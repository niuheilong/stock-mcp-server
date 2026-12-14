import unittest

from qinglong import dashboard


class TestDashboardShaping(unittest.TestCase):
    def test_ladder_sorted_desc(self):
        pool = {"items": [
            {"boards": 2, "name": "A"},
            {"boards": 5, "name": "B"},
            {"boards": 2, "name": "C"},
        ]}
        ladder = dashboard._ladder(pool)
        self.assertEqual([r["boards"] for r in ladder], [5, 2])
        self.assertEqual(ladder[1]["count"], 2)

    def test_summary_contains_key_facts(self):
        sent = {
            "heat_score": 68, "heat_label": "偏暖", "limit_up_count": 57,
            "limit_down_count": 6, "broken_board_rate_percent": 20.8,
            "max_boards": 5,
        }
        sectors = {"sectors": [{"industry": "包装印刷", "limit_up_count": 4}]}
        leaders = {"leaders": [{"name": "西安饮食", "boards": 5, "industry": "酒店餐饮", "tier": "总龙头"}]}
        out = dashboard._summary(sent, sectors, leaders)
        self.assertIn("偏暖", out["headline"])
        self.assertIn("包装印刷", out["lines"][0])
        self.assertIn("西安饮食", out["lines"][1])


    def test_no_total_leader_falls_back_to_highest_board(self):
        sent = {
            "heat_score": 60, "heat_label": "偏暖", "limit_up_count": 50,
            "limit_down_count": 6, "broken_board_rate_percent": 45.7,
            "max_boards": 6,
        }
        sectors = {"sectors": [{"industry": "电力", "limit_up_count": 8}]}
        leaders = {"leaders": [
            {"name": "华电辽能", "boards": 2, "industry": "电力", "tier": "板块龙头"},
            {"name": "西安饮食", "boards": 6, "industry": "酒店餐饮", "tier": "强势跟风"},
        ]}
        out = dashboard._summary(sent, sectors, leaders)
        self.assertIn("最高板", out["lines"][1])
        self.assertIn("西安饮食", out["lines"][1])
        self.assertNotIn("总龙头：华电辽能", out["lines"][1])


if __name__ == "__main__":
    unittest.main()
