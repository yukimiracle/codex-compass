# Modified for Codex Compass 3D. Allow source-backed scenario fixtures.
"""Replay omission tests in an isolated installation. The three review sheets are fixtures."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from install import install


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class Probe:
    def __init__(self, root, original=None):
        self.root = root
        install(root)
        self.folder = root / "work-items" / "CASE"
        self.source = root / "需求.txt"
        self.target = root / "交付.txt"
        self.original = original or ["设备监控平台", "设备接入不少于1000台，采集周期不得超过5秒，历史记录保存不少于5年。",
                         "系统不得使用模拟数据。", "断线时必须通知值班人员。"]
        self.source.write_text("\n".join(self.original), encoding="utf-8")
        self.call("index", "CASE", self.source.name)
        self.units = load(self.folder / "source_index.json")["units"]
        self.a = self.sheet("a")
        self.b = self.sheet("b")
        self.spec = dict(goal="准确交付技术条款", sources=[self.source.name],
                         requirements=[dict(id="R%d" % i, file=self.target.name, criterion=text,
                                            check="contains", terms=[term])
                                       for i, (text, term) in enumerate(zip(self.original[1:],
                                            ["采集周期", "模拟数据", "值班人员"]), 1)],
                         coverage={u["id"]: (dict(ids=["R%d" % i]) if i else
                                   dict(ids=[], reason="标题")) for i, u in enumerate(self.units)})
        self.write_inputs()

    def call(self, *args, code=0, event=None):
        command = [sys.executable, "-I", "-X", "utf8", str(self.root/"codex-flow"/"flow.py"), *args]
        data = json.dumps(event).encode() if event else b""
        p = subprocess.run(command, cwd=self.root, env=dict(os.environ, CODEX_THREAD_ID="probe", CODEX_FLOW_REVIEW="local",
                           CODEX_FLOW_HOME=os.environ.get("CODEX_FLOW_TEST_HOME") or str(self.root / ".test-profile")),
                           input=data, capture_output=True, timeout=25)
        if p.returncode != code:
            raise AssertionError((args, p.returncode, p.stdout.decode(), p.stderr.decode()))
        return p.stdout.decode()

    def sheet(self, role):
        package = json.loads(self.call("packet", "CASE", role))
        return dict(reviewer="fixture-" + role, fingerprint=package["fingerprint"],
                    decisions={u["id"]: (dict(kind="requirement", claims=[u["text"]]) if i else
                               dict(kind="background", reason="标题")) for i, u in enumerate(self.units)})

    def write_inputs(self):
        for key, value in (("extraction_a", self.a), ("extraction_b", self.b), ("spec", self.spec)):
            save(self.folder / (key + ".json"), value)

    def audit(self, lines):
        self.target.write_text("\n".join(lines), encoding="utf-8")
        packet = json.loads(self.call("packet", "CASE", "audit"))
        audit = dict(reviewer="fixture-independent", fingerprint=packet["fingerprint"], extras=[],
                     decisions={u["id"]: (dict(kind="satisfied", evidence=[dict(file=self.target.name,
                                quote=lines[i])]) if i else dict(kind="background", reason="标题"))
                                for i, u in enumerate(self.units)})
        save(self.folder/"final_audit.json", audit)
        return audit


def exercise(root):
    p = Probe(root)
    report = dict(mode="隔离测试，使用固定答卷，未调用外部模型", cases={})
    def reject(case, expected):
        p.write_inputs()
        data = json.loads(p.call("preflight", "CASE", code=1))
        if not expected <= {err["code"] for err in data["errors"]}:
            raise AssertionError((case, data))
        report["cases"][case] = dict(blocked=True, details=data["errors"])
        p.spec, p.a, p.b = json.loads(reference)

    reference = json.dumps([p.spec, p.a, p.b])
    for sheet in [p.a, p.b]:
        del sheet["decisions"]["SRC-0004"]
    del p.spec["coverage"]["SRC-0004"]
    p.spec["requirements"].pop()
    reject("missing_source", {"missing_source", "extraction_gap"})
    p.call("start", "CASE", code=2)
    if (p.folder/"baseline.json").exists():
        raise AssertionError("不完整任务错误地冻结了基线")
    p.spec["coverage"]["SRC-0003"] = dict(ids=[], reason="错误归为背景")
    reject("misclassified", {"misclassified"})
    p.b["decisions"]["SRC-0002"]["claims"] = ["设备接入不少于1000台"]
    reject("disagreement", {"unresolved"})
    for key, old, new in [("changed_limit", "不得超过", "不得少于"), ("wrong_unit", "5秒", "5分钟"),
                          ("lost_clause", "，历史记录保存不少于5年", "")]:
        p.spec["requirements"][0]["criterion"] = p.original[1].replace(old, new)
        reject(key, {"changed_limit"})
    p.spec["requirements"].append(dict(id="R99", file=p.target.name, criterion="承诺免费维护",
                                       check="contains", terms=["维护"]))
    reject("unfounded", {"unfounded"})
    p.write_inputs()
    p.call("start", "CASE")
    # A permissive text check and an inaccurate external audit both say 'pass'.
    bad = p.original.copy()
    bad[1] = bad[1].replace("，历史记录保存不少于5年", "")
    p.audit(bad)
    failure = json.loads(p.call("check", "CASE", code=1))
    if (not all(r["status"] == "pass" for r in failure["results"][:-1])
            or "5年" not in str(failure["trace"]["audit_errors"])):
        raise AssertionError(failure)
    report["cases"]["final_omission"] = dict(blocked=True, original_checks_passed=True,
                                            errors=failure["trace"]["audit_errors"])
    p.target.write_text("\n".join(p.original), encoding="utf-8")
    stale = json.loads(p.call("check", "CASE", code=1))
    if "过期" not in str(stale["trace"]):
        raise AssertionError(stale)
    report["cases"]["stale_audit"] = dict(blocked=True)
    p.audit(p.original)
    p.call("submit")
    final = json.loads(p.call("check", "CASE"))
    if not final["passed"]:
        raise AssertionError(final)
    report["cases"]["repaired"] = dict(passed=True)
    report["all_expected"] = True
    return report


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory() as d:
        print(json.dumps(exercise(Path(d).resolve()), indent=2, ensure_ascii=False))
