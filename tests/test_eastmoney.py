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


class TestPoolItemUnits(unittest.TestCase):
    def test_units_match_quote(self):
        row = {
            "c": "000721", "n": "西安饮食", "p": 9140, "zdp": 9.99, "lbc": 5,
            "zttj": {"days": 8, "ct": 6}, "fbt": 92500, "lbt": 92500,
            "fund": 372000000, "zbc": 0, "hs": 2.93,
            "amount": 137000000, "ltsz": 4683000000, "hybk": "酒店餐饮",
        }
        item = eastmoney._zt_item(row)
        self.assertEqual(item["price"], 9.14)          # p is price * 1000
        self.assertEqual(item["turnover_percent"], 2.93)  # hs is already percent
        self.assertEqual(item["seal_amount_100m_cny"], 3.72)
        self.assertEqual(item["float_cap_100m_cny"], 46.83)
        self.assertEqual(item["first_seal_time"], "09:25:00")


class TestSectorBreadth(unittest.TestCase):
    def test_lone_limit_up_gets_no_breadth_credit(self):
        item = make_item(boards=2)
        self.assertEqual(
            eastmoney.score_leader(item, 2)["score"]
            - eastmoney.score_leader(item, 1)["score"],
            4.0,
        )


class TestMarketClosed(unittest.TestCase):
    def test_weekend_failure_is_not_reported_as_quota(self):
        closed = {
            "is_open": False,
            "is_trading_day": False,
            "phase": "weekend",
            "label": "休市（周末）",
            "last_trading_day": "2026-12-11",
        }
        with mock.patch.object(eastmoney, "_get_json", side_effect=eastmoney.EastmoneyError("empty")), \
             mock.patch.object(eastmoney.market_calendar, "status", return_value=closed):
            with self.assertRaises(eastmoney.MarketClosedError):
                eastmoney.get_market_top(limit=3)


class TestAfterHours(unittest.TestCase):
    def test_after_hours_failure_is_not_called_market_closed(self):
        state = {
            "is_open": False,
            "is_trading_day": True,
            "phase": "after_hours",
            "label": "已收盘",
            "last_trading_day": "2026-12-14",
        }
        with mock.patch.object(eastmoney, "_get_json", side_effect=eastmoney.EastmoneyError("empty")), \
             mock.patch.object(eastmoney.market_calendar, "status", return_value=state), \
             mock.patch.object(eastmoney, "_sina_top", side_effect=RuntimeError("sina down")):
            with self.assertRaises(eastmoney.EastmoneyError) as ctx:
                eastmoney.get_market_top(limit=3)
        self.assertNotIsInstance(ctx.exception, eastmoney.MarketClosedError)
        self.assertIn("暂时不可用", str(ctx.exception))


class TestSinaFallback(unittest.TestCase):
    def test_sina_top_mapping(self):
        fake = mock.Mock()
        fake.status_code = 200
        fake.text = "[{}]"
        fake.json.return_value = [{
            "code": "300308", "name": "中际旭创", "trade": "418.63",
            "changepercent": 0.451, "amount": 12419303689,
            "turnoverratio": 2.6986, "mktcap": 49074177.1, "nmc": 46228638.6,
        }]
        with mock.patch.object(eastmoney.requests, "get", return_value=fake):
            out = eastmoney._sina_top(1, "amount")
        self.assertEqual(out["source"], "sina")
        row = out["items"][0]
        self.assertEqual(row["code"], "300308")
        self.assertAlmostEqual(row["amount_100m_cny"], 124.19, places=2)
        self.assertAlmostEqual(row["total_cap_100m_cny"], 4907.42, places=1)
        self.assertEqual(row["industry"], None)

    def test_market_top_falls_back_when_eastmoney_fails(self):
        state = {
            "is_open": False, "is_trading_day": True, "phase": "after_hours",
            "label": "已收盘", "last_trading_day": "2026-12-14",
        }
        fallback = {"source": "sina", "count": 1, "items": [{"code": "300308"}]}
        with mock.patch.object(eastmoney, "_get_json", side_effect=eastmoney.EastmoneyError("empty")), \
             mock.patch.object(eastmoney.market_calendar, "status", return_value=state), \
             mock.patch.object(eastmoney, "_sina_top", return_value=fallback):
            out = eastmoney.get_market_top(limit=3)
        self.assertEqual(out["source"], "sina")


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
