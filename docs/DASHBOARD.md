# Local dashboard — one-screen daily review

`qinglong-dashboard` starts a local-only web page (default
`http://127.0.0.1:8765`). It is a **view layer** over the same functions the
MCP server exposes; no data leaves the machine and no extra service is needed.

## Two tabs

- **龙头战法** — the short-term flow below.
- **全景视图** — indices (20/60-day, MA20), macro (CPI/PPI/PMI/M2/GDP),
  industry capital flow (in/out), and short-term temperature.

The header shows the market phase (`休市（周末）` / `上午交易` / `已收盘` …) and
the last trading day, so a weekend snapshot is never mistaken for live data.

The stock drawer now carries the panoramic layer: 5/10/20-day capital flow,
recent financials, industry rank, a five-dimension observation score with its
evidence, and rule-based risk flags.

## What it answers, in one scroll

1. **How is the market?** — heat score 0–100, limit-up/down counts,
   broken-board rate, max board, consecutive/first-board counts.
2. **Where is the money?** — main sectors ranked by limit-up count, with the
   tallest board, total seal size and the sector's leading names.
3. **Who is in the ladder?** — 5板 / 4板 / 3板 / 2板 / 1板 columns; click any
   stock for a quote and a 20-day sparkline.
4. **Who is the leader?** — explainable 龙头战法 score with reasons and risk
   flags (not a black box).
5. **What else moved?** — top 200 by change/amount/turnover, filterable by
   board, searchable by name/code/industry.
6. **Hand-off** — "copy to agent" produces a prompt for Claude Code / Cursor
   wired to the Qinglong MCP server.

## How it differs from 开盘啦 and similar terminals

| | 开盘啦-style terminals | Qinglong dashboard |
|---|---|---|
| Speed | tick/Level-2, real-time | seconds-delayed public data |
| Coverage | news, announcements, L2 | price/volume/pools only |
| Scoring | mostly opaque | every score has reasons + risk flags |
| Workflow | many tabs | one vertical flow: sentiment → sectors → ladder → leaders → top 200 |
| Agent hand-off | none | one-click copy to an MCP-capable agent |
| Data source | bundled | bring-your-own, quota documented |
| Privacy / ads | account + ads | local, no ads, no upload |

We do **not** try to beat them on tick speed or news. The edge is
**transparency, a single review path, and agent readiness**.

## Architecture

```
Eastmoney public endpoints ──> qinglong.eastmoney ──> dashboard.py ──> index.html
Tencent quotes/K-line ───────> qinglong.api ────────┘
                                      │
                                      └──> MCP server (same functions)
```

- `qinglong/dashboard.py` — HTTP server, `/api/dashboard`, `/api/overview`,
  `/api/stock`.
- `dashboard/index.html` — one file, vanilla JS/CSS, no build step.
- Cache: 30 s for the short-term payload, 120 s for the overview and each
  stock deep-dive (the deep-dive makes several upstream calls).

## Run

```bash
uv run qinglong-dashboard
# or
python -m qinglong.dashboard --port 8765 --no-open
```

### Run as a background service (macOS launchd)

The page's 刷新 button needs the local server to be alive. If you start it in a
terminal and close that terminal, the page will stop updating. Install it as a
LaunchAgent so it starts at login and restarts after a crash:

```bash
cd ~/Projects/qinglong-mcp
bash scripts/install-dashboard-agent.sh
# check
launchctl print gui/$(id -u)/com.laoniu.qinglong-dashboard | grep -E 'state =|pid ='
curl -s http://127.0.0.1:8765/health
```

- URL: `http://127.0.0.1:8765`
- Logs: `/tmp/qinglong-dashboard.log` and `/tmp/qinglong-dashboard.err.log`
- The page auto-refreshes every 60 s (checkbox is on by default) and the
  刷新 button refreshes whichever tab is active.
- After editing `dashboard/index.html`, just reload the page; the server reads
  the file per request.

### Desktop one-click launcher (macOS)

```bash
bash scripts/install-desktop-launcher.sh
# creates ~/Desktop/青龙仪表盘.app
```

Double-click `青龙仪表盘` on the Desktop: it ensures the LaunchAgent is loaded
and healthy, then opens `http://127.0.0.1:8765` in your default browser. The
AppleScript source is `scripts/qinglong-dashboard.applescript`.

`--host 0.0.0.0` exposes it on the LAN (not recommended without a firewall).

## Limits (honest)

- Data is delayed by seconds; not exchange-grade.
- No news, announcements, Level-2 or intraday tick data.
- Financial statements are year-to-date cumulative, not single-quarter.
- Industry flow may fall back to 同花顺 when Eastmoney is rate-limited; the
  source is shown in the API response, and the two methodologies are not mixed.
- Eastmoney/Tencent are public endpoints and may rate-limit; the page shows a
  clear error instead of inventing numbers.
- Research only, not investment advice.
