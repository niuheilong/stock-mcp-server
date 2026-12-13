import unittest
from unittest import mock

from qinglong import shortterm


def row(**over):
    base = {
        "code": "600000", "name": "测试股", "price": 12.0,
        "change_percent": 4.0, "amount_100m_cny": 20.0,
        "turnover_percent": 8.0, "total_cap_100m_cny": 100.0,
        "industry": "测试行业",
    }
    base.update(over)
    return base


class TestLimitPct(unittest.TestCase):
    def test_boards(self):
        self.assertEqual(shortterm.limit_pct("600519"), 10.0)
        self.assertEqual(shortterm.limit_pct("300750"), 20.0)
        self.assertEqual(shortterm.limit_pct("688981"), 20.0)
        self.assertEqual(shortterm.limit_pct("830799"), 30.0)

    def test_st(self):
        self.assertEqual(shortterm.limit_pct("600000", "ST测试"), 5.0)


class TestScore(unittest.TestCase):
    def test_strong_candidate(self):
        out = shortterm.score_candidate(
            row(), sector_limit_ups=4, prev_change_percent=2.0
        )
        self.assertEqual(out["score"], 100.0)
        self.assertEqual(out["attention"], "高关注")
        self.assertTrue(any("板块" in x for x in out["reasons"]))

    def test_weak_candidate(self):
        out = shortterm.score_candidate(
            row(change_percent=-5, amount_100m_cny=1, turnover_percent=0.5,
                total_cap_100m_cny=10),
            sector_limit_ups=0,
        )
        self.assertLess(out["score"], 30)
        self.assertEqual(out["attention"], "回避")

    def test_late_session_weakness(self):
        out = shortterm.score_candidate(row(), sector_limit_ups=3, prev_change_percent=6.0)
        self.assertTrue(any("走弱" in x for x in out["risk_flags"]))


class TestExclusion(unittest.TestCase):
    def test_st(self):
        self.assertIn("ST", shortterm._exclusion(row(name="ST测试")))

    def test_limit_up(self):
        self.assertIn("涨停", shortterm._exclusion(row(change_percent=9.9)))

    def test_new_listing(self):
        self.assertIn("新股", shortterm._exclusion(row(name="N测试")))

    def test_illiquid(self):
        self.assertIn("成交额", shortterm._exclusion(row(amount_100m_cny=1)))

    def test_normal_passes(self):
        self.assertIsNone(shortterm._exclusion(row()))


class TestBaseRates(unittest.TestCase):
    def test_overnight_and_next_close(self):
        bars = [
            {"date": "d1", "open": 10, "close": 10},
            {"date": "d2", "open": 10.1, "close": 10.2},
            {"date": "d3", "open": 10.0, "close": 10.0},
            {"date": "d4", "open": 10.3, "close": 10.4},
        ]
        with mock.patch.object(shortterm.api, "get_kline", return_value={"bars": bars}):
            out = shortterm.base_rates(["sh000001"])
        self.assertEqual(out[0]["overnight"]["n"], 3)
        self.assertEqual(out[0]["next_close"]["n"], 3)
        self.assertEqual(out[0]["overnight"]["win_rate_percent"], 66.67)


if __name__ == "__main__":
    unittest.main()
