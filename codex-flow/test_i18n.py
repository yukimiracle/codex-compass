"""Tests for bilingual presentation and review integrity."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import i18n
import review_worker
from bilingual_demo import Trial, save
from demo import Probe
from test_worker import packet, reply, stream
from traceability import aligned


class Bilingual(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        original = i18n.language
        self.addCleanup(setattr, i18n, "language", original)
        env = patch.dict(os.environ, CODEX_FLOW_LANG="auto")
        env.start()
        self.addCleanup(env.stop)

    def test_auto_and_override(self):
        self.assertEqual(i18n.choose("Please implement batch rendering."), "en")
        self.assertEqual(i18n.choose("render_batch.py", "en"), "en")
        self.assertEqual(i18n.choose("检查 ComfyUI 接口", "en"), "zh")
        self.assertEqual(i18n.choose("English task", override="zh"), "zh")
        self.assertEqual(i18n.choose("中文需求", override="en"), "en")
        self.assertTrue(aligned("The sampling interval must be at most 5 seconds", "Sampling interval ≤ 5000 ms"))
        self.assertFalse(aligned("The delay must be 5 seconds", "The timeout must be 5 seconds"))

    def test_independent_packets_and_audit_are_language_invariant(self):
        p = Probe(self.root)
        p.call("start", "CASE")
        p.audit(p.original)
        for role in ("a", "b", "audit"):
            zh, en = [json.loads(p.call("--lang", lang, "packet", "CASE", role)) for lang in ("zh","en")]
            self.assertNotEqual(zh.pop("instruction"), en.pop("instruction"))
            self.assertEqual(zh, en)
        for lang in ("en", "zh"):
            self.assertTrue(json.loads(p.call("--lang", lang, "check", "CASE"))["passed"])
        p.target.write_text("changed", encoding="utf-8")
        p.call("--lang", "zh", "checkpoint", code=1)
        self.assertIn("Repeated failure", p.call("--lang", "en", "checkpoint", code=1))

    def test_agreeing_background_votes_cannot_hide_obligation(self):
        t = Trial(self.root / "project", "auto")
        t.register("Deliver the brief", ["Provide a summary.", "Training is prohibited."],
                   ["out.txt", "out.txt"], ["summary", "Training"])
        for role in ("a", "b"):
            data = json.loads(t.run("packet", "PAIR", role))
            self.assertIn("Independently", data["instruction"])
            path = t.folder / ("extraction_" + role + ".json")
            sheet = json.loads(path.read_text("utf-8"))
            sheet["decisions"][t.ids[1]] = dict(kind="background", reason="Context")
            save(path, sheet)
        t.spec["coverage"][t.ids[1]] = dict(ids=[], reason="Context", resolution="Agreed")
        t.spec["requirements"].pop()
        save(t.folder / "spec.json", t.spec)
        result = json.loads(t.run("preflight", "PAIR", code=1))
        self.assertIn("misclassified", [row["code"] for row in result["errors"]])

    def test_language_follows_the_prompt_and_survives_compaction(self):
        t = Trial(self.root / "project", "auto")
        def hook(kind, **kwargs):
            return json.loads(t.run("hook", event=dict(hook_event_name=kind, session_id="paired", **kwargs)))
        event = hook("UserPromptSubmit", prompt="Read only. Explain the architecture.")
        self.assertIn("Suggested tier: light", str(event))
        self.assertIn("Compass active", str(hook("SessionStart", source="compact")))
        blocked = hook("PreToolUse", tool_name="Bash", tool_input={"command": "python train.py"})
        self.assertIn("read-only", blocked["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIn("自动分级", str(hook("UserPromptSubmit", prompt="只读，解释项目结构。")))

    def test_advisory_language_does_not_expand_the_packet(self):
        i18n.choose(override="en")
        message, schema = review_worker._request(packet())
        self.assertIn(b"Independently", message)
        self.assertEqual(json.loads(message.splitlines()[-1]), packet())
        result = reply(reason="Two observations only", next="Compare the same samples")
        self.assertEqual(review_worker._answer(stream(json.dumps(result)), schema), result)
        for unsafe in ("https://example.invalid", "python train.py", "/path", "x" * 130, "   "):
            with self.assertRaises(ValueError):
                review_worker._answer(stream(json.dumps(dict(result, next=unsafe))), schema)


if __name__ == "__main__":
    unittest.main()
