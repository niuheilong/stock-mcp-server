"""Eastmoney public endpoints for market-wide A-share analysis.

These are *public, unauthenticated* endpoints used by Eastmoney's own web
pages.  They are free but rate-limited per IP and not covered by an SLA.
The module therefore:

* caches responses briefly (pools 60s, rankings 30s),
* throttles requests (one every ~350ms),
* retries with backoff on empty replies,
* raises ``QuotaError`` when the upstream refuses service, so callers can
  tell the user to switch source or buy an official data plan.

No fabricated data: every number comes from the upstream response.
"""

from __future__ import annotations

import datetime as _dt
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from qinglong import market_calendar

CLIST_URL = "https://push2.eastmoney.com/api/qt/clist/get"
SINA_URL = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"
_SINA_SORT = {"change": "changepercent", "amount": "amount", "turnover": "turnoverratio"}
ZT_POOL_URL = "https://push2ex.eastmoney.com/getTopicZTPool"
ZB_POOL_URL = "https://push2ex.eastmoney.com/getTopicZBPool"
DT_POOL_URL = "https://push2ex.eastmoney.com/getTopicDTPool"
POOL_UT = "7eea3edcaed734bea9cbfc24409ed989"

# Eastmoney field map used below (push2 / push2ex):
#   f2/f43 price*100 (cents), f3/f170 change%*100, f6 amount (yuan),
#   f8 turnover%, f12 code, f14 name, f20/f116 total cap (yuan),
#   f21/f117 float cap (yuan), f100 industry.
# Limit-up pool (push2ex): c code, n name, p price*1000, zdp change%,
#   lbc consecutive boards, fbt/lbt first/last seal HHMMSS, fund seal (yuan),
#   zbc break count, hs turnover%, amount (yuan), ltsz float cap (yuan), hybk industry.

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Referer": "https://quote.eastmoney.com/",
}

TIMEOUT = 10
_CACHE: Dict[str, Tuple[float, Any]] = {}
_LAST_CALL = 0.0
_MIN_INTERVAL = 0.35

BOARD_FILTERS = {
    "all": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048",
    "main": "m:0+t:6,m:1+t:2",
    "chinext": "m:0+t:80",
    "star": "m:1+t:23",
    "bse": "m:0+t:81+s:2048",
}

SORT_FIELDS = {"change": "f3", "amount": "f6", "turnover": "f8"}

CLIST_FIELDS = "f12,f14,f2,f3,f6,f8,f20,f21,f100"


class EastmoneyError(Exception):
    """Upstream data unavailable or malformed."""


class QuotaError(EastmoneyError):
    """Upstream refused service (rate limit / daily quota / IP block)."""


class MarketClosedError(EastmoneyError):
    """The market is closed; a market-wide endpoint may not serve data."""


def _throttle() -> None:
    global _LAST_CALL
    wait = _MIN_INTERVAL - (time.time() - _LAST_CALL)
    if wait > 0:
        time.sleep(wait)
    _LAST_CALL = time.time()


def _get_json(
    url: str, params: Dict[str, Any], ttl: int, key: str, attempts: int = 3
) -> Dict[str, Any]:
    cached = _CACHE.get(key)
    if cached and time.time() - cached[0] < ttl:
        return cached[1]

    last_error: Optional[Exception] = None
    for attempt in range(max(1, attempts)):
        _throttle()
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
            if resp.status_code != 200 or not resp.text.strip():
                last_error = QuotaError(
                    "东方财富接口返回空响应（常见原因：请求过快被限流，或该 IP 被临时限制）。"
                )
                if attempt < max(1, attempts) - 1:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise last_error
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise EastmoneyError(f"东方财富接口请求失败: {exc}") from exc

        if payload.get("rc") not in (0, None):
            raise EastmoneyError(f"东方财富接口返回错误码 rc={payload.get('rc')}")
        _CACHE[key] = (time.time(), payload)
        return payload

    raise EastmoneyError(f"东方财富接口请求失败: {last_error}")


def today_cn() -> str:
    """Today's date in Asia/Shanghai as YYYYMMDD."""
    tz = _dt.timezone(_dt.timedelta(hours=8))
    return _dt.datetime.now(tz).strftime("%Y%m%d")


