import datetime as dt
import os
import unittest
from unittest import mock

from qinglong import eastmoney, sources


def make_item(**over):
    item = {
        "boards": 3,
        "seal_amount_100m_cny": 2.0,
        "float_cap_100m_cny": 60.0,
        "break_count": 0,
        "first_seal_time": "09:30:00",
        "amount_100m_cny": 8.0,
    }
    item.update(over)
    return item


class TestDates(unittest.TestCase):
    def test_default_is_today(self):
        self.assertRegex(eastmoney.normalize_date(None), r"^\d{8}$")

    def test_dash_format(self):
        self.assertEqual(eastmoney.normalize_date("2026-12-11"), "20261211")

    def test_invalid(self):
        with self.assertRaises(eastmoney.EastmoneyError):
            eastmoney.normalize_date("2026/12")


class TestScoring(unittest.TestCase):
    def test_strong_leader(self):
        r = eastmoney.score_leader(
            make_item(boards=5, seal_amount_100m_cny=4.0, first_seal_time="09:25:00"),
            sector_limit_up_count=6,
        )
        self.assertGreater(r["score"], 50)
        self.assertIn("5连板", r["reasons"])
        self.assertIn("高位连板，注意分歧", r["risk_flags"])

    def test_thin_seal_and_breaks(self):
        r = eastmoney.score_leader(
            make_item(boards=2, seal_amount_100m_cny=0.2, break_count=2, amount_100m_cny=0.3),
            sector_limit_up_count=1,
        )
        self.assertLess(r["score"], 30)
        self.assertIn("封单偏薄", r["risk_flags"])
        self.assertIn("炸板2次，封板不稳", r["risk_flags"])
        self.assertIn("成交清淡", r["risk_flags"])

    def test_missing_fields_do_not_crash(self):
        r = eastmoney.score_leader({}, 1)
        self.assertIsInstance(r["score"], float)
        self.assertIsInstance(r["reasons"], list)


class TestSourceRegistry(unittest.TestCase):
    def test_default_order(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("QINGLONG_SOURCE", None)
            self.assertEqual(sources.configured_sources(), ["eastmoney", "tencent"])

    def test_env_order_filters_unknown(self):
        with mock.patch.dict(os.environ, {"QINGLONG_SOURCE": "tencent,bogus,eastmoney"}):
            self.assertEqual(sources.configured_sources(), ["tencent", "eastmoney"])

    def test_matrix_has_expected_sources(self):
        ids = {s["id"] for s in sources.SOURCES}
        for expected in ("eastmoney", "tencent", "tdx", "ths", "tushare"):
            self.assertIn(expected, ids)


if __name__ == "__main__":
    unittest.main()
