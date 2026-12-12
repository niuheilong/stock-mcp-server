import unittest
from unittest import mock

from qinglong import analysis


def flow(d5=1.0, d20=2.0, r5=1.0, r20=0.5):
    return {
        "sum": {
            "d5": {"main_net_100m_cny": d5, "main_net_ratio_avg_percent": r5},
            "d10": {"main_net_100m_cny": 0.0, "main_net_ratio_avg_percent": 0.0},
            "d20": {"main_net_100m_cny": d20, "main_net_ratio_avg_percent": r20},
        }
    }


def fin(revenue_yoy=20, profit_yoy=25, roe=18, gross=35, net=12, debt=45):
    return {"items": [{
        "period": "2026三季报",
        "revenue_yoy_percent": revenue_yoy,
        "net_profit_yoy_percent": profit_yoy,
        "roe_percent": roe,
        "gross_margin_percent": gross,
        "net_margin_percent": net,
        "debt_ratio_percent": debt,
    }]}


class TestCodes(unittest.TestCase):
    def test_secid(self):
        self.assertEqual(analysis.secid("600519"), "1.600519")
        self.assertEqual(analysis.secid("000001"), "0.000001")

    def test_secucode(self):
        self.assertEqual(analysis.secucode("600519"), "600519.SH")
        self.assertEqual(analysis.secucode("300750"), "300750.SZ")


class TestScoreTrend(unittest.TestCase):
    def test_strong(self):
        score, ev = analysis._score_trend({
            "last_close": 120, "ma20": 110, "ma60": 100,
            "pct_20d": 15, "pct_60d": 30, "distance_to_high_60d_percent": -1,
        })
        self.assertGreater(score, 80)
        self.assertTrue(any("MA20" in x for x in ev))

    def test_weak(self):
        score, _ = analysis._score_trend({
            "last_close": 80, "ma20": 100, "ma60": 110,
            "pct_20d": -15, "pct_60d": -30, "distance_to_high_60d_percent": -35,
        })
        self.assertLess(score, 25)


class TestScoreFund(unittest.TestCase):
    def test_inflow(self):
        score, ev = analysis._score_fund(flow(d5=5, d20=8, r5=3, r20=1.5))
        self.assertGreater(score, 60)
        self.assertTrue(any("净流入" in x or "净占比" in x for x in ev))

    def test_outflow(self):
        score, _ = analysis._score_fund(flow(d5=-5, d20=-8, r5=-3, r20=-1.5))
        self.assertLess(score, 40)


class TestScoreProfitGrowth(unittest.TestCase):
    def test_high_quality(self):
        score, _ = analysis._score_profit(fin())
        self.assertGreaterEqual(score, 75)

    def test_loss_making(self):
        score, _ = analysis._score_profit(fin(roe=-5, net=-8, debt=85))
        self.assertLess(score, 40)

    def test_growth_positive(self):
        score, _ = analysis._score_growth(fin(revenue_yoy=35, profit_yoy=40))
        self.assertGreater(score, 70)

    def test_growth_negative(self):
        score, _ = analysis._score_growth(fin(revenue_yoy=-20, profit_yoy=-40))
        self.assertLess(score, 35)


class TestValuation(unittest.TestCase):
    def test_cheap_vs_industry(self):
        score, _ = analysis._score_valuation(
            {"pe_dynamic": 10, "pb": 1.2},
            {"pe_percentile_in_industry": 10, "industry_pe_median": 25},
        )
        self.assertGreater(score, 80)

    def test_expensive_vs_industry(self):
        score, _ = analysis._score_valuation(
            {"pe_dynamic": 80, "pb": 9},
            {"pe_percentile_in_industry": 95, "industry_pe_median": 25},
        )
        self.assertLess(score, 20)

    def test_percentile_is_linear_score(self):
        mid, _ = analysis._score_valuation(
            {"pe_dynamic": 25, "pb": 3}, {"pe_percentile_in_industry": 50}
        )
        cheap, _ = analysis._score_valuation(
            {"pe_dynamic": 10, "pb": 1}, {"pe_percentile_in_industry": 10}
        )
        rich, _ = analysis._score_valuation(
            {"pe_dynamic": 80, "pb": 9}, {"pe_percentile_in_industry": 95}
        )
        self.assertEqual(mid, 50)
        self.assertEqual(cheap, 90)
        self.assertEqual(rich, 10)

    def test_negative_pe(self):
        score, ev = analysis._score_valuation(
            {"pe_dynamic": -5, "pb": 2}, {}
        )
        self.assertEqual(score, 30)
        self.assertTrue(any("PE" in x for x in ev))


class TestThsParser(unittest.TestCase):
    HTML = """
    <table>
      <tr><th>序号</th><th>行业</th></tr>
      <tr><td>1</td><td><a>电力</a></td><td>1731.55</td><td>1.58%</td>
          <td>132.02</td><td>108.31</td><td>23.71</td><td>110</td></tr>
      <tr><td>2</td><td><a>半导体</a></td><td>900.0</td><td>-2.31%</td>
          <td>10.0</td><td>110.0</td><td>-100.77</td><td>80</td></tr>
      <tr><td>bad</td><td>skip</td></tr>
    </table>
    """

    def test_parses_valid_rows(self):
        rows = analysis._parse_ths_rows(self.HTML)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["name"], "电力")
        self.assertEqual(rows[0]["main_net_100m_cny"], 23.71)
        self.assertEqual(rows[1]["change_percent"], -2.31)

    def test_skips_malformed_rows(self):
        rows = analysis._parse_ths_rows("<tr><td>x</td></tr>")
        self.assertEqual(rows, [])


class TestIndustryFlowFallback(unittest.TestCase):
    def test_falls_back_and_sorts(self):
        rows = [
            {"name": "A", "change_percent": 1, "main_net_100m_cny": 5,
             "main_net_ratio_percent": None, "super_large_net_100m_cny": None,
             "large_net_100m_cny": None, "medium_net_100m_cny": None,
             "small_net_100m_cny": None},
            {"name": "B", "change_percent": -1, "main_net_100m_cny": -8,
             "main_net_ratio_percent": None, "super_large_net_100m_cny": None,
             "large_net_100m_cny": None, "medium_net_100m_cny": None,
             "small_net_100m_cny": None},
            {"name": "C", "change_percent": 2, "main_net_100m_cny": 9,
             "main_net_ratio_percent": None, "super_large_net_100m_cny": None,
             "large_net_100m_cny": None, "medium_net_100m_cny": None,
             "small_net_100m_cny": None},
        ]
        with mock.patch.object(analysis, "_em_json", side_effect=RuntimeError("quota")), \
             mock.patch.object(analysis, "_ths_industry_rows", return_value=rows):
            out = analysis.get_industry_flow(top=2)
        self.assertEqual(out["source"], "10jqka")
        self.assertEqual([x["name"] for x in out["inflow"]], ["C", "A"])
        self.assertEqual([x["name"] for x in out["outflow"]], ["B"])


if __name__ == "__main__":
    unittest.main()
