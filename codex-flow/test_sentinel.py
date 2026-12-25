"""3C tests. CLI probes use local rules. Model dispatch is mocked in unit tests."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from demo import Probe, load
import sentinel
import activity


def event(cmd, when="PostToolUse", sid="probe"):
    return dict(session_id=sid, hook_event_name=when, tool_name="Bash",
                tool_input={"command":cmd}, tool_response={"exit_code":0})


class HookTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Probe(Path(temp.name).resolve())

    def start(self, goal="交付图像工作流", constraints=None):
        self.p.spec.update(goal=goal, constraints=constraints or [])
        self.p.write_inputs()
        self.p.call("start","CASE")

    def hook(self, e):
        out = json.loads(self.p.call("hook",event=e))
        self.assertNotIn("执行异常", str(out))
        return out

    def state(self):
        return json.loads(self.p.call("watch"))

    def test_denies_before_training_allows_other_modules_and_no_leaks(self):
        self.start(constraints=["禁止训练模型"])
        self.assertEqual(self.hook(event("Write-Output '训练模型'")), {})
        self.assertEqual(self.state()["level"],"normal")
        self.assertEqual(self.hook(event("python train.py --help","PreToolUse")), {})
        out = self.hook(event("python train.py --key PRIVATE","PreToolUse"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"],"deny")
        s = self.state()
        self.assertEqual(s["level"], "conflict")
        self.assertEqual(s["denied"], 1)
        self.assertNotIn("PRIVATE",str(s))
        self.assertEqual(self.hook(event("python tests.py","PreToolUse")), {})
        self.assertEqual(self.hook(event("python score.py --sample 3","PreToolUse")), {})
        self.assertEqual(self.hook(dict(session_id="probe",hook_event_name="Stop"))["decision"],"block")
        self.assertEqual(self.state()["n"],2)

    def test_scoped_training_and_unrelated_deployment(self):
        self.start("训练模型并验证精度")
        for cmd in ("python prepare_dataset.py","python train.py"):
            self.assertEqual(self.hook(event(cmd,"PreToolUse")), {})
        self.assertIn("deny",str(self.hook(event("python deploy.py","PreToolUse"))))

    def test_sessions_changes_and_progress_high_water(self):
        self.start()
        self.hook(event("python diagnose.py"))
        self.p.target.write_text("改了文件",encoding="utf8")
        self.hook(event("python detect.py"))
        self.assertEqual(self.state()["level"],"watch")
        sid = "new-thread"
        key = hashlib.sha256(sid.encode()).hexdigest()[:16]
        self.p.call("--key",key,"attach","CASE")
        self.hook(dict(session_id=sid,hook_event_name="SessionStart",source="compact"))
        self.assertIn("疑似偏航", str(self.hook(event("python segment.py",sid=sid))))
        self.assertIn("deny", str(self.hook(event("python segment.py","PreToolUse",sid))))
        self.assertEqual(self.state()["denied"],1)
        self.assertEqual(self.state()["misses"],3)
        for content in ("采集周期","回退","采集周期"):
            self.p.target.write_text(content,encoding="utf8")
            self.hook(event("Get-Location"))
        s = self.state()
        self.assertEqual((s["progress"],s["misses"],s["level"]), (1,2,"review"))
        self.assertIsNone(load(self.p.folder/"direction.json")["branch"])

    def test_unbound_separation_and_plan(self):
        self.start()
        self.assertEqual(self.hook(dict(event("python detect.py"),permission_mode="plan")), {})
        self.assertEqual(self.state()["n"],0)
        self.assertIn("deny",str(self.hook(event("python train.py","PreToolUse","other"))))
        self.assertEqual(self.state()["level"],"normal")
        self.assertEqual(self.hook(dict(session_id="other",hook_event_name="Stop"))["decision"], "block")
        self.assertNotIn("decision",self.hook(dict(session_id="other",hook_event_name="Stop")))

    def test_goal_change_separate_from_immutable_goal(self):
        self.start()
        out = self.hook(dict(session_id="probe",hook_event_name="UserPromptSubmit",
                             prompt="请修改总体目标，取消成图质量要求"))
        self.assertIn("涉及总体目标改变",str(out))
        self.assertEqual(self.state()["level"],"decision")
        self.assertEqual(load(self.p.folder/"direction.json")["plan"]["goal"],"交付图像工作流")


class RuleTests(unittest.TestCase):
    def test_batch_is_finite_and_success_required(self):
        s = dict(n=0,misses=0,variants=[],history=[])
        for i in range(67):
            e = event("python evaluate.py --sample "+str(i))
            sentinel._activity(s,activity.features(e),e)
        self.assertEqual((s["misses"],len(s["variants"])), (3,64))
        s["variants"] = []
        e["tool_response"]["exit_code"]=1
        sentinel._activity(s,activity.features(e),e)
        self.assertEqual(s["misses"],4)
        self.assertFalse(s["variants"])
        self.assertEqual(len(s["history"]),32)

    def test_model_budget_survives_display_rotation(self):
        s = dict(goal="general", n=1, reviews=[], history=[], progress=0, misses=1,
                 reason="escalation", level="review",alarms=0)
        with patch.dict(os.environ,CODEX_FLOW_REVIEW="auto"):
            self.assertEqual(sum(bool(sentinel._reserve(s,None)) for _ in range(30)),3)
        self.assertEqual(len(s["reviews"]),12)

    def test_automatic_dispatch_dedup_and_timeout(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,CODEX_FLOW_REVIEW="auto"), \
                patch("sentinel.path_of",return_value=Path(temp)/"data.json"), \
                patch("sentinel.checked",side_effect=lambda p:p), \
                patch("verify.checked",side_effect=lambda p:p), \
                patch("sentinel._launch",side_effect=sentinel._dispatch), \
                patch("review_worker.review",side_effect=ValueError("timeout")) as worker:
            for cmd in ["python diagnose.py PRIVATE","python detect.py","python segment.py","python detect.py"]:
                result = sentinel.observe(None,"local",event(cmd))
            self.assertEqual(worker.call_count,1)
            self.assertNotIn("PRIVATE",str(worker.call_args))
            self.assertIn("timeout",result[0])
            self.assertIn("疑似偏航",result[0])
            self.assertEqual(sentinel.get(None,"local")["progress"],0)

    def test_late_reply_does_not_clear_new_alarm_or_recreate_deleted_task(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,CODEX_FLOW_REVIEW="auto"), \
                patch("sentinel.path_of",return_value=Path(temp)/"data.json"), \
                patch("sentinel.checked",side_effect=lambda p:p), patch("verify.checked",side_effect=lambda p:p), \
                patch("sentinel._launch") as launch:
            for cmd in ["python diagnose.py","python detect.py","python segment.py","python train.py"]:
                sentinel.observe(None,"local",event(cmd))
            self.assertEqual(launch.call_count,2)
            sentinel._record(*launch.call_args_list[0].args,dict(status="completed",result=dict(verdict="on_track")))
            s = sentinel.get(None,"local")
            self.assertTrue(s["reviews"][0]["stale"])
            self.assertEqual(s["level"],"review")
            Path(temp,"data.json").unlink()
            with self.assertRaises(FileNotFoundError):
                sentinel._record(*launch.call_args_list[1].args,dict(status="timeout"))
            self.assertFalse(Path(temp,"data.json").exists())


if __name__ == "__main__":
    unittest.main()