def normalize_date(date: Optional[str]) -> str:
    """Accept YYYYMMDD / YYYY-MM-DD; default to today (Asia/Shanghai)."""
    if date is None or str(date).strip() == "":
        return today_cn()
    raw = str(date).strip().replace("-", "").replace("/", "")
    if not re.fullmatch(r"\d{8}", raw):
        raise EastmoneyError("date 必须是 YYYYMMDD 或 YYYY-MM-DD")
    return raw


def _fmt_time(value: Any) -> Optional[str]:
    if value in (None, "", 0):
        return None
    try:
        digits = f"{int(value):06d}"
    except (TypeError, ValueError):
        return None
    return f"{digits[0:2]}:{digits[2:4]}:{digits[4:6]}"


def _pool(url: str, date: str, page_size: int, sort: str) -> Dict[str, Any]:
    params = {
        "ut": POOL_UT,
        "dpt": "wz.ztzt",
        "Pageindex": 0,
        "pagesize": max(1, min(int(page_size), 200)),
        "sort": sort,
        "date": date,
    }
    payload = _get_json(url, params, ttl=60, key=f"{url}:{date}:{sort}:{params['pagesize']}")
    return payload.get("data") or {}


def _latest_pool(url: str, date: Optional[str], page_size: int, sort: str) -> Tuple[str, Dict[str, Any]]:
    """Fetch a pool; when date is omitted and today has no data, walk back up to 10 days."""
    if date is not None and str(date).strip() != "":
        d = normalize_date(date)
        return d, _pool(url, d, page_size, sort)

    day = _dt.datetime.strptime(today_cn(), "%Y%m%d")
    for _ in range(10):
        d = day.strftime("%Y%m%d")
        data = _pool(url, d, page_size, sort)
        if data.get("pool"):
            qdate = data.get("qdate")
            return (str(qdate) if qdate else d), data
        day -= _dt.timedelta(days=1)
    return today_cn(), {}


def _list_of(node: Any) -> List[Dict[str, Any]]:
    if isinstance(node, list):
        return [x for x in node if isinstance(x, dict)]
    if isinstance(node, dict):
        return [x for x in node.values() if isinstance(x, dict)]
    return []


