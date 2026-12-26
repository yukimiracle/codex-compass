"""Run real harmless tests inside temporary installations, then replay their Hook events."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo import Probe, save, load


class WorkEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.p = Probe(self.root)
        self.call = self.p.call

    def hook(self, kind, sid="probe", **extra):
        response = json.loads(self.call("hook", event=dict(session_id=sid, cwd=str(self.root),
                              hook_event_name=kind, **extra)))
        self.assertNotIn("执行异常", str(response))
        return response

    def report(self, passed=False):
        out = json.loads(self.call("check", "CASE", code=0 if passed else 1))
        self.assertNotIn("error", out)
        return out

    def start(self):
        self.p.write_inputs()
        self.call("start", "CASE")
        self.p.audit(self.p.original)

    def judge(self):
        packet = json.loads(self.call("direction", "packet"))
        save(self.p.folder/"direction_review.json", dict(fingerprint=packet["fingerprint"],
             reviewer="fixture-direction", reference="SRC-0002", verdict="on_track",
             reason="合成项目，临时审查", next="核对验收"))
        self.call("direction", "judge")
        return packet

    def test_before_after_and_scoped_explanations(self):
        local = self.root/"prior.py"
        local.write_text("before", encoding="utf8")
        self.start()
        self.report(True)
        before = self.judge()
        self.report(True)
        extra = self.root/"side.py"
        extra.write_text("feature", encoding="utf8")
        local.unlink()
        cache = self.root/"__pycache__"
        cache.mkdir(exist_ok=True)
        (cache/"not-an-edit.pyc").touch()
        out = self.report()
        self.assertEqual(out["workspace"]["unassigned"], 2)
        self.assertFalse(out["direction"]["approved"])
        after = json.loads(self.call("direction", "packet"))
        self.assertNotEqual(before["fingerprint"], after["fingerprint"])
        self.assertEqual({r["kind"] for r in after["workspace"]["changes"]}, {"added", "removed"})
        self.call("direction", "judge", code=2)
        self.call("workspace", "relate", "side.py", "--requirement", "BAD", "--evidence", "测试", code=2)
        self.call("workspace", "relate", "side.py", "--requirement", "R2", "--evidence", "模拟关联")
        self.call("workspace", "external", "prior.py", "--evidence", "模拟并行工作")
        self.judge()
        self.report(True)
        extra.write_text("another change", encoding="utf8")
        self.assertEqual(self.report()["workspace"]["unassigned"], 1)

    def test_workspace_origin_cannot_be_reset_by_deleting_the_snapshot(self):
        self.start()
        (self.p.folder/"workspace_origin.json").unlink()
        self.assertIn("清单", self.call("check", "CASE", code=1))

    def configure_suite(self):
        self.impl = self.root / "alarm.py"
        self.impl.write_text("def alert(): return False\n", encoding="utf8")
        (self.root / "test_alarm.py").write_text(
            "import unittest, alarm\nclass Notify(unittest.TestCase):\n"
            "    def test_alarm(self): self.assertTrue(alarm.alert())\n", encoding="utf8")
        self.argv = [sys.executable, "-B", "-m", "unittest", "test_alarm"]
        cmd = subprocess.list2cmdline(self.argv)
        self.p.spec["tests"] = [dict(id="Alarm", requirement="R3", command=cmd,
                                files=["alarm.py", "test_alarm.py"])]
        self.start()
        self.data = dict(tool_name="Bash", tool_input=dict(command=cmd), tool_use_id="run1")

    def run_suite(self):
        self.assertEqual(self.hook("PreToolUse", **self.data), {})
        actual = subprocess.run(self.argv, cwd=self.root, capture_output=True, timeout=15)
        self.assertIn(b"Ran 1 test", actual.stderr)
        self.hook("PostToolUse", **self.data, tool_response={"exit_code":actual.returncode})
        return actual.returncode

    def test_actual_failure_fix_stale_and_retest(self):
        self.configure_suite()
        initial = self.report()
        self.assertEqual(initial["workspace"]["tests"][0]["status"], "missing")
        self.assertIn("R3", initial["mainline"]["open"])
        self.assertEqual(initial["mainline"]["pending_tests"], ["Alarm"])
        self.assertEqual(self.run_suite(), 1)
        self.assertEqual(self.report()["workspace"]["tests"][0]["status"], "fail")
        self.impl.write_text("def alert(): return True\n", encoding="utf8")
        self.assertEqual(self.run_suite(), 0)
        self.report(True)
        self.impl.write_text("def alert(): return 1\n", encoding="utf8")
        self.assertEqual(self.report()["workspace"]["tests"][0]["status"], "stale")
        self.assertEqual(self.run_suite(), 0)
        self.report(True)
        self.impl.write_text("def alert(): return False\n", encoding="utf8")
        self.assertEqual(self.run_suite(), 1)
        self.assertFalse(self.report()["passed"])

    def test_unpaired_mismatched_and_racing_test_results(self):
        self.configure_suite()
        self.hook("PostToolUse", **self.data, tool_response={"exit_code":0})
        self.assertEqual(self.report()["workspace"]["tests"][0]["status"], "unverified")
        self.hook("PreToolUse", **self.data)
        self.hook("PostToolUse", **dict(self.data, tool_use_id="other"), tool_response={"exit_code":0})
        self.report()
        self.hook("PreToolUse", **self.data)
        self.impl.write_text("def alert(): return True\n", encoding="utf8")
        self.hook("PostToolUse", **self.data, tool_response={"exit_code":0})
        self.report()
        self.hook("PreToolUse", **self.data)
        self.hook("PostToolUse", **self.data, tool_response={"exit_code":False})
        self.report()

    def test_optional_failure_is_disclosed_and_clears_on_recovery(self):
        self.start()
        event = dict(tool_name="Bash", tool_input={"command":"python -m pytest tests/test_other.py"})
        result = self.hook("PostToolUse", **event, tool_response={"exit_code":1})
        self.assertIn("未登记", str(result))
        self.assertIn("未登记", str(self.hook("Stop")))
        self.assertEqual(self.report(True)["workspace"]["optional_failures"], 1)
        self.hook("PostToolUse", **event, tool_response={"exit_code":0})
        self.assertEqual(self.report(True)["workspace"]["optional_failures"], 0)

    def test_invalid_suite_never_launches_arbitrary_code(self):
        for invalid in ("echo OK", "python -m unittest && echo ok", "python train.py"):
            self.p.spec["tests"] = [dict(id="Bad", requirement="R1", command=invalid, files=["x.py"])]
            self.p.write_inputs()
            self.call("start", "CASE", code=2)
            self.assertFalse((self.p.folder/"baseline.json").exists())

    def test_readonly_attach_and_same_task_snapshot(self):
        self.start()
        sid = "resume"
        key = hashlib.sha256(sid.encode()).hexdigest()[:16]
        edit = dict(tool_name="Edit", tool_input=dict(file_path=self.p.target.name))
        self.hook("UserPromptSubmit", sid=sid, prompt="只读，查看进度")
        self.call("--key", key, "attach", "CASE")
        self.assertIn("deny", str(self.hook("PreToolUse", sid=sid, **edit)))
        self.hook("UserPromptSubmit", sid=sid, prompt="按原任务继续")
        self.assertEqual(self.hook("PreToolUse", sid=sid, **edit), {})
        self.p.target.write_text("草稿", encoding="utf8")
        self.call("--key", key, "attach", "CASE")
        self.assertEqual(self.hook("Stop", sid=sid)["decision"], "block")


if __name__ == "__main__":
    unittest.main(verbosity=2)
