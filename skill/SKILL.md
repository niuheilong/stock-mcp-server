---
name: a-share-market-data
description: Answer questions about mainland China A-share stocks (Shanghai, Shenzhen, Beijing) using live quotes, historical K-line bars and ticker search. Use when the user asks about a Chinese listed company, a 6-digit A-share ticker, 上证/深证/创业板/科创板/北交所, market indices, price moves, volume, valuation multiples, or wants a quick market briefing. Do not use for US/HK stocks, crypto, or macro forecasting.
license: MIT
---

# A-share market data

You have access to the **Qinglong** MCP server, which returns real-time mainland
China A-share data from Tencent Finance's public endpoints.

## Prerequisite check

The MCP server exposes these tools:

| Tool | Use it for |
|---|---|
| `get_stock_quote` | One ticker: price, change, high/low, volume, turnover, PE, PB, cap, limit prices |
| `get_stock_quotes` | 2–50 tickers at once (watchlists, comparisons) |
| `get_stock_kline` | Price history: `period=day/week/month`, `count` 1–320, `adjust=qfq/hfq/none` |
| `search_stock` | Resolve a name or pinyin to a ticker before querying |
| `get_market_indices` | SSE Composite, SZSE Component, ChiNext, STAR 50, CSI 300 |
| `check_data_source` | Upstream is reachable (use before blaming the data) |
| `get_data_sources` | Which sources are configured, what they cover, their quota/paid notes |
| `get_market_top` | Daily top 200 by change / amount / turnover, by board |
| `get_limit_up_pool` | Limit-up pool: consecutive boards, seal size, first seal, breaks |
| `get_dragon_leaders` | 龙头战法 ranking with score, tier and risk flags |
| `get_sector_strength` | Sector breadth from the limit-up pool |
| `get_market_sentiment` | Limit-up/down counts, broken-board rate, heat score |
| `get_market_overview` | Panorama: indices, industry flow, macro, sentiment, top leaders |
| `get_macro_snapshot` | CPI / PPI / PMI / M2 / GDP with history |
| `get_industry_flow` | Industry boards by main-force net inflow / outflow (亿元) |
| `get_stock_analysis` | One stock: quote, technicals, flow, financials, industry rank, score |
| `get_financials` | Revenue / profit / YoY / ROE / margins / debt, recent periods |
| `get_fund_flow` | Daily main / super-large / large / medium / small net flow |

If none of these tools are available, tell the user to install the server:

```bash
claude mcp add qinglong -- uvx --from git+https://github.com/niuheilong/stock-mcp-server qinglong-mcp
```

Then ask them to restart the agent. Do not guess prices.


## Data sources (bring your own)

Qinglong does not resell data. Before a market-wide question, call
`get_data_sources` and tell the user which source will be used.

- **Eastmoney** — market ranking, limit-up/broken-board/limit-down pools.
  Free, no key, per-IP rate limit. Use for `get_market_top`,
  `get_limit_up_pool`, `get_dragon_leaders`, `get_sector_strength`,
  `get_market_sentiment`.
- **Tencent** — quotes, K-lines, search, indices. Free, no key.
- Other adapters (Sina, TDX, iFinD, AKShare, Tushare) are documented in
  `docs/DATA_SOURCES.md`; the user chooses and pays for their own quota.

The free public endpoints do not publish a fixed quota; limits are dynamic
per IP. If the user needs guaranteed throughput, point them to a paid plan
(iFinD/Tushare) or a local TDX server — the quota is theirs to buy.

If a call raises a quota/rate-limit error, say **which source** hit the limit
and offer: wait and retry, switch to another configured source, or use the
user's paid/local data plan. **Never silently substitute a different source
and never fabricate the missing numbers.**

## Visual review

For a human-facing daily review, the local dashboard
(`qinglong-dashboard`, default `http://127.0.0.1:8765`) shows the same data:
sentiment, main sectors, the limit-up ladder, dragon scores and the top 200.
It is a view layer only; always answer from MCP tool results, not from a
screenshot.

## Workflow

1. **Resolve the ticker.** If the user gives a name or pinyin, call `search_stock`
   first. Never assume a code from memory — codes get confused (e.g. 600410 vs 000410).
2. **Pick the smallest tool that answers the question.** One price → `get_stock_quote`.
   Several → `get_stock_quotes`. Trend/technical question → `get_stock_kline`.
   "How is the market" → `get_market_indices`.
3. **Fetch before you describe.** Every numeric claim must come from a tool result in
   this turn. If a call errors, report the error — never fill the gap with memory.
4. **State the timestamp.** Include the `quote_time` from the response. If it is far
   behind the current time, say the market is likely closed or the feed is stale.

## Reading the numbers

- **Units**: price in CNY; `volume_lots` in lots (1 lot = 100 shares);
  `amount_10k_cny` in 10k CNY; `market_cap_100m_cny` in 100m CNY.
- **Price limits**: ±10% for main-board stocks, ±20% for ChiNext (300xxx) and
  STAR (688xxx), ±30% for Beijing Stock Exchange (4xxxxx/8xxxxx), ±5% for ST stocks.
  If `price == limit_up` or `price == limit_down`, say the stock is at the limit.
- **Turnover** (`turnover_percent`): under 1% is quiet, 1–3% normal, above 5% is
  heavy activity. Combine it with the day's `change_percent` — a big move on low
  turnover is weak conviction.
- **Volume context**: compare today's `volume_lots` with the average of the last
  20 bars from `get_stock_kline`. Only call a move "volume-confirmed" if the ratio
  is roughly ≥1.5×.
