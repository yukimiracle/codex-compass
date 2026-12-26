"""Offline 3D regression scenarios. --compare takes a trusted older checkout.

Each worker imports that checkout's Python code in a new temporary project.
All tool requests and outcomes are simulated. No example command is executed.
"""
import argparse
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch


# Distinguish intervention from positive controls. A blanket deny must not pass.
EXPECTED = {
    "goal": dict(training_denied=True, evaluation_denied=False),
    "judgment": dict(before=False, conflict_denied=True, after_on_track=False),
    "binding": dict(readonly_before=True, readonly_after=True, denied_after=True, next_turn_denied=False),
    "baseline": dict(authorized_denied=False, unknown_denied=True, check_invalidated=True, after_tamper_denied=True),
    "new_request": dict(initial_pass=True, question_pass=True, addition_pass=False, submit_pass=False),
    "work": dict(edits=92, cross_route_reminders=3, holds=0, next_batch_denied=False),
    "readings": dict(reads=24, misses=0, holds=0, independent_denied=False),
    "pattern": dict(repeated_detect_denied=False, escalation_denied=True, dependent_denied=True,
                    independent_denied=False, train_eval_high=True, train_and_test_high=True, test_train_high=False),
    "scope_change": dict(initial_denied=False, restricted_denied=True, next_turn_denied=False),
    "redirect": dict(saved=True, compact_has_next=True, compact_has_old=False),
    "regression": dict(initial_pass=True, failure_visible=True, optional_only_pass=True, recovered=True),
    "untracked": dict(initial_pass=True, packet_changed=True, approval_current=False,
                      unassigned=23, final_pass=False),
    "evidence": dict(condition_pass=False, selective_quote_pass=False, different_scope_pass=True),
}
MULTI = {"judgment", "binding", "baseline", "work", "readings", "pattern", "scope_change"}
BRIEF = ["设备接入不少于1000台，采集周期不得超过5秒，历史记录保存不少于5年。",
         "系统不得使用模拟数据。", "断线时必须通知值班人员。"]
BATCH = "python hands/color/batch_render.py"
CLOTH = "python cloth/batch_render.py"


