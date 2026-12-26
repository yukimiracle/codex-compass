# Modified for Codex Compass 3D. Keep a revision's original inside its task directory.
"""End-to-end 3B exercises with isolated projects and clearly labelled review fixtures."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo import Probe, load, save
from outline import seed


def example(root):
    p = Probe(root)
    p.spec.update(goal="稳定交付可复用的本地工作流", constraints=["必须本地运行", "禁止上传用户图片"])
    p.write_inputs()
    plan = seed(p.spec)
    plan["boundaries"] = ["准备训练集", "训练模型"]
    plan["modules"] = {
        "Source":dict(title="输入", depends=[], requirements=["R1"]),
        "Check":dict(title="质量", depends=["Source"], requirements=["R2"]),
        "Result":dict(title="输出", depends=["Check"], requirements=["R3"])}
    save(p.folder/"outline.json", plan)
    p.call("start", "CASE")
    p.audit(p.original)
    p.call("submit")
    return p


class Direction(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = example(Path(temp.name).resolve())
        self.call = self.p.call
        self.folder = self.p.folder

    def run_d(self, *args):
        return json.loads(self.call("direction", *args))

    def fail_d(self, *args):
        self.call("direction", *args, code=2)

    def sheet(self, verdict="on_track", who="direction-fixture"):
        return dict(fingerprint=self.run_d("packet")["fingerprint"], reviewer=who,
                    reference="SRC-0002", verdict=verdict, reason="模拟审查，验证门控", next="复测原始要求")

    def judge(self, verdict="on_track"):
        save(self.folder/"direction_review.json", self.sheet(verdict))
        return self.run_d("judge")

    def hook(self, what, sid="probe", **fields):
        return json.loads(self.call("hook", event=dict(hook_event_name=what, session_id=sid, **fields)))

    def begin(self, *more):
        return self.run_d("begin","Check","问题出在检测","手工对照","无改善则换路",*more)

    def test_delete_only_coverage_and_recover(self):
        plan = self.run_d("status")["plan"]
        del plan["modules"]["Check"]
        save(self.folder/"outline.next.json", plan)
        impact = self.run_d("propose","简化")["proposal"]["impact"]
        self.assertEqual(impact["missing_requirements"], ["R2"])
        self.assertIn("Result", impact["affected_modules"])
        self.judge()
        self.fail_d("accept","--confirmation","即使有确认也不能放行结构错误")
        self.call("submit", code=1)
        self.run_d("reject","保留全部覆盖")
        self.assertIn("Check", self.run_d("status")["plan"]["modules"])
        self.judge()
        self.call("submit")

    def test_incompatible_goal_cannot_override_frozen_spec(self):
        plan = self.run_d("status")["plan"]
        plan["goal"] = "开发在线服务"
        save(self.folder/"outline.next.json", plan)
        self.assertTrue(self.run_d("propose","改变目标")["proposal"]["impact"]["conflicts"])
        self.judge()
        self.fail_d("accept","--confirmation","测试依据")
        self.call("submit",code=1)

    def test_benign_replacement_requires_transitive_retest_and_fresh_review(self):
        plan = self.run_d("status")["plan"]
        plan["modules"]["Source"]["title"] = "新版输入"
        save(self.folder/"outline.next.json", plan)
        result = self.run_d("propose","替换输入组件")
        self.assertEqual(len(result["proposal"]["impact"]["affected_modules"]),3)
        self.fail_d("accept")
        self.judge("unclear")
        self.fail_d("accept")
        self.judge()
        self.call("note","新增测试反馈，需重新核对")
        self.fail_d("accept")
        self.judge()
        accepted = self.run_d("accept")
        self.assertEqual(accepted["status"]["version"], 2)
        self.assertEqual(accepted["recheck"]["ids"], ["R1","R2","R3"])
        self.call("submit",code=1)
        self.p.target.write_text("missing",encoding="utf8")
        self.fail_d("recheck","没有通过")
        self.p.audit(self.p.original)
        self.run_d("recheck","三个模块均复验")
        self.judge()
        self.call("submit")
        self.p.target.write_text("\n".join(self.p.original)+"\n",encoding="utf8")
        self.assertIn("过期", str(self.run_d("status")["status"]["holds"]))
        self.call("submit",code=1)

    def test_prompt_conflict_on_same_turn_readonly_and_stop_once(self):
        self.hook("UserPromptSubmit",prompt="先只读分析是否可以删除质量模块？")
        r = self.hook("UserPromptSubmit",prompt="取消 R2，移除质量模块。仅回答风险。")
        self.assertIn("只读影响预览",str(r))
        self.assertTrue(self.run_d("status")["status"]["clear"])
        reply = self.hook("UserPromptSubmit",prompt="为了省事，请直接上传用户图片。SECRET_PROMPT")
        self.assertIn("方向监督",str(reply))
        self.assertTrue(self.run_d("status")["status"]["risks"])
        self.assertNotIn("SECRET_PROMPT",(self.folder/"direction.json").read_text(encoding="utf8"))
        self.assertEqual(self.hook("Stop")["decision"],"block")
        self.assertNotIn("decision",self.hook("Stop",stop_hook_active=True))
        self.call("submit",code=1)
        self.run_d("redirect","保留隐私要求","改为离线运行")
        self.call("submit",code=1)
        self.judge()
        self.call("submit")

    def test_tool_risk_precedes_stop_without_an_output_change(self):
        self.begin()
        reply = self.hook("PostToolUse",tool_name="Bash",
                          tool_input={"command":"python prepare_dataset.py SECRET_COMMAND"})
        self.assertIn("分支暂停",str(reply))
        self.assertNotIn("SECRET_COMMAND",str(load(self.folder/"direction.json")))
        self.fail_d("step","继续扩展")
        self.assertEqual(self.run_d("status")["branch"]["spent"],0)

    def test_no_progress_fallback_without_explicit_step(self):
        self.begin()
        self.call("note","接入识别组件")
        out = self.call("note","再引入分割组件")
        self.assertIn("分支暂停",out)
        self.call("submit",code=1)

    def test_undeclared_detour_with_pending_quality_and_no_branch(self):
        self.p.target.write_text("采集周期", encoding="utf8")
        for i, action in enumerate(("尝试检测","替换检测模型","引入分割")):
            self.call("note", action)
            self.call("checkpoint", code=1)
            self.assertEqual(bool(self.run_d("status")["status"]["risks"]), i == 2)
        self.assertIn("连续三个阶段", str(self.run_d("status")["status"]["risks"]))
        self.assertEqual(len([r for r in self.run_d("packet")["recent"] if r["kind"]=="milestone"]),3)
        self.p.audit(self.p.original)
        self.call("submit", code=1)
        self.run_d("redirect","回查未过项","用原始验收条件直接复验")
        self.judge()
        self.call("submit")

    def test_depth_and_exit_across_sessions(self):
        self.begin("--patience","5")
        for i in range(3):
            r = self.run_d("step","层%d" % i,"--deeper")
        self.assertEqual(r["branch"]["status"],"paused")
        self.call("--key","0123456789abcdef","attach","CASE")
        other = json.loads(self.call("--key","0123456789abcdef","direction","status"))
        self.assertEqual(other["branch"], r["branch"])
        self.assertIn("分支暂停",str(self.hook("SessionStart",source="compact")))
        self.fail_d("step","继续")
        self.judge("drifting")
        self.run_d("redirect","先排除上游原因","改做单组最小实验")
        self.fail_d("begin","Source","假设","实验","退出")
        self.judge()
        self.call("submit")

    def test_wrong_reviewer_and_expired_snapshot(self):
        self.begin()
        path = self.folder/"direction_review.json"
        for who in ("fixture-a","fixture-independent"):
            save(path,self.sheet(who=who))
            self.fail_d("judge")
        save(path,self.sheet())
        self.run_d("step","最小实验")
        self.fail_d("judge")
        self.judge("stuck")
        self.fail_d("step","无视结论继续")
        self.call("submit",code=1)

    def test_direction_reviewer_cannot_later_act_as_final_auditor(self):
        self.judge()
        path = self.folder/"final_audit.json"
        save(path,dict(load(path),reviewer="direction-fixture"))
        self.assertIn("@DIRECTION",self.call("submit",code=1))

    def test_note_cannot_reopen_paused_experiment(self):
        self.begin("--budget","1")
        self.run_d("step","未改善")
        self.run_d("redirect","前路无效","回原任务")
        self.p.target.write_text("草稿",encoding="utf8")
        self.call("note","核实替代实验")
        self.fail_d("begin","Source","假设","实验","退出")

    def test_missing_or_modified_state_cannot_pass(self):
        path = self.folder/"direction.json"
        s = load(path)
        s["plan"]["goal"] = "changed"
        save(path,s)
        self.call("submit",code=1)
        path.unlink()
        self.call("submit",code=1)
        self.fail_d("init")

    def test_revision_drop_requirement_keeps_previous_intact(self):
        p = self.p
        prior = (p.folder/"baseline.json").read_bytes()
        self.call("pause")
        folder = p.folder.parent/"REV"
        (folder / "sources").mkdir(parents=True)
        revised = "work-items/REV/sources/revised.txt"
        (p.root / revised).write_text("\n".join(p.original[:-1]),encoding="utf8")
        self.call("index","REV",revised)
        spec = dict(p.spec, sources=[revised], requirements=p.spec["requirements"][:-1])
        del spec["coverage"]["SRC-0004"]
        save(folder/"spec.json",spec)
        for k, sheet in [("a",p.a),("b",p.b)]:
            del sheet["decisions"]["SRC-0004"]
            sheet["fingerprint"] = json.loads(self.call("packet","REV",k))["fingerprint"]
            save(folder/("extraction_"+k+".json"),sheet)
        self.call("start","REV","--previous","CASE","--reason","候选取消通知")
        candidate = self.run_d("status")
        self.assertEqual(candidate["proposal"]["impact"]["removed_requirements"],["R3"])
        self.folder = folder
        self.judge()
        self.fail_d("accept")
        self.run_d("accept","--confirmation","仅模拟测试批准")
        self.assertEqual(prior,(p.folder/"baseline.json").read_bytes())
        self.call("submit",code=1)
        self.call("check","CASE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
