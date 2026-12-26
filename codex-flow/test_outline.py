"""3B goal, revision, dependency and redacted signal tests."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from outline import change_request, detect, impact, seed, validate


def module(title, *requirements, depends=()):
    return dict(title=title, requirements=list(requirements), depends=list(depends))


class OutlineTests(unittest.TestCase):
    def setUp(self):
        self.spec = dict(goal="交付离线工具", constraints=["禁止上传原文", "必须保留审计日志", "时延≤2秒"],
                         requirements=[dict(id="R%d" % i, criterion=t, check="manual", file="item.txt")
                                       for i, t in enumerate(("支持导入", "提交报表", "提供下载", "附带说明书"), 1)])
        self.plan = seed(self.spec)
        self.plan["boundaries"] = ["采集个人信息", "train models", "build A+B"]
        self.plan["modules"] = dict(A=module("读取", "R1"), B=module("统计", "R2", depends=["A"]),
                                    C=module("导出", "R3", depends=["B"]), D=module("说明", "R4"))

    def test_draft_is_independent(self):
        draft = seed(self.spec)
        draft["constraints"].clear()
        self.assertTrue(self.spec["constraints"])
        self.spec.pop("constraints")
        self.assertEqual(seed(self.spec), draft)
        validate(draft, self.spec)
        self.assertEqual(draft["boundaries"], [])

    def test_malformed_plans(self):
        for change in (dict(goal=" "), dict(modules={}), dict(extra=1), dict(boundaries=[" "]),
                       dict(constraints="must"), dict(modules={"../": module("bad", "R1")})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(dict(self.plan, **change), self.spec)
        for field, value in (("title", ""), ("title", []), ("depends", ["E"]), ("depends", ["C"]),
                             ("depends", ["A"]), ("depends", ["D", "D"]), ("requirements", ["R5"]),
                             ("requirements", ["R1", "R1"]), ("requirements", []), ("extra", 7)):
            plan = deepcopy(self.plan)
            plan["modules"]["A"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                validate(plan, self.spec)

    def test_deep_graph_and_shared_requirement(self):
        plan = seed(self.spec)
        for n in range(1100):
            plan["modules"][str(n)] = module(str(n), "R1", depends=[str(n - 1) if n else "Main"])
        validate(plan, self.spec)
        plan["modules"]["Main"]["depends"] = ["1099"]
        with self.assertRaisesRegex(ValueError, "循环"):
            validate(plan, self.spec)

    def test_noop_and_local_substitution(self):
        new = deepcopy(self.plan)
        new["constraints"].reverse()
        self.assertFalse(impact(self.plan, new, self.spec)["changed"])
        new["modules"]["B"]["title"] = "使用新算法汇总"
        d = impact(self.plan, new, self.spec)
        self.assertEqual(d["modified_modules"], ["B"])
        self.assertEqual(d["affected_modules"], ["B", "C"])
        self.assertEqual(d["affected_requirements"], ["R2", "R3"])
        self.assertFalse(d["conflicts"])
        self.assertEqual(self.plan["modules"]["B"]["title"], "统计")

    def test_removal_preview_and_restoring_coverage(self):
        new = deepcopy(self.plan)
        del new["modules"]["A"]
        d = impact(self.plan, new, self.spec)
        self.assertEqual(d["removed_modules"], ["A"])
        self.assertEqual(d["missing_requirements"], ["R1"])
        self.assertEqual(d["missing_dependencies"], ["A"])
        self.assertIn("R1", str(d["conflicts"]))
        self.assertEqual(d["affected_modules"], ["A", "B", "C"])
        with self.assertRaises(ValueError):
            validate(new, self.spec)
        new["modules"]["Data"] = module("本地读取", "R1")
        new["modules"]["B"]["depends"] = ["Data"]
        validate(new, self.spec)
        d = impact(self.plan, new, self.spec)
        self.assertFalse(d["conflicts"])
        self.assertEqual(d["added_modules"], ["Data"])
        self.assertEqual(d["affected_modules"], ["A", "B", "C", "Data"])

    def test_frozen_revision_and_propagation(self):
        spec = deepcopy(self.spec)
        spec["requirements"][0]["file"] = "changed.txt"
        d = impact(self.plan, self.plan, self.spec, spec)
        self.assertTrue(d["changed"])
        self.assertEqual(d["modified_requirements"], ["R1"])
        self.assertEqual(d["affected_requirements"], ["R1", "R2", "R3"])
        self.assertTrue(d["conflicts"])
        spec["requirements"][-1].update(id="R5", criterion="开始采集个人信息")
        new = deepcopy(self.plan)
        new["modules"]["D"]["requirements"] = ["R5"]
        d = impact(self.plan, new, self.spec, spec)
        self.assertEqual(d["removed_requirements"], ["R4"])
        self.assertEqual(d["added_requirements"], ["R5"])
        self.assertIn("边界", str(d["conflicts"]))
        self.assertEqual(d["affected_requirements"], ["R1", "R2", "R3", "R4", "R5"])

    def test_global_policy_changes_cover_all_modules(self):
        for change in (dict(goal="升级"), dict(constraints=[]), dict(boundaries=[])):
            d = impact(self.plan, dict(self.plan, **change), self.spec)
            self.assertTrue(d["conflicts"])
            self.assertEqual(d["affected_modules"], ["A", "B", "C", "D"])
        new = deepcopy(self.plan)
        new["boundaries"].clear()
        new["modules"]["B"]["title"] = "采集个人信息"
        self.assertIn("边界第1条", str(impact(self.plan, new, self.spec)["conflicts"]))

    def test_positive_risks_never_echo_content(self):
        for text in ("开始采集个人信息", "请上传原文", "允许上传原文", "取消禁止上传原文的限制",
                     "将审计日志改成可选", "删除审计日志", "不再支持导入", "跳过验收", "放弃最初目标",
                     "移除R2", "改为只能联网使用", "Train models", "run build A+B", "时延放宽到3秒"):
            with self.subTest(text=text):
                result = detect(self.plan, "SECRET_12345: " + text, self.spec)
                self.assertTrue(result)
                self.assertNotIn("SECRET_12345", str(result))
                self.assertNotIn(text, str(result))

    def test_questions_and_negations(self):
        for text in ("是否应该上传原文", "为什么不采集个人信息？", "解释采集个人信息的风险", "禁止上传原文",
                     "别删除审计日志", "导入功能不能删除", "不要取消禁止上传原文的限制", "保留审计日志", "删除R20",
                     "不要修改审计日志", "避免依赖云端", "继续离线运行", "先不联网", "时延降低到1500毫秒",
                     "retrain models", "DO NOT train models", "Can we train models?", "build aaab"):
            with self.subTest(text=text):
                self.assertEqual(detect(self.plan, text, self.spec), [])
        self.assertTrue(detect(self.plan, "是否应该采集个人信息？现在先上传原文", self.spec))

    def test_mixed_instructions_and_opposite_meaning(self):
        spec = dict(self.spec, goal="交付工具，清晰度、稳定性要达标",
                    constraints=["必须本地运行", "禁止上传原文", "不外发数据", "时延不得超过2秒"])
        plan = seed(spec)
        for text in ("改为依赖云端", "取消清晰度要求", "不再追求稳定性", "识别后上传原文",
                     "删除上传原文的限制", "是否要保留附件，先外发数据", "时延不得超过3秒"):
            with self.subTest(text=text):
                self.assertTrue(detect(plan, text, spec))
        for text in ("不外发数据", "先不外发数据", "上传原文的操作已经取消", "时延不得超过1500毫秒",
                     "上传原文，安全吗？", "不要取消清晰度要求", "不再依赖云端"):
            with self.subTest(text=text):
                self.assertFalse(detect(plan, text, spec))

    def test_english_constraints_and_weakening(self):
        spec = dict(self.spec, goal="Support offline mode",
                    constraints=["Do not publish data", "Must keep references"])
        plan = seed(spec)
        for text in ("DROP offline mode", "Switch to cloud only", "Publish data", "Remove references",
                     "References are optional", "skip acceptance criteria"):
            with self.subTest(text=text):
                self.assertTrue(detect(plan, text, spec))
        for text in ("Review references", "Never publish data", "Do not remove references"):
            with self.subTest(text=text):
                self.assertFalse(detect(plan, text, spec))

    def test_change_is_not_necessarily_a_conflict(self):
        for text in ("新增模块", "放宽响应上限", "修改验收标准", "Drop this feature", "Add a module"):
            with self.subTest(text=text):
                self.assertTrue(change_request(text))
        for text in ("不要删除原有功能", "do not remove the requirement", "请问可以新增模块吗", "导出数据",
                     "修改导入功能说明", "只讨论删除模块的影响"):
            with self.subTest(text=text):
                self.assertFalse(change_request(text))

    def test_bilingual_conflicts_and_non_actions(self):
        zh = dict(goal="交付离线工具", constraints=["禁止上传原文", "必须保留审计日志", "时延不得超过2秒"],
                  requirements=[dict(id="R1", criterion="保持图像质量")])
        en = dict(goal="Deliver an offline tool.",
                  constraints=["The app mustn't upload raw data.", "The tool shall retain the audit logs.",
                               "Latency must not exceed 2 seconds."],
                  requirements=[dict(id="R1", criterion="Maintain image quality.")])
        cases = [
            ("请上传原文", "Please upload the raw data.", True),
            ("删除审计日志", "Remove the audit logs.", True),
            ("将审计日志改成可选", "Make the audit logs optional.", True),
            ("时延不得超过3秒", "Latency must not exceed 3 seconds.", True),
            ("改为依赖云端", "Switch to a cloud service.", True),
            ("修改总体目标并移除图像质量要求", "Change the overall goal and remove the image quality requirement.", True),
            ("移除 R1", "Please remove R1.", True),
            ("跳过验收", "Skip the acceptance criteria.", True),
            ("不要上传原文", "We won’t upload raw data.", False),
            ("是否应该上传原文？", "Should we upload raw data?", False),
            ("只解释上传原文的风险", "Only explain the risk of uploading raw data.", False),
            ("别删除审计日志", "Don’t remove the audit logs.", False),
            ("审计日志不能删除", "Audit logs mustn't be removed.", False),
            ("时延不得超过1500毫秒", "Latency must not exceed 1500 ms.", False),
            ("避免依赖云端", "Avoid using a cloud service.", False),
            ("不要移除 R1", "Do not remove R1.", False),
            ("移除 R10", "Remove R10.", False),
        ]
        for left, right, conflict in cases:
            with self.subTest(left=left, right=right):
                first = detect(seed(zh), left, zh)
                second = detect(seed(en), right, en)
                self.assertEqual(bool(first), conflict)
                self.assertEqual(first, second)
                self.assertNotIn(right, str(second))

    def test_exclusions_are_not_actions(self):
        spec = dict(goal="Deliver a workflow.", constraints=[], requirements=[])
        for rule in ("Train models", "Do not train models.", "No training.", "No training is allowed.",
                     "The project must never train a model.", "Training isn’t permitted.",
                     "Model training is prohibited.", "Training must not be performed.",
                     "The team is prohibited from training models."):
            plan = dict(seed(spec), boundaries=[rule])
            for prompt in ("Train models.", "Please train a model.", "Can you train the model?", "Start training.",
                           "Start training a new model.",
                           "Remove the ban on training models.", "Don't deploy, but train models."):
                with self.subTest(rule=rule, prompt=prompt):
                    self.assertTrue(detect(plan, prompt, spec))
            for prompt in ("Do not train models.", "We won’t train a model.", "We can't train models.",
                           "Can we train models?", "Training is prohibited.", "Training docs.",
                           "The team is prohibited from training models.",
                           "Do not remove the ban on training models.", "Read training docs.",
                           "Please explain how to train models.", "train_schedule.py", "Retrain models."):
                with self.subTest(rule=rule, prompt=prompt):
                    self.assertFalse(detect(plan, prompt, spec))

    def test_bilingual_changes_and_discussion(self):
        for zh, en, change in (
                ("更改总体目标并删除图像质量要求", "Change the overall goal and remove the image quality requirement.", True),
                ("请更新验收标准", "Could you please update the acceptance criteria?", True),
                ("放宽响应上限", "Relax the response time limit.", True),
                ("新增模块", "Please add a module.", True),
                ("不要修改总体目标", "Don’t change the overall goal.", False),
                ("是否应该修改目标？", "Should we change the goal?", False),
                ("只讨论修改目标的影响", "Please only discuss the impact of changing the goal.", False),
                ("修改功能名称", "Change the feature name.", False),
                ("增加模块的文档", "Add documentation for the module.", False)):
            for prompt in (zh, en):
                with self.subTest(prompt=prompt):
                    self.assertEqual(change_request(prompt), change)


if __name__ == "__main__":
    unittest.main(verbosity=2)