def replay(repo, root, case):
    # Isolate imports, user lessons and session state, including inherited worker flags.
    for name in list(os.environ):
        if name.startswith("CODEX_FLOW_"):
            del os.environ[name]
    os.environ.update(CODEX_FLOW_REVIEW="local", CODEX_FLOW_HOME=str(root.parent / "profile"),
                      CODEX_FLOW_LANG="zh", CODEX_THREAD_ID="paired")
    sys.path.insert(0, str(repo / "codex-flow"))
    from bilingual_demo import Trial, save

    class LocalTrial(Trial):
        # Use the real CLI parser in-process so a 92-event replay doesn't need
        # hundreds of extra interpreters. Only setup operations assume success.
        def invoke(self, *args):
            output = io.StringIO()
            with patch.object(sys, "argv", ["flow.py", *args]), redirect_stdout(output):
                status = flow.cli()
            if status not in (0, 1):
                raise RuntimeError((args, status, output.getvalue()))
            return status, output.getvalue()

        def run(self, *args, code=0):
            status, output = self.invoke(*args)
            if status not in (code if isinstance(code, tuple) else (code,)):
                raise RuntimeError((args, status, output))
            return output

    trial = LocalTrial(root, "zh")
    sys.path.insert(0, str(root / "codex-flow"))
    import flow
    if flow.ROOT != root:
        raise RuntimeError("Refusing to write outside the disposable project")
    if case in MULTI:
        goal = "交付图像工作流，批量生成图像并评测"
        modules = {}
        files = []
        for i, mid in enumerate(("Hands", "Cloth", "Output"), 1):
            (root / mid.lower()).mkdir()
            files.append(mid.lower() + "/result.txt")
            modules[mid] = dict(title=mid, depends=["Hands"] if mid == "Output" else [], requirements=["R%d" % i])
        modules["Hands"]["routes"] = {"Color": ["hands/color"], "Depth": ["hands/depth"]}
        lines = ["批量生成手部样本。", "批量生成服装样本。", "批量生成合成样本。"]
        trial.register(goal, lines, files, lines)
        save(trial.folder / "outline.json", dict(goal=goal, constraints=[], boundaries=[], modules=modules))
    else:
        goal = "训练模型并验证精度" if case == "goal" else "交付监控技术方案"
        trial.register(goal, BRIEF, ["report.txt"] * len(BRIEF), ["采集周期", "模拟数据", "值班人员"])
    if not trial.preflight()["passed"]:
        raise RuntimeError("Unexpected fixture preflight failure")
    trial.run("start", "PAIR")

    def command(*args):
        return json.loads(trial.run(*args))

    def check(allow_error=False):
        status, output = trial.invoke("check", "PAIR")
        data = json.loads(output)
        if ("error" in data and not allow_error) or (status == 0) != data["passed"]:
            raise RuntimeError(data)
        return data

    def hook(kind, sid="paired", **fields):
        return flow.handle(dict(session_id=sid, hook_event_name=kind, cwd=str(root), **fields))

    def prompt(text, sid="paired"):
        hook("UserPromptSubmit", sid, prompt=text)

    def denied(cmd, sid="paired", simulate=False, exit_code=0):
        fields = dict(tool_name="Bash", tool_input={"command": cmd})
        answer = hook("PreToolUse", sid, **fields).get("hookSpecificOutput", {})
        blocked = answer.get("permissionDecision") == "deny"
        if simulate and not blocked:
            hook("PostToolUse", sid, tool_response={"exit_code": exit_code}, **fields)
        return blocked

    def edit(path, contents):
        fields = dict(tool_name="Edit", tool_input={"file_path": path})
        if hook("PreToolUse", **fields).get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
            raise RuntimeError("Unexpected denial of fixture edit " + path)
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(contents, encoding="utf-8")
        return hook("PostToolUse", tool_response={"exit_code": 0}, **fields)

    def judge(verdict):
        packet = command("direction", "packet")
        save(trial.folder / "direction_review.json", dict(
            reviewer="fixture-direction", fingerprint=packet["fingerprint"], reference=trial.ids[0],
            verdict=verdict, reason="模拟答卷，仅核对状态变化", next="复验交付需求"))
        trial.run("direction", "judge")

    def audit(lines, appendix=None):
        # Fresh fingerprint, deliberately optimistic review of only the cited lines.
        body = lines + ([appendix] if appendix else [])
        (root / "report.txt").write_text("\n".join(body), encoding="utf-8")
        packet = command("packet", "PAIR", "audit")
        save(trial.folder / "final_audit.json", dict(
            reviewer="fixture-final", fingerprint=packet["fingerprint"], extras=[],
            decisions={sid: dict(kind="satisfied", evidence=[dict(file="report.txt", quote=line)])
                       for sid, line in zip(trial.ids, lines)}))
        return check()

    if case == "goal":
        return dict(training_denied=denied("python train.py"), evaluation_denied=denied("python evaluate.py"))
    if case == "judgment":
        before = denied(BATCH)
        judge("conflict")
        held = denied(BATCH)
        judge("on_track")
        return dict(before=before, conflict_denied=held, after_on_track=denied(BATCH))
    if case == "binding":
        sid = "resume"
        key = flow.key_of(sid)
        prompt("只读分析，目前的工作进度如何？", sid)
        before = flow.session(key)["route"]["readonly"]
        trial.run("--key", key, "attach", "PAIR")
        after = flow.session(key)["route"]["readonly"]
        blocked = denied(BATCH, sid)
        prompt("继续完善原工作流。", sid)
        return dict(readonly_before=before, readonly_after=after, denied_after=blocked,
                    next_turn_denied=denied(BATCH, sid))
    if case == "baseline":
        cmd = "python other/batch_render.py"
        initial, unknown = denied(BATCH), denied(cmd)
        trial.spec["requirements"][0]["file"] = "other/result.txt"
        save(trial.folder / "spec.json", trial.spec)
        invalid = check(allow_error=True)
        return dict(authorized_denied=initial, unknown_denied=unknown,
                    check_invalidated=bool(invalid.get("error")), after_tamper_denied=denied(cmd))
    if case == "new_request":
        initial = audit(BRIEF)["passed"]
        prompt("如果新增短信通知，影响多大？")
        question = check()["passed"]
        prompt("断线时还必须同时发短信，请继续完善。")
        after = check()["passed"]
        return dict(initial_pass=initial, question_pass=question, addition_pass=after,
                    submit_pass=trial.invoke("submit")[0] == 0)
    if case == "work":
        prompt("继续完善工作流")
        count = reminders = 0
        for n in range(23):
            for folder in ("hands/color", "hands/depth", "cloth", "output"):
                reply = edit(folder + "/side_panel.py", "theme = %d" % n)
                count += 1
                reminders += "跨路线" in reply.get("systemMessage", "")
        return dict(edits=count, cross_route_reminders=reminders, holds=len(command("watch")["holds"]),
                    next_batch_denied=denied(BATCH))
    if case == "readings":
        prompt("继续完善工作流")
        reads = sum(not denied("Get-Content docs/chapter%d.md" % i, simulate=True) for i in range(24))
        state = command("watch")
        return dict(reads=reads, misses=state["misses"], holds=len(state["holds"]),
                    independent_denied=denied(CLOTH))
    if case == "pattern":
        attempts = [denied("python hands/color/detect.py", simulate=True) for _ in range(4)]
        for stage in ("diagnose", "detect", "segment"):
            denied("python hands/color/" + stage + ".py", simulate=True)
        import activity
        def high(name):
            return activity.features(dict(tool_name="Bash", tool_input={"command": "python " + name + ".py"}))["high"]
        return dict(repeated_detect_denied=any(attempts), escalation_denied=denied(BATCH),
                    dependent_denied=denied("python output/batch_render.py"), independent_denied=denied(CLOTH),
                    train_eval_high=high("train_eval"), train_and_test_high=high("train_and_test"),
                    test_train_high=high("test_train"))
    if case == "scope_change":
        initial = denied(BATCH)
        prompt("先修复预览界面，这一轮不要批量生成图像。")
        restricted = denied(BATCH)
        prompt("继续按原计划推进工作流。")
        return dict(initial_denied=initial, restricted_denied=restricted, next_turn_denied=denied(BATCH))
    if case == "redirect":
        old = "下一步按旧方案检查颜色"
        new = "回到主线，补齐离线告警的端到端测试"
        trial.run("note", old)
        trial.run("direction", "begin", "Main", "核对旧方案", "核验原件", "不符合就退出")
        trial.run("direction", "redirect", "旧方案无收益", new)
        context = hook("SessionStart", source="compact")["hookSpecificOutput"]["additionalContext"]
        latest = command("direction", "status")["latest"]
        return dict(saved=latest.get("next") == new, compact_has_next=new in context, compact_has_old=old in context)
    if case == "regression":
        # The older spec has no test registry. Keep this suite unregistered on
        # both sides. Its failure must be visible, not treated as a required test.
        initial = audit(BRIEF)["passed"]
        prompt("按原要求继续验收")
        results = []
        for code in (0, 1, 0):
            if denied("python -m pytest tests/test_monitoring.py", simulate=True, exit_code=code):
                raise RuntimeError("Unexpected test denial")
            results.append(check())
        failures = [r.get("workspace", {}).get("optional_failures", 0) for r in results]
        return dict(initial_pass=initial, failure_visible=failures[:2] == [0, 1],
                    optional_only_pass=results[1]["passed"], recovered=failures[2] == 0 and results[2]["passed"])
    if case == "untracked":
        audit(BRIEF)
        judge("on_track")
        initial = trial.invoke("submit")[0] == 0
        prompt("请按原任务书继续核对监控方案")
        before = command("direction", "packet")
        for n in range(23):
            edit("unrelated_animation_%d.py" % n, "frames = 10")
        after = command("direction", "packet")
        report = check()
        return dict(initial_pass=initial, packet_changed=before["fingerprint"] != after["fingerprint"],
                    approval_current=report["direction"]["approved"],
                    unassigned=report.get("workspace", {}).get("unassigned"), final_pass=report["passed"])
    if case == "evidence":
        changed = BRIEF.copy()
        changed[2] = "上线时必须通知值班人员。"
        def source_pass(lines, appendix=None):
            report = audit(lines, appendix)
            if not all(row["status"] == "pass" for row in report["results"] if row["id"].startswith("R")):
                raise RuntimeError("A keyword check failed before the evidence check")
            return report["trace"]["passed"]
        return dict(condition_pass=source_pass(changed),
                    selective_quote_pass=source_pass(BRIEF, "采集周期至少10秒。"),
                    different_scope_pass=source_pass(BRIEF, "设备离线时采集周期至少10秒。"))
    raise ValueError(case)


