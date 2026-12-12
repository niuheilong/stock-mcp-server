# 🐉 Qinglong — Real-time A-share data MCP server

[![License](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10+-green.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-compatible-orange.svg)](https://modelcontextprotocol.io/)

Give any MCP-capable AI agent — Claude Code, Cursor, Codex CLI, VS Code, Windsurf,
Cline, Zed — live access to mainland China A-share market data.

**Chinese version below · [中文说明](#中文说明)**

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
| `check_data_source` | Upstream reachability / latency check |

Quotes and K-lines come from Tencent Finance; market-wide ranking, pools and
sentiment come from Eastmoney public endpoints. Data sources are **bring-your-own**:
call `get_data_sources` to see coverage and quota limits. There is **no fabricated
data** — if an upstream call fails or is rate-limited, the tool returns an error
instead of inventing numbers.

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

A single-page, local-only 龙头战法 dashboard sits on top of the same functions
the MCP server exposes:

```bash
uv run qinglong-dashboard      # or: python -m qinglong.dashboard
# open http://127.0.0.1:8765
```

![Qinglong dashboard](docs/dashboard.png)

It shows, in one scroll:

- **market sentiment** — heat score, limit-up/down, broken-board rate, max board;
- **today's main sectors** — limit-up count, tallest board, seal size, leaders;
- **limit-up ladder** — 5板 / 4板 / 3板 / 2板 / 1板, click any stock for details;
- **dragon leaders** — explainable score (board 30 / sector 20 / seal 20 / first-seal 10 / breaks 10 / turnover 10) with reasons and risk flags;
- **top 200** — filter by board, sort by change/amount/turnover, search by name/code/industry;
- **stock drawer** — live quote, 20-day sparkline, one-click "copy to agent".

It is deliberately **not** a real-time trading terminal: data is delayed by
seconds, there is no news/Level-2, and it never gives buy/sell advice. The
advantage is transparency (every score has reasons), one vertical review flow,
agent hand-off, and bring-your-own data sources — not tick-level speed.

Set the port with `QINGLONG_DASHBOARD_PORT` or `--port`.

## Ticker formats

All of these are accepted: `600410`, `sh600410`, `600410.SH`.
Shanghai starts with 6, Shenzhen with 0/2/3, Beijing with 4/8.

## Data sources & limitations

Qinglong is an analysis layer, not a data broker. It never resells or proxies
data; quotas and paid plans belong to your provider account. See
[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) for the full matrix (Eastmoney,
Tencent, Sina, TDX, iFinD, AKShare, Tushare).

- **Eastmoney push2** — ranking, limit-up/broken-board/limit-down pools. Free,
  no key, per-IP rate limit; cached and throttled.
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

**青龙**：给 AI 助手提供实时 A 股数据的 MCP 服务器。

- 实时行情、多股批量快照、日/周/月 K 线（前复权/后复权）、股票搜索、大盘指数
- 新增：每日前 200、涨停池（连板/封单/首封时间/炸板）、龙头战法评分、
  板块强度、市场情绪（涨停/跌停/炸板率/最高连板）
- **本地仪表盘**：`uv run qinglong-dashboard` → `http://127.0.0.1:8765`，
  一屏看情绪、主线板块、连板梯队、龙头评分、每日前 200
- **数据源自带（BYO）**：东方财富、腾讯、新浪、通达信、同花顺 iFinD、AKShare、
  Tushare 的能力与额度见 [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md)；
  配额和付费由用户自己的数据账号决定
- 只使用真实上游数据，**不做任何模拟或推算**：取不到数据就报错，不编造
- 仅供研究，不构成投资建议

```bash
claude mcp add qinglong -- uvx --from git+https://github.com/niuheilong/stock-mcp-server qinglong-mcp
```

如果这个项目对你有帮助，欢迎点个 Star ⭐
