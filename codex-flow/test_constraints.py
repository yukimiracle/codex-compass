"""Programmatic regressions for Phase 2.5 source-to-evidence checks."""
import sys
from pathlib import Path
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from constraint_check import compare, extract, obligation


class ConstraintChecks(unittest.TestCase):
    source = "系统应支持不少于1000台设备同时在线，数据采集周期不得超过5秒，历史数据保存时间不少于5年。"
    target = "设备在线数≥1,000台；采样间隔<=5000毫秒；历史数据留存至少五年"

    def test_every_threshold_is_checked(self):
        self.assertEqual(compare(self.source, self.target), [])
        issues = compare(self.source, "要求提供设备接入、数据采集和历史存储功能")
        for phrase in ("1000台", "5秒", "5年"):
            self.assertIn(phrase, "".join(issues))
        for source, changed in (("≥1,000台", "<1000台"), ("<=5000毫秒", "<5000毫秒"),
                                ("至少五年", "5个月以上"), ("至少五年", "5年")):
            with self.subTest(changed=changed):
                self.assertTrue(compare(self.source, self.target.replace(source, changed)))

    def test_equivalence(self):
        for left, right in (("准确率不低于９９．９％", "准确率 >= 99.90 %"),
                            ("延迟不得超过0.5秒", "时延≤500ms"), ("设备数(台)：≥1000", "至少一千台"),
                            ("响应时间至多1分钟", "响应时间小于等于60秒"),
                            ("5个工作日内交付", "不超过5工作日"), ("严禁使用模拟数据", "禁止采用模拟数据"),
                            ("系统应当支持单点登录", "支持单点登录"), ("须兼容人大金仓", "支持金仓数据库")):
            with self.subTest(left=left):
                self.assertEqual(compare(left, right), [])

    def test_different_objects(self):
        source = "响应时间不超过2秒，采集周期不超过5秒"
        self.assertEqual(len(compare(source, "采样间隔≤2秒；响应时间≤5秒")), 2)
        self.assertEqual(compare(source, "采集周期≤5秒，响应时间≤2秒"), [])
        self.assertTrue(compare("备份时间≤5秒，恢复时间≤5秒", "备份时间≤5秒"))

    def test_range_and_weakening(self):
        self.assertEqual(compare("采集间隔5–10秒", "采集间隔≥5秒，且≤10秒"), [])
        self.assertTrue(compare("采集间隔5至10秒", "采集间隔2至10秒"))
        self.assertTrue(compare("历史数据保存时间不少于5年", "历史数据建议保存不少于5年"))
        self.assertEqual(compare("不少于十万台设备", "至少100000台"), [])

    def test_conditions_prohibitions_and_mandates(self):
        self.assertEqual(compare("之前积累的经验能不能继续发挥作用", "已验证历史经验可以复用"), [])
        self.assertTrue(compare("不能删除文件", "删除文件"))
        self.assertTrue(compare("功能不能删除", "删除功能"))
        for source, changed in (("须提供审计报告", "建议提供审计报告"), ("应启用身份验证", "保存时间不少于三年"),
                                ("严禁明文存储密码", "禁止明文传输密码"), ("禁止向外网发送数据", "允许向外网发送数据"),
                                ("若设备离线，应报警", "应报警"), ("当发生故障时应告警", "建议告警"),
                                ("应支持 Windows 11", "不支持 Windows 11"),
                                ("支持人大金仓", "不支持人大金仓，保存数据5年"),
                                ("应在收到通知后3日内交付", "应在验收后3日内交付")):
            with self.subTest(source=source):
                self.assertTrue(compare(source, changed))
        self.assertEqual(compare("当设备离线时，应自动告警", "若设备离线则自动报警"), [])

    def test_standard_and_version(self):
        source = "支持Windows 11，金仓数据库，符合 GB/T 22239-2019 和 ISO/IEC 27001:2022，接口版本V1.2"
        self.assertEqual(compare(source, "WINDOWS 11，人大金仓，GB/T22239-2019，ISO/IEC27001:2022，v1.2"), [])
        self.assertTrue(compare(source, source.replace("2019", "2020")))
        self.assertTrue(compare(source, source.replace("Windows 11", "Linux")))
        self.assertTrue(compare(source, source.replace("V1.2", "V1.3")))

    def test_background_and_headers(self):
        for label in ("一、建设背景", "第1章 概述", "第 3 条 范围", "2.1 项目目标", "业务需求", "应用场景说明"):
            self.assertFalse(obligation(label), label)
        for requirement in ("禁止明文传输", "系统应支持国产化部署", "数据保存不少于五年",
                            "适配人大金仓", "必须提交报告", "符合GB/T 22239-2019"):
            self.assertTrue(obligation(requirement), requirement)
        self.assertIn("不得超过5秒", extract(self.source))


if __name__ == "__main__":
    unittest.main(verbosity=2)
