"""Replay task handoffs and changing instructions in disposable test projects only."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mainline
from demo import Probe, load, save


SMS = "断线时还必须同时发短信，请继续完善。"


class Intent(unittest.TestCase):
    def test_direct_requests_are_distinct_from_questions_and_quotes(self):
        for text in [SMS, "继续 T1 并新增 CSV 导出。", "请另外加个离线模式。", "还要生成一份 PDF。",
                     "新增类别筛选，另外补充单元测试。",
                     "Please also add a PDF export.", "Can you include a CSV export?",
                     "The agent must also send an SMS.", "Build a report and add a new chart."]:
            with self.subTest(text=text):
                flags = mainline.observe(None, text)
                self.assertEqual(flags["change"], "addition")
                self.assertNotIn(text, str(flags))
        for text in ["请把超时时间改为 3 秒。", "Change the timeout to 3 seconds.", "Drop R2."]:
            with self.subTest(text=text):
                self.assertEqual(mainline.observe(None, text)["change"], "revision")
        for text in ["如果新增邮件通知，影响多大？", "是否还要生成 PDF？", "请问需要新增功能吗？",
                     "不要新增功能。", "这次无需增加功能。", "请修正错别字。", "请直接上传用户图片。",
                     "Should we add export?", "What if we add another requirement?", "Do not add a new module.",
                     "Add unit tests for the existing feature.", "Explain how to add a new module.",
                     "\x60\x60\x60\nAdd a new feature.\n\x60\x60\x60"]:
            with self.subTest(text=text):
                self.assertIsNone(mainline.observe(None, text)["change"])
        self.assertIsNone(mainline.observe(None, SMS, readonly=True)["change"])

    def test_restrictions_apply_only_to_the_current_request(self):
        for text, expected in [
            ("先不要训练，也别批量生成。", ["bulk", "train"]),
            ("本轮不训练也不部署", ["deploy", "train"]),
            ("只读，暂时不准备训练数据。", ["dataset", "edit"]),
            ("先完成文档，不要部署到生产。", ["deploy"]),
            ("Don't train or deploy yet.", ["deploy", "train"]),
            ("No batch rendering or dataset preparation.", ["bulk", "dataset"]),
            ("Read only. No changes.", ["edit"]),
            ("继续查看训练进度", []),
            ("分别训练两个模型", []),
            ("Review training logs.", []),
        ]:
            with self.subTest(text=text):
                self.assertEqual(mainline.observe(None, text)["restrictions"], expected)
        self.assertFalse(mainline.observe(None, "继续")["restrictions"])
        self.assertFalse(mainline.observe(None, "Implement a read-only field.")["readonly"])


class Handoff(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Probe(Path(temp.name).resolve())
        self.call = self.p.call
        self.folder = self.p.folder
        self.call("start", "CASE")

    def cli(self, *args):
        return json.loads(self.call(*args))

    def event(self, kind, sid="probe", **fields):
        result = json.loads(self.call("hook", event=dict(session_id=sid, hook_event_name=kind, **fields)))
        return result["hookSpecificOutput"]["additionalContext"]

    def test_redirect_beats_old_note_and_focus_across_sessions(self):
        self.call("note", "下一步走旧路线")
        focus = self.cli("mainline", "focus", "--requirement", "R1", "--next", "旧选择",
                         "--phase", "样例检查", "--evidence", "样例 A")
        self.assertEqual(focus["requirements"], ["R1"])
        self.assertEqual(focus["phase"], "样例检查")
        self.assertEqual(focus["evidence"][0]["text"], "样例 A")
        self.call("mainline", "focus", "--requirement", "Missing", "--next", "坏选择", code=2)
        self.assertIn("下一步走旧路线", self.event("SessionStart", source="resume"))
        self.call("direction", "begin", "Main", "验证旧路线", "一组对照", "效果相同就结束")
        self.call("direction", "step", "对照", "--result", "learning", "--evidence", "误差不变 → 重新取样")
        self.call("direction", "redirect", "效果相同", "改用独立样例")
        checkpoint = load(self.folder / "mainline.json")
        self.assertIsNone(checkpoint["focus"])
        self.assertEqual(checkpoint["abandoned"], "效果相同")
        self.assertIn("误差不变", str(checkpoint["evidence"]))
        key = hashlib.sha256(b"other").hexdigest()[:16]
        self.call("--key", key, "attach", "CASE")
        for source in ["resume", "compact"]:
            message = self.event("SessionStart", "other", source=source)
            self.assertIn("改用独立样例", message)
            self.assertNotIn("下一步走旧路线", message)
            self.assertNotIn("旧选择", message)
        self.call("note", "已执行新样例")
        self.assertIn("已执行新样例", self.event("SessionStart", source="compact"))

    def test_pending_deduplicates_without_persisting_chat(self):
        self.p.audit(self.p.original)
        self.call("submit")
        for _ in range(2):
            self.event("UserPromptSubmit", prompt=SMS + " PRIVATE_MESSAGE_17")
        changes = self.cli("change", "list")["changes"]
        self.assertEqual(len(changes), 1)
        cid = changes[0]["id"]
        for directory in [self.folder, self.p.root / "codex-flow" / ".local"]:
            for path in directory.rglob("*.json"):
                self.assertNotIn("PRIVATE_MESSAGE_17", path.read_text(encoding="utf-8"))
                self.assertNotIn("同时发短信", path.read_text(encoding="utf-8"))
        self.assertIn("@CHANGE", self.call("check", "CASE", code=1))
        self.assertIn(cid, self.event("SessionStart", source="resume"))
        self.call("change", "resolve", cid, "withdrawn", "--evidence", " ", code=2)
        self.call("change", "resolve", cid, "incorporated", "--evidence", "缺少版本", code=2)
        self.call("change", "resolve", cid, "withdrawn", "--evidence", "测试中用户明确撤回追加请求")
        self.call("change", "resolve", cid, "withdrawn", "--evidence", "重复处置", code=2)
        self.assertFalse(self.cli("mainline")["pending"])
        self.call("check", "CASE")

    def test_first_prompt_survives_attach_but_is_not_a_new_source(self):
        key = hashlib.sha256(b"other").hexdigest()[:16]
        self.event("UserPromptSubmit", "other", prompt="继续 CASE 并新增邮件提醒。")
        self.assertFalse(self.cli("change")["changes"])
        self.call("--key", key, "attach", "CASE")
        self.call("--key", key, "attach", "CASE")
        self.assertEqual(len(self.cli("change")["changes"]), 1)
        self.assertNotIn("邮件提醒", str(load(self.folder / "source_index.json")))

    def test_incorporation_needs_real_revision_and_matching_source(self):
        p = self.p
        self.event("UserPromptSubmit", prompt=SMS + "另外加上邮件提醒。")
        primary, unrelated = [c["id"] for c in self.cli("change")["changes"]]
        self.call("pause")
        (p.root / "update.txt").write_text("\n".join(p.original + [SMS]), encoding="utf-8")
        self.call("index", "REV", "update.txt")
        rev = p.folder.parent / "REV"
        spec = dict(p.spec, sources=["update.txt"])
        spec["requirements"] = [dict(r, file="new.txt") for r in p.spec["requirements"]]
        spec["requirements"].append(dict(id="R4", file="new.txt", criterion=SMS, check="contains", terms=["短信"]))
        spec["coverage"]["SRC-0005"] = dict(ids=["R4"])
        save(rev / "spec.json", spec)
        for role, sheet in [("a", p.a), ("b", p.b)]:
            sheet["decisions"]["SRC-0005"] = dict(kind="requirement", claims=[SMS])
            sheet["fingerprint"] = self.cli("packet", "REV", role)["fingerprint"]
            save(rev / ("extraction_" + role + ".json"), sheet)
        self.call("start", "REV", "--previous", "CASE", "--reason", "新增要求，测试数据")
        old = ["--key", "0123456789abcdef"]
        self.call(*old, "attach", "CASE")
        resolve = lambda cid: old + ["change", "resolve", cid, "incorporated", "--revision", "REV",
                                     "--evidence", "测试版用户决定"]
        self.call(*resolve(primary), code=2)
        packet = self.cli("direction", "packet")
        save(rev / "direction_review.json", dict(fingerprint=packet["fingerprint"], reviewer="test-direction",
             reference="SRC-0005", verdict="on_track", reason="合成样例，复验变更", next="测试新样例"))
        self.call("direction", "judge")
        self.call("direction", "accept", "--confirmation", "合成样例，用户同意")
        self.assertIn("@PREVIOUS_CHANGE", self.call("check", "REV", code=1))
        self.call(*resolve(unrelated), code=2)
        result = self.cli(*resolve(primary))
        self.assertEqual(result["source"], "SRC-0005")
        self.assertEqual(result["requirements"], ["R4"])
        remaining = self.cli("mainline")["previous_pending"]
        self.assertEqual([(r["task"], r["id"]) for r in remaining], [("CASE", unrelated)])
        self.call(*old, "change", "resolve", unrelated, "withdrawn", "--evidence", "用户撤回邮件提醒")
        self.assertFalse(self.cli("mainline")["previous_pending"])
        self.assertNotIn("@PREVIOUS_CHANGE", self.call("check", "REV", code=1))
        self.assertIn("@SUPERSEDED", self.call("check", "CASE", code=1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
