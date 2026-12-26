# Modified for Codex Compass 3D: cover scoped authorization and supervision behavior.
"""Exercise 3C.1 through installed local hooks. Commands are event data only."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo import Probe, save


class IsolationTests(unittest.TestCase):
    def start(self, routes=False, constraints=(), cost_budget=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        original = ["图像工作流", "批量生成手部样本。", "批量生成服装样本。", "批量生成合成样本。"]
        self.p = p = Probe(Path(temp.name).resolve(), original=original)
        self.sid = "probe"
        p.spec.update(goal="交付图像工作流，批量生成图像并评测", constraints=list(constraints))
        modules = {}
        # The dependent's directory deliberately differs from its module ID.
        folders = (("Hands", "hands"), ("Cloth", "cloth"), ("Compose", "outputs"))
        for req, (name, folder) in zip(p.spec["requirements"], folders):
            req["terms"] = [req["criterion"]]
            req["file"] = folder + "/result.txt"
            (p.root / req["file"]).parent.mkdir()
            modules[name] = dict(title=name, requirements=[req["id"]],
                                 depends=["Hands"] if name == "Compose" else [])
        if routes:
            modules["Hands"]["routes"] = {"Depth": ["hands/depth"], "Color": ["hands/color"]}
        p.write_inputs()
        plan = dict(goal=p.spec["goal"], constraints=p.spec["constraints"], boundaries=[], modules=modules)
        if cost_budget is not None:
            plan["cost_budget"] = cost_budget
        save(p.folder / "outline.json", plan)
        p.call("start", "CASE")

    def hook(self, kind, **data):
        event = dict(session_id=self.sid, hook_event_name=kind, **data)
        output = json.loads(self.p.call("hook", event=event))
        self.assertNotIn("执行异常", str(output), event)
        return output.get("hookSpecificOutput", {})

    def gate(self, command, deny=False):
        result = self.hook("PreToolUse", tool_name="Bash", tool_input=dict(command=command))
        self.assertEqual(result.get("permissionDecision"), "deny" if deny else None, (command, result))
        if deny:
            self.assertEqual(result["hookEventName"], "PreToolUse")
            self.assertTrue(result["permissionDecisionReason"].strip())
            self.assertNotIn("无法核对高成本操作", result["permissionDecisionReason"])

    def run_script(self, path):
        command = "python " + path + ".py"
        self.gate(command)
        self.hook("PostToolUse", tool_name="Bash", tool_input=dict(command=command),
                  tool_response=dict(exit_code=0))

    def drift(self, folder):
        for action in ("diagnose", "detect", "segment"):
            self.run_script(folder + "/" + action)

    def test_branch_blocks_only_related_actions(self):
        self.start(routes=True)
        self.gate("python hands/depth/batch_render.py")
        self.drift("hands/depth")
        for action in ("detect", "segment", "batch_render"):
            with self.subTest(action=action):
                self.gate("python hands/depth/" + action + ".py", deny=True)
                self.gate("python hands/color/" + action + ".py")
                self.gate("python cloth/" + action + ".py")
        self.gate("python hands/depth/evaluate.py --sample 1")
        self.run_script("cloth/batch_render")
        self.gate("python hands/color/batch_render.py")
        self.gate("python hands/depth/batch_render.py", deny=True)

    def test_modules_without_routes_and_uncertain_ownership(self):
        self.start()
        self.gate("python outputs/batch_render.py")
        self.drift("hands")
        for folder in ("hands", "outputs", "unknown"):
            with self.subTest(folder=folder):
                self.gate("python " + folder + "/batch_render.py", deny=True)
        self.gate("python outputs/evaluate.py --sample 2")
        self.gate("python cloth/detect.py")
        self.gate("python cloth/tools/batch_render.py")

    def test_unscoped_training_affects_entire_module(self):
        self.start(routes=True)
        self.gate("python hands/color/batch_render.py")
        self.gate("python hands/depth/train.py", deny=True)
        self.gate("python hands/depth/batch_render.py", deny=True)
        self.gate("python hands/color/batch_render.py", deny=True)
        self.gate("python outputs/batch_render.py", deny=True)
        self.gate("python cloth/batch_render.py")
        self.gate("python hands/depth/evaluate.py")

    def test_project_boundary_overrides_local_isolation(self):
        self.start(constraints=["禁止训练模型"])
        self.drift("hands")
        self.gate("python cloth/batch_render.py")
        self.gate("python hands/train.py", deny=True)
        self.gate("python cloth/batch_render.py", deny=True)
        self.gate("python cloth/evaluate.py --sample 3")

    def test_project_goal_change_holds_costly_work(self):
        self.start()
        self.gate("python cloth/batch_render.py")
        self.hook("UserPromptSubmit", prompt="请修改总体目标，取消成图质量要求")
        self.gate("python cloth/batch_render.py", deny=True)
        self.gate("python hands/batch_render.py", deny=True)
        self.gate("python hands/evaluate.py --sample 4")

    def test_project_cost_budget_is_shared_across_modules(self):
        self.start(cost_budget=1)
        self.run_script("cloth/evaluate")
        self.run_script("hands/batch_render")
        self.gate("python cloth/batch_render.py", deny=True)
        self.gate("python hands/batch_render.py", deny=True)
        self.gate("python cloth/evaluate.py --sample 5")

    def test_explicit_experiment_cost_review_stays_local(self):
        self.start()
        self.p.call("direction", "begin", "Hands", "改善手部细节", "固定输入对照", "无改善就结束")
        self.run_script("hands/batch_render")
        self.run_script("cloth/batch_render")
        self.gate("python hands/batch_render.py", deny=True)
        self.gate("python outputs/batch_render.py", deny=True)
        state = json.loads(self.p.call("direction", "status"))
        self.assertEqual(state["branch"]["status"], "paused")
        self.assertEqual([(r["scope"], r["module"]) for r in state["risk_scopes"].values()],
                         [("module", "Hands")])

    def test_independent_exploration_can_begin_while_other_risk_is_open(self):
        self.start()
        self.drift("hands")
        for module in ("Hands", "Compose", "Cloth"):
            self.p.call("direction", "begin", module, "改善细节", "对照测试", "无改善就结束",
                        code=0 if module == "Cloth" else 2)
        self.gate("python cloth/batch_render.py")
        self.gate("python hands/batch_render.py", deny=True)

    def test_explicit_exploration_budget_is_local_to_module_and_dependents(self):
        self.start(routes=True)
        self.p.call("direction", "begin", "Hands", "改善手部细节", "固定输入对照",
                    "无改善就结束", "--budget", "1")
        result = json.loads(self.p.call("direction", "step", "对照成图未改善"))
        self.assertEqual(result["branch"]["status"], "paused")
        self.gate("python hands/depth/batch_render.py", deny=True)
        self.gate("python hands/color/batch_render.py", deny=True)
        self.gate("python outputs/batch_render.py", deny=True)
        self.run_script("cloth/batch_render")
        self.gate("python cloth/batch_render.py")
        self.gate("python hands/evaluate.py")

    def test_chain_does_not_join_distinct_modules_or_routes(self):
        self.start(routes=True)
        self.run_script("hands/depth/diagnose")
        self.run_script("cloth/detect")
        self.run_script("hands/color/segment")
        for folder in ("hands/depth", "hands/color", "cloth"):
            with self.subTest(folder=folder):
                self.gate("python " + folder + "/detect.py")
                self.gate("python " + folder + "/batch_render.py")

    def test_distinct_risks_coexist_across_sessions(self):
        self.start(routes=True)
        self.drift("hands/depth")
        self.sid = "resumed"
        key = hashlib.sha256(self.sid.encode()).hexdigest()[:16]
        self.p.call("--key", key, "attach", "CASE")
        self.hook("SessionStart", source="compact")
        self.gate("python hands/depth/segment.py", deny=True)
        self.gate("python cloth/batch_render.py")
        self.drift("cloth")
        self.sid = "probe"
        self.gate("python cloth/batch_render.py", deny=True)
        self.gate("python hands/depth/batch_render.py", deny=True)
        self.gate("python hands/color/batch_render.py")

    def test_unrelated_progress_neither_resets_chain_nor_clears_hold(self):
        self.start()
        self.run_script("hands/diagnose")
        self.run_script("hands/detect")
        cloth = self.p.spec["requirements"][1]
        (self.p.root / cloth["file"]).write_text(cloth["criterion"], encoding="utf-8")
        self.run_script("cloth/evaluate")
        self.assertEqual(json.loads(self.p.call("watch"))["progress"], 1)
        self.run_script("hands/segment")
        self.gate("python hands/batch_render.py", deny=True)
        self.gate("python cloth/batch_render.py")
        compose = self.p.spec["requirements"][2]
        (self.p.root / compose["file"]).write_text(compose["criterion"], encoding="utf-8")
        self.run_script("outputs/evaluate")
        self.assertEqual(json.loads(self.p.call("watch"))["progress"], 2)
        self.gate("python hands/detect.py", deny=True)
        self.gate("python cloth/batch_render.py")

    def test_mixed_invocation_cannot_borrow_unrelated_permission(self):
        self.start()
        self.drift("hands")
        good, held = "python cloth/batch_render.py", "python hands/batch_render.py"
        for command in (good + " && " + held, held + " && " + good):
            with self.subTest(command=command):
                self.gate(command, deny=True)
        self.gate(good)

    def test_local_judgment_is_bound_to_the_correct_route(self):
        self.start(routes=True)
        self.drift("hands/depth")
        self.drift("hands/color")
        self.drift("cloth")
        depth=["--module","Hands","--route","Depth"]
        packet=json.loads(self.p.call("direction","packet",*depth))
        def sheet(p):
            save(self.p.folder/"direction_review.json",dict(fingerprint=p["fingerprint"],
                 reviewer="isolated-test-fixture",reference="SRC-0002",verdict="on_track",
                 reason="模拟复核已完成限定对照",next="仅在已核实的范围内恢复"))
        sheet(packet)
        self.p.call("direction","judge","--module","Hands",code=2)
        self.p.call("direction","judge",*depth)
        self.gate("python hands/depth/batch_render.py")
        self.gate("python hands/color/batch_render.py",deny=True)
        self.gate("python cloth/batch_render.py",deny=True)
        sheet(json.loads(self.p.call("direction","packet","--module","Hands")))
        state=json.loads(self.p.call("direction","judge","--module","Hands"))
        self.assertFalse(state["status"]["approved"])
        self.assertEqual([r["module"] for r in state["risk_scopes"].values()],["Cloth"])
        self.gate("python hands/color/batch_render.py")
        self.gate("python cloth/batch_render.py",deny=True)
        self.p.call("submit",code=1)

    def test_next_independent_turn_keeps_submission_gate(self):
        self.start()
        self.drift("hands")
        self.hook("UserPromptSubmit",prompt="继续做服装对照")
        self.run_script("cloth/batch_render")
        out=json.loads(self.p.call("hook",event=dict(session_id=self.sid,hook_event_name="Stop")))
        self.assertNotIn("decision",out)
        self.gate("python hands/batch_render.py",deny=True)
        self.p.call("submit",code=1)

    def test_old_unlocated_risk_is_kept_project_wide(self):
        self.start()
        path=self.p.folder/"sentinel.json"
        s=json.loads(path.read_text(encoding="utf8"))
        s.update(version="3C",level="review",reason="escalation",chain_hold=True)
        for k in ("tracks","holds","admitted"):
            s.pop(k)
        save(path,s)
        self.gate("python cloth/batch_render.py",deny=True)
        self.gate("python hands/detect.py",deny=True)
        self.gate("python cloth/evaluate.py")


if __name__ == "__main__":
    unittest.main()