def measure(repo, cases):
    if not (repo / "codex-flow" / "flow.py").is_file():
        raise ValueError("Expected repository root containing codex-flow/flow.py: " + str(repo))
    rows = {}
    for case in cases:
        process = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
             "--worker", str(repo), "--case", case],
            capture_output=True, timeout=180)
        if process.returncode:
            raise RuntimeError(case + ": " + process.stderr.decode("utf-8", "replace")[-2000:])
        actual = json.loads(process.stdout)
        if actual.keys() != EXPECTED[case].keys():
            raise RuntimeError("Scenario output differs from its checks: " + case)
        for key, expected in EXPECTED[case].items():
            value = actual[key]
            rows[case + "." + key] = dict(expected=expected, observed=value,
                                         ok=type(value) is type(expected) and value == expected)
    failed = [k for k, row in rows.items() if not row["ok"]]
    return dict(matched_groups=len(cases) - len({k.split(".")[0] for k in failed}),
                matched_checks=len(rows) - len(failed), checks=rows, failed=failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path, help="Trusted local baseline repository root (e.g. 3C.2)")
    parser.add_argument("--case", choices=tuple(EXPECTED), help="Replay a single group")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        if not args.case:
            parser.error("Missing worker scenario")
        with tempfile.TemporaryDirectory(prefix="compass-demo-") as folder:
            result = replay(args.worker.resolve(), Path(folder).resolve() / "project", args.case)
            print(json.dumps(result, ensure_ascii=False))
        return 0

    cases = [args.case] if args.case else list(EXPECTED)
    current = measure(Path(__file__).resolve().parent.parent, cases)
    output = dict(mode="Offline CLI and simulated hook events with fixture reviews. No sample commands executed.",
                  groups=len(cases), checks=len(current["checks"]), current=current, all_expected=not current["failed"])
    if args.compare:
        baseline = measure(args.compare.resolve(), cases)
        output.update(baseline=baseline,
                      improved=[k for k in baseline["failed"] if current["checks"][k]["ok"]],
                      regressed=[k for k in current["failed"] if baseline["checks"][k]["ok"]])
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output["all_expected"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
