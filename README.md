# 🐉 Qinglong — A-share research system for AI agents

[![License](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-green.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-compatible-orange.svg)](https://modelcontextprotocol.io/)

**Panorama first, short-term second.** Qinglong gives any MCP-capable agent —
Claude Code, Cursor, Codex CLI, VS Code, Windsurf, Cline, Zed — two connected
layers of A-share research:

1. **Panoramic layer** — macro (CPI/PPI/PMI/M2/GDP), industry capital flow,
   stock valuation, financials, industry position, technicals and capital flow.
2. **Short-term layer** — market sentiment, limit-up pool, sector breadth,
   dragon-leader scoring and a one-screen local dashboard.

The two layers share one data model and one agent hand-off, so a macro or
industry view can be traced down to a single stock, and a limit-up candidate can
be checked against its fundamentals and capital flow in the same conversation.

**Chinese manual: [docs/USER_GUIDE.md](docs/USER_GUIDE.md) · 中文说明 below.**

## Two layers, one chain

```
macro  ->  industry flow  ->  stock deep-dive  ->  short-term sentiment / leaders
```

| Question | Tools |
|---|---|
| Where is the market / economy? | `get_market_overview`, `get_macro_snapshot`, `get_industry_flow`, `get_market_indices` |
| Is this company worth deeper work? | `get_stock_analysis`, `get_financials`, `get_fund_flow`, `get_stock_kline` |
| Is today a short-term day? | `get_market_sentiment`, `get_limit_up_pool`, `get_sector_strength`, `get_dragon_leaders` |

## What it does

| Tool | Returns |
|---|---|
| `get_stock_quote` | Real-time snapshot: price, change %, high/low, volume, amount, turnover, PE, PB, market cap, limit-up/down |
| `get_stock_quotes` | Snapshots for up to 50 tickers in one call |
| `get_stock_kline` | Daily / weekly / monthly OHLCV bars, forward- or backward-adjusted, 1–320 bars |
| `search_stock` | Look up tickers by code, Chinese name or pinyin initials (`平安`, `600519`, `payh`) |
| `get_market_indices` | SSE Composite, SZSE Component, ChiNext, STAR 50, CSI 300 |
| `get_data_sources` | Data-source matrix: coverage, free/paid limits, configured order |
| `get_market_top` | Daily top 200 by change / amount / turnover, by board |
| `get_limit_up_pool` | Limit-up pool with consecutive boards, seal size, first-seal time, breaks |
| `get_dragon_leaders` | 龙头战法 ranking: total leader / sector leader / follower, with score and risk flags |
| `get_sector_strength` | Sector breadth from the limit-up pool: count, height, seal size |
| `get_market_sentiment` | Limit-up/down counts, broken-board rate, max board, 0-100 heat score |
| `get_late_session_candidates` | Late-session attention ranking with reasons and risk flags (research only) |
| `get_market_overview` | Indices with 20/60-day trend, industry flow, macro, sentiment and top leaders in one call |
| `get_macro_snapshot` | CPI / PPI / PMI / M2 / GDP with a short history |
| `get_industry_flow` | Industry boards ranked by main-force net inflow / outflow (亿元) |
| `get_stock_analysis` | One stock, every angle: quote, valuation, technicals, flow, financials, industry position, observation score |
| `get_financials` | Revenue, net profit, YoY, ROE, margins, debt ratio for recent report periods |
| `get_fund_flow` | Daily main / super-large / large / medium / small net flow plus 5/10/20-day totals |
| `check_data_source` | Upstream reachability / latency check |

Quotes and K-lines come from Tencent Finance; market-wide ranking, pools,
sentiment, industry flow and fundamentals come from Eastmoney public endpoints
(with a 同花顺 fallback for industry flow). Data sources are **bring-your-own**:
call `get_data_sources` to see coverage and quota limits. There is **no
fabricated data** — if an upstream call fails or is rate-limited, the tool
returns an error instead of inventing numbers.

Every score is **evidence-backed**: the response includes the exact inputs and
risk flags, so you can audit or disagree with the weighting. Qinglong never
gives buy/sell advice or target prices.

## Install

Requirements: Python 3.10+ and [uv](https://docs.astral.sh/uv/).

```bash
# run straight from GitHub, no checkout needed
uvx --from git+https://github.com/niuheilong/stock-mcp-server qinglong-mcp
```

Or install locally:

```bash
git clone https://github.com/niuheilong/stock-mcp-server.git
cd stock-mcp-server
uv sync          # or: pip install -e .
qinglong-mcp
```

## Connect your agent

### Claude Code

```bash
claude mcp add qinglong -- uvx --from git+https://github.com/niuheilong/stock-mcp-server qinglong-mcp
```

### Cursor / Windsurf / Cline / VS Code (`.mcp.json` or MCP settings)

```json
{
  "mcpServers": {
    "qinglong": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/niuheilong/stock-mcp-server", "qinglong-mcp"]
    }
  }
}
```

### Claude Desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "qinglong": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/niuheilong/stock-mcp-server", "qinglong-mcp"]
    }
  }
}
```

### HTTP mode (shared server)

```bash
docker build -t qinglong-mcp .
docker run -p 8000:8000 qinglong-mcp
# endpoint: http://localhost:8000/mcp
```

## Example

> **User:** How is Kweichow Moutai doing today?

```
get_stock_quote("600519")
→ price 1,680.00 CNY, +2.35% (+38.50), high 1,692.00, low 1,641.10
  volume 125,000 lots, amount 2.10B CNY, turnover 0.42%
  PE(TTM) 28.5, PB 8.1, market cap 21,100亿 CNY
