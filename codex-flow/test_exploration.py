"""Check the exploration state machine independently of storage and hooks."""
import json
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from exploration import advance, pause, start


PLAN = ("性能", "重复读取影响响应时间", "同一批请求对比开关缓存", "延迟不变就排除缓存路线")


class Exploration(unittest.TestCase):
    def test_bilingual_learning_and_duplicate_evidence(self):
        english = ("Performance", "Repeated reads increase latency.",
                   "Compare identical requests with and without caching.", "Stop if latency is unchanged.")
        for plan, learning, repeated in (
                (PLAN, "缓存没有改善时延 → 检查网络", "缓存没有改善时延。"),
                (english, "Caching didn't reduce latency -> Check the network.", "CACHING DIDN’T REDUCE LATENCY.")):
            with self.subTest(module=plan[0]):
                active = advance(start(*plan), plan[2], result="learning", evidence=learning, deeper=True)
                self.assertEqual((active["status"], active["depth"], active["spent"]), ("active", 1, 1))
                self.assertEqual(active["steps"][-1]["evidence"], learning)
                warning = advance(active, plan[2], result="gain", evidence=repeated)
                self.assertEqual((warning["status"], warning["stagnant"]), ("warning", 1))
                self.assertTrue(warning["steps"][-1]["repeated"])
                self.assertEqual(warning["steps"][-1]["evidence"], repeated)
                paused = advance(warning, plan[2], result="none")
                self.assertEqual((paused["status"], paused["spent"], paused["stagnant"]), ("paused", 3, 2))
                with self.assertRaises(ValueError):
                    advance(paused, plan[2])

    def test_fresh_branch_and_json_round_trip(self):
        initial = start(*PLAN)
        self.assertEqual((initial["budget"], initial["max_depth"], initial["patience"]), (5, 3, 2))
        self.assertEqual((initial["spent"], initial["depth"], initial["stagnant"]), (0, 0, 0))
        self.assertEqual(initial["status"], "active")
        self.assertIn("最小实验", initial["advice"])
        first = advance(initial, "建立对照组", cost=2)
        restored = json.loads(json.dumps(first))
        second = advance(restored, "比较延迟", result="gain", evidence="中位数下降20%")
        self.assertEqual((len(second["steps"]), second["spent"], second["depth"]), (2, 3, 0))
        self.assertEqual((second["status"], second["stagnant"]), ("active", 0))
        second["steps"][0]["action"] = "修改副本"
        self.assertEqual(initial, start(*PLAN))
        self.assertEqual(first, restored)

    def test_no_progress_warns_then_stops_even_if_actions_differ(self):
        first = advance(start(*PLAN), "调整参数")
        self.assertEqual(first["status"], "warning")
        stopped = advance(first, "换工具")
        self.assertEqual((stopped["stagnant"], stopped["status"]), (2, "paused"))
        self.assertIn("无进展", stopped["reason"])
        for term in ("上级目标", "替代路线", "退出条件"):
            self.assertIn(term, stopped["advice"])
        with self.assertRaisesRegex(ValueError, "暂停"):
            advance(stopped, "再试一次", result="gain", evidence="新增结果")

    def test_depth_advances_only_on_descent_and_caps_productive_work(self):
        branch = start(*PLAN)
        for i, status in enumerate(("active", "warning", "paused"), 1):
            branch = advance(branch, "拆分原因", deeper=True, evidence=f"结果{i}", result="gain")
            self.assertEqual((branch["depth"], branch["status"], branch["stagnant"]), (i, status, 0))
        self.assertIn("深度", branch["reason"])
        self.assertLess(branch["spent"], branch["budget"])

    def test_cost_threshold_and_overspend_are_visible(self):
        branch = advance(start(*PLAN), "跑小样本", cost=4, result="gain", evidence="对照结果")
        self.assertEqual(branch["status"], "warning")
        self.assertIn("预算", branch["reason"])
        for cost in (1, 2):
            with self.subTest(cost=cost):
                stopped = advance(branch, "复测", cost=cost, result="gain", evidence="复测结果")
                self.assertEqual((stopped["status"], stopped["spent"]), ("paused", 4 + cost))
                self.assertIn("预算", stopped["reason"])

    def test_simultaneous_limits_are_all_reported(self):
        stopped = advance(start(*PLAN, budget=1, max_depth=1, patience=1), "加一层", deeper=True)
        self.assertEqual(stopped["status"], "paused")
        for term in ("预算", "深度", "无进展"):
            self.assertIn(term, stopped["reason"])

    def test_wait_preserves_stall_but_cannot_run_forever(self):
        branch = advance(start(*PLAN, budget=3), "未发现差异")
        waiting = advance(branch, "待取样", result="wait")
        self.assertEqual((waiting["status"], waiting["stagnant"]), ("warning", 1))
        stopped = advance(waiting, "仍待取样", result="wait")
        self.assertEqual((stopped["status"], stopped["stagnant"]), ("paused", 1))
        self.assertIn("预算", stopped["reason"])
        self.assertNotIn("无进展", stopped["reason"])
        self.assertEqual(advance(waiting, "重试")["stagnant"], 2)

    def test_learning_changes_decision_and_clears_stall(self):
        branch = advance(start(*PLAN), "准备对比")
        for separator in ("→", "->"):
            with self.subTest(separator=separator):
                evidence = "耗时相同 " + separator + " 改查网络耗时"
                updated = advance(branch, "排除缓存", result="learning", evidence=evidence)
                step = updated["steps"][-1]
                self.assertEqual((updated["status"], updated["stagnant"]), ("active", 0))
                self.assertTrue(step["progress"])
                self.assertEqual((step["evidence"], step["decision"]), (evidence, "改查网络耗时"))

    def test_relabelled_or_reformatted_old_evidence_cannot_clear_stall(self):
        first = advance(start(*PLAN), "测量", result="learning", evidence="延迟 4 ms → 检查网络")
        second = advance(first, "改口", result="gain", evidence="延迟４ＭＳ。")
        third = advance(second, "再换决策", result="learning", evidence="延迟 4 ms -> 改查磁盘")
        for step in third["steps"][1:]:
            self.assertTrue(step["repeated"])
            self.assertFalse(step["progress"])
        self.assertEqual((third["stagnant"], third["status"]), (2, "paused"))

    def test_nonconsecutive_repetition_is_detected(self):
        first = advance(start(*PLAN), "测量", result="gain", evidence="结果一")
        second = advance(first, "换工具", result="gain", evidence="结果二")
        third = advance(second, "换工具复测", result="gain", evidence="结果一")
        self.assertEqual((third["stagnant"], third["status"]), (1, "warning"))
        self.assertIn("重复", third["reason"])

    def test_whole_learning_note_cannot_be_reused_as_gain_or_vice_versa(self):
        for before, after in (("learning", "gain"), ("gain", "learning")):
            with self.subTest(before=before):
                first = advance(start(*PLAN), "测量", result=before, evidence="耗时不变 -> 改查网络")
                second = advance(first, "复述", result=after, evidence="耗时不变→改查网络。")
                self.assertTrue(second["steps"][-1]["repeated"])
                self.assertEqual(second["stagnant"], 1)

    def test_manual_pause_retains_evidence_and_requires_replanning(self):
        active = advance(start(*PLAN), "测量", result="gain", evidence="延迟下降")
        stopped = pause(active, "独立审查发现偏航")
        self.assertEqual((stopped["status"], active["status"]), ("paused", "active"))
        self.assertEqual(stopped["steps"], active["steps"])
        self.assertIn("偏航", stopped["advice"])
        self.assertEqual(pause(stopped, stopped["reason"]), stopped)
        with self.assertRaises(ValueError):
            advance(stopped, "继续深入", deeper=True)
        with self.assertRaises(ValueError):
            pause(active, " ")

    def test_invalid_plan_and_step_inputs(self):
        for i in range(len(PLAN)):
            plan = list(PLAN)
            plan[i] = "  "
            with self.subTest(field=i), self.assertRaises(ValueError):
                start(*plan)
        branch = start(*PLAN)
        for number in (True, 0, -2, 0.5, "1", None):
            for key in ("budget", "max_depth", "patience"):
                with self.subTest(key=key, value=number), self.assertRaises(ValueError):
                    start(*PLAN, **{key: number})
            with self.subTest(cost=number), self.assertRaises(ValueError):
                advance(branch, "尝试", cost=number)
        for options in (dict(action=" "), dict(action="尝试", deeper=1),
                        dict(action="尝试", result="unknown"), dict(action="尝试", evidence=None),
                        dict(action="尝试", result="gain", evidence=" ")):
            with self.subTest(options=options), self.assertRaises(ValueError):
                advance(branch, **options)
        for proof in ("", "观察结果", " → 改用小样本", "观察结果 -> ", "同一句 → 同一句"):
            with self.subTest(proof=proof), self.assertRaises(ValueError):
                advance(branch, "尝试", result="learning", evidence=proof)
        self.assertEqual(branch, start(*PLAN))


if __name__ == "__main__":
    unittest.main(verbosity=2)