def _sina_top(limit: int, sort: str) -> Dict[str, Any]:
    """Fallback ranking from Sina when Eastmoney's clist is unavailable."""
    if sort not in _SINA_SORT:
        raise EastmoneyError(f"sort 必须是 {sorted(SORT_FIELDS)} 之一")
    items: List[Dict[str, Any]] = []
    page_size = 100
    pages = (limit + page_size - 1) // page_size
    for page in range(1, pages + 1):
        want = min(page_size, limit - len(items))
        if want <= 0:
            break
        resp = requests.get(
            SINA_URL,
            params={
                "page": page,
                "num": want,
                "sort": _SINA_SORT[sort],
                "asc": 0,
                "node": "hs_a",
                "symbol": "",
                "_s_r_a": "page",
            },
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        if resp.status_code != 200 or not resp.text.strip():
            raise EastmoneyError(f"新浪排行接口返回 HTTP {resp.status_code}")
        rows = resp.json() or []
        for row in rows:
            items.append(
                {
                    "code": row.get("code"),
                    "name": row.get("name"),
                    "price": _num(row.get("trade")),
                    "change_percent": _num(row.get("changepercent")),
                    "amount_100m_cny": _div(row.get("amount"), 1e8),
                    "turnover_percent": _num(row.get("turnoverratio")),
                    "total_cap_100m_cny": _div(row.get("mktcap"), 1e4),
                    "float_cap_100m_cny": _div(row.get("nmc"), 1e4),
                    "industry": row.get("industry") or None,
                }
            )
        if len(rows) < want:
            break
    if not items:
        raise EastmoneyError("新浪排行接口没有返回数据")
    return {
        "source": "sina",
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sort": sort,
        "board": "all",
        "total": None,
        "count": len(items),
        "items": items,
        "note": "东方财富排行暂不可用，已回退新浪排行（无行业字段）。",
    }


def get_market_top(limit: int = 200, sort: str = "change", board: str = "all") -> Dict[str, Any]:
    """Top N A-share stocks by change / amount / turnover."""
    if sort not in SORT_FIELDS:
        raise EastmoneyError(f"sort 必须是 {sorted(SORT_FIELDS)} 之一")
    if board not in BOARD_FILTERS:
        raise EastmoneyError(f"board 必须是 {sorted(BOARD_FILTERS)} 之一")
    limit = max(1, min(int(limit), 200))

    items: List[Dict[str, Any]] = []
    total = None
    page_size = 100
    pages = (limit + page_size - 1) // page_size
    state = market_calendar.status()
    attempts = 3 if state.get("is_trading_day") else 1
    try:
        for pn in range(1, pages + 1):
            want = min(page_size, limit - len(items))
            if want <= 0:
                break
            params = {
                "pn": pn,
                "pz": want,
                "po": 1,
                "np": 1,
                "fltt": 2,
                "invt": 2,
                "fid": SORT_FIELDS[sort],
                "fs": BOARD_FILTERS[board],
                "fields": CLIST_FIELDS,
            }
            payload = _get_json(
                CLIST_URL, params, ttl=30, key=f"top:{sort}:{board}:{limit}:{pn}",
                attempts=attempts,
            )
            data = payload.get("data") or {}
            total = data.get("total", total)
            rows = _list_of(data.get("diff"))
            for row in rows:
                items.append(
                    {
                        "code": row.get("f12"),
                        "name": row.get("f14"),
                        "price": _num(row.get("f2")),
                        "change_percent": _num(row.get("f3")),
                        "amount_100m_cny": _div(row.get("f6"), 1e8),
                        "turnover_percent": _num(row.get("f8")),
                        "total_cap_100m_cny": _div(row.get("f20"), 1e8),
                        "float_cap_100m_cny": _div(row.get("f21"), 1e8),
                        "industry": row.get("f100") or None,
                    }
                )
            if len(rows) < want:
                break
    except EastmoneyError as exc:
        if state.get("phase") in ("weekend", "holiday", "pre_open"):
            raise MarketClosedError(
                f"当前{state['label']}（最近交易日 {state['last_trading_day']}），"
                "全市场排行接口未返回数据。休市/盘前该接口可能不提供数据；"
                "涨停池、情绪、龙头不受影响。"
            ) from exc
        if board == "all":
            try:
                return _sina_top(limit, sort)
            except Exception:
                pass
        raise EastmoneyError(
            f"全市场排行接口暂时不可用（当前{state['label']}，"
            "可能是东方财富限流、接口维护或网络波动）。"
            "涨停池、情绪、龙头不受影响，请稍后重试。"
        ) from exc

    return {
        "source": "eastmoney",
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "sort": sort,
        "board": board,
        "total": total,
        "count": len(items),
        "items": items,
    }


def get_limit_up_pool(
    date: Optional[str] = None, min_boards: int = 1, limit: int = 200
) -> Dict[str, Any]:
    """Limit-up pool with consecutive-board count, seal size and break count."""
    min_boards = max(1, int(min_boards))
    use_date, data = _latest_pool(ZT_POOL_URL, date, 200, "fbt:asc")
    raw = _list_of(data.get("pool"))

    items = []
    for row in raw:
        boards = int(row.get("lbc") or 0)
        if boards < min_boards:
            continue
        items.append(_zt_item(row))

    items.sort(key=lambda x: (-x["boards"], x["first_seal_time"] or "99:99:99"))
    items = items[: max(1, min(int(limit), 200))]

    return {
        "source": "eastmoney",
        "date": use_date,
        "total_limit_up": data.get("tc"),
        "count": len(items),
        "max_boards": max((x["boards"] for x in items), default=0),
        "items": items,
    }


def _zt_item(row: Dict[str, Any]) -> Dict[str, Any]:
    days = row.get("zttj") or {}
    return {
        "code": row.get("c"),
        "name": row.get("n"),
        "price": _div(row.get("p"), 1000),
        "change_percent": round(float(row.get("zdp") or 0), 2),
        "boards": int(row.get("lbc") or 0),
        "days_in_window": days.get("days"),
        "boards_in_window": days.get("ct"),
        "first_seal_time": _fmt_time(row.get("fbt")),
        "last_seal_time": _fmt_time(row.get("lbt")),
        "seal_amount_100m_cny": _div(row.get("fund"), 1e8),
        "break_count": int(row.get("zbc") or 0),
        "turnover_percent": _round(_num(row.get("hs"))),
        "amount_100m_cny": _div(row.get("amount"), 1e8),
        "float_cap_100m_cny": _div(row.get("ltsz"), 1e8),
        "industry": row.get("hybk") or None,
    }


def get_sector_strength(date: Optional[str] = None, top: int = 20) -> Dict[str, Any]:
    """Sector strength derived from the limit-up pool (count / height / seal size)."""
    pool = get_limit_up_pool(date=date, min_boards=1, limit=200)
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for item in pool["items"]:
        key = item.get("industry") or "未分类"
        groups.setdefault(key, []).append(item)

    sectors = []
    for name, members in groups.items():
        sectors.append(
            {
                "industry": name,
                "limit_up_count": len(members),
                "max_boards": max(m["boards"] for m in members),
                "seal_amount_100m_cny": round(
                    sum(m["seal_amount_100m_cny"] or 0 for m in members), 2
                ),
                "avg_change_percent": round(
                    sum(m["change_percent"] or 0 for m in members) / len(members), 2
                ),
                "leaders": [
                    m["name"] for m in sorted(members, key=lambda x: -x["boards"])[:3]
                ],
            }
        )
    sectors.sort(key=lambda x: (-x["limit_up_count"], -x["max_boards"]))

    return {
        "source": "eastmoney",
        "date": pool["date"],
        "basis": "limit-up pool (not sector index performance)",
        "count": len(sectors),
        "sectors": sectors[: max(1, min(int(top), 50))],
    }


def get_market_sentiment(date: Optional[str] = None) -> Dict[str, Any]:
    """Limit-up / limit-down / broken-board counts and a simple heat score."""
    zt_date, zt = _latest_pool(ZT_POOL_URL, date, 200, "fbt:asc")
    _, zb = _latest_pool(ZB_POOL_URL, zt_date, 200, "fbt:asc")
    _, dt = _latest_pool(DT_POOL_URL, zt_date, 200, "fund:asc")

    zt_rows = _list_of(zt.get("pool"))
    zb_rows = _list_of(zb.get("pool"))
    dt_rows = _list_of(dt.get("pool"))

    zt_count = int(zt.get("tc") or len(zt_rows))
    zb_count = int(zb.get("tc") or len(zb_rows))
    dt_count = int(dt.get("tc") or len(dt_rows))
    attempts = zt_count + zb_count
    broken_rate = round(zb_count / attempts * 100, 1) if attempts else 0.0

    boards = [int(x.get("lbc") or 0) for x in zt_rows]
    max_boards = max(boards, default=0)
    consecutive = sum(1 for b in boards if b >= 2)
    first_board = sum(1 for b in boards if b == 1)

    heat = 50.0
    heat += min(zt_count, 120) * 0.30
    heat -= min(dt_count, 60) * 0.50
    heat -= broken_rate * 0.30
    heat += min(max_boards, 10) * 2.0
    heat = int(max(0, min(100, round(heat))))
    if heat >= 75:
        label = "火热"
    elif heat >= 55:
        label = "偏暖"
    elif heat >= 40:
        label = "中性"
    elif heat >= 25:
        label = "偏冷"
    else:
        label = "冰点"

    return {
        "source": "eastmoney",
        "date": zt_date,
        "limit_up_count": zt_count,
        "limit_down_count": dt_count,
        "broken_board_count": zb_count,
        "broken_board_rate_percent": broken_rate,
        "max_boards": max_boards,
        "consecutive_board_count": consecutive,
        "first_board_count": first_board,
        "heat_score": heat,
        "heat_label": label,
    }


def get_dragon_leaders(
    date: Optional[str] = None, top: int = 20, min_boards: int = 2
) -> Dict[str, Any]:
    """Rank limit-up stocks with a transparent 龙头战法 score.

    Factors (total 100):
      * board height            30
      * sector limit-up count   20
      * seal / float cap        20
      * first-seal time         10
      * break count             10
      * turnover amount         10
    """
    pool = get_limit_up_pool(date=date, min_boards=1, limit=200)
    sector = get_sector_strength(date=pool["date"], top=50)
    sector_counts = {s["industry"]: s["limit_up_count"] for s in sector["sectors"]}

    candidates = []
    for item in pool["items"]:
        if item["boards"] < max(1, int(min_boards)):
            continue
        scored = score_leader(item, sector_counts.get(item.get("industry") or "未分类", 1))
        scored.update(
            {
                "code": item["code"],
                "name": item["name"],
                "price": item["price"],
                "change_percent": item["change_percent"],
                "boards": item["boards"],
                "days_in_window": item.get("days_in_window"),
                "boards_in_window": item.get("boards_in_window"),
                "industry": item["industry"],
                "first_seal_time": item["first_seal_time"],
                "seal_amount_100m_cny": item["seal_amount_100m_cny"],
                "break_count": item["break_count"],
                "turnover_percent": item["turnover_percent"],
                "amount_100m_cny": item["amount_100m_cny"],
                "float_cap_100m_cny": item["float_cap_100m_cny"],
            }
        )
        candidates.append(scored)

    candidates.sort(key=lambda x: -x["score"])
    total_candidates = len(candidates)
    for idx, item in enumerate(candidates):
        if idx == 0 and item["boards"] >= 3:
            item["tier"] = "总龙头"
        elif idx < max(1, round(total_candidates * 0.2)):
            item["tier"] = "板块龙头"
        elif idx < max(2, round(total_candidates * 0.5)):
            item["tier"] = "强势跟风"
        else:
            item["tier"] = "补涨/观察"

    top_n = candidates[: max(1, min(int(top), 50))]

    return {
        "source": "eastmoney",
        "date": pool["date"],
        "min_boards": max(1, int(min_boards)),
        "count": len(top_n),
        "leaders": top_n,
        "disclaimer": "仅供研究，不构成投资建议。连板高位股波动极大。",
    }


def score_leader(item: Dict[str, Any], sector_limit_up_count: int) -> Dict[str, Any]:
    """Pure scoring function (also used by tests)."""
    boards = int(item.get("boards") or 0)
    seal = float(item.get("seal_amount_100m_cny") or 0)
    float_cap = float(item.get("float_cap_100m_cny") or 0)
    breaks = int(item.get("break_count") or 0)
    first = item.get("first_seal_time") or "99:99:99"
    amount = float(item.get("amount_100m_cny") or 0)

    board_score = min(boards, 10) / 10 * 30
    # A lone limit-up is not sector breadth: require at least 2 names.
    sector_score = min(sector_limit_up_count, 10) / 10 * 20 if sector_limit_up_count >= 2 else 0
    seal_ratio = seal / float_cap if float_cap > 0 else 0
    seal_score = min(seal_ratio / 0.20, 1) * 20

    # Auction limit-ups arrive as "09:25:00", so <= 09:30 is the auction bucket.
    if first <= "09:30:00":
        time_score = 10
    elif first <= "10:00:00":
        time_score = 8
    elif first <= "11:00:00":
        time_score = 6
    elif first <= "13:30:00":
        time_score = 4
    else:
        time_score = 2

    break_score = max(0, 10 - breaks * 3)
    liquidity_score = min(amount / 20, 1) * 10

    total = round(
        board_score + sector_score + seal_score + time_score + break_score + liquidity_score,
        1,
    )

    reasons = []
    if boards >= 2:
        reasons.append(f"{boards}连板")
    if max(sector_limit_up_count, 1) >= 3:
        reasons.append(f"板块{sector_limit_up_count}只涨停")
    if seal_ratio >= 0.02:
        reasons.append(f"封单{seal:.2f}亿，占流通市值{seal_ratio*100:.1f}%")
    if first <= "10:00:00":
        reasons.append(f"{first} 首封")
    if breaks == 0:
        reasons.append("0次炸板")
    if amount >= 10:
        reasons.append(f"成交{amount:.1f}亿")

    risk_flags = []
    if boards >= 5:
        risk_flags.append("高位连板，注意分歧")
    if breaks >= 2:
        risk_flags.append(f"炸板{breaks}次，封板不稳")
    if 0 < seal_ratio < 0.01:
        risk_flags.append("封单偏薄")
    if float_cap and float_cap < 30:
        risk_flags.append("小市值，波动大")
    if 0 < amount < 0.5:
        risk_flags.append("成交清淡")

    return {
        "score": total,
        "reasons": reasons,
        "risk_flags": risk_flags,
    }


def _num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _round(value: Optional[float]) -> Optional[float]:
    return round(value, 2) if value is not None else None


def _div(value: Any, base: float) -> Optional[float]:
    num = _num(value)
    return round(num / base, 2) if num is not None else None