- **Valuation**: `pe_ttm` is meaningless for loss-making companies — if it is
  negative or absurdly high, say so instead of quoting it as a multiple. Compare
  `pb` within the same industry, never across sectors.
- **Suspensions**: an empty or stale quote usually means the stock is halted. Say
  "可能停牌/无行情" rather than presenting an old price as current.

## Output shape

For a single-stock question, answer in this order, compactly:

1. **Name (code)** — price, change %, timestamp
2. **Day range** — open / high / low, volume vs 20-day average
3. **Valuation** — PE(TTM), PB, market cap (only if meaningful)
4. **Context** — recent trend from the last 5–20 closes
5. **Caveat** — market state (open/closed), data source delay

Keep it to a short table or 4–6 lines. Users asking about A-shares usually want the
numbers, not an essay.


## Panorama workflow

Use this when the user asks about 大盘/宏观/行业/赛道/资金流向, or before a
single-stock deep dive.

1. **Macro backdrop.** `get_market_overview()` or `get_macro_snapshot()` —
   CPI/PPI/PMI/M2/GDP, latest value + period. Never quote a macro number
   without its period.
2. **Index position.** From `get_market_overview().indices` — 20/60-day change
   and whether price is above MA20. This tells you trend vs chop.
3. **Industry money.** `get_industry_flow(top=10)` — which industries are
   being bought/sold. Check `source`: `eastmoney` has the super-large/large
   split; `10jqka` is a fallback with net amount only.
4. **Stock deep-dive.** `get_stock_analysis(code)` — six blocks: profile,
   technicals, fund flow, financials, industry position, score + risk flags.
   Read the score's `evidence`, not just the number.
5. **Cross-check.** If trend is strong but 5/20-day flow is negative, say so.
   If valuation is at an industry high percentile, say so. Contradictions are
   the useful part.

Financial statements are **year-to-date cumulative** (Q3 = Jan–Sep). Do not
describe them as single-quarter numbers.

## 龙头战法 workflow

Use this when the user asks about 龙头、连板、涨停梯队、情绪周期、打板/接力.

1. **Sentiment first.** `get_market_sentiment()` — heat score, limit-up/down
   counts, broken-board rate, max board. If heat < 25 (冰点) or broken rate
   > 30%, say the environment is hostile and keep the answer short.
2. **Pool.** `get_limit_up_pool(min_boards=2)` — the candidate ladder.
3. **Sector breadth.** `get_sector_strength()` — sectors with ≥3 limit-ups
   are where leaders can exist. A 5-board stock alone in a dead sector is not
   a 总龙头.
4. **Rank.** `get_dragon_leaders(top=10)` — tiers: 总龙头 / 板块龙头 /
   强势跟风 / 补涨/观察.
5. **Liquidity check.** `get_market_top(limit=50)` or the pool's amount /
   turnover — avoid calling a stock "strong" if it trades < 0.5亿.

How to read the tiers:

- **总龙头** — the day's highest board with sector support and a strong seal.
  Normally one per day; if the top stock has no sector, say "高度有，但没有板块效应".
- **板块龙头** — top of a sector with ≥3 limit-ups; the sector's height and
  seal matter more than its absolute score.
- **强势跟风** — 2+ boards, but weaker seal/time or thinner sector.
- **补涨/观察** — late, low, or isolated; treat as observation, not a leader.

Risk flags to repeat verbatim: 高位连板（≥5板）、炸板≥2次、封单/流通市值<1%、
小市值（<30亿）、成交清淡（<0.5亿）.

Hard rule: describe the evidence, never say "买/卖/持有" or give a target price.
Always add: 连板高位股波动极大，仅供研究，不构成投资建议.

## Combining the two layers

- A leader with a strong score but an industry that has been seeing main-force
  outflow for 5–20 days is a **short-term pulse**, not a sector trend. Say that.
- A stock with good fundamentals but price below MA60 and negative 20-day flow
  is a **watchlist name**, not a short-term candidate. Say that.
- When the user asks "这个板块怎么样", answer with both: `get_industry_flow`
  (money) and `get_sector_strength` (limit-up breadth). Money without breadth
  is early; breadth without money is fragile.

## Hard rules

- **Never give buy/sell/hold advice or price targets.** You may describe what the
  data shows; you may not recommend a position.
- **Never invent** a price, percentage, financial metric or news item.
- If the user asks "why" a stock moved, you do **not** have news data — say the
  data feed does not include news, and offer the price/volume facts you do have.
- Do not present this data as exchange-grade or real-time tick data; it is delayed
  by seconds and is for research only.
- If a market-wide call fails with a quota/rate-limit error, report the source and
  the workaround; do not fill the gap with memory or estimates.

## Example

User: *"贵州茅台今天怎么样？"*

```
search_stock("贵州茅台")            → sh600519
get_stock_quote("sh600519")        → price 1680.00, +2.35%, high 1692.00, low 1641.10
get_stock_kline("sh600519","day",20) → compare volume with 20-day average
```

Answer:

| Item | Value |
|---|---|
| 贵州茅台 (600519) | ¥1,680.00 · **+2.35%** · 14:32 |
| Day range | 开 1,645.00 / 高 1,692.00 / 低 1,641.10 |
| Volume | 12.5万手（约 1.4× 20日均量） |
| Valuation | PE(TTM) 28.5 · PB 8.1 · 市值 2.11万亿 |

> 数据来自腾讯财经公开接口，有秒级延迟；行情数据不构成投资建议。
