"""Panoramic analysis for Qinglong: macro -> industry -> stock deep-dive.

The short-term 龙头战法 layer lives in :mod:`qinglong.eastmoney`.  This module
adds the medium/long-term context around it, using the same public Eastmoney
endpoints plus Tencent K-lines:

* macro snapshot (CPI / PPI / PMI / M2 / GDP)
* industry capital flow (board-level main-force net inflow)
* stock profile, valuation, industry position
* financial statements (revenue / profit / ROE / margins / debt)
* individual stock capital flow (main / super-large / large / medium / small)
* a transparent, evidence-backed observation score

Design rules
------------
* No fabricated numbers: every value comes from an upstream response, missing
  values stay ``None`` and are described as missing.
* No buy/sell advice, no target prices.  Scores describe *observations*, not
  expected returns.
* Every score ships with the exact evidence that produced it, so the user can
  disagree with the weighting.
"""

from __future__ import annotations

import datetime as _dt
import re
import statistics
from typing import Any, Dict, List, Optional, Tuple

import requests

from qinglong import api, eastmoney, market_calendar

DATACENTER = "https://datacenter-web.eastmoney.com/api/data/v1/get"
SECURITIES = "https://datacenter.eastmoney.com/securities/api/data/v1/get"
FFLOW_URL = "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get"
STOCK_URL = "https://push2.eastmoney.com/api/qt/stock/get"
CLIST_URL = eastmoney.CLIST_URL

# Eastmoney single-stock fields:
#   f43 price*100, f60 prev close*100, f170 change%*100, f47 volume (lots),
#   f48 amount (yuan), f50 volume ratio, f116/f117 total/float cap (yuan),
#   f162 PE(dynamic)*100, f167 PB*100, f173 ROE%, f127 industry,
#   f128 region, f129 concepts (comma separated).
STOCK_FIELDS = "f57,f58,f43,f60,f170,f47,f48,f50,f116,f117,f162,f167,f173,f127,f128,f129"
MEMBER_FIELDS = "f12,f14,f2,f3,f9,f20,f23"

# Board names that are index / style tags rather than an industry or a theme.
_STYLE_WORDS = (
    "指数", "标普", "富时", "MSCI", "融资融券", "沪股通", "深股通", "转融券",
    "证金", "汇金", "基金重仓", "社保重仓", "QFII", "券商相关", "预盈预增",
    "预亏预减", "破净股", "高送转", "次新股", "昨日", "举牌", "股权激励",
    "回购", "增持", "减持", "摘帽", "超跌", "低价股", "高价股", "百元股",
    "微盘股", "小盘股", "中盘股", "大盘股", "权重股", "机构重仓", "养老金",
    "茅指数", "宁组合", "深成500", "中证500", "上证180", "上证50", "沪深300",
    "创业板综", "科创50", "央视50", "HS300", "MSCI中国", "富时罗素",
)

_BOARD_CACHE: Tuple[float, List[Dict[str, Any]]] = (0.0, [])
_THS_CACHE: Tuple[float, List[Dict[str, Any]]] = (0.0, [])


