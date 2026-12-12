"""A-share trading calendar and session clock.

Why this exists
---------------
Market-wide Eastmoney endpoints behave differently when the market is closed:
``push2ex`` (limit-up pools) keeps serving the last trading day's snapshot, while
``push2`` ranking endpoints may stop returning data.  A weekend/holiday outage
must not be reported as "rate limited", and a page opened at 08:00 must not
pretend it has live quotes.

The calendar is authoritative when available: Shenzhen Stock Exchange publishes
a per-month trading-day list (``jybz=1`` means trading).  If that endpoint is
unreachable, we fall back to "weekday = trading day" and say so in
``calendar_source``.

All times are Asia/Shanghai, no external dependencies beyond ``requests``.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any, Dict, Optional, Tuple

import requests

CN_TZ = _dt.timezone(_dt.timedelta(hours=8))
CALENDAR_URL = "https://www.szse.cn/api/report/exchange/onepersistenthour/monthList"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
_TIMEOUT = 6

# month -> (fetched_at_epoch, {date: is_trading}, source)
_MONTH_CACHE: Dict[Tuple[int, int], Tuple[float, Dict[_dt.date, bool], str]] = {}
_CACHE_TTL = 24 * 3600

LABELS = {
    "weekend": "休市（周末）",
    "holiday": "休市（节假日）",
    "pre_open": "盘前",
    "call_auction": "集合竞价",
    "morning": "上午交易",
    "lunch": "午间休市",
    "afternoon": "下午交易",
    "after_hours": "已收盘",
}


def now_cn() -> _dt.datetime:
    return _dt.datetime.now(CN_TZ)


def _fetch_month(year: int, month: int) -> Tuple[Optional[Dict[_dt.date, bool]], str]:
    try:
        resp = requests.get(
            CALENDAR_URL,
            params={"month": f"{year:04d}-{month:02d}"},
            headers=HEADERS,
            timeout=_TIMEOUT,
        )
        if resp.status_code != 200:
            return None, "weekday"
        rows = (resp.json() or {}).get("data") or []
        mapping = {
            _dt.date.fromisoformat(str(row["jyrq"])): str(row.get("jybz")) == "1"
            for row in rows
            if row.get("jyrq")
        }
        if not mapping:
            return None, "weekday"
        return mapping, "szse"
    except Exception:
        return None, "weekday"


def _month_map(year: int, month: int) -> Tuple[Dict[_dt.date, bool], str]:
    key = (year, month)
    hit = _MONTH_CACHE.get(key)
    if hit and _dt.datetime.now().timestamp() - hit[0] < _CACHE_TTL:
        return hit[1], hit[2]
    mapping, source = _fetch_month(year, month)
    if mapping is None:
        # Do not cache failures for a whole day; retry after 10 minutes.
        fallback: Dict[_dt.date, bool] = {}
        _MONTH_CACHE[key] = (_dt.datetime.now().timestamp() - _CACHE_TTL + 600, fallback, source)
        return fallback, source
    _MONTH_CACHE[key] = (_dt.datetime.now().timestamp(), mapping, source)
    return mapping, source


def is_trading_day(day: _dt.date) -> bool:
    """True on exchange trading days. Weekends short-circuit without network."""
    if day.weekday() >= 5:
        return False
    mapping, _source = _month_map(day.year, day.month)
    if not mapping:
        return True  # weekday fallback when the exchange calendar is unavailable
    return mapping.get(day, True)


def phase_for(now: _dt.datetime, trading: bool) -> str:
    """Return the session phase for an Asia/Shanghai timestamp."""
    if not trading:
        return "weekend" if now.weekday() >= 5 else "holiday"
    minutes = now.hour * 60 + now.minute
    if minutes < 9 * 60 + 15:
        return "pre_open"
    if minutes < 9 * 60 + 25:
        return "call_auction"
    if minutes < 11 * 60 + 30:
        return "morning"
    if minutes < 13 * 60:
        return "lunch"
    if minutes < 15 * 60:
        return "afternoon"
    return "after_hours"


def previous_trading_day(day: _dt.date) -> _dt.date:
    cur = day - _dt.timedelta(days=1)
    for _ in range(15):
        if is_trading_day(cur):
            return cur
        cur -= _dt.timedelta(days=1)
    return day


def _note(phase: str, last_day: str) -> str:
    if phase in ("weekend", "holiday"):
        return (
            f"休市期间行情与排行可能只保留最近交易日（{last_day}）快照；"
            "全市场排行取不到数据通常不是限流。"
        )
    if phase == "pre_open":
        return f"盘前，行情为上一交易日（{last_day}）收盘。"
    if phase == "lunch":
        return "午间休市，行情停留在上午收盘。"
    if phase == "after_hours":
        return "已收盘，行情为当日收盘。"
    return "交易时段，行情为秒级延迟的公开数据。"


def status(now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    """Full market clock: phase, whether it is open, last trading day, source."""
    current = now.astimezone(CN_TZ) if now else now_cn()
    day = current.date()
    trading = is_trading_day(day)
    phase = phase_for(current, trading)
    _mapping, source = _month_map(day.year, day.month) if day.weekday() < 5 else ({}, "weekend")
    last_day = day if trading and phase not in ("pre_open",) else previous_trading_day(day)
    last_str = last_day.strftime("%Y-%m-%d")
    return {
        "now": current.strftime("%Y-%m-%d %H:%M:%S"),
        "timezone": "Asia/Shanghai",
        "date": day.isoformat(),
        "weekday": day.strftime("%A"),
        "is_trading_day": trading,
        "is_open": phase in ("call_auction", "morning", "afternoon"),
        "phase": phase,
        "label": LABELS[phase],
        "last_trading_day": last_str,
        "calendar_source": source,
        "note": _note(phase, last_str),
    }
