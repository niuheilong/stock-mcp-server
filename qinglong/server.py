"""Qinglong MCP server — real-time A-share market data for AI agents.

Run over stdio (Claude Code / Cursor / Claude Desktop default):

    uvx --from git+https://github.com/niuheilong/stock-mcp-server qinglong-mcp

Or over streamable HTTP:

    qinglong-mcp --transport http --port 8000
"""

from __future__ import annotations

import argparse
from typing import Any, Dict, List

from mcp.server.fastmcp import FastMCP

from qinglong import analysis, api, eastmoney, shortterm, sources

mcp = FastMCP(
    "qinglong-a-share",
    instructions=(
        "Real-time mainland China A-share market data (Shanghai, Shenzhen, Beijing). "
        "Prices are quoted in CNY, volume in lots (1 lot = 100 shares), "
        "amounts in 10k CNY, market cap in 100m CNY. "
        "Quotes and K-lines come from public Tencent endpoints; market-wide "
        "ranking, limit-up pools and sentiment come from Eastmoney public "
        "endpoints. Data sources are bring-your-own: call get_data_sources to "
        "see coverage and quota limits. Never fabricate missing data. "
        "Two layers are available: (1) panoramic macro / industry / stock "
        "fundamental analysis via get_market_overview, get_stock_analysis, "
        "get_financials, get_fund_flow and get_industry_flow; (2) short-term "
        "limit-up / dragon-leader analysis via get_market_sentiment, "
        "get_dragon_leaders and get_sector_strength. Every score must be "
        "explained with its evidence; missing data stays missing. "
        "For research only — never present output as investment advice."
    ),
)


@mcp.tool()
def get_stock_quote(code: str) -> Dict[str, Any]:
    """Get a real-time snapshot for one A-share ticker.

    Args:
        code: Ticker such as "600519", "sh600519" or "600519.SH".
              Shanghai starts with 6, Shenzhen with 0/2/3, Beijing with 4/8.
    """
    return api.get_quote(code)


@mcp.tool()
def get_stock_quotes(codes: List[str]) -> List[Dict[str, Any]]:
    """Get real-time snapshots for several A-share tickers in one call (max 50)."""
    return api.get_quotes(codes)


@mcp.tool()
def get_stock_kline(code: str, period: str = "day", count: int = 60, adjust: str = "qfq") -> Dict[str, Any]:
    """Get historical OHLCV bars for an A-share ticker.

    Args:
        code: Ticker such as "600519" or "sh600519".
        period: "day", "week" or "month".
        count: Number of bars, 1-320.
        adjust: "qfq" (forward-adjusted, default), "hfq" (backward) or "none".
    """
    return api.get_kline(code, period=period, count=count, adjust=adjust)


@mcp.tool()
def search_stock(keyword: str, limit: int = 10) -> List[Dict[str, Any]]:
    """Search A-share tickers by code, Chinese name or pinyin initials.

    Args:
        keyword: For example "平安", "600519" or "payh".
        limit: Maximum results, default 10.
    """
    return api.search_stock(keyword, limit=limit)


@mcp.tool()
def get_market_indices() -> List[Dict[str, Any]]:
    """Get snapshots for major mainland indices: SSE Composite, SZSE Component,
    ChiNext, STAR 50 and CSI 300."""
    return api.get_index_quotes()


@mcp.tool()
def check_data_source() -> Dict[str, Any]:
    """Check whether the upstream A-share data source is reachable."""
    return api.health_check()


@mcp.tool()
def get_data_sources() -> Dict[str, Any]:
    """List A-share data sources, their coverage, free/paid limits and the
    currently configured order (env QINGLONG_SOURCE).

    Call this before market-wide analysis so you can tell the user which
    source will be used and what its quota looks like.
    """
    return sources.get_data_sources()


def _eastmoney_only(source: str) -> None:
    src = sources.require(source)
    if src != "eastmoney":
        raise ValueError(
            f"{src} 适配器暂未实现市场排行/涨停池；请使用 source='eastmoney'，"
            "或用 get_data_sources 查看已支持的能力。"
        )


@mcp.tool()
def get_market_top(
    limit: int = 200, sort: str = "change", board: str = "all", source: str = "eastmoney"
) -> Dict[str, Any]:
    """Daily top-N A-share ranking.

    Args:
        limit: 1-200, default 200.
        sort: "change" (percent), "amount" (turnover value) or "turnover".
        board: "all", "main", "chinext", "star" or "bse".
        source: data source id, default "eastmoney".
    """
    _eastmoney_only(source)
    return eastmoney.get_market_top(limit=limit, sort=sort, board=board)


