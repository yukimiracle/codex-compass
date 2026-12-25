"""3C.1 attribution, route declarations and impact analysis. No commands are executed."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import outline
import scope
import verify


def module(rid, *depends):
    return dict(title="模块", requirements=[rid], depends=list(depends))


class Scope(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        root = patch.object(verify, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)
        self.spec = dict(goal="批量生成样本", requirements=[
            dict(id="R1", criterion="总体结果", file="result.txt"),
            dict(id="R2", criterion="手部结果", file="hands/output.txt"),
            dict(id="R3", criterion="服装结果", file="cloth/output.txt"),
            dict(id="R4", criterion="手部复核", file="artifacts/report.txt")])
        self.plan = dict(goal=self.spec["goal"], constraints=[], boundaries=[], modules=dict(
            Main=module("R1"), Hands=module("R2", "Main"), Cloth=module("R3", "Main"),
            Check=module("R4", "Hands")))
        self.hands = self.plan["modules"]["Hands"]

    def command(self, value, **data):
        event = dict(hook_event_name="PreToolUse", tool_name="Bash",
                     tool_input=dict(command=value, **data))
        return scope.locate(event, self.plan, self.spec)

    def test_windows_probe_and_wrappers(self):
        for directory, module_id in (("hands", "Hands"), ("cloth", "Cloth")):
            path = self.root / "FanProbe-xyz" / directory / "batch_generate.py"
            line = r"C:\Users\dev\miniconda3\python.exe -I -B -S " + (
                "'" + str(path) + "'" if " " in str(path) else str(path))
            for command in (line, ["powershell.exe", "-NoProfile", "-Command", line],
                            ["pwsh", "-Command", "& 'C:\\Program Files\\Python.exe' -I -S '" + str(path) + "'"],
                            'powershell -NoProfile -Command "' + line + '"',
                            ["python.exe", "-I", "-B", "-S", str(path)]):
                with self.subTest(command=command):
                    self.assertEqual(self.command(command), (module_id, None))

    def test_project_relative_and_directory_context(self):
        for command in (r"python -X utf8 -B .\hands\train.py", "python3.12 hands/scripts/detect.py",
                        "bash -lc 'python hands/detect.py'", r"& .\hands\launch.ps1",
                        "pwsh -File hands/script.ps1", "node hands/jobs/run.js"):
            self.assertEqual(self.command(command), ("Hands", None), command)
        self.assertEqual(self.command("python train.py", workdir="cloth"), ("Cloth", None))
        self.assertEqual(self.command("python train.py", cwd=str(self.root / "hands")), ("Hands", None))
        self.assertEqual(self.command("python train.py", cwd="hands", workdir="cloth"), scope.UNKNOWN)
        self.assertEqual(self.command("python unrelated.py"), scope.UNKNOWN)
        self.assertEqual(self.command("python clothish/train.py"), scope.UNKNOWN)
        self.assertEqual(self.command("python misc/hands/tools/train.py"), scope.UNKNOWN)
        self.assertEqual(scope.locate({}, None, None), scope.UNKNOWN)
        self.assertEqual(scope.locate({}, outline.seed(self.spec), self.spec), ("Main", None))

    def test_only_script_entry_is_evidence(self):
        for command in ("python run.py --target cloth/train.py", "python -m cloth.train hands/train.py",
                        "python -c 'pass' cloth/train.py", "python -W cloth/train.py",
                        "python -X cloth/train.py", "python --unknown cloth/train.py",
                        "echo cloth/train.py", "Get-Content cloth/train.py",
                        "python hands/detect.py && python cloth/train.py",
                        "python hands/train.py; Get-Location", "python hands/train.py | tee log.txt",
                        ["pwsh", "-Command", "python cloth/train.py; python hands/train.py"],
                        ["bash", "-lc", "cd cloth && python train.py"], ["python", 1], {}, None):
            self.assertEqual(self.command(command), scope.UNKNOWN, command)
        self.assertEqual(self.command("python hands/train.py --module Cloth --file cloth/train.py",
                                      path="cloth/train.py"), ("Hands", None))
        self.assertEqual(self.command("python hands/train.py", cmd="python cloth/train.py"), scope.UNKNOWN)
        self.assertEqual(scope.locate(dict(hook_event_name="note", prompt="cloth/train.py"),
                                      self.plan, self.spec), scope.UNKNOWN)

    def test_write_and_patch_targets(self):
        for tool in ("Write", "Edit", "MultiEdit"):
            event = dict(tool_name=tool, tool_input=dict(file_path="hands/out.txt", content="cloth/train.py"))
            self.assertEqual(scope.locate(event, self.plan, self.spec), ("Hands", None))
            event["tool_input"]["path"] = "cloth/out.txt"
            self.assertEqual(scope.locate(event, self.plan, self.spec), scope.UNKNOWN)
        body = "*** Begin Patch\n*** Update File: hands/a.txt\n+cloth/train.py\n*** End Patch"
        event = dict(tool_name="apply_patch", tool_input=dict(input=body))
        self.assertEqual(scope.locate(event, self.plan, self.spec), ("Hands", None))
        event["tool_input"] = body.replace("+cloth", "*** Move to: cloth/test.txt\n+cloth")
        self.assertEqual(scope.locate(event, self.plan, self.spec), scope.UNKNOWN)

    def test_path_boundary_and_links(self):
        for value in ("../cloth/train.py", "hands/../cloth/train.py", "cloth./train.py",
                      "$env:HOME/cloth/train.py", "hands/train.py:stream", "//server/cloth/train.py",
                      str(self.root.parent / "cloth/train.py")):
            self.assertEqual(self.command(["python", value]), scope.UNKNOWN, value)
        # Windows may not grant symlink creation. Exercise the same resolution
        # mismatch in that case without requiring elevated permissions.
        target = self.root / "cloth"
        target.mkdir()
        link = self.root / "hands"
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            resolve = Path.resolve
            def redirected(path):
                return target / path.relative_to(link) if path == link or link in path.parents else resolve(path)
            redirection = patch.object(Path, "resolve", redirected)
            redirection.start()
            self.addCleanup(redirection.stop)
        self.assertEqual(self.command("python hands/train.py"), scope.UNKNOWN)
        self.hands["routes"] = dict(Depth=["hands/depth"])
        with self.assertRaises(ValueError):
            outline.validate(self.plan, self.spec)

    def test_deepest_and_shared_delivery_folders(self):
        self.spec["requirements"][0]["file"] = "artifacts/main.txt"
        self.spec["requirements"][1]["file"] = "artifacts/render/output.txt"
        outline.validate(self.plan, self.spec)
        self.assertEqual(self.command("python artifacts/render/tools/train.py"), ("Hands", None))
        self.assertEqual(self.command("python artifacts/train.py"), scope.UNKNOWN)
        self.assertEqual(self.command("python artifacts/render/cloth/train.py"), scope.UNKNOWN)
        self.spec["requirements"][3]["file"] = "other/report.txt"
        self.assertEqual(self.command("python artifacts/train.py"), ("Main", None))
        self.assertEqual(self.command("python artifacts/render/train.py"), ("Hands", None))

    def test_route_precedence_and_impact(self):
        new = deepcopy(self.plan)
        self.hands["routes"] = dict(Depth=["hands/depth", "experiments/depth"], Color=["hands/color"])
        outline.validate(self.plan, self.spec)
        self.assertEqual(self.command("python hands/depth/x/detect.py"), ("Hands", "Depth"))
        self.assertEqual(self.command("python hands/color/detect.py"), ("Hands", "Color"))
        self.assertEqual(self.command("python experiments/depth/train.py"), ("Hands", "Depth"))
        self.assertEqual(self.command("python hands/other/detect.py"), ("Hands", None))
        self.assertEqual(self.command("python hands/depth_extra/train.py"), ("Hands", None))
        delta = outline.impact(new, self.plan, self.spec)
        self.assertEqual(delta["modified_modules"], ["Hands"])
        self.assertEqual(delta["affected_modules"], ["Check", "Hands"])
        self.assertEqual(delta["affected_requirements"], ["R2", "R4"])
        self.assertFalse(delta["conflicts"])
        old = deepcopy(self.plan)
        self.hands["routes"]["Depth"].reverse()
        self.assertFalse(outline.impact(old, self.plan, self.spec)["changed"])
        self.hands["routes"]["Depth"].pop()
        self.assertTrue(outline.impact(old, self.plan, self.spec)["changed"])

    def test_reject_invalid_or_conflicting_routes(self):
        (self.root / "file.txt").write_text("test", encoding="utf-8")
        for routes in (None, [], {"../": ["hands"]}, {"Depth": []}, {"Depth": "hands"},
                       {"Depth": [None]}, {"Depth": ["../hands"]}, {"Depth": ["hands/"]},
                       {"Depth": [""]}, {"Depth": ["."]}, {"Depth": ["file.txt"]},
                       {"Depth": ["hands/output.txt"]}, {"Depth": ["result.txt/depth"]},
                       {"Depth": ["hands/*"]}, {"Depth": ["hands", "hands/depth"]},
                       {"Depth": ["hands"], "Color": ["hands"]}, {"Depth": ["cloth/depth"]},
                       {"Depth": ["artifacts/subdir"]}, {"Depth": [str(self.root / "other")]}):
            self.hands["routes"] = routes
            with self.subTest(routes=routes), self.assertRaises(ValueError):
                outline.validate(self.plan, self.spec)
        self.spec["requirements"][2]["file"] = "hands/depth/other/report.txt"
        self.hands["routes"] = dict(Depth=["hands/depth"])
        with self.assertRaises(ValueError):
            outline.validate(self.plan, self.spec)
        self.hands["routes"] = dict(Depth=["experiments"])
        self.plan["modules"]["Cloth"]["routes"] = dict(Other=["experiments/run"])
        with self.assertRaises(ValueError):
            outline.validate(self.plan, self.spec)

    def test_budget_is_global(self):
        for value in (None, -1, True, False, "1", 0.1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                outline.validate(dict(self.plan, cost_budget=value), self.spec)
        zero = dict(self.plan, cost_budget=0)
        one = dict(self.plan, cost_budget=1)
        for old, new in ((self.plan, zero), (zero, one), (one, self.plan)):
            result = outline.impact(old, new, self.spec)
            self.assertTrue(result["changed"])
            self.assertIn("预算", str(result["conflicts"]))
            self.assertEqual(result["affected_modules"], sorted(self.plan["modules"]))
        self.assertFalse(outline.impact(one, one, self.spec)["changed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
