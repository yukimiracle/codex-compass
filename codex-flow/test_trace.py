"""Integration tests of registration, delivery and lifecycle checks with real CLI processes."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo import Probe, exercise, save, load


class Trace(unittest.TestCase):
    def project(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name).resolve()

    def test_all_replay_cases(self):
        self.assertTrue(exercise(self.project())["all_expected"])

    def test_registration_required_and_packets_isolated(self):
        p = Probe(self.project())
        for role in ("a", "b"):
            packet = json.loads(p.call("packet", "CASE", role))
            self.assertEqual(set(packet), {"role", "instruction", "fingerprint", "originals"})
        (p.folder/"source_index.json").unlink()
        p.call("start", "CASE", code=2)
        self.assertFalse((p.folder/"baseline.json").exists())

    def test_multiple_sources_one_removed(self):
        p = Probe(self.project())
        p.call("pause")
        second = p.root/"附录.txt"
        second.write_text("必须支持报警", encoding="utf-8")
        p.call("index", "NEXT", p.source.name, second.name)
        folder = p.root/"work-items"/"NEXT"
        save(folder/"spec.json", p.spec)
        p.call("start", "NEXT", code=2)
        self.assertFalse((folder/"baseline.json").exists())

    def test_independence_and_frozen_answer_integrity(self):
        p = Probe(self.project())
        p.b["reviewer"] = "FIXTURE-A"
        p.write_inputs()
        self.assertIn("same_reviewer", p.call("preflight", "CASE", code=1))
        p.b["reviewer"] = "B"
        p.write_inputs()
        p.call("start", "CASE")
        p.b["reviewer"] = "replacement"
        p.write_inputs()
        self.assertIn("error", json.loads(p.call("check", "CASE", code=1)))

    def test_block_stale_index_or_reused_source(self):
        p = Probe(self.project())
        p.spec["requirements"][0]["file"] = p.source.name
        p.write_inputs()
        p.call("start", "CASE", code=2)
        p.source.write_text("新原件", encoding="utf-8")
        p.call("index", "CASE", p.source.name, code=2)
        p.call("packet", "CASE", "a", code=2)

    def test_verbatim_and_independent_final_audit(self):
        p = Probe(self.project())
        p.call("start", "CASE")
        audit = p.audit(p.original)
        packet = json.loads(p.call("packet", "CASE", "audit"))
        self.assertEqual(set(packet), {"role", "instruction", "fingerprint", "originals", "outputs"})
        audit["reviewer"] = p.a["reviewer"]
        audit["decisions"]["SRC-0002"]["evidence"][0]["quote"] = "伪造的证据"
        audit["extras"] = ["无依据承诺"]
        save(p.folder/"final_audit.json", audit)
        result = json.loads(p.call("check", "CASE", code=1))
        for expected in ("独立", "无法在", "无依据"):
            self.assertIn(expected, str(result["trace"]))

    def test_hooks_before_and_after_registration(self):
        p = Probe(self.project())
        def event(what, **kw):
            return json.loads(p.call("hook", event=dict(hook_event_name=what, session_id="probe", **kw)))
        self.assertIn("登记前", str(event("SessionStart", source="compact")))
        self.assertNotIn("decision", event("Stop"))
        p.call("start", "CASE")
        p.audit(p.original)
        self.assertIn("2.5", str(event("UserPromptSubmit")))
        p.target.write_text("\n".join(p.original).replace("5年", "1年"), encoding="utf-8")
        result = event("Stop")
        self.assertEqual(result["decision"], "block")
        self.assertIn("@AUDIT", result["reason"])
        self.assertNotIn("decision", event("Stop", stop_hook_active=True))
        self.assertFalse(load(p.folder/"verification.json")["passed"])
        p.audit(p.original)
        p.call("submit")
        self.assertEqual(event("Stop"), {})

    def test_exclusion_evidence_does_not_override_checks(self):
        p = Probe(self.project())
        row = p.spec["requirements"][1]
        row.update(check="excludes", terms=["模拟数据"])
        p.write_inputs()
        p.call("start", "CASE")
        lines = list(p.original)
        for clean in (False, True):
            if clean:
                lines[2] = ""
            audit = p.audit(lines)
            audit["decisions"]["SRC-0003"]["evidence"] = [
                dict(file=p.target.name, verification="逐行确认正文不含禁止项")]
            save(p.folder/"final_audit.json", audit)
            result = json.loads(p.call("check", "CASE", code=0 if clean else 1))
            self.assertEqual(result["passed"], clean)


if __name__ == "__main__":
    unittest.main(verbosity=2)
