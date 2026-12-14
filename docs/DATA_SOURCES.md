# Data sources — bring your own access

Qinglong is an **analysis layer**, not a data broker. It does not proxy,
resell, or bulk-download market data. Every adapter talks to a provider
endpoint that you choose; quotas, rate limits, paid plans and terms of service
belong to **your** account with that provider.

## What ships in the box

| Source | What it covers | Auth | Free tier | Paid tier | Adapter |
|---|---|---|---|---|---|
| **Eastmoney push2** | Full-market ranking, limit-up / broken-board / limit-down pools, sentiment, industry flow | none | Yes, no key; per-IP rate limit | No official paid tier for these public endpoints | `qinglong.eastmoney`, `qinglong.analysis` |
| **Eastmoney datacenter** | Financial statements, core themes, CPI/PPI/PMI/M2/GDP | none | Yes, no key; per-IP rate limit | No official paid tier | `qinglong.analysis` |
| **同花顺 数据中心** | Industry fund flow (net amount only) — fallback when Eastmoney flow is limited | none (public page) | Yes, public page | Formal API requires a contract | `qinglong.analysis` fallback |
| **深交所交易日历** | Per-month trading-day list (`jybz=1`); drives market phase and weekend/holiday labels | none | Yes | None | `qinglong.market_calendar` |
| **Tencent qt.gtimg** | Real-time quotes, K-line, ticker search, indices | none | Yes, no key; per-IP rate limit | No official paid tier | `qinglong.api` |
| **Sina ranking** | Full-market ranking fallback when Eastmoney clist fails | none | Yes, no key | None | `qinglong.eastmoney` fallback |
| **Sina hq.sinajs** | Real-time quotes (fallback) | none | Yes, no key; per-IP rate limit | No official paid tier | optional, not bundled |
| **TDX / pytdx** | Quotes, K-line, financials, blocks | none (local TDX server) | Free if you run TDX yourself | None | optional, not bundled |
| **Sina hq.sinajs** | Real-time quotes (fallback) | none | Yes, no key | None | optional, not bundled |
| **THS iFinD / 问财** | Full market, financials, sectors, Level-2, NL screening | account / API key | Trial only | Yes — contract with 同花顺 | optional, not bundled |
| **AKShare** | Aggregated quotes / financials / sectors | none | Yes | None | optional, not bundled |
| **Tushare Pro** | Quotes, financials, index, fundamentals | token | Points-based | Yes | optional, not bundled |

> Free-tier limits change frequently. Treat the table as orientation and
> confirm the current quota with the provider.

## Configure the order

```bash
# Try Eastmoney first, fall back to Tencent for quotes.
export QINGLONG_SOURCE=eastmoney,tencent
```

Tools that need market-wide data (ranking, pools, dragon leaders, sentiment)
currently require `source="eastmoney"`. Quote/K-line tools use Tencent. If an
adapter is not implemented, the tool returns a clear error instead of silently
using another provider.

## Latency and calculation caveats

| Data | Typical latency | Caveat |
|---|---|---|
| Quotes / K-line (Tencent) | seconds | not exchange-grade; no Level-2; check `adjust_applied` for qfq/hfq fallback |
| Limit-up / broken-board pools (Eastmoney push2ex) | seconds | pool updates during the session |
| Full-market ranking (Eastmoney push2 → Sina fallback) | seconds | per-IP throttle; **may be unavailable outside trading hours**; falls back to Sina ranking (no industry field) and labels `source="sina"` |
| Industry flow fallback (同花顺) | seconds | **different methodology**: net amount only, no super-large/large split (`has_breakdown=false`) |
| Financial statements (Eastmoney datacenter) | report publication lag | year-to-date cumulative, not single quarter |
| Macro (Eastmoney datacenter) | release lag | latest value may be last month/quarter; always cite `period` |

Never add or rank numbers from two different sources without saying so. The
response always carries `source`; surface it in the answer.

## Trading calendar and closed-market behaviour

`qinglong/market_calendar.py` uses the Shenzhen exchange monthly calendar
(`jybz=1` = trading day), cached for 24h, with a weekday fallback. Outside the
session it returns `MarketClosedError` for ranking endpoints rather than
pretending the empty response is a quota error. `push2ex` pools continue to
serve the last trading day's snapshot.

## What happens when a quota runs out

Eastmoney returns empty responses when it throttles an IP. Qinglong:

1. caches pool data for 60 seconds and rankings for 30 seconds;
2. throttles requests to roughly one every 350 ms;
3. retries up to three times with backoff;
4. for industry flow, falls back to the 同花顺 page and labels `source="10jqka"`;
5. for quotes/K-lines, falls back to the other configured quote adapter;
6. for full-market ranking, falls back to Sina ranking (`source="sina"`, no industry field);
7. otherwise raises `QuotaError` with an actionable message.

The agent should then tell the user which source failed and suggest either
waiting, switching to another configured source, or using a paid plan / local
TDX server. If the source switched (e.g. Eastmoney → 同花顺), say so explicitly.
**Qinglong never invents numbers to fill the gap.**

## Add your own adapter

Create `qinglong/providers/<name>.py` (or a module next to `eastmoney.py`)
exposing the functions the tools need, register it in `qinglong/sources.py`,
and add a `source=` branch in `server.py`. Keep the same return shape so the
analysis layer (dragon scoring, sentiment) stays provider-agnostic.

## Terms of service

The bundled Eastmoney/Tencent endpoints are public web endpoints, not official
commercial APIs. They may be rate-limited, changed, or blocked, and their terms
may restrict commercial redistribution. If you need guaranteed throughput,
buy an official plan (iFinD, Tushare) or run your own TDX data server.

## How much free traffic do the free sources give?

The public Eastmoney / Tencent / Sina endpoints do **not** publish a fixed
quota. Limits are dynamic per IP and can change without notice; bursts are
throttled and may return empty responses. There is no official paid tier for
these particular web endpoints. If you need guaranteed throughput or
commercial redistribution rights, use an official paid plan (iFinD, Tushare)
or run your own TDX data server — the quota is then between you and that
provider.