@mcp.tool()
def get_limit_up_pool(
    date: str = "", min_boards: int = 1, limit: int = 200, source: str = "eastmoney"
) -> Dict[str, Any]:
    """Limit-up pool for a trading day.

    Args:
        date: YYYYMMDD or YYYY-MM-DD; empty = latest trading day.
        min_boards: minimum consecutive boards, default 1.
        limit: max rows, default 200.
        source: data source id.
    """
    _eastmoney_only(source)
    return eastmoney.get_limit_up_pool(date=date or None, min_boards=min_boards, limit=limit)


@mcp.tool()
def get_dragon_leaders(
    date: str = "", top: int = 20, min_boards: int = 2, source: str = "eastmoney"
) -> Dict[str, Any]:
    """Rank limit-up stocks with a 龙头战法 score (board height, sector
    breadth, seal size, first-seal time, breaks, liquidity).

    Args:
        date: YYYYMMDD / YYYY-MM-DD; empty = latest trading day.
        top: number of leaders to return, default 20.
        min_boards: ignore stocks below this board count, default 2.
        source: data source id.
    """
    _eastmoney_only(source)
    return eastmoney.get_dragon_leaders(date=date or None, top=top, min_boards=min_boards)


@mcp.tool()
def get_sector_strength(
    date: str = "", top: int = 20, source: str = "eastmoney"
) -> Dict[str, Any]:
    """Sector strength derived from the limit-up pool: how many limit-ups,
    the tallest board and total seal size per industry."""
    _eastmoney_only(source)
    return eastmoney.get_sector_strength(date=date or None, top=top)


@mcp.tool()
def get_market_sentiment(date: str = "", source: str = "eastmoney") -> Dict[str, Any]:
    """Market sentiment: limit-up/down counts, broken-board rate, max board
    height, consecutive/first-board counts and a 0-100 heat score."""
    _eastmoney_only(source)
    return eastmoney.get_market_sentiment(date=date or None)



@mcp.tool()
def get_market_overview() -> Dict[str, Any]:
    """Panoramic market view: indices with 20/60-day trend, industry capital
    flow (in/out), macro snapshot (CPI/PPI/PMI/M2/GDP), market sentiment and
    the top dragon leaders. Use this before any stock-level work."""
    return analysis.get_market_overview()


@mcp.tool()
def get_macro_snapshot(periods: int = 6) -> Dict[str, Any]:
    """Latest CPI / PPI / PMI / M2 / GDP with a short history.

    Args:
        periods: number of published periods per indicator, 2-12.
    """
    return analysis.get_macro_snapshot(periods=periods)


@mcp.tool()
def get_industry_flow(top: int = 12) -> Dict[str, Any]:
    """Industry boards ranked by main-force net inflow and outflow (亿元)."""
    return analysis.get_industry_flow(top=top)


@mcp.tool()
def get_stock_analysis(code: str, days: int = 20) -> Dict[str, Any]:
    """One stock, every angle: quote, valuation, technicals, capital flow,
    financials, industry position and a transparent observation score.

    Args:
        code: Ticker such as "600519" or "600519.SH".
        days: capital-flow lookback window, 1-120.
    """
    return analysis.get_stock_analysis(code, days=days)


@mcp.tool()
def get_financials(code: str, periods: int = 8) -> Dict[str, Any]:
    """Reported revenue / net profit / YoY / ROE / margins / debt ratio for
    the latest periods (A-share reports are year-to-date cumulative)."""
    return analysis.get_financials(code, periods=periods)


@mcp.tool()
def get_fund_flow(code: str, days: int = 20) -> Dict[str, Any]:
    """Daily main-force / super-large / large / medium / small net flow for one
    stock, plus 5/10/20-day totals."""
    return analysis.get_fund_flow(code, days=days)




@mcp.tool()
def get_late_session_candidates(top: int = 10, limit: int = 200) -> Dict[str, Any]:
    """Rank a liquid A-share universe for late-session *attention* (14:30
    style), with visible reasons and risk flags.

    This is a research ranking, not a return forecast. A-share T+1 means a
    position bought today cannot be sold today. Use the snapshot command first
    and backtest before treating any name as a trade.

    Args:
        top: number of candidates, 1-30.
        limit: liquid-universe size by amount, 50-200.
    """
    return shortterm.get_late_session_candidates(top=top, limit=limit)


def main() -> None:
    parser = argparse.ArgumentParser(description="Qinglong A-share MCP server")
    parser.add_argument("--transport", choices=["stdio", "http", "sse"], default="stdio")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run()
    else:
        mcp.settings.host = args.host
        mcp.settings.port = args.port
        mcp.run(transport="streamable-http" if args.transport == "http" else "sse")


if __name__ == "__main__":
    main()
