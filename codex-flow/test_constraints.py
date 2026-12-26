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


class EnglishConstraintChecks(unittest.TestCase):
    def check_variants(self, source, equivalent, *changed):
        with self.subTest(source=source, equivalent=equivalent):
            self.assertTrue(obligation(source))
            self.assertTrue(extract(source))
            self.assertEqual(compare(source, equivalent, lang="en"), [])
        for text in changed:
            with self.subTest(source=source, changed=text):
                self.assertTrue(compare(source, text, lang="en"))

    def test_reference_sentences(self):
        self.check_variants("Support at least 1,000 devices.", "Support >=1000 devices",
                            "Support at most 1000 devices", "Support 1,000 users", "Support >=100 devices")
        self.check_variants("Sample at most every 5 seconds.", "Sampling interval ≤ 5,000 milliseconds",
                            "Sample at least every 5 seconds", "Sample at most every 5 minutes")
        self.check_variants("Retain history for at least 5 years.", "Retention >= five years",
                            "Retention >= 5 months", "Retain history for 5 years", "Retention ≥4 years")
        self.check_variants("Do not upload customer images.", "The system shall not upload customer images.",
                            "Upload customer images", "Do not download customer images", "Do not upload images")
        self.check_variants("If the device disconnects, notify the operator.",
                            "When device disconnects, notify operator.", "Notify the operator.",
                            "If the device connects, notify the operator.", "If the device disconnects,",
                            "If the device disconnects, do not notify the operator.")
        self.check_variants("Latency must be at most 5 ms.", "LATENCY MUST NOT EXCEED 0.005 SECONDS",
                            "Latency must be at least 5 ms", "Latency < 5 ms", "Latency ≤ 5 s")

    def test_bounds_and_units(self):
        for phrase in ("at most", "no more than", "must not exceed", "shall not be greater than",
                       "must be within", "up to", "<=", "≤"):
            self.check_variants("Response time " + phrase + " one minute", "Latency ≤ 60 SECS",
                                "Latency < 60 seconds", "Latency ≥ 60 seconds")
        for phrase in ("at least", "no fewer than", "not less than", "shall be no less than", ">=", "≥"):
            self.check_variants("Support " + phrase + " one thousand devices", "Support 1,000 devices or more",
                                "Support > 1,000 devices", "Support ≤ 1,000 devices")
        self.check_variants("Availability above 99.9 percent", "Uptime >99.90%", "Uptime ≥99.9%")
        self.check_variants("Latency below 0.50 seconds", "Latency <500 msec", "Latency ≤500ms")
        self.check_variants("Latency (ms): 5", "Latency = 5 milliseconds", "Latency = 5 seconds")
        self.check_variants("Delay ≤ .5 seconds", "Latency at most 500 ms", "Delay ≤5s")
        self.check_variants("Temperature above 5°C", "Temperature > 5℃", "Temperature > 5°F")
        self.check_variants("Retain data for at least 1 year", "Retention ≥12 months", "Retention ≥365 days")
        self.check_variants("Deliver within 1 day", "Deliver within 24 hr", "Deliver within 1 business day")
        self.check_variants("Capacity ≥1,000,000 concurrent users", "Capacity at least one million concurrent users",
                            "Capacity ≥1000000 concurrent devices")

    def test_ranges_and_distinct_metrics(self):
        for phrase in ("5–10 seconds", "5 seconds to 10 seconds", "between five and ten seconds"):
            self.check_variants("Sample interval " + phrase, "Sampling ≥5000ms and ≤10s",
                                "Sampling ≥5s", "Sampling 5 to 9 seconds", "Sampling >5s and ≤10s")
        self.check_variants("Latency ≤2s. Sampling interval ≤5s.", "Sample ≤ 5 s; response time ≤ 2000 ms",
                            "Latency ≤5s. Sampling interval ≤2s.")
        self.check_variants("Backup within 2 minutes and recovery within 5 minutes",
                            "Restore ≤300s; backup ≤120s", "Backup ≤300s; recovery ≤120s")
        self.check_variants("Upload ≤5s; download ≤5s", "Download ≤5s. Upload ≤5s.", "Upload ≤5s")

    def test_negation_and_weakening_have_local_scope(self):
        self.check_variants("Never upload customer images", "Don't upload customer images",
                            "Should not upload customer images", "Never upload employee images")
        self.check_variants("Customer images must not be deleted", "Customer images shall not be deleted",
                            "Customer logs shall not be deleted")
        self.check_variants("The system must enable logging.", "Enable logging",
                            "Disable logging", "Logging is optional", "The system should enable logging",
                            "If possible, enable logging", "Enable logging if possible")
        self.check_variants("Must enable TLS 1.3", "Enable TLS version 1.3", "Must disable TLS 1.3")
        self.check_variants("Support Windows 11. Do not upload data. Linux is optional.",
                            "Never upload data. Windows 11. Optional Linux.",
                            "Do not upload data. Windows 11 is not supported. Optional Linux.",
                            "Do not upload data. Optional Windows 11. Linux is optional.")
        self.check_variants("Support at least 1,000 devices", "Support no fewer than 1,000 devices",
                            "Do not support at least 1,000 devices", "Support for >=1,000 devices is optional")
        self.assertEqual(extract("Latency must not exceed 5 seconds."), ["must not exceed 5 seconds"])

    def test_conditions_preserve_polarity_and_consequence(self):
        self.check_variants("If the device disconnects, notify the operator.",
                            "Notify the operator if the device disconnects.", "If the device disconnects, notify users.",
                            "Unless the device disconnects, notify the operator.",
                            "If the device disconnects, the system may notify the operator.")
        self.check_variants("If the device does not respond then send an alert",
                            "When the device does not respond, send an alert", "If the device responds, send an alert")

    def test_versions_standards_and_product_polarity(self):
        self.check_variants("The system must support PostgreSQL version 16.2", "Compatible with POSTGRESQL v16.2",
                            "Support PostgreSQL 16.1", "Support MySQL 16.2", "PostgreSQL 16.2 is unsupported")
        self.check_variants("Support Windows 11", "Windows 11", "No Windows 11 support",
                            "Windows 11 support is not required", "Not compatible with Windows 11")
        self.check_variants("Comply with ISO/IEC 27001:2022", "ISO/IEC27001:2022",
                            "ISO/IEC 27001:2013", "Do not comply with ISO/IEC 27001:2022")
        self.check_variants("Interface version 1.2", "Interface V1.2", "Interface version 1.3")

    def test_headings_and_diagnostic_language(self):
        for heading in ("1 Scope", "2.1 Methods", "2 Service Overview", "3 History", "A mustard seed"):
            self.assertFalse(obligation(heading), heading)
        original = "Support AT LEAST 1,000 devices"
        self.assertIn("AT LEAST 1,000 devices", extract(original))
        self.assertEqual(compare(original, "Support <1000 devices", lang="en"),
                         ["Value, unit or comparison missing or changed: " + original])
        self.assertIn("数值、单位或方向", compare(original, "Support <1000 devices")[0])
        self.assertIn("时延≤５毫秒", compare("时延≤５毫秒", "时延≤6毫秒", lang="en")[0])

    def test_actions_and_exceptions_stay_attached(self):
        self.check_variants("The system must retain logs for 5 days.", "Retain logs for 120 hours.",
                            "The system must retain passwords for 5 days.")
        self.check_variants("Do not upload images.", "Never upload images.",
                            "Do not upload images unless approved.")
        self.check_variants("Latency must be at most 5 ms.", "Latency ≤ 5 ms.",
                            "Latency is not at most 5 ms.",
                            "Latency must be at most 5 ms. Latency must be at least 15 ms.")
        self.check_variants("No user data may be exported.", "No user data may be exported",
                            "All user data may be exported.")
        self.check_variants("Encryption is mandatory.", "Encryption is mandatory",
                            "Encryption is optional.")
        self.check_variants("If disconnected, notify staff. If on battery, send an alert.",
                            "Send an alert if on battery. Notify staff when disconnected.",
                            "If disconnected, send an alert. If on battery, notify staff.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
