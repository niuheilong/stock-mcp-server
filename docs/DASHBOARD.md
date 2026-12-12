# Local dashboard — one-screen daily review

`qinglong-dashboard` starts a local-only web page (default
`http://127.0.0.1:8765`). It is a **view layer** over the same functions the
MCP server exposes; no data leaves the machine and no extra service is needed.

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

- `qinglong/dashboard.py` — HTTP server, `/api/dashboard`, `/api/stock`.
- `dashboard/index.html` — one file, vanilla JS/CSS, no build step.
- Cache: 30 s for the dashboard payload and each stock detail.

## Run

```bash
uv run qinglong-dashboard
# or
python -m qinglong.dashboard --port 8765 --no-open
```

`--host 0.0.0.0` exposes it on the LAN (not recommended without a firewall).

## Limits (honest)

- Data is delayed by seconds; not exchange-grade.
- No news, announcements, financial statements or Level-2.
- Eastmoney/Tencent are public endpoints and may rate-limit; the page shows a
  clear error instead of inventing numbers.
- Research only, not investment advice.
