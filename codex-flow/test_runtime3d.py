"""3D runtime regressions. All script invocations are inert event dictionaries."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import direction
import i18n
import outline
import permissions
import sentinel
import traceability
import verify
from verify import write_json


class Runtime3D(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for context in (patch.object(verify, "ROOT", self.root),
                        patch.object(verify, "ITEMS", self.root / "work-items"),
                        patch.object(i18n, "language", "zh"),
                        patch.dict(os.environ, CODEX_FLOW_REVIEW="local")):
            context.start()
            self.addCleanup(context.stop)
        self.name = "EXAMPLE"
        self.folder = verify.item(self.name)
        self.source = self.root / "brief.txt"

    def start(self, goal="训练模型", source="训练模型。", grants=None, routes=False, budget=None):
        self.source.write_text(source, encoding="utf-8")
        traceability.index(self.name, ["brief.txt"])
        idx = traceability.checked_index(self.name)
        unit, = idx["units"]
        sid = unit["id"]
        self.spec = dict(goal=goal, constraints=[], sources=["brief.txt"],
                         requirements=[dict(id="R1", file="result.txt", check="manual", criterion=source)],
                         coverage={sid: dict(ids=["R1"])})
        if grants is not None:
            self.spec["permissions"] = grants
        write_json(self.folder / "spec.json", self.spec)
        for role in "ab":
            write_json(self.folder / ("extraction_" + role + ".json"),
                       dict(reviewer="fixture-" + role, fingerprint=traceability.fingerprint(idx),
                            decisions={sid: dict(kind="requirement", claims=[source])}))
        plan = outline.seed(self.spec)
        if routes:
            plan["modules"]["Main"]["routes"] = {letter: [letter] for letter in "ABCD"}
        if budget is not None:
            plan["cost_budget"] = budget
        write_json(self.folder / "outline.json", plan)
        spec, stamp = verify.specification(self.name)
        stamp["trace"] = traceability.freeze_trace(self.name, spec, stamp)
        stamp["direction"] = direction.initialize(self.name, spec, stamp)
        write_json(self.folder / "baseline.json", stamp)
        write_json(self.folder / "progress.json", dict(note="initial"))
        sentinel.progress(self.name, dict(results=[]))

    def event(self, command, pre=True, **data):
        event = dict(hook_event_name="PreToolUse" if pre else "PostToolUse", tool_name="Bash",
                     tool_input=dict(command=command, **data), tool_response=dict(exit_code=0))
        return sentinel.observe(self.name, None, event)

    def state(self):
        return sentinel.get(self.name, None)

    def test_invented_goal_is_not_authority(self):
        self.start(source="记录监控设备和报警结果。")
        reason, deny = self.event("python train.py")
        self.assertTrue(deny)
        self.assertIn("原文授权", reason)
        self.assertEqual(self.state()["last_decision"]["reason"], "permission")
        self.assertEqual(self.state()["admitted"], 0)

    def test_source_cannot_be_background_negation_or_hypothesis(self):
        plan = {"modules": {"Main": {"requirements": ["R1"]}}}
        for source in ("是否训练模型？", "禁止训练模型", "编写训练模型的说明", "Consider training a model.",
                       "Read training logs.", "Discuss whether to train a model."):
            matrix = [dict(unit="SRC-0001", text=source, requirements=["R1"])]
            self.assertIsNotNone(permissions.restriction("train", "Main", {}, {}, plan, matrix), source)
        matrix = [dict(unit="SRC-0001", text="Train a model.", requirements=[])]
        self.assertEqual(permissions.restriction("train", "Main", {}, {}, plan, matrix), "permission")

    def test_custom_entry_and_path_matching(self):
        self.start(grants=[dict(family="train", source="SRC-0001", module="Main", entry="src/run.py")])
        self.assertFalse(self.event("python src/run.py --help")[1])
        self.assertEqual(self.state()["admitted"], 0)
        self.assertTrue(self.event("python src/run.py && echo done")[1])
        self.assertEqual(self.state()["last_decision"]["reason"], "unknown")
        self.assertFalse(self.event("python run.py", workdir="src")[1])
        self.assertEqual(self.state()["admitted"], 1)
        self.assertTrue(self.event("python train_eval.py")[1])
        self.assertEqual(self.state()["last_decision"]["reason"], "permission")
        self.assertTrue(self.event("python src/run.py")[1])
        self.assertEqual(self.state()["admitted"], 1)

    def test_module_boundary_and_explicit_empty_allowlist(self):
        self.start(grants=[])
        self.assertTrue(self.event("python train.py")[1])
        self.assertEqual(self.state()["last_decision"]["reason"], "permission")
        plan = {"modules": {"A": {"requirements": ["R1"]}, "B": {"requirements": ["R2"]}}}
        matrix = [dict(unit="SRC-0001", text="Train a model.", requirements=["R1"])]
        self.assertEqual(permissions.restriction("train", "B", {}, {}, plan, matrix), "permission")
        for field, invalid in (("module", "B"), ("source", "SRC-0002"), ("entry", "../train.py"),
                               ("family", "deploy"), ("module", "*"), ("entry", "scripts/*.py")):
            grant = dict(family="train", source="SRC-0001", module="A", entry="*")
            grant[field] = invalid
            with self.assertRaises(ValueError):
                permissions.validate_permissions(self.name, {"permissions": [grant]}, plan, matrix)

    def test_bad_original_grant_rejected_at_start(self):
        with self.assertRaisesRegex(ValueError, "permissions"):
            self.start(source="记录监控设备和报警结果。",
                       grants=[dict(family="train", source="SRC-0001", module="Main", entry="*")])

    def test_every_cost_admission_rechecks_source_spec_and_extractions(self):
        self.start(grants=[dict(family="train", source="SRC-0001", module="Main", entry="*")])
        self.assertFalse(self.event("python train.py")[1])
        for path in (self.source, self.folder / "spec.json", self.folder / "extraction_a.json",
                     self.folder / "workspace_origin.json"):
            before = path.read_bytes()
            path.write_bytes(before + b" broken")
            self.assertTrue(self.event("python train.py")[1], path)
            self.assertEqual(self.state()["last_decision"]["reason"], "baseline")
            self.assertEqual(self.state()["admitted"], 1)
            path.write_bytes(before)
        self.assertFalse(self.event("python train.py")[1])

    def test_formal_drift_held_until_full_positive_review(self):
        self.start()
        for verdict in ("drifting", "conflict", "unclear", "on_track"):
            d, stamp = direction._read(self.name)
            files = direction._hashes(self.spec)
            packet = direction._packet(self.name, d, self.spec, files)
            write_json(self.folder / "direction_review.json",
                       dict(fingerprint=packet["fingerprint"], reviewer="fixture-review", reference="SRC-0001",
                            verdict=verdict, reason="fixture evidence", next="fixture comparison"))
            direction._judge(self.name, d, self.spec, files)
            direction._save(self.name, d, stamp)
            self.assertEqual(self.event("python train.py")[1], verdict != "on_track")
            if verdict != "on_track":
                self.assertEqual(self.state()["last_decision"]["blocked_by"]["reason"], "judgment")
                self.assertFalse(self.event("python evaluate.py")[1])

    def test_cross_route_stall_is_soft_and_reading_is_neutral(self):
        self.start(routes=True)
        for _ in range(26):
            self.event("Get-Content guide.md", pre=False)
        self.assertEqual(self.state()["misses"], 0)
        prompts = []
        for _ in range(23):
            for route in "ABCD":
                e = dict(hook_event_name="PostToolUse", tool_name="Edit",
                         tool_input={"file_path": route + "/unrelated.py"})
                message, _ = sentinel.observe(self.name, None, e)
                if message:
                    prompts.append(message)
        self.assertEqual(len(prompts), 3)
        self.assertTrue(all("跨路线" in message for message in prompts))
        self.assertEqual(self.state()["misses"], 92)
        self.assertEqual(self.state()["holds"], [])
        self.assertEqual(self.state()["level"], "watch")
        self.assertFalse(self.event("python A/train.py")[1])
        sentinel.progress(self.name, dict(results=[dict(id="R1", file="result.txt", sha256="abc", status="pass")]))
        self.assertEqual(self.state()["level"], "normal")
        self.assertNotIn("recap", self.state())

    def test_repeat_detection_does_not_invent_a_method_change(self):
        self.start(goal="批量生成图像", source="批量生成图像。")
        for _ in range(5):
            self.event("python detect.py", pre=False)
        self.assertEqual(self.state()["level"], "normal")
        self.assertFalse(self.event("python batch_generate.py")[1])
        for script in ("diagnose", "detect", "segment"):
            self.event("python " + script + ".py", pre=False)
        self.assertTrue(self.event("python batch_generate.py")[1])

    def test_mixed_entry_and_zero_budget(self):
        self.start(budget=0)
        for script in ("train_and_test", "train_eval"):
            self.assertTrue(self.event("python " + script + ".py")[1])
            self.assertEqual(self.state()["last_decision"]["reason"], "budget")
        self.assertFalse(self.event("python test_train.py")[1])

    def test_advisory_never_includes_workspace_paths(self):
        self.start()
        summary = dict(unassigned=2, associated=4, failed_tests=1, path="private")
        state = dict(goal="training", history=[], level="review", reason="cost", progress=1, misses=3)
        with patch("workspace3d.summary", return_value=summary):
            data = sentinel._packet(state, self.name)
        self.assertEqual(data["signals"], dict(unassigned=2, associated=4, failed_tests=1))
        self.assertNotIn("private", str(data))


if __name__ == "__main__":
    unittest.main()