```

> **User:** Show me the last 5 trading days for 华胜天成.

```
get_stock_kline("600410", period="day", count=5)
→ 2026-11-13  open 13.40  close 14.30  high 14.30  low 12.88  volume 1,789,255 lots
  ...
```

> **User:** What is the market sentiment today, and who are the dragon heads?

```
get_market_sentiment()
→ limit-up 57, limit-down 6, broken-board 15 (20.8%), max board 5, heat 68 (偏暖)

get_dragon_leaders(top=5)
→ 总龙头 西安饮食 (5板, 酒店餐饮, score 45.6)
  板块龙头 峨眉山Ａ (3板, 旅游及景), 浙大网新 (2板, IT服务)
  risk flags: 高位连板，注意分歧
```

## Local dashboard

A single-page, local-only dashboard sits on top of the same functions the MCP
server exposes. It has two tabs — **龙头战法** (short-term) and **全景视图**
(macro + industry flow):

```bash
uv run qinglong-dashboard      # or: python -m qinglong.dashboard
# open http://127.0.0.1:8765
```

![Qinglong dashboard](docs/dashboard.png)

**龙头战法 tab**

- **market sentiment** — heat score, limit-up/down, broken-board rate, max board;
- **today's main sectors** — limit-up count, tallest board, seal size, leaders;
- **limit-up ladder** — 5板 / 4板 / 3板 / 2板 / 1板, click any stock for details;
- **dragon leaders** — explainable score (board 30 / sector 20 / seal 20 / first-seal 10 / breaks 10 / turnover 10) with reasons and risk flags;
- **top 200** — filter by board, sort by change/amount/turnover, search by name/code/industry.

**全景视图 tab**

- **indices** — 20/60-day trend and MA20 position;
- **macro** — CPI / PPI / PMI / M2 / GDP, latest value and change;
- **industry flow** — top net inflow / outflow with bars;
- **short-term temperature** — the same sentiment + leader data, in context.

**Stock drawer** — live quote, 20-day sparkline, 5/10/20-day capital flow,
recent financials, industry rank, observation score with evidence, risk flags,
and one-click "copy to agent".

It is deliberately **not** a real-time trading terminal: data is delayed by
seconds, there is no news/Level-2, and it never gives buy/sell advice. The
advantage is transparency (every score has reasons), one vertical review flow,
agent hand-off, and bring-your-own data sources — not tick-level speed.

Set the port with `QINGLONG_DASHBOARD_PORT` or `--port`.

## Research library

- [docs/PREDICTION_LANDSCAPE.md](docs/PREDICTION_LANDSCAPE.md) — who does short-term prediction well, which software to study (Qlib, Alphalens, WorldQuant 101, RQAlpha), and what to borrow.
- [docs/SHORTTERM_RESEARCH.md](docs/SHORTTERM_RESEARCH.md) — A-share T+1, costs, walk-forward backtest, 6-week plan.

## Late-session research (experimental)

`qinglong-shortterm` archives a 14:30 snapshot and ranks the liquid universe by
observable late-session evidence. It is a **research tool**, not a return
forecast: A-share T+1 means a position bought today cannot be sold today, and
the score has not been backtested yet.

```bash
uv run qinglong-shortterm snapshot          # run on trading days around 14:30
uv run qinglong-shortterm candidates --top 10
uv run qinglong-shortterm base-rate         # overnight / next-day base rates
```

Read [docs/SHORTTERM_RESEARCH.md](docs/SHORTTERM_RESEARCH.md) for the target
definition, costs, walk-forward backtest protocol and the 6-week plan. Do not
treat the list as buy/sell advice.

## Ticker formats

All of these are accepted: `600410`, `sh600410`, `600410.SH`.
Shanghai starts with 6, Shenzhen with 0/2/3, Beijing with 4/8.

## Data sources & limitations

Qinglong is an analysis layer, not a data broker. It never resells or proxies
data; quotas and paid plans belong to your provider account. See
[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) for the full matrix (Eastmoney,
Tencent, Sina, TDX, iFinD, AKShare, Tushare).

- **Eastmoney push2** — ranking, limit-up/broken-board/limit-down pools,
  industry flow, fundamentals. Free, no key, per-IP rate limit; cached and
  throttled. When the board-flow endpoint is rate-limited, Qinglong falls back
  to the 同花顺 industry table and labels `source` as `10jqka`.
- **Tencent `qt.gtimg.cn`** — quotes, K-lines, search, indices. Free, no key.
- Quotes are real-time-ish but not exchange-grade; treat them as research data.
- Beijing Stock Exchange coverage depends on the upstream endpoint.
- Not affiliated with Eastmoney or Tencent. For research and educational use only.
- **This is not investment advice.**

Set the order with `QINGLONG_SOURCE=eastmoney,tencent` (default: Eastmoney then
Tencent). When a source is rate-limited, the tool raises a clear quota error
instead of switching silently.

## Development

```bash
uv sync
uv run python -c "from qinglong import api; print(api.get_quote('600519'))"
uv run python -m qinglong.server          # stdio
uv run python -m qinglong.server --transport http --port 8000
```

## License

MIT — see [LICENSE](LICENSE).

---

## 中文说明

**青龙**：给 AI 助手用的 A 股研究体系——先看全景，再做短线。

- **全景层**：宏观（CPI/PPI/PMI/M2/GDP）、行业资金流、个股估值/财务/行业地位/
  技术位置/资金流，一次 `get_stock_analysis` 给出六块证据
- **短线层**：每日前 200、涨停池（连板/封单/首封时间/炸板）、龙头战法评分、
  板块强度、市场情绪（涨停/跌停/炸板率/最高连板）
- **两层打通**：宏观 → 行业 → 个股 → 短线情绪/龙头，共用一套数据和同一个 Agent
- **本地仪表盘**：`uv run qinglong-dashboard` → `http://127.0.0.1:8765`，
  两个页签：龙头战法 / 全景视图；个股抽屉带资金流、财报、行业排名、观察分
- **观察分有证据**：五维加权（趋势 30 / 资金 25 / 盈利 20 / 成长 15 / 估值 10），
  每项都列出计算依据和风险旗标，不是黑箱
- **数据源自带（BYO）**：东方财富、腾讯、同花顺、通达信、iFinD、AKShare、
  Tushare 的能力与额度见 [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)；
  配额和付费由用户自己的数据账号决定
- 只使用真实上游数据，**不做任何模拟或推算**：取不到数据就报错，不编造
- **完整中文手册**：[docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- 仅供研究，不构成投资建议

```bash
claude mcp add qinglong -- uvx --from git+https://github.com/niuheilong/stock-mcp-server qinglong-mcp
```

如果这个项目对你有帮助，欢迎点个 Star ⭐