class AnalysisError(Exception):
    """Panoramic analysis data unavailable or malformed."""


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _num(value: Any) -> Optional[float]:
    if value in (None, "", "-", "--"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _round(value: Optional[float], digits: int = 2) -> Optional[float]:
    return None if value is None else round(value, digits)


def _yi(value: Any) -> Optional[float]:
    """Convert yuan to 100-million yuan."""
    num = _num(value)
    return None if num is None else round(num / 1e8, 2)


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def secid(code: str) -> str:
    """Eastmoney secid, e.g. 600519 -> 1.600519, 000001 -> 0.000001."""
    symbol = api.normalize_code(code)
    market = "1" if symbol.startswith("sh") else "0"
    return f"{market}.{symbol[2:]}"


def secucode(code: str) -> str:
    """Eastmoney SECUCODE, e.g. 600519.SH."""
    symbol = api.normalize_code(code)
    return f"{symbol[2:]}.{symbol[:2].upper()}"


def _em_json(
    url: str, params: Dict[str, Any], ttl: int, key: str, attempts: int = 3
) -> Dict[str, Any]:
    return eastmoney._get_json(url, params, ttl=ttl, key=key, attempts=attempts)


def _datacenter(
    report: str, ttl: int, sort: Optional[str] = "REPORT_DATE", **params: Any
) -> List[Dict[str, Any]]:
    query = {
        "reportName": report,
        "columns": "ALL",
        "pageNumber": 1,
        "pageSize": 20,
    }
    if sort:
        query["sortColumns"] = sort
        query["sortTypes"] = -1
    query.update({k: v for k, v in params.items() if v is not None})
    key = f"dc:{report}:{sorted(query.items())}"
    payload = _em_json(DATACENTER, query, ttl, key)
    if not payload.get("success", True):
        raise AnalysisError(
            f"宏观/财务接口 {report} 返回错误: {payload.get('message') or 'unknown'}"
        )
    return ((payload.get("result") or {}).get("data")) or []


def _board_index(board_code: str) -> Dict[str, Any]:
    payload = _em_json(
        STOCK_URL,
        {"secid": f"90.{board_code}", "fields": "f43,f58,f170"},
        ttl=60,
        key=f"boardidx:{board_code}",
    )
    data = payload.get("data") or {}
    return {
        "name": data.get("f58"),
        "change_percent": _round(_num(data.get("f170")) / 100, 2) if _num(data.get("f170")) is not None else None,
    }


# ---------------------------------------------------------------------------
# macro
# ---------------------------------------------------------------------------

_MACRO_SPEC = {
    "cpi": ("RPT_ECONOMY_CPI", "NATIONAL_SAME", "CPI 同比", "%"),
    "ppi": ("RPT_ECONOMY_PPI", "BASE_SAME", "PPI 同比", "%"),
    "pmi": ("RPT_ECONOMY_PMI", "MAKE_INDEX", "制造业 PMI", ""),
    "m2": ("RPT_ECONOMY_CURRENCY_SUPPLY", "CURRENCY_SAME", "M2 同比", "%"),
    "gdp": ("RPT_ECONOMY_GDP", "SUM_SAME", "GDP 同比", "%"),
}


def get_macro_snapshot(periods: int = 6) -> Dict[str, Any]:
    """Latest CPI / PPI / PMI / M2 / GDP with a short history."""
    periods = max(2, min(int(periods), 12))
    out: Dict[str, Any] = {"source": "eastmoney-datacenter", "indicators": {}}
    for key, (report, field, label, unit) in _MACRO_SPEC.items():
        try:
            rows = _datacenter(
                report,
                ttl=3600,
                pageSize=periods,
                sortColumns="REPORT_DATE",
                sortTypes=-1,
            )
            series = []
            for row in rows:
                value = _num(row.get(field))
                if value is None:
                    continue
                series.append(
                    {
                        "period": str(row.get("TIME") or row.get("REPORT_DATE") or "")[:30],
                        "value": value,
                    }
                )
            latest = series[0] if series else None
            previous = series[1] if len(series) > 1 else None
            out["indicators"][key] = {
                "label": label,
                "unit": unit,
                "latest": latest,
                "previous": previous,
                "delta": (
                    round(latest["value"] - previous["value"], 2)
                    if latest and previous
                    else None
                ),
                "series": list(reversed(series)),
            }
        except Exception as exc:  # one missing indicator must not break the page
            out["indicators"][key] = {
                "label": label,
                "unit": unit,
                "error": str(exc),
                "latest": None,
                "series": [],
            }
    out["as_of"] = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    out["note"] = "宏观数据为最新已公布值，存在发布滞后；同比单位见 unit。"
    return out


# ---------------------------------------------------------------------------
# industry
# ---------------------------------------------------------------------------

def _boards() -> List[Dict[str, Any]]:
    """All Eastmoney industry boards (496). Cached for one hour."""
    global _BOARD_CACHE
    stamp, cached = _BOARD_CACHE
    if cached and _dt.datetime.now().timestamp() - stamp < 3600:
        return cached
    rows: List[Dict[str, Any]] = []
    attempts = 3 if market_calendar.status()["is_trading_day"] else 1
    for page in range(1, 7):
        payload = _em_json(
            CLIST_URL,
            {
                "pn": page,
                "pz": 100,
                "po": 1,
                "np": 1,
                "fltt": 2,
                "invt": 2,
                "fid": "f20",
                "fs": "m:90+t:2",
                "fields": "f12,f14",
            },
            ttl=3600,
            key=f"boards:{page}",
            attempts=attempts,
        )
        data = payload.get("data") or {}
        batch = eastmoney._list_of(data.get("diff"))
        rows.extend(
            {"code": row.get("f12"), "name": row.get("f14")} for row in batch
        )
        if len(batch) < 100:
            break
    _BOARD_CACHE = (_dt.datetime.now().timestamp(), rows)
    return rows


def _board_members(board_code: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for page in range(1, 5):
        payload = _em_json(
            CLIST_URL,
            {
                "pn": page,
                "pz": 100,
                "po": 1,
                "np": 1,
                "fltt": 2,
                "invt": 2,
                "fid": "f20",
                "fs": f"b:{board_code}",
                "fields": MEMBER_FIELDS,
            },
            ttl=300,
            key=f"members:{board_code}:{page}",
        )
        data = payload.get("data") or {}
        batch = eastmoney._list_of(data.get("diff"))
        rows.extend(
            {
                "code": row.get("f12"),
                "name": row.get("f14"),
                "price": _num(row.get("f2")),
                "change_percent": _num(row.get("f3")),
                "pe": _num(row.get("f9")),
                "total_cap_100m_cny": _yi(row.get("f20")),
                "pb": _num(row.get("f23")),
            }
            for row in batch
        )
        if len(batch) < 100:
            break
    return rows


_THS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Referer": "https://data.10jqka.com.cn/funds/hyzjl/",
}


def _parse_ths_rows(html: str) -> List[Dict[str, Any]]:
    """Parse the 同花顺 industry fund-flow table.

    Columns: 序号 | 行业 | 指数 | 涨跌幅 | 净流入 | 净流出 | 净额 | 家数.
    """
    rows: List[Dict[str, Any]] = []
    for block in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", block, re.S)
        texts = [
            re.sub(r"<[^>]+>", "", c).replace("&nbsp;", " ").strip()
            for c in cells
        ]
        if len(texts) < 8 or not re.match(r"^\d+$", texts[0] or ""):
            continue
        try:
            net = float(texts[6].replace(",", ""))
            change = float(texts[3].replace("%", "").replace(",", ""))
        except ValueError:
            continue
        rows.append(
            {
                "name": texts[1],
                "change_percent": change,
                "main_net_100m_cny": net,
                "main_net_ratio_percent": None,
                "super_large_net_100m_cny": None,
                "large_net_100m_cny": None,
                "medium_net_100m_cny": None,
                "small_net_100m_cny": None,
            }
        )
    return rows


def _ths_industry_rows() -> List[Dict[str, Any]]:
    """Fallback: 同花顺 industry fund-flow table (90 industries, 2 pages)."""
    global _THS_CACHE
    stamp, cached = _THS_CACHE
    if cached and _dt.datetime.now().timestamp() - stamp < 120:
        return cached
    rows: List[Dict[str, Any]] = []
    for page in (1, 2):
        url = (
            "https://data.10jqka.com.cn/funds/hyzjl/"
            if page == 1
            else f"https://data.10jqka.com.cn/funds/hyzjl/page/{page}/"
        )
        resp = requests.get(url, headers=_THS_HEADERS, timeout=12)
        if resp.status_code != 200 or not resp.content:
            raise AnalysisError(f"同花顺行业资金流请求失败: HTTP {resp.status_code}")
        rows.extend(_parse_ths_rows(resp.content.decode("gbk", errors="ignore")))
    if not rows:
        raise AnalysisError("同花顺行业资金流页面解析失败")
    _THS_CACHE = (_dt.datetime.now().timestamp(), rows)
    return rows


def get_industry_flow(top: int = 12) -> Dict[str, Any]:
    """Board-level main-force net inflow, ranked both directions.

    Primary source is Eastmoney (includes super-large / large breakdown).
    When Eastmoney rate-limits, fall back to the 同花顺 industry table and
    label the source so the numbers are never silently mixed.
    """
    top = max(1, min(int(top), 30))

    def rank(po: int) -> List[Dict[str, Any]]:
        attempts = 3 if market_calendar.status()["is_trading_day"] else 1
        payload = _em_json(
            CLIST_URL,
            {
                "pn": 1,
                "pz": top,
                "po": po,
                "np": 1,
                "fltt": 2,
                "invt": 2,
                "fid": "f62",
                "fs": "m:90+t:2",
                "fields": "f12,f14,f2,f3,f62,f184,f66,f72,f78,f84",
            },
            ttl=60,
            key=f"indflow:{top}:{po}",
            attempts=attempts,
        )
        return [
            {
                "code": row.get("f12"),
                "name": row.get("f14"),
                "change_percent": _num(row.get("f3")),
                "main_net_100m_cny": _yi(row.get("f62")),
                "main_net_ratio_percent": _num(row.get("f184")),
                "super_large_net_100m_cny": _yi(row.get("f66")),
                "large_net_100m_cny": _yi(row.get("f72")),
                "medium_net_100m_cny": _yi(row.get("f78")),
                "small_net_100m_cny": _yi(row.get("f84")),
            }
            for row in eastmoney._list_of((payload.get("data") or {}).get("diff"))
        ]

    try:
        inflow, outflow = rank(1), rank(0)
        source = "eastmoney"
        note = "主力净流入 = 超大单 + 大单；单位亿元，按板块汇总，正为净流入。"
    except Exception as exc:
        rows = _ths_industry_rows()
        inflow = sorted(
            [r for r in rows if r["main_net_100m_cny"] > 0],
            key=lambda r: r["main_net_100m_cny"],
            reverse=True,
        )[:top]
        outflow = sorted(
            [r for r in rows if r["main_net_100m_cny"] < 0],
            key=lambda r: r["main_net_100m_cny"],
        )[:top]
        source = "10jqka"
        state = market_calendar.status()
        prefix = f"当前{state['label']}；" if not state["is_open"] else ""
        note = (
            f"{prefix}东方财富板块资金流暂不可用，已回退到同花顺行业资金流"
            f"（口径不同，仅净额，无超大单拆分）。原错误：{str(exc)[:120]}"
        )

    return {
        "source": source,
        "has_breakdown": source == "eastmoney",
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "inflow": inflow,
        "outflow": outflow,
        "note": note,
    }


# ---------------------------------------------------------------------------
# stock profile / financials / flow
# ---------------------------------------------------------------------------

def get_stock_profile(code: str) -> Dict[str, Any]:
    payload = _em_json(
        STOCK_URL,
        {"secid": secid(code), "fields": STOCK_FIELDS},
        ttl=15,
        key=f"profile:{secid(code)}",
    )
    data = payload.get("data") or {}
    if not data.get("f58"):
        raise AnalysisError(f"未获取到 {code} 的行情资料（代码可能不存在或已停牌）")

    industry_name = data.get("f127") or None
    industry = None
    if industry_name:
        try:
            boards = _boards()
        except Exception:
            boards = []
        match = next((b for b in boards if b["name"] == industry_name), None)
        if match is None:
            stripped = industry_name.rstrip("ⅠⅡⅢ")
            match = next((b for b in boards if b["name"].rstrip("ⅠⅡⅢ") == stripped), None)
        industry = {
            "code": match["code"] if match else None,
            "name": match["name"] if match else industry_name,
            "is_industry": True,
        }

    concepts = [
        name.strip()
        for name in str(data.get("f129") or "").split(",")
        if name.strip() and not any(w in name for w in _STYLE_WORDS)
    ]
    boards = ([industry] if industry else []) + [
        {"code": None, "name": name, "is_industry": False} for name in concepts
    ]

    return {
        "code": data.get("f57"),
        "name": data.get("f58"),
        "price": _round(_num(data.get("f43")) / 100 if _num(data.get("f43")) else None),
        "prev_close": _round(_num(data.get("f60")) / 100 if _num(data.get("f60")) else None),
        "change_percent": _round(_num(data.get("f170")) / 100 if _num(data.get("f170")) is not None else None),
        "volume_lots": _num(data.get("f47")),
        "amount_100m_cny": _yi(data.get("f48")),
        "volume_ratio": _num(data.get("f50")),
        "total_cap_100m_cny": _yi(data.get("f116")),
        "float_cap_100m_cny": _yi(data.get("f117")),
        "pe_dynamic": _round(_num(data.get("f162")) / 100 if _num(data.get("f162")) is not None else None),
        "pb": _round(_num(data.get("f167")) / 100 if _num(data.get("f167")) is not None else None),
        "roe_percent": _num(data.get("f173")),
        "region": data.get("f128"),
        "industry": industry,
        "concepts": concepts[:10],
        "boards": boards,
        "source": "eastmoney",
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def get_financials(code: str, periods: int = 8) -> Dict[str, Any]:
    periods = max(1, min(int(periods), 12))
    rows = _datacenter(
        "RPT_F10_FINANCE_MAINFINADATA",
        ttl=3600,
        pageSize=periods,
        sortColumns="REPORT_DATE",
        sortTypes=-1,
        filter=f'(SECUCODE="{secucode(code)}")',
    )
    items = []
    for row in rows:
        items.append(
            {
                "period": row.get("REPORT_DATE_NAME"),
                "report_date": str(row.get("REPORT_DATE") or "")[:10],
                "notice_date": str(row.get("NOTICE_DATE") or "")[:10],
                "revenue_100m_cny": _yi(row.get("TOTALOPERATEREVE")),
                "revenue_yoy_percent": _num(row.get("TOTALOPERATEREVETZ")),
                "net_profit_100m_cny": _yi(row.get("PARENTNETPROFIT")),
                "net_profit_yoy_percent": _num(row.get("PARENTNETPROFITTZ")),
                "roe_percent": _num(row.get("ROEJQ")),
                "gross_margin_percent": _num(row.get("XSMLL")),
                "net_margin_percent": _num(row.get("XSJLL")),
                "debt_ratio_percent": _num(row.get("ZCFZL")),
                "eps": _num(row.get("EPSJB")),
                "bps": _num(row.get("BPS")),
                "ocf_per_share": _num(row.get("MGJYXJJE")),
            }
        )
    return {
        "code": api.normalize_code(code)[2:],
        "source": "eastmoney-datacenter",
        "count": len(items),
        "items": items,
        "note": "A 股定期报告为年初至今累计口径；同比为报告期同比。",
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def get_fund_flow(code: str, days: int = 20) -> Dict[str, Any]:
    days = max(1, min(int(days), 120))
    payload = _em_json(
        FFLOW_URL,
        {
            "lmt": 0,
            "klt": 101,
            "secid": secid(code),
            "fields1": "f1,f2,f3,f7",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63",
        },
        ttl=60,
        key=f"fflow:{secid(code)}",
    )
    data = payload.get("data") or {}
    rows = data.get("klines") or []
    items = []
    for line in rows[-days:]:
        parts = str(line).split(",")
        if len(parts) < 13:
            continue
        items.append(
            {
                "date": parts[0],
                "main_net_100m_cny": _yi(parts[1]),
                "small_net_100m_cny": _yi(parts[2]),
                "medium_net_100m_cny": _yi(parts[3]),
                "large_net_100m_cny": _yi(parts[4]),
                "super_large_net_100m_cny": _yi(parts[5]),
                "main_net_ratio_percent": _num(parts[6]),
                "close": _num(parts[11]),
                "change_percent": _num(parts[12]),
            }
        )

    def window(n: int) -> Dict[str, Any]:
        chunk = items[-n:]
        return {
            "days": len(chunk),
            "main_net_100m_cny": round(sum(x["main_net_100m_cny"] or 0 for x in chunk), 2),
            "main_net_ratio_avg_percent": _round(
                _mean([x["main_net_ratio_percent"] for x in chunk if x["main_net_ratio_percent"] is not None])
            ),
        }

    return {
        "code": data.get("code"),
        "name": data.get("name"),
        "source": "eastmoney",
        "items": items,
        "sum": {"d5": window(5), "d10": window(10), "d20": window(20)},
        "note": "主力 = 超大单 + 大单；净额为负表示净流出。单位亿元。",
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def get_industry_rank(code: str, profile: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    profile = profile or get_stock_profile(code)
    industry = profile.get("industry")
    if not industry:
        return {"industry": None, "rank": None, "note": "未找到行业板块归属。"}
    if not industry.get("code"):
        return {
            "industry": industry,
            "rank": None,
            "note": "行业板块代码暂不可用（东财限流），市值排名与估值分位暂缺。",
        }

    members = _board_members(industry["code"])
    target = api.normalize_code(code)[2:]
    ordered = sorted(members, key=lambda x: x["total_cap_100m_cny"] or 0, reverse=True)
    position = next((i for i, m in enumerate(ordered, 1) if m["code"] == target), None)
    pes = [m["pe"] for m in ordered if m["pe"] and m["pe"] > 0]
    own_pe = profile.get("pe_dynamic")
    percentile = None
    if own_pe and own_pe > 0 and pes:
        percentile = round(sum(1 for pe in pes if pe < own_pe) / len(pes) * 100, 1)

    board = _board_index(industry["code"])
    return {
        "industry": industry,
        "member_count": len(ordered),
        "rank_by_market_cap": position,
        "share_of_industry_market_cap_percent": (
            round(
                next((m["total_cap_100m_cny"] or 0 for m in ordered if m["code"] == target), 0)
                / sum(m["total_cap_100m_cny"] or 0 for m in ordered)
                * 100,
                2,
            )
            if ordered and sum(m["total_cap_100m_cny"] or 0 for m in ordered)
            else None
        ),
        "industry_change_percent": board.get("change_percent"),
        "industry_pe_median": _round(statistics.median(pes)) if pes else None,
        "pe_percentile_in_industry": percentile,
        "top_peers": ordered[:5],
        "note": "排名按板块内总市值降序；估值分位越低表示相对行业越便宜。",
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


# ---------------------------------------------------------------------------
# technicals and scoring
# ---------------------------------------------------------------------------

def _technicals(code: str, count: int = 120) -> Dict[str, Any]:
    bars = api.get_kline(code, period="day", count=count)["bars"]
    closes = [b["close"] for b in bars if b["close"] is not None]
    volumes = [b["volume_lots"] for b in bars if b["volume_lots"] is not None]
    if not closes:
        raise AnalysisError(f"{code} 无 K 线数据")

    def ma(n: int) -> Optional[float]:
        return round(sum(closes[-n:]) / n, 2) if len(closes) >= n else None

    def pct(n: int) -> Optional[float]:
        return round((closes[-1] / closes[-1 - n] - 1) * 100, 2) if len(closes) > n else None

    highs = [b["high"] for b in bars if b["high"] is not None]
    high60 = max(highs[-60:]) if highs else None
    up_days = 0
    for i in range(len(closes) - 1, 0, -1):
        if closes[i] > closes[i - 1]:
            up_days += 1
        else:
            break

    return {
        "last_close": closes[-1],
        "ma5": ma(5),
        "ma10": ma(10),
        "ma20": ma(20),
        "ma60": ma(60),
        "pct_5d": pct(5),
        "pct_20d": pct(20),
        "pct_60d": pct(60),
        "high_60d": high60,
        "distance_to_high_60d_percent": (
            round((closes[-1] / high60 - 1) * 100, 2) if high60 else None
        ),
        "volume_ratio_5d": (
            round(volumes[-1] / (sum(volumes[-6:-1]) / 5), 2)
            if len(volumes) >= 6 and sum(volumes[-6:-1])
            else None
        ),
        "consecutive_up_days": up_days,
        "bars": bars,
    }


def _score_trend(t: Dict[str, Any]) -> Tuple[float, List[str]]:
    score = 50.0
    ev: List[str] = []
    price = t["last_close"]
    if t.get("ma20"):
        if price >= t["ma20"]:
            score += 12
            ev.append(f"收盘 {price} 站上 MA20 {t['ma20']}")
        else:
            score -= 12
            ev.append(f"收盘 {price} 低于 MA20 {t['ma20']}")
    if t.get("ma60"):
        if price >= t["ma60"]:
            score += 10
            ev.append(f"站上 MA60 {t['ma60']}，中期趋势未破")
        else:
            score -= 10
            ev.append(f"低于 MA60 {t['ma60']}，中期趋势偏弱")
    if t.get("pct_20d") is not None:
        score += _clamp(t["pct_20d"] * 0.8, -18, 18)
        ev.append(f"近 20 日 {t['pct_20d']:+.2f}%")
    if t.get("pct_60d") is not None:
        score += _clamp(t["pct_60d"] * 0.2, -8, 8)
        ev.append(f"近 60 日 {t['pct_60d']:+.2f}%")
    if t.get("distance_to_high_60d_percent") is not None:
        dist = t["distance_to_high_60d_percent"]
        if dist > -3:
            score += 5
            ev.append(f"距 60 日高点 {dist:+.2f}%，处于高位区")
        elif dist < -25:
            score -= 5
            ev.append(f"距 60 日高点 {dist:+.2f}%，回撤较深")
    return _clamp(score), ev


def _score_fund(flow: Dict[str, Any]) -> Tuple[float, List[str]]:
    score = 50.0
    ev: List[str] = []
    d5, d20 = flow["sum"]["d5"], flow["sum"]["d20"]
    ratio5, ratio20 = d5.get("main_net_ratio_avg_percent"), d20.get("main_net_ratio_avg_percent")
    if ratio5 is not None:
        score += _clamp(ratio5 * 4, -30, 30)
        ev.append(f"近 5 日主力平均净占比 {ratio5:+.2f}%")
    if ratio20 is not None:
        score += _clamp(ratio20 * 2, -15, 15)
        ev.append(f"近 20 日主力平均净占比 {ratio20:+.2f}%")
    ev.append(f"近 5 日主力净额 {d5['main_net_100m_cny']:+.2f} 亿")
    ev.append(f"近 20 日主力净额 {d20['main_net_100m_cny']:+.2f} 亿")
    if d5["main_net_100m_cny"] > 0 and d20["main_net_100m_cny"] > 0:
        score += 5
    elif d5["main_net_100m_cny"] < 0 and d20["main_net_100m_cny"] < 0:
        score -= 5
    return _clamp(score), ev


def _score_profit(fin: Dict[str, Any]) -> Tuple[float, List[str]]:
    score = 40.0
    ev: List[str] = []
    latest = (fin.get("items") or [None])[0]
    if not latest:
        return 40.0, ["无最新财报数据"]
    roe = latest.get("roe_percent")
    if roe is not None:
        if roe >= 20:
            score += 25
        elif roe >= 15:
            score += 18
        elif roe >= 10:
            score += 10
        elif roe >= 5:
            score += 0
        elif roe >= 0:
            score -= 10
        else:
            score -= 25
        ev.append(f"{latest['period']} ROE {roe:.2f}%")
    gm = latest.get("gross_margin_percent")
    if gm is not None:
        score += 15 if gm >= 40 else 8 if gm >= 25 else 3 if gm >= 15 else 0
        ev.append(f"毛利率 {gm:.2f}%")
    nm = latest.get("net_margin_percent")
    if nm is not None:
        score += 10 if nm >= 20 else 5 if nm >= 10 else -10 if nm < 0 else 0
        ev.append(f"净利率 {nm:.2f}%")
    debt = latest.get("debt_ratio_percent")
    if debt is not None:
        score += 10 if debt <= 40 else 5 if debt <= 60 else -10 if debt > 70 else 0
        ev.append(f"资产负债率 {debt:.2f}%")
    return _clamp(score), ev


def _score_growth(fin: Dict[str, Any]) -> Tuple[float, List[str]]:
    score = 50.0
    ev: List[str] = []
    latest = (fin.get("items") or [None])[0]
    if not latest:
        return 50.0, ["无最新财报数据"]
    rev = latest.get("revenue_yoy_percent")
    profit = latest.get("net_profit_yoy_percent")
    if rev is not None:
        score += 20 if rev >= 30 else 12 if rev >= 15 else 4 if rev > 0 else -12 if rev < -10 else 0
        ev.append(f"营收同比 {rev:+.2f}%")
    if profit is not None:
        score += 20 if profit >= 30 else 12 if profit >= 15 else 4 if profit > 0 else -12 if profit < -10 else 0
        if profit < -30:
            score -= 10
        ev.append(f"净利同比 {profit:+.2f}%")
    return _clamp(score), ev


def _score_valuation(
    profile: Dict[str, Any], industry: Dict[str, Any]
) -> Tuple[float, List[str]]:
    score = 50.0
    ev: List[str] = []
    pe = profile.get("pe_dynamic")
    pb = profile.get("pb")
    pct = industry.get("pe_percentile_in_industry")
    if pe is None or pe <= 0:
        score = 30.0
        ev.append("PE 为负或缺失（可能亏损），估值参考失效")
    else:
        if pct is not None:
            # When a percentile exists it *is* the score (linear, 10-90);
            # this intentionally replaces the 50 baseline. PB and the industry
            # median are context, not additional addends.
            score = _clamp(100 - pct, 10, 90)
            ev.append(f"PE {pe:.2f}，处于行业 {pct:.0f}% 分位（越低越便宜）")
        else:
            score += 5 if pe < 15 else -5 if pe > 60 else 0
            ev.append(f"PE {pe:.2f}，行业分位缺失")
    if pb is not None:
        ev.append(f"PB {pb:.2f}")
    median = industry.get("industry_pe_median")
    if median is not None:
        ev.append(f"行业 PE 中位数 {median:.2f}")
    return _clamp(score), ev


def _risk_flags(
    t: Dict[str, Any], flow: Dict[str, Any], fin: Dict[str, Any],
    profile: Dict[str, Any], industry: Dict[str, Any],
) -> List[str]:
    flags: List[str] = []
    dist = t.get("distance_to_high_60d_percent")
    pct60 = t.get("pct_60d")
    if dist is not None and dist > -2 and pct60 is not None and pct60 > 50:
        flags.append("位置偏高：贴近 60 日高点且 60 日涨幅已大")
    d5, d20 = flow["sum"]["d5"], flow["sum"]["d20"]
    if d5["main_net_100m_cny"] < 0 and d20["main_net_100m_cny"] < 0:
        flags.append("资金持续流出：5 日与 20 日主力均为净流出")
    pct = industry.get("pe_percentile_in_industry")
    if pct is not None and pct >= 80:
        flags.append("估值偏高：PE 处于行业 80% 分位以上")
    latest = (fin.get("items") or [None])[0]
    if latest:
        debt = latest.get("debt_ratio_percent")
        if debt is not None and debt > 70:
            flags.append(f"负债率偏高：{debt:.1f}%")
        profit_yoy = latest.get("net_profit_yoy_percent")
        if profit_yoy is not None and profit_yoy < -30:
            flags.append(f"利润同比下滑：{profit_yoy:+.1f}%")
    if t.get("ma60") and t["last_close"] < t["ma60"]:
        flags.append("中期趋势偏弱：收盘低于 MA60")
    if (profile.get("volume_ratio") or 0) > 3:
        flags.append("成交过热：量比超过 3")
    return flags


def get_stock_analysis(code: str, days: int = 20) -> Dict[str, Any]:
    """One stock, every angle: quote, technicals, flows, financials, industry."""
    profile = get_stock_profile(code)
    technicals = _technicals(code)
    try:
        financials = get_financials(code, periods=8)
    except Exception as exc:
        financials = {"items": [], "error": str(exc)}
    try:
        flow = get_fund_flow(code, days=days)
    except Exception as exc:
        flow = {
            "items": [],
            "sum": {
                "d5": {"days": 0, "main_net_100m_cny": 0, "main_net_ratio_avg_percent": None},
                "d10": {"days": 0, "main_net_100m_cny": 0, "main_net_ratio_avg_percent": None},
                "d20": {"days": 0, "main_net_100m_cny": 0, "main_net_ratio_avg_percent": None},
            },
            "error": str(exc),
        }
    try:
        industry = get_industry_rank(code, profile=profile)
    except Exception as exc:
        industry = {"industry": profile.get("industry"), "error": str(exc)}

    trend_score, trend_ev = _score_trend(technicals)
    fund_score, fund_ev = _score_fund(flow)
    profit_score, profit_ev = _score_profit(financials)
    growth_score, growth_ev = _score_growth(financials)
    valuation_score, valuation_ev = _score_valuation(profile, industry)
    weights = {"trend": 0.30, "fund": 0.25, "profit": 0.20, "growth": 0.15, "valuation": 0.10}
    total = round(
        trend_score * weights["trend"]
        + fund_score * weights["fund"]
        + profit_score * weights["profit"]
        + growth_score * weights["growth"]
        + valuation_score * weights["valuation"],
        1,
    )
    if total >= 75:
        label = "偏强"
    elif total >= 60:
        label = "中性偏强"
    elif total >= 45:
        label = "中性"
    elif total >= 30:
        label = "中性偏弱"
    else:
        label = "偏弱"

    return {
        "profile": profile,
        "technicals": {k: v for k, v in technicals.items() if k != "bars"},
        "bars": technicals["bars"][-20:],
        "financials": financials,
        "fund_flow": flow,
        "industry": industry,
        "score": {
            "total": total,
            "label": label,
            "dimensions": {
                "trend": {"score": round(trend_score, 1), "weight": weights["trend"], "evidence": trend_ev},
                "fund": {"score": round(fund_score, 1), "weight": weights["fund"], "evidence": fund_ev},
                "profit": {"score": round(profit_score, 1), "weight": weights["profit"], "evidence": profit_ev},
                "growth": {"score": round(growth_score, 1), "weight": weights["growth"], "evidence": growth_ev},
                "valuation": {"score": round(valuation_score, 1), "weight": weights["valuation"], "evidence": valuation_ev},
            },
            "note": (
                "观察分只汇总已披露数据的强弱，不含预测，不构成买卖建议；"
                "财务指标为报告期累计口径。"
            ),
        },
        "risk_flags": _risk_flags(technicals, flow, financials, profile, industry),
        "market": market_calendar.status(),
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "disclaimer": "数据来自公开接口，可能延迟或有误；仅供研究，不构成投资建议。",
    }


# ---------------------------------------------------------------------------
# market overview
# ---------------------------------------------------------------------------

def _index_detail(index: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(index)
    try:
        bars = api.get_kline(index.get("symbol") or index["code"], count=60)["bars"]
        closes = [b["close"] for b in bars if b["close"] is not None]
        out["pct_20d"] = round((closes[-1] / closes[-21] - 1) * 100, 2) if len(closes) > 20 else None
        out["pct_60d"] = round((closes[-1] / closes[0] - 1) * 100, 2) if len(closes) > 1 else None
        out["ma20"] = round(sum(closes[-20:]) / 20, 2) if len(closes) >= 20 else None
        out["above_ma20"] = bool(out.get("ma20") and closes[-1] >= out["ma20"])
    except Exception as exc:
        out["error"] = str(exc)
    return out


def get_market_overview() -> Dict[str, Any]:
    """Macro + indices + industry flow + sentiment in one payload."""
    parts: Dict[str, Any] = {}
    errors: Dict[str, str] = {}

    try:
        parts["indices"] = [_index_detail(x) for x in api.get_index_quotes()]
    except Exception as exc:
        errors["indices"] = str(exc)

    try:
        parts["industry_flow"] = get_industry_flow(top=10)
    except Exception as exc:
        errors["industry_flow"] = str(exc)

    try:
        parts["macro"] = get_macro_snapshot(periods=6)
    except Exception as exc:
        errors["macro"] = str(exc)

    try:
        parts["sentiment"] = eastmoney.get_market_sentiment()
    except Exception as exc:
        errors["sentiment"] = str(exc)

    parts["market"] = market_calendar.status()

    try:
        parts["leaders"] = eastmoney.get_dragon_leaders(top=5, min_boards=2)
    except Exception as exc:
        errors["leaders"] = str(exc)

    headline: List[str] = []
    idx = (parts.get("indices") or [None])[0]
    if idx and idx.get("change_percent") is not None:
        headline.append(f"{idx.get('name')} {idx['change_percent']:+.2f}%")
    sent = parts.get("sentiment")
    if sent:
        headline.append(
            f"情绪 {sent['heat_label']}（{sent['heat_score']}）｜涨停 {sent['limit_up_count']}｜最高 {sent['max_boards']} 板"
        )
    flow = parts.get("industry_flow") or {}
    if flow.get("inflow"):
        top = flow["inflow"][0]
        if top.get("main_net_100m_cny") is not None:
            headline.append(f"主力流入首位 {top['name']} {top['main_net_100m_cny']:+.1f} 亿")

    return {
        "as_of": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        **parts,
        "headline": "｜".join(headline),
        "errors": errors,
        "disclaimer": "数据来自公开接口；仅供研究，不构成投资建议。",
    }
