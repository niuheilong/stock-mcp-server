"""Late-session candidate ranking and snapshot archiving.

This module is a **research tool**, not a predictor.  It ranks a liquid universe
using only information observable late in the session and records 14:30
snapshots so the ranking can be backtested later.  It never claims a future
return and never gives buy/sell advice.

A-share reality check
---------------------
* T+1: shares bought today cannot be sold today.  "Morning buy, same-day sell"
  is only possible as 做T against an existing position.
* The earliest realistic exit for a 14:30 entry is the next trading day.
* Index base rates over the last ~320 sessions show overnight win rates around
  42-49% and next-day close win rates around 49-54%, with mean returns close to
  zero.  Any selection model must beat these base rates *after* costs.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from qinglong import api, eastmoney, market_calendar

SNAPSHOT_DIR = Path(
    os.environ.get("QINGLONG_SNAPSHOT_DIR", str(Path.home() / ".qinglong" / "snapshots"))
)

DISCLAIMER = (
    "尾盘观察名单：按可解释的公开数据打分，不是收益预测，不构成买卖建议。"
    "A 股 T+1，当日买入最早次日卖出；回测和纸面交易通过前不要投入真金白银。"
)


def limit_pct(code: str, name: str = "") -> float:
    """Price-limit percentage for the board (ST stocks are 5%)."""
    if "ST" in (name or "").upper():
        return 5.0
    raw = str(code)
    if raw.startswith(("300", "301", "688", "689")):
        return 20.0
    if raw.startswith(("4", "8", "920")):
        return 30.0
    return 10.0


def _num(value: Any) -> Optional[float]:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def score_candidate(
    row: Dict[str, Any],
    sector_limit_ups: int = 0,
    prev_change_percent: Optional[float] = None,
) -> Dict[str, Any]:
    """Score one stock for late-session *attention*, with visible evidence."""
    change = _num(row.get("change_percent")) or 0.0
    amount = _num(row.get("amount_100m_cny")) or 0.0
    turnover = _num(row.get("turnover_percent")) or 0.0
    cap = _num(row.get("total_cap_100m_cny")) or 0.0
    name = str(row.get("name") or "")
    code = str(row.get("code") or "")
    limit = limit_pct(code, name)

    score = 50.0
    reasons: List[str] = []
    risks: List[str] = []

    if 1.5 <= change <= 6.5:
        score += 12
        reasons.append(f"涨幅 {change:+.2f}%，处于可接力区间")
    elif 6.5 < change < limit - 0.3:
        score += 4
        reasons.append(f"涨幅 {change:+.2f}%，偏强但未封板")
    elif -2 <= change < 1.5:
        pass
    elif -4 <= change < -2:
        score -= 6
        risks.append(f"涨幅 {change:+.2f}%，偏弱")
    else:
        score -= 12
        risks.append(f"涨幅 {change:+.2f}%，波动过大")

    if 5 <= amount <= 50:
        score += 10
        reasons.append(f"成交额 {amount:.1f} 亿，流动性合适")
    elif 2 <= amount < 5:
        score += 4
        reasons.append(f"成交额 {amount:.1f} 亿，偏小但可交易")
    elif amount > 80:
        score -= 4
        risks.append(f"成交额 {amount:.1f} 亿，体量偏大、弹性受限")
    elif amount < 2:
        score -= 12
        risks.append(f"成交额 {amount:.1f} 亿，流动性不足")

    if 3 <= turnover <= 15:
        score += 8
        reasons.append(f"换手 {turnover:.1f}%，活跃不过热")
    elif 1 <= turnover < 3:
        score += 3
        reasons.append(f"换手 {turnover:.1f}%，偏清淡")
    elif turnover > 25:
        score -= 8
        risks.append(f"换手 {turnover:.1f}%，过热")
    elif turnover < 1:
        score -= 8
        risks.append(f"换手 {turnover:.1f}%，过低")

    if 30 <= cap <= 300:
        score += 8
        reasons.append(f"市值 {cap:.0f} 亿，弹性区间")
    elif 300 < cap <= 800:
        score += 3
    elif cap < 20:
        score -= 8
        risks.append(f"市值 {cap:.0f} 亿，过小")
    elif cap > 1500:
        score -= 6
        risks.append(f"市值 {cap:.0f} 亿，过大")

    if sector_limit_ups >= 4:
        score += 12
        reasons.append(f"所属板块 {sector_limit_ups} 家涨停")
    elif sector_limit_ups == 3:
        score += 8
        reasons.append(f"所属板块 {sector_limit_ups} 家涨停")
    elif sector_limit_ups == 2:
        score += 4
        reasons.append(f"所属板块 {sector_limit_ups} 家涨停")
    elif sector_limit_ups == 0:
        score -= 6
        risks.append("所属板块无涨停，缺乏板块效应")

    if prev_change_percent is not None:
        delta = change - prev_change_percent
        if 0.5 <= delta <= 3:
            score += 10
            reasons.append(f"尾盘较上次快照走强 {delta:+.2f} 个点")
        elif 3 < delta <= 6:
            score += 3
            risks.append(f"尾盘急拉 {delta:+.2f} 个点，注意透支")
        elif delta > 6:
            score -= 8
            risks.append(f"尾盘急拉 {delta:+.2f} 个点，次日兑现压力大")
        elif delta <= -1.5:
            score -= 10
            risks.append(f"尾盘走弱 {delta:+.2f} 个点")

    score = round(_clamp(score), 1)
    if score >= 78:
        attention = "高关注"
    elif score >= 68:
        attention = "中关注"
    elif score >= 58:
        attention = "低关注"
    else:
        attention = "回避"

    return {
        "score": score,
        "attention": attention,
        "reasons": reasons[:6],
        "risk_flags": risks,
    }


def _exclusion(row: Dict[str, Any]) -> Optional[str]:
    name = str(row.get("name") or "")
    code = str(row.get("code") or "")
    change = _num(row.get("change_percent")) or 0.0
    amount = _num(row.get("amount_100m_cny")) or 0.0
    price = _num(row.get("price")) or 0.0
    if "ST" in name.upper() or "退" in name:
        return "ST/退市风险"
    if name.startswith(("N", "C")):
        return "新股/次新，涨跌幅规则不同"
    if price and price < 2:
        return "股价低于 2 元"
    if amount < 2:
        return "成交额低于 2 亿"
    limit = limit_pct(code, name)
    if change >= limit - 0.3:
        return "涨停/接近涨停，买不到或次日风险高"
    if change <= -limit + 0.3:
        return "跌停/接近跌停"
    return None


def _snapshot_day_dir(day: Optional[str] = None) -> Path:
    day = day or market_calendar.status()["date"]
    return SNAPSHOT_DIR / day


def take_snapshot() -> Dict[str, Any]:
    """Archive the current top-200-by-amount universe plus sentiment."""
    state = market_calendar.status()
    top = eastmoney.get_market_top(limit=200, sort="amount")
    try:
        sentiment = eastmoney.get_market_sentiment()
    except Exception as exc:
        sentiment = {"error": str(exc)}
    payload = {
        "time": state["now"],
        "market": state,
        "sentiment": sentiment,
        "rows": top["items"],
    }
    out_dir = _snapshot_day_dir(state["date"])
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%H%M%S")
    path = out_dir / f"{stamp}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return {"path": str(path), "rows": len(top["items"]), "market": state}


def _previous_snapshot() -> Dict[str, Dict[str, Any]]:
    """Latest snapshot from today, keyed by code (used for late-session delta)."""
    folder = _snapshot_day_dir()
    if not folder.exists():
        return {}
    files = sorted(folder.glob("*.json"))
    if not files:
        return {}
    try:
        payload = json.loads(files[-1].read_text(encoding="utf-8"))
    except Exception:
        return {}
    return {str(row.get("code")): row for row in payload.get("rows", [])}


def get_late_session_candidates(top: int = 10, limit: int = 200) -> Dict[str, Any]:
    """Rank today's liquid universe for late-session attention (not a forecast)."""
    state = market_calendar.status()
    if not state["is_open"]:
        raise eastmoney.MarketClosedError(
            f"当前{state['label']}，没有可用的盘中尾盘数据；最近交易日 {state['last_trading_day']}。"
        )
    top = max(1, min(int(top), 30))
    data = eastmoney.get_market_top(limit=max(50, min(int(limit), 200)), sort="amount")
    try:
        sectors = eastmoney.get_sector_strength(top=20)["sectors"]
        sector_counts = {s["industry"]: int(s["limit_up_count"]) for s in sectors}
    except Exception:
        sector_counts = {}
    previous = _previous_snapshot()

    candidates: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    for row in data["items"]:
        reason = _exclusion(row)
        if reason:
            excluded.append({"code": row.get("code"), "name": row.get("name"), "reason": reason})
            continue
        prev_chg = _num((previous.get(str(row.get("code"))) or {}).get("change_percent"))
        scored = score_candidate(
            row,
            sector_limit_ups=sector_counts.get(row.get("industry") or "", 0),
            prev_change_percent=prev_chg,
        )
        candidates.append({**row, **scored})

    candidates.sort(key=lambda x: x["score"], reverse=True)
    return {
        "as_of": state["now"],
        "market": state,
        "universe": data.get("count"),
        "eligible": len(candidates),
        "excluded_count": len(excluded),
        "candidates": candidates[:top],
        "excluded_sample": excluded[:10],
        "method": "尾盘强度分：涨幅区间 + 成交额 + 换手 + 市值 + 板块涨停数 + 尾盘变化",
        "disclaimer": DISCLAIMER,
        "note": (
            "该分数未经历史回测验证；先记录快照、跑回测，再谈使用。"
            + (
                "当前排行来自新浪回退源，行业字段缺失，板块加成为 0。"
                if data.get("source") not in (None, "eastmoney")
                else ""
            )
        ),
    }


