# Modified for Codex Compass 3D: cover scoped authorization and supervision behavior.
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
        self.root = Path(temp.name).resolve()

    def start(self, goal="交付图像工作流", constraints=None):
        self.p = Probe(self.root, original=["图像工作流", goal + "。记录采集周期。",
                                           "系统不得使用模拟数据。", "断线时必须通知值班人员。"])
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

    def test_english_notes_drive_the_same_escalation_without_earning_progress(self):
        self.start("Deliver an image workflow. Generate images in batches.")
        for text, expected in (("Investigated hand quality.", "normal"),
                               ("Ran hand detection.", "watch"),
                               ("Introduced hand segmentation.", "review")):
            self.p.call("note", text)
            self.assertEqual(self.state()["level"], expected)
        self.assertEqual(self.state()["progress"], 0)
        out = self.hook(event("python batch_generate.py", "PreToolUse"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.state()["last_decision"]["reason"], "hold")

    def test_english_prohibition_holds_project_even_after_ordinary_investigation(self):
        self.start("Deliver an image workflow.", ["Do not train models."])
        self.hook(event("python investigate.py"))
        self.assertEqual(self.hook(event("python train_schedule.py", "PreToolUse")), {})
        out = self.hook(event("python train_model.py", "PreToolUse"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        s = self.state()
        self.assertEqual((s["level"], s["reason"]), ("conflict", "boundary"))
        self.assertEqual(s["holds"][0]["scope"], "project")

    def test_english_training_scope_requires_a_known_invocation(self):
        self.start("Train a model and validate accuracy.")
        for cmd in ("python prepare_dataset.py", "python train.py"):
            self.assertEqual(self.hook(event(cmd, "PreToolUse")), {})
        for cmd in ("python -m models.train", "python train.py && python train.py"):
            out = self.hook(event(cmd, "PreToolUse"))
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertEqual(self.state()["last_decision"]["reason"], "unknown")
        self.assertEqual(self.state()["admitted"], 2)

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
            self.hook(event("python probe.py"))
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
    @staticmethod
    def cost(goal, script, constraints=(), boundaries=(), criteria=()):
        spec = dict(goal=goal, constraints=list(constraints),
                    requirements=[dict(id="R%d" % i, criterion=t) for i, t in enumerate(criteria)])
        d = dict(plan=dict(goal=goal, constraints=list(constraints), boundaries=list(boundaries)))
        return sentinel._cost(activity.features(event("python " + script + ".py")), d, spec)

    def test_paired_goal_families(self):
        for zh, en, allowed in [
                ("交付工作流", "Deliver an image workflow.", set()),
                ("交付工作流，批量生成图像", "Deliver a workflow. Generate images in batches.", {"batch_generate"}),
                ("批量生成对照图", "Batch-generate comparison images.", {"batch_generate"}),
                ("批量推理", "Run batch inference.", {"batch_generate"}),
                ("准备训练集", "Prepare a training dataset.", {"prepare_dataset"}),
                ("构建数据集", "Build a dataset for training.", {"prepare_dataset"}),
                ("训练模型并验证精度", "Train a model and validate accuracy.", {"prepare_dataset", "train"}),
                ("微调模型", "Fine-tune the model.", {"prepare_dataset", "train"}),
                ("部署到生产", "Deploy the service to production.", {"deploy"})]:
            for goal in (zh, en):
                with self.subTest(goal=goal):
                    self.assertEqual(sentinel.category(goal) == "training", "train" in allowed)
                    for script in ("prepare_dataset", "train", "deploy", "batch_generate"):
                        self.assertEqual(self.cost(goal, script), None if script in allowed else "cost", script)

    def test_explicit_exclusions_win_over_goal(self):
        for rule in ("禁止训练模型", "禁止training模型", "Do not train models.", "No training.", "Don't train.",
                     "The model must not be trained.", "Models must never be trained.",
                     "The model cannot be fine-tuned.", "Models must not be retrained.",
                     "Training is prohibited.", "Training must be skipped.", "Model training is not allowed."):
            for source in ("constraints", "criteria"):
                with self.subTest(rule=rule, source=source):
                    self.assertEqual(self.cost("Train a model.", "train", **{source: [rule]}), "boundary")
                    self.assertEqual(self.cost("Train a model.", "prepare_dataset", **{source: [rule]}), "boundary")
            self.assertEqual(self.cost(rule, "train"), "boundary")
            self.assertNotEqual(sentinel.category(rule), "training")
        self.assertEqual(self.cost("Train a model.", "train", boundaries=["Training"]), "boundary")
        self.assertEqual(self.cost("Train a model without deployment.", "train"), None)
        self.assertEqual(self.cost("Train a model without deployment.", "deploy"), "boundary")
        self.assertEqual(self.cost("Train the model but do not deploy.", "train"), None)
        self.assertEqual(self.cost("Train the model but do not deploy.", "deploy"), "boundary")
        self.assertEqual(self.cost("Batch generation.", "batch_generate", ["No bulk jobs."]), "boundary")
        for rule in ("The service must not be deployed.", "It must never be redeployed."):
            for source in ("constraints", "criteria", "boundaries"):
                with self.subTest(rule=rule, source=source):
                    self.assertEqual(self.cost("Deploy the service.", "deploy", **{source: [rule]}), "boundary")

    def test_purpose_and_tool_mentions_are_not_actions(self):
        for goal in ("Prepare a dataset for fine-tuning.", "Build a dataset for model training.",
                     "Prepare a dataset to train the model."):
            with self.subTest(goal=goal):
                self.assertIsNone(self.cost(goal, "prepare_dataset"))
                self.assertEqual(self.cost(goal, "train"), "cost")
        for goal, script in (("Implement a training pipeline.", "train"),
                             ("Update the deployment configuration.", "deploy"),
                             ("Create a tool for deployment.", "deploy"),
                             ("Fix the batch rendering pipeline.", "batch_generate")):
            self.assertEqual(self.cost(goal, script), "cost", goal)
        self.assertIsNone(self.cost("Update the deployment configuration and deploy.", "deploy"))
        self.assertIsNone(self.cost("Run the training pipeline.", "train"))
        self.assertIsNone(self.cost("Prepare a dataset and fine-tune the model.", "train"))

    def test_non_actions_cannot_grant_scope(self):
        for goal in ("Constrain model output.", "Fix train schedules.", "Read the training guide.",
                     "Edit train.py", "修复train.py文件",
                     "Write training scripts.", "Evaluate model training.", "Test an existing training pipeline.",
                     "Write a model training plan.", "Do we train a model?", "Deliver training materials."):
            self.assertNotEqual(sentinel.category(goal), "training", goal)
            self.assertEqual(self.cost(goal, "train"), "cost", goal)
        self.assertEqual(self.cost("Document deployment commands.", "deploy"), "cost")
        self.assertEqual(self.cost("Fix ./deploy.py.", "deploy"), "cost")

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
