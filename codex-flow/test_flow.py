"""Exercise isolated installations, never the active workspace or its event log."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from install import install, hook_command


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "项目 空格"
        self.root.mkdir()
        self.config = self.root / ".codex" / "hooks.json"
        install(self.root)
        self.folder = self.root / "work-items" / "T1"
        self.folder.mkdir(parents=True)
        self.target = self.root / "结果.txt"
        self.source = self.root / "原文.txt"
        self.source.write_text("原始内容", encoding="utf-8")
        self.spec = {"goal": "按任务书交付", "sources": ["原文.txt"], "constraints": ["保留编号"],
                     "requirements": [
                         dict(id="R1", criterion="保留编号", file="结果.txt", check="contains", terms=["编号"]),
                         dict(id="R2", criterion="删除占位", file="结果.txt", check="excludes", terms=["TODO"])]}
        self.path = self.folder / "spec.json"
        save(self.path, self.spec)

    def run_flow(self, *args, code=0, data=None, session="A"):
        p = subprocess.run([sys.executable, "-I", "-X", "utf8", str(self.root/"codex-flow"/"flow.py"), *args],
                           env=dict(os.environ, CODEX_THREAD_ID=session,
                                    CODEX_FLOW_HOME=str(self.root / ".test-profile")), cwd=self.folder,
                           input=data or b"", capture_output=True, timeout=15)
        self.assertEqual(p.returncode, code, (p.stdout.decode(), p.stderr.decode()))
        return p.stdout.decode()

    def hook(self, event, sid="A", **extra):
        data = dict(session_id=sid, hook_event_name=event, cwd=str(self.root), **extra)
        return json.loads(self.run_flow("hook", data=json.dumps(data).encode()))

    def attach_legacy(self):
        """Restore a task already frozen by v2.0. New work uses test_trace.py."""
        sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        save(self.folder / "baseline.json", dict(spec=sha(self.path), sources={"原文.txt":sha(self.source)}))
        save(self.folder / "progress.json", {"note": "既有基线"})
        self.run_flow("attach", "T1")

    def test_install_is_idempotent_and_portable(self):
        self.assertEqual(install(self.root), [])
        self.run_flow("doctor")
        self.assertFalse((self.root / "codex-flow"/".local").exists())
        self.assertFalse((self.root / "codex-flow"/"__pycache__").exists())
        config = json.loads(self.config.read_text(encoding="utf-8"))
        for name in ("SessionStart", "UserPromptSubmit", "Stop"):
            self.assertEqual(config["hooks"][name][0]["hooks"][0]["command"], hook_command(self.root))
        event = {"session_id": "A", "source": "startup", "hook_event_name": "SessionStart"}
        shell = (["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", hook_command(self.root)]
                 if os.name == "nt" else ["/bin/sh", "-c", hook_command(self.root)])
        out = subprocess.check_output(shell, cwd=self.folder, input=json.dumps(event).encode(), timeout=15)
        self.assertIn("hookSpecificOutput", json.loads(out))
        self.assertIn("SessionStart.startup", self.run_flow("doctor"))

    def test_merge_and_refuse_conflicts(self):
        other = self.root/"other"
        (other/".codex").mkdir(parents=True)
        hooks = other/".codex"/"hooks.json"
        guide = other/"AGENTS.md"
        guide.write_text("Keep me", encoding="utf-8")
        hooks.write_text("bad", encoding="utf-8")
        with self.assertRaises(ValueError):
            install(other)
        self.assertFalse((other/"codex-flow").exists())
        save(hooks, {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo existing"}]}]}})
        install(other)
        self.assertTrue(guide.read_text(encoding="utf-8").startswith("Keep me"))
        self.assertEqual(len(json.loads(hooks.read_text(encoding="utf-8"))["hooks"]["Stop"]), 2)
        self.assertEqual(install(other), [])
        (other/"codex-flow"/"flow.py").write_text("# changed", encoding="utf-8")
        with self.assertRaises(ValueError):
            install(other)

    def test_recover_isolate_pause_and_no_chat_log(self):
        self.assertIn("spec.json", str(self.hook("SessionStart", source="startup")))
        self.attach_legacy()
        self.run_flow("note", "验收前检查图表")
        for src in ("compact", "resume"):
            response = self.hook("SessionStart", source=src)["hookSpecificOutput"]["additionalContext"]
            for phrase in ("保留编号", "验收前检查图表", "R1", "按任务书交付"):
                self.assertIn(phrase, response)
        self.hook("UserPromptSubmit", prompt="PRIVATE_TEXT")
        self.assertEqual(self.hook("Stop", last_assistant_message="PRIVATE_TEXT"), {})
        self.assertNotIn("PRIVATE_TEXT", str([p.read_bytes() for p in (self.root/"codex-flow"/".local").glob("*")]))
        self.assertNotIn("验收前检查图表", str(self.hook("SessionStart", "B", source="fork")))
        self.assertEqual(self.hook("Stop", "B"), {})
        self.run_flow("pause")
        self.assertEqual(self.hook("Stop"), {})
        self.run_flow("attach", "T1", session="B")
        self.assertIn("验收前检查图表", str(self.hook("SessionStart", "B", source="compact")))

    def test_unfinished_draft_and_skipped_submit(self):
        self.hook("UserPromptSubmit")
        self.attach_legacy()
        self.target.write_text("TODO", encoding="utf-8")
        alert = self.hook("Stop")
        self.assertIn("R1", alert["systemMessage"])
        self.assertNotIn("decision", alert)
        self.run_flow("submit", code=1)
        self.assertNotIn("decision", self.hook("Stop", permission_mode="plan"))
        self.run_flow("pause")
        self.assertEqual(self.hook("Stop"), {})

    def test_malformed_or_empty_inputs_do_not_pass(self):
        self.path.write_text('{"goal":"A","goal":"B"}', encoding="utf-8")
        self.run_flow("start", "T1", code=2)
        save(self.path, self.spec)
        self.attach_legacy()
        self.target.write_text("", encoding="utf-8")
        report = json.loads(self.run_flow("check", "T1", code=1))
        self.assertTrue(all(r["status"] == "fail" for r in report["results"]))
        self.target.write_text("编号", encoding="utf-8")
        self.run_flow("submit")
        self.target.unlink()
        self.assertNotIn("decision", self.hook("Stop", stop_hook_active=True))
        self.assertIn("R1", str(self.hook("SessionStart", source="compact")))

    def test_delivery_and_regression(self):
        self.attach_legacy()
        self.hook("UserPromptSubmit")
        self.run_flow("submit", code=1)
        self.assertEqual(self.hook("Stop")["decision"], "block")
        self.assertNotIn("decision", self.hook("Stop", stop_hook_active=True))
        self.assertNotIn("decision", self.hook("Stop"))
        self.target.write_text("编号一", encoding="utf-8")
        self.run_flow("submit")
        self.assertEqual(self.hook("Stop"), {})
        self.hook("UserPromptSubmit")
        self.target.write_text("编号一 TODO", encoding="utf-8")
        self.hook("SessionStart", source="compact")
        self.assertIn("R2", self.hook("Stop")["reason"])
        self.assertFalse(json.loads(self.run_flow("check", "T1", code=1))["passed"])
        self.hook("UserPromptSubmit")
        self.assertEqual(self.hook("Stop"), {})  # unchanged, unrelated question

    def test_manual_and_changed_file(self):
        self.spec["requirements"].append(dict(id="R3", file="结果.txt", check="manual", criterion="复核"))
        save(self.path, self.spec)
        self.target.write_text("编号一", encoding="utf-8")
        self.attach_legacy()
        self.run_flow("submit", code=1)
        self.assertNotIn("decision", self.hook("Stop"))
        self.run_flow("review", "R3", "测试用户确认")
        self.run_flow("submit")
        self.target.write_text("编号二", encoding="utf-8")
        self.assertIn("待复核", self.run_flow("submit", code=1))

    def test_baseline_inputs_and_spec(self):
        self.target.write_text("编号", encoding="utf-8")
        self.attach_legacy()
        self.run_flow("submit")
        self.source.write_text("改动", encoding="utf-8")
        self.assertIn("error", json.loads(self.run_flow("check", "T1", code=1)))
        self.source.write_text("原始内容", encoding="utf-8")
        self.spec["requirements"].pop()
        save(self.path, self.spec)
        self.assertIn("error", json.loads(self.run_flow("check", "T1", code=1)))
        self.run_flow("start", "T1", code=2)
        self.assertIn("systemMessage", self.hook("Stop"))

    def test_invalid_requirements(self):
        for invalid in ("../a.txt", "C:/x", "/tmp/y", "a:secret", ".codex/hooks.json", "codex-flow/.local/x"):
            self.spec["requirements"][0]["file"] = invalid
            save(self.path, self.spec)
            self.run_flow("start", "T1", code=2)
        self.spec["requirements"] = []
        save(self.path, self.spec)
        self.run_flow("start", "T1", code=2)
        self.assertFalse((self.folder/"baseline.json").exists())

    def test_office_text_across_runs(self):
        for row, ext, part, ns in zip(self.spec["requirements"], ["docx", "pptx"],
                          ["word/document.xml", "ppt/slides/slide1.xml"],
                          ["wordprocessingml/2006/main", "drawingml/2006/main"]):
            row.update(file="例."+ext, check="contains", terms=["编号"])
            with ZipFile(self.root / row["file"], "w") as z:
                z.writestr(part, '<p xmlns="http://schemas.openxmlformats.org/'+ns+'">'
                           '<r><t>编</t></r><r><t>号</t></r></p>')
        save(self.path, self.spec)
        self.attach_legacy()
        self.run_flow("submit")
        (self.root/"例.docx").write_bytes(b"broken")
        self.run_flow("submit", code=1)
        report = json.loads(self.run_flow("check", "T1", code=1))
        self.assertIn("sha256", report["results"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
