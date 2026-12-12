import datetime as dt
import unittest
from unittest import mock

from qinglong import market_calendar as mc


def cn(iso):
    return dt.datetime.fromisoformat(iso).replace(tzinfo=mc.CN_TZ)


class TestPhase(unittest.TestCase):
    def test_weekend(self):
        self.assertEqual(mc.phase_for(cn("2026-12-13T10:00:00"), False), "weekend")

    def test_holiday_weekday(self):
        self.assertEqual(mc.phase_for(cn("2026-12-11T10:00:00"), False), "holiday")

    def test_sessions(self):
        d = "2026-12-11T"
        self.assertEqual(mc.phase_for(cn(d + "08:00:00"), True), "pre_open")
        self.assertEqual(mc.phase_for(cn(d + "09:20:00"), True), "call_auction")
        self.assertEqual(mc.phase_for(cn(d + "10:00:00"), True), "morning")
        self.assertEqual(mc.phase_for(cn(d + "12:00:00"), True), "lunch")
        self.assertEqual(mc.phase_for(cn(d + "14:00:00"), True), "afternoon")
        self.assertEqual(mc.phase_for(cn(d + "15:30:00"), True), "after_hours")


class TestCalendar(unittest.TestCase):
    def test_weekend_is_closed_without_network(self):
        with mock.patch.object(mc, "_month_map") as mm:
            self.assertFalse(mc.is_trading_day(dt.date(2026, 12, 13)))
            mm.assert_not_called()

    def test_weekday_uses_exchange_calendar(self):
        mapping = {dt.date(2026, 12, 11): True, dt.date(2026, 12, 10): False}
        with mock.patch.object(mc, "_month_map", return_value=(mapping, "szse")):
            self.assertTrue(mc.is_trading_day(dt.date(2026, 12, 11)))
            self.assertFalse(mc.is_trading_day(dt.date(2026, 12, 10)))

    def test_previous_trading_day_skips_weekend(self):
        with mock.patch.object(mc, "is_trading_day", side_effect=lambda d: d.weekday() < 5):
            self.assertEqual(
                mc.previous_trading_day(dt.date(2026, 12, 13)),
                dt.date(2026, 12, 11),
            )


class TestStatus(unittest.TestCase):
    def test_sunday_snapshot(self):
        out = mc.status(cn("2026-12-13T00:55:00"))
        self.assertEqual(out["phase"], "weekend")
        self.assertFalse(out["is_open"])
        self.assertEqual(out["last_trading_day"], "2026-12-11")
        self.assertIn("2026-12-11", out["note"])

    def test_morning_open(self):
        with mock.patch.object(mc, "is_trading_day", return_value=True), \
             mock.patch.object(mc, "_month_map", return_value=({}, "szse")):
            out = mc.status(cn("2026-12-11T10:00:00"))
        self.assertTrue(out["is_open"])
        self.assertEqual(out["phase"], "morning")
        self.assertEqual(out["last_trading_day"], "2026-12-11")


if __name__ == "__main__":
    unittest.main()
