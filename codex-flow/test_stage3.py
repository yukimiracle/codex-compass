"""Exercise 3A with unrelated workspace copies, fresh processes and a disposable profile."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo import Probe, load
from install import install
import supervisor
import verify
from routing import classify


PRIVATE = "ONLY_IN_FIRST_PROJECT_7E21"
ADVICE = "交付文档前核对占位符并检查关键图表。"
PROMPT = "请整理文档格式并检查图表"


class BilingualRouting(unittest.TestCase):
    def test_equivalent_requests_and_questions(self):
        cases = [
            ("请解释如何迁移数据库。", "Please explain how to migrate the database.", "light", True, "software"),
            ("只读检查跨模块迁移", "Read-only: inspect the cross-module migration.", "light", True, "software"),
            ("暂停部署", "Please hold off on deployment.", "light", True, "software"),
            ("不要训练模型。", "Do not train models.", "light", True, "general"),
            ("只讨论是否应该改动目标", "Only discuss whether to change the goal.", "light", True, "general"),
            ("目前进度如何？", "Give me a progress update.", "light", True, "general"),
            ("润色第一段落", "Please polish the first paragraph.", "light", False, "document"),
            ("整理表格", "Clean up the spreadsheet.", "standard", False, "data"),
            ("生成报告并保留原件", "Generate a report without modifying the originals.", "standard", False, "document"),
            ("新增一个 API 并补回归测试", "Could you add an API and regression tests?", "standard", False, "software"),
            ("修复暂停按钮功能", "Fix the pause button in the app.", "standard", False, "software"),
            ("交付用于手部和服装批量生成的 ComfyUI 图像工作流",
             "Deliver a ComfyUI image workflow with batch generation for hands and clothing.",
             "standard", False, "software"),
            ("撰写文献综述", "Write a literature review.", "strict", False, "research"),
            ("申请专利", "Create a patent application.", "strict", False, "research"),
            ("按任务书编写技术方案", "Draft a technical proposal from the task brief.", "strict", False, "document"),
            ("编写数据库迁移计划", "Write a database migration plan.", "strict", False, "software"),
            ("执行数据库迁移计划", "Execute the database migration plan.", "engineering", False, "software"),
            ("搭建监控平台", "Can you build a monitoring platform?", "engineering", False, "software"),
            ("构建应用", "Build an application.", "engineering", False, "software"),
            ("实现前后端联调", "Implement the front end and back end.", "engineering", False, "software"),
            ("实现跨模块接口", "Would you implement a cross-module API?", "engineering", False, "software"),
            ("跨仓库重构", "Refactor across repositories.", "engineering", False, "software"),
            ("跨项目集成接口", "Integrate APIs across projects.", "engineering", False, "software"),
        ]
        for zh, en, level, readonly, topic in cases:
            for prompt in (zh, en):
                with self.subTest(prompt=prompt):
                    route = classify(prompt)
                    self.assertEqual((route["level"], route["readonly"], route["topics"]),
                                     (level, readonly, [topic]))

    def test_english_readonly_priority_and_bound_metadata(self):
        for prompt in ("Make no changes to this repository.", "Don’t run the migration.",
                       "Please tell me about the full-stack system.", "Could you show me how to add a module?",
                       "Just inspect the deployment.", "We won't train models.", "Training is prohibited.",
                       "Can we change the acceptance criteria?", "Review the plan without editing files."):
            with self.subTest(prompt=prompt):
                self.assertTrue(classify(prompt, bound=True)["readonly"])
        self.assertFalse(classify("Don't train models. Generate a report.")["readonly"])
        for prompt in ("Change the overall goal and remove the image quality requirement.",
                       "Can you please change the project goal?", "Can you train a model?",
                       "Implement a read-only field.", "Update the stop button."):
            with self.subTest(prompt=prompt):
                self.assertFalse(classify(prompt)["readonly"])
        self.assertEqual(classify("Fix a typo", bound=True)["level"], "strict")
        self.assertEqual(classify("Do not train models.", bound=True, task_metadata=True)["level"], "strict")
        self.assertEqual(classify("Build a software platform.", bound=True, task_metadata=True)["level"],
                         "engineering")

    def test_topic_word_boundaries(self):
        self.assertEqual(classify("Excellent description of my preferences.")["topics"], ["general"])
        self.assertEqual(classify("Citations, presentations, tests and charts.")["topics"],
                         ["document", "research", "software", "data"])


class StageThree(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.home = self.root / "独立个人库"
        self.first, self.second = self.root / "项目 A", self.root / "项目 B"
        # Guard against an accidental fallback to the actual home directory.
        profile = self.root / "独立用户"
        profile.mkdir()
        env = patch.dict(os.environ, CODEX_FLOW_HOME=str(self.home), CODEX_FLOW_TEST_HOME=str(self.home),
                         HOME=str(profile), USERPROFILE=str(profile))
        env.start()
        self.addCleanup(env.stop)
        for project in (self.first, self.second):
            project.mkdir()
            install(project)

    def cli(self, project, *args, code=0, event=None):
        result = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", str(project/"codex-flow"/"flow.py"), *args],
            cwd=project, capture_output=True, timeout=25,
            input=json.dumps(event).encode() if event else b"",
            env=dict(os.environ, CODEX_THREAD_ID="creator"))
        self.assertEqual(result.returncode, code, (args, result.stdout.decode(), result.stderr.decode()))
        return json.loads(result.stdout) if code == 0 else None

    def hook(self, project, sid, event="UserPromptSubmit", **fields):
        return self.cli(project, "hook", event=dict(session_id=sid, cwd=str(project),
                                                    hook_event_name=event, **fields))

    def context(self, project, sid, prompt=PROMPT):
        return self.hook(project, sid, prompt=prompt)["hookSpecificOutput"]["additionalContext"]

    def propose(self, advice=ADVICE, *options):
        row = self.cli(self.first, "experience", "propose", "document", advice,
                       "--evidence", PRIVATE, *options)
        self.assertEqual(row["status"], "pending")
        return row["id"]

    def authorize(self, key, scope, action="approve"):
        return self.cli(self.first, "experience", action, key, "--scope", scope, "--confirmed")

    def registered(self):
        probe = Probe(self.second)
        probe.call("start", "CASE")
        probe.audit(probe.original)
        probe.call("submit")
        return probe

    def test_classification_and_readonly_priority(self):
        self.assertEqual(classify("核实配置是否生效", True, task_metadata=True)["level"], "strict")
        cases = [
            ("润色一句话", "light", False),
            ("新增一个 API 并补单元测试", "standard", False),
            ("请按任务书改两处错字", "strict", False),
            ("实施跨模块数据库迁移", "engineering", False),
            ("请暂停，先只读检查跨模块迁移的进度", "light", True),
            ("如何迁移数据库？", "light", True),
            ("升级工作机制并验证跨项目复用", "engineering", False),
        ]
        for prompt, level, readonly in cases:
            with self.subTest(prompt=prompt):
                result = self.cli(self.first, "classify", prompt)
                self.assertEqual((result["level"], result["readonly"]), (level, readonly))

    def test_project_candidate_confirmation_and_session_isolation(self):
        key = self.propose()
        self.assertNotIn(ADVICE, self.context(self.first, "before-approval"))
        self.cli(self.first, "experience", "approve", key, "--scope", "project", code=2)
        self.assertNotIn(ADVICE, self.context(self.first, "after-rejection"))
        self.authorize(key, "project")
        self.assertIn(ADVICE, self.context(self.first, "new-session"))
        recovered = self.hook(self.first, "new-session", "SessionStart", source="compact")
        self.assertIn(ADVICE, recovered["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn(ADVICE, self.context(self.second, "another-project"))
        self.assertNotIn(ADVICE, self.context(self.first, "code-only", "修复一个 API 的单元测试"))
        self.authorize(key, "project", "revoke")
        self.assertNotIn(ADVICE, self.context(self.first, "new-session"))

    def test_cross_project_recall_revocation_and_private_evidence(self):
        key = self.propose()
        self.authorize(key, "personal")
        self.assertIn(ADVICE, self.context(self.first, "new-session"))
        context = self.context(self.second, "unrelated-session")
        self.assertIn(ADVICE, context)
        self.assertNotIn(PRIVATE, context)
        personal = self.cli(self.second, "experience", "list")
        self.assertEqual(personal["project"], [])
        self.assertEqual(personal["personal"][0]["id"], key)
        self.assertNotIn("evidence", personal["personal"][0])
        self.assertIn(PRIVATE, str(self.cli(self.first, "experience", "list")["project"]))
        for path in self.home.rglob("*.json"):
            self.assertNotIn(PRIVATE, path.read_text(encoding="utf-8"))
            self.assertNotIn(str(self.first), str(load(path)))
        other = self.root / "另一用户"
        with patch.dict(os.environ, CODEX_FLOW_HOME=str(other)):
            self.assertNotIn(ADVICE, self.context(self.second, "isolated-profile"))
        self.authorize(key, "personal", "revoke")
        self.assertNotIn(ADVICE, self.context(self.second, "unrelated-session"))
        self.assertNotIn(ADVICE, self.context(self.second, "after-revocation"))

    def test_personal_guard_changes_other_project_verdict(self):
        p = self.registered()
        key = self.propose(ADVICE, "--forbid", "模拟数据", "--ext", ".txt")
        unrelated = self.propose("限定为排版用文档的检查。", "--forbid", "模拟数据", "--ext", ".docx")
        self.authorize(unrelated, "personal")
        self.assertTrue(json.loads(p.call("check", "CASE"))["passed"])
        self.authorize(key, "personal")
        alert = self.hook(self.second, "probe", "PostToolUse", tool_name="Bash")
        self.assertIn("@" + key, str(alert))
        blocked = json.loads(p.call("check", "CASE", code=1))
        self.assertFalse(blocked["passed"])
        failed = [row for row in blocked["results"] if row["status"] == "fail"]
        self.assertEqual([row["id"] for row in failed], ["@" + key])
        self.assertEqual(failed[0]["affected"], [p.target.name])
        self.authorize(key, "personal", "revoke")
        self.assertTrue(json.loads(p.call("check", "CASE"))["passed"])

    def test_engineering_task_retains_new_topic_and_revoke_does_not_restore_private(self):
        p = Probe(self.second)
        p.spec["goal"] = "跨模块开发数据库"
        p.write_inputs()
        p.call("start", "CASE")
        key = self.propose()
        self.authorize(key, "project")
        self.authorize(key, "personal")
        context = self.context(self.second, "probe", "请编写 Word 文档")
        self.assertIn("工程", context)
        self.assertIn(ADVICE, context)
        self.authorize(key, "personal", "revoke")
        self.assertNotIn(ADVICE, self.context(self.first, "check-in-first"))
        self.assertNotIn(ADVICE, self.context(self.second, "probe"))

    def test_post_tool_regression_is_immediate_and_recovery_is_a_candidate(self):
        p = self.registered()
        self.context(self.second, "probe", PROMPT + " PRIVATE_PROMPT")
        p.target.write_text("临时草稿", encoding="utf-8")
        output = self.hook(self.second, "probe", "PostToolUse", tool_name="apply_patch",
                           tool_input={"command": "PRIVATE_COMMAND"}, tool_response="PRIVATE_OUTPUT")
        self.assertIn("R1", str(output))
        log = p.folder / "supervision.json"
        self.assertIn("R1", load(log)["history"][-1]["regressions"])
        p.target.write_text("\n".join(p.original), encoding="utf-8")
        self.hook(self.second, "probe", "PostToolUse", tool_name="Bash")
        self.assertIn("R1", load(log)["history"][-1]["recovered"])
        records = self.cli(self.second, "experience", "list")
        self.assertTrue(records["project"])
        self.assertTrue(all(r["status"] == "pending" for r in records["project"]))
        self.assertFalse(records["personal"])
        self.hook(self.second, "probe", "Stop", last_assistant_message="PRIVATE_REPLY")
        for path in [log, *(self.second/"codex-flow"/".local").rglob("*.json")]:
            self.assertNotIn("PRIVATE_", path.read_text(encoding="utf-8"))

    def test_repeated_failure_is_counted_on_explicit_attempts(self):
        p = self.registered()
        p.target.write_text("临时草稿", encoding="utf-8")
        p.call("checkpoint", code=1)
        self.hook(self.second, "probe", "Stop", stop_hook_active=True)
        log = p.folder / "supervision.json"
        self.assertEqual(load(log)["attempts"], 1)
        p.call("submit", code=1)
        self.assertEqual(load(log)["attempts"], 2)
        pending = self.cli(self.second, "experience", "list")["project"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["status"], "pending")
        p.call("submit", code=1)
        self.assertEqual(len(self.cli(self.second, "experience", "list")["project"]), 1)

    def test_history_bound_and_periodic_refresh(self):
        report = {"passed": True, "results": [{"id": "R1", "status": "pass"}]}
        folder = self.second / "work-items"
        with patch.object(verify, "ROOT", self.second), patch.object(verify, "ITEMS", folder):
            for _ in range(supervisor.KEEP + 5):
                supervisor.observe("TEST", report, "checkpoint")
            state = load(folder/"TEST"/"supervision.json")
            self.assertEqual(len(state["history"]), supervisor.KEEP)
            for _ in range(supervisor.EVERY - 1):
                self.assertFalse(supervisor.changed("TEST"))
            self.assertTrue(supervisor.changed("TEST"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