def base_rates(symbols: List[str], bars: int = 320) -> List[Dict[str, Any]]:
    """Overnight and next-day-close base rates for indices/stocks (descriptive)."""
    out = []
    for symbol in symbols:
        try:
            rows = api.get_kline(symbol, count=bars)["bars"]
        except Exception as exc:
            out.append({"symbol": symbol, "error": str(exc)})
            continue
        overnight, next_close = [], []
        for a, b in zip(rows, rows[1:]):
            if a.get("close") and b.get("open"):
                overnight.append(b["open"] / a["close"] - 1)
            if a.get("close") and b.get("close"):
                next_close.append(b["close"] / a["close"] - 1)

        def stats(values: List[float]) -> Dict[str, Any]:
            if not values:
                return {"n": 0}
            return {
                "n": len(values),
                "win_rate_percent": round(sum(1 for v in values if v > 0) / len(values) * 100, 2),
                "mean_percent": round(statistics.mean(values) * 100, 3),
                "std_percent": round(statistics.pstdev(values) * 100, 2),
            }

        out.append(
            {
                "symbol": symbol,
                "bars": len(rows),
                "overnight": stats(overnight),
                "next_close": stats(next_close),
            }
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Qinglong late-session research tools")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("snapshot", help="archive the current top-200-by-amount snapshot")

    p_cand = sub.add_parser("candidates", help="rank late-session attention candidates")
    p_cand.add_argument("--top", type=int, default=10)
    p_cand.add_argument("--limit", type=int, default=200)

    p_base = sub.add_parser("base-rate", help="overnight / next-day base rates")
    p_base.add_argument("--symbols", default="sh000001,sz399001,sz399006,sh000300")
    p_base.add_argument("--bars", type=int, default=320)

    args = parser.parse_args()
    try:
        if args.cmd == "snapshot":
            print(json.dumps(take_snapshot(), ensure_ascii=False, indent=2))
        elif args.cmd == "candidates":
            print(json.dumps(
                get_late_session_candidates(top=args.top, limit=args.limit),
                ensure_ascii=False,
                indent=2,
            ))
        else:
            symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
            print(json.dumps(base_rates(symbols, bars=args.bars), ensure_ascii=False, indent=2))
    except eastmoney.MarketClosedError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        raise SystemExit(2)


if __name__ == "__main__":
    main()
