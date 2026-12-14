"""Local single-page dashboard for Qinglong.

Run:  qinglong-dashboard  (or python -m qinglong.dashboard)
Open: http://127.0.0.1:8765

The page is a thin view layer over the same functions the MCP server exposes.
Two views: short-term (sentiment -> limit-up pool -> sectors -> dragon leaders
-> top 200) and panoramic (macro -> industry flow -> indices -> leaders).
No extra dependencies; stdlib http.server only.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from qinglong import analysis, api, eastmoney, market_calendar

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "dashboard" / "index.html"
_CACHE: Dict[str, tuple[float, Any]] = {}
_CACHE_LOCK = threading.Lock()
_TTL = 30
_OVERVIEW_TTL = 120
_STOCK_TTL = 120


def _cached(key: str, builder, ttl: int = _TTL):
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    value = builder()
    with _CACHE_LOCK:
        _CACHE[key] = (time.time(), value)
    return value


def _ladder(pool: Dict[str, Any]):
    groups: Dict[int, list] = {}
    for item in pool["items"]:
        groups.setdefault(int(item["boards"]), []).append(item)
    return [
        {"boards": b, "count": len(groups[b]), "items": groups[b]}
        for b in sorted(groups, reverse=True)
    ]


def _summary(
    sent: Dict[str, Any],
    sectors: Dict[str, Any],
    leaders: Dict[str, Any],
    warnings: Optional[list] = None,
):
    top = sectors["sectors"][:3]
    sector_txt = "；".join(f"{s['industry']} {s['limit_up_count']}家" for s in top) or "暂无"
    listed = leaders.get("leaders") or []
    total = next((x for x in listed if x.get("tier") == "总龙头"), None)
    if total:
        leader_line = (
            f"总龙头：{total['name']}（{total['boards']}板，{total.get('industry') or '—'}）"
        )
    elif listed:
        # Do not call a 板块龙头 "总龙头": fall back to the tallest board.
        tallest = max(listed, key=lambda x: x.get("boards") or 0)
        leader_line = (
            f"最高板：{tallest['name']}（{tallest['boards']}板，"
            f"{tallest.get('industry') or '—'}）· 暂无总龙头"
        )
    else:
        leader_line = "总龙头：暂无"
    lines = [
        f"情绪 {sent['heat_label']}（{sent['heat_score']}）｜涨停 {sent['limit_up_count']} · 跌停 {sent['limit_down_count']} · 炸板率 {sent['broken_board_rate_percent']}%｜最高 {sent['max_boards']} 板",
        f"主线：{sector_txt}",
        leader_line,
    ]
    for item in warnings or []:
        lines.append(f"提示：{item}")
    if sent["broken_board_rate_percent"] >= 30:
        lines.append("风险：炸板率偏高，追高需谨慎。")
    elif sent["heat_label"] in ("冰点", "偏冷"):
        lines.append("风险：情绪偏冷，控制仓位，等确认。")
    return {"headline": lines[0], "lines": lines[1:]}


def build_dashboard(date: Optional[str] = None, refresh: bool = False) -> Dict[str, Any]:
    key = f"dash:{date or 'latest'}"

    def build():
        sent = eastmoney.get_market_sentiment(date=date)
        day = sent["date"]
        pool = eastmoney.get_limit_up_pool(date=day, min_boards=1, limit=200)
        sectors = eastmoney.get_sector_strength(date=day, top=12)
        leaders = eastmoney.get_dragon_leaders(date=day, top=12, min_boards=2)
        warnings = []
        market = market_calendar.status()
        try:
            top = eastmoney.get_market_top(limit=200, sort="change", board="all")
            if top.get("source") not in (None, "eastmoney"):
                warnings.append(
                    f"东方财富排行暂不可用，前 200 已回退 {top.get('source')}（无行业字段）。"
                )
        except eastmoney.MarketClosedError as exc:
            top = {"items": [], "total": None}
            warnings.append(str(exc))
        except Exception as exc:
            top = {"items": [], "total": None}
            warnings.append(f"排行榜暂不可用：{str(exc)[:50]}…")
        try:
            indices = api.get_index_quotes()
        except Exception:
            indices = []
        sample_amount = (
            round(sum((x.get("amount_100m_cny") or 0) for x in top["items"]), 1)
            if top["items"]
            else None
        )
        return {
            "date": day,
            "as_of": time.strftime("%Y-%m-%d %H:%M:%S"),
            "market": market,
            "sentiment": sent,
            "stats": {
                "total_stocks": top.get("total"),
                "limit_up": sent["limit_up_count"],
                "limit_down": sent["limit_down_count"],
                "broken": sent["broken_board_count"],
                "broken_rate": sent["broken_board_rate_percent"],
                "max_boards": sent["max_boards"],
                "consecutive": sent["consecutive_board_count"],
                "first_board": sent["first_board_count"],
                "sample_amount_100m": sample_amount,
            },
            "indices": [x for x in indices if "error" not in x],
            "summary": _summary(sent, sectors, leaders, warnings),
            "sectors": sectors["sectors"],
            "ladder": _ladder(pool),
            "leaders": leaders["leaders"],
            "top": top["items"],
            "pool": pool["items"],
            "warnings": warnings,
            "disclaimer": "数据来自公开接口，延迟数秒；仅供研究，不构成投资建议。",
        }

    if refresh:
        _CACHE.pop(key, None)
    return _cached(key, build)


def build_overview(refresh: bool = False) -> Dict[str, Any]:
    key = "overview"

    def build():
        return analysis.get_market_overview()

    if refresh:
        _CACHE.pop(key, None)
    return _cached(key, build, _OVERVIEW_TTL)


def stock_detail(code: str, refresh: bool = False) -> Dict[str, Any]:
    key = f"stock:{code}"

    def build():
        quote = api.get_quote(code)
        try:
            deep = analysis.get_stock_analysis(code)
        except Exception as exc:
            return {"quote": quote, "bars": [], "analysis": None, "analysis_error": str(exc)}
        return {
            "quote": quote,
            "bars": deep.get("bars") or [],
            "analysis": deep,
        }

    if refresh:
        _CACHE.pop(key, None)
    return _cached(key, build, _STOCK_TTL)


class Handler(BaseHTTPRequestHandler):
    server_version = "QinglongDashboard/6.0.3"

    def _json(self, obj: Any, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _html(self) -> None:
        if not INDEX.exists():
            self._json({"error": f"dashboard/index.html not found at {INDEX}"}, 500)
            return
        body = INDEX.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        try:
            if parsed.path in ("/", "/index.html"):
                self._html()
                return
            if parsed.path == "/health":
                self._json({"status": "ok", "time": time.strftime("%Y-%m-%d %H:%M:%S")})
                return
            if parsed.path == "/api/dashboard":
                date = (qs.get("date") or [""])[0] or None
                refresh = (qs.get("refresh") or ["0"])[0] == "1"
                self._json(build_dashboard(date=date, refresh=refresh))
                return
            if parsed.path == "/api/overview":
                refresh = (qs.get("refresh") or ["0"])[0] == "1"
                self._json(build_overview(refresh=refresh))
                return
            if parsed.path == "/api/stock":
                code = (qs.get("code") or [""])[0]
                if not code:
                    self._json({"error": "code is required"}, 400)
                    return
                refresh = (qs.get("refresh") or ["0"])[0] == "1"
                self._json(stock_detail(code, refresh=refresh))
                return
            self._json({"error": "not found"}, 404)
        except eastmoney.QuotaError as exc:
            self._json({"error": str(exc), "kind": "quota"}, 503)
        except Exception as exc:  # surface, never fake data
            self._json({"error": f"{type(exc).__name__}: {exc}"}, 502)

    def log_message(self, fmt: str, *args: Any) -> None:  # silence access logs
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Qinglong local dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}/"
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    print(f"Qinglong dashboard: {url}")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
