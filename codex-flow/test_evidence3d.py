"""3D regression checks. The CLI fixture simulates an overly optimistic final reviewer."""
import json
from pathlib import Path
import tempfile
import unittest

from constraint_check import compare, conflicting_limits
from demo import Probe


class Evidence3D(unittest.TestCase):
    def test_condition_stays_with_action(self):
        source = "断线时必须通知值班人员。"
        for changed in ("上线时必须通知值班人员。", "必须通知值班人员。", "断线时必须不通知值班人员。",
                        "除非断线，否则必须通知值班人员。", "断线时不得通知值班人员。"):
            with self.subTest(changed=changed):
                self.assertTrue(compare(source, changed))
        self.assertEqual(compare(source, "当断线时，应通知值班人员。"), [])
        self.assertTrue(compare("若设备离线，应通知值班人员；若设备恢复，应关闭告警。",
                                "若设备恢复，应通知值班人员；若设备离线，应关闭告警。"))
        self.assertTrue(compare("If disconnected, notify staff.", "Unless disconnected, notify staff."))

    def test_shared_terms_do_not_override_action(self):
        for source, reversed_action, equivalent in (
            ("系统必须开启 TLS 1.3", "系统必须关闭 TLS 1.3", "系统必须启用 TLS 1.3"),
            ("必须上传客户原始数据", "必须下载客户原始数据", "上传客户原始数据"),
            ("禁止上传客户原始数据", "禁止下载客户原始数据", "不得上传客户原始数据"),
            ("必须保存用户日志5天", "必须保存用户密码5天", "必须保存用户日志120小时"),
            ("必须开启TLS 1.3，必须关闭TLS 1.2", "必须开启TLS 1.2，必须关闭TLS 1.3",
             "必须关闭TLS 1.2，必须启用TLS 1.3"),
            ("Must enable TLS 1.3", "Must disable TLS 1.3", "Enable TLS version 1.3"),
        ):
            with self.subTest(source=source):
                self.assertTrue(compare(source, reversed_action))
                self.assertEqual(compare(source, equivalent), [])

    def test_conflict_in_another_sentence(self):
        for quote, conflict in (
            ("采集周期不得超过5秒。", "采集周期至少10000毫秒。"),
            ("采集周期不得超过5秒。", "采集周期为10秒。"),
            ("若设备离线，采集周期≤5秒。", "设备离线时采集周期超过5秒。"),
            ("Latency must be at most 5 ms.", "Latency must be at least 15 ms."),
            ("If offline, latency ≤5 ms.", "Latency >5 ms if offline."),
        ):
            for doc in (quote + "\n" + conflict, conflict + "\n" + quote):
                with self.subTest(doc=doc):
                    self.assertTrue(conflicting_limits(doc, [quote]))

    def test_no_cross_condition_or_cross_subject_conflict(self):
        for quote, other in (
            ("设备断线时采集周期不超过5秒。", "若设备在线，采集周期至少10秒。"),
            ("主机采集周期不超过5秒。", "备机采集周期至少10秒。"),
            ("采集周期≤5秒。", "采集周期≥5秒。"),
            ("If offline, latency ≤5 ms.", "Latency ≥15 ms if online."),
            ("API latency ≤5 ms.", "DB latency ≥15 ms."),
            ("Latency ≤5 ms.", "Latency ≥0.005 seconds."),
        ):
            with self.subTest(quote=quote, other=other):
                self.assertEqual(conflicting_limits(quote + "\n" + other, [quote]), [])
        self.assertEqual(conflicting_limits("设备离线时采集周期≤5秒。采集周期≥10秒。", ["采集周期≤5秒。"]), [])

    def test_check_rejects_fresh_but_incomplete_audit(self):
        with tempfile.TemporaryDirectory() as directory:
            probe = Probe(Path(directory).resolve())
            probe.call("start", "CASE")
            changed = probe.original.copy()
            changed[3] = "上线时必须通知值班人员。"
            probe.audit(changed)
            report = json.loads(probe.call("check", "CASE", code=1))
            self.assertIn("SRC-0004", str(report["trace"]["audit_errors"]))
            # The reviewer sees the new file, but quotes only the original four lines.
            probe.audit(probe.original + ["采集周期至少10秒。"])
            report = json.loads(probe.call("check", "CASE", code=1))
            self.assertTrue(all(row["status"] == "pass" for row in report["results"]
                                if row["id"].startswith("R")))
            self.assertIn("采集周期至少10秒", str(report["trace"]["audit_errors"]))
            probe.audit(probe.original + ["设备离线时采集周期至少10秒。"])
            self.assertTrue(json.loads(probe.call("check", "CASE"))["passed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
