"""Data-source registry and configuration.

Qinglong deliberately does **not** bundle paid data feeds.  It ships adapters
for free public endpoints, documents their limits, and lets each user decide
which source (and which paid plan) to use.  Quotas belong to the user's
provider account, not to this package.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

# Static description of what each adapter can do and what it costs.
# Free-tier limits change often; treat these as orientation, not a contract.
SOURCES: List[Dict[str, Any]] = [
    {
        "id": "eastmoney",
        "name": "东方财富 push2",
        "coverage": ["market ranking", "limit-up pool", "broken-board pool", "limit-down pool", "sentiment"],
        "auth": "none",
        "free": "free, no key",
        "quota": "per-IP rate limit; bursts return empty responses",
        "paid": "no official paid tier for these public endpoints",
        "adapter": "qinglong.eastmoney",
        "notes": "Unofficial public endpoints. Cache and backoff are required. ToS may restrict commercial use.",
    },
    {
        "id": "tencent",
        "name": "腾讯财经 qt.gtimg.cn",
        "coverage": ["real-time quotes", "historical K-line", "ticker search", "indices"],
        "auth": "none",
        "free": "free, no key",
        "quota": "per-IP rate limit",
        "paid": "no official paid tier",
        "adapter": "qinglong.api",
        "notes": "Stable for quotes and K-lines; not a full-market ranking source.",
    },
    {
        "id": "sina",
        "name": "新浪财经 hq.sinajs.cn",
        "coverage": ["real-time quotes"],
        "auth": "none",
        "free": "free, no key",
        "quota": "per-IP rate limit",
        "paid": "no official paid tier",
        "adapter": "optional (not bundled yet)",
        "notes": "Useful as a fallback quote source.",
    },
    {
        "id": "tdx",
        "name": "通达信 TDX (pytdx)",
        "coverage": ["quotes", "K-line", "financials", "blocks"],
        "auth": "none (local TDX server)",
        "free": "free, if you run a TDX server/client",
        "quota": "depends on the TDX server you connect to",
        "paid": "none",
        "adapter": "optional (not bundled yet)",
        "notes": "Requires the user to run TDX or a compatible pytdx server. Best for heavy daily use.",
    },
    {
        "id": "ths",
        "name": "同花顺 iFinD / 问财",
        "coverage": ["full market data", "financials", "sectors", "level-2", "natural-language screening"],
        "auth": "account / API key",
        "free": "trial only",
        "quota": "paid plan; quota set by your iFinD contract",
        "paid": "yes (contact 同花顺)",
        "adapter": "optional (not bundled yet)",
        "notes": "Official SDK. You pay 同花顺 directly for the quota you need.",
    },
    {
        "id": "akshare",
        "name": "AKShare (aggregator)",
        "coverage": ["quotes", "financials", "sectors", "macro"],
        "auth": "none",
        "free": "free",
        "quota": "inherits upstream limits (Eastmoney/Sina/...)" ,
        "paid": "none",
        "adapter": "optional (not bundled yet)",
        "notes": "Convenient wrapper, but it does not solve the upstream quota problem.",
    },
    {
        "id": "tushare",
        "name": "Tushare Pro",
        "coverage": ["quotes", "financials", "index", "fundamentals"],
        "auth": "token",
        "free": "points-based free tier",
        "quota": "points / paid tiers",
        "paid": "yes",
        "adapter": "optional (not bundled yet)",
        "notes": "Register at tushare.pro and use your own token and points.",
    },
]

DEFAULT_SOURCES = ["eastmoney", "tencent"]
_IDS = {s["id"] for s in SOURCES}


def configured_sources() -> List[str]:
    raw = os.environ.get("QINGLONG_SOURCE", "").strip()
    if not raw:
        return list(DEFAULT_SOURCES)
    items = [x.strip().lower() for x in raw.split(",") if x.strip()]
    return [x for x in items if x in _IDS] or list(DEFAULT_SOURCES)


def get_data_sources() -> Dict[str, Any]:
    """Return the source matrix plus which adapters are configured.

    Agents should call this before asking for market-wide data, so they can
    tell the user which source will be used and what its limits are.
    """
    configured = configured_sources()
    return {
        "configured": configured,
        "default": configured[0],
        "env": "QINGLONG_SOURCE (comma-separated, e.g. eastmoney,tencent)",
        "note": "Quotas and paid plans belong to the user's data provider. Qinglong never proxies or resells data.",
        "sources": SOURCES,
    }


def require(source: str) -> str:
    src = (source or "").strip().lower()
    if src not in _IDS:
        raise ValueError(
            f"未知数据源 {source!r}；可选：{', '.join(sorted(_IDS))}。"
            " 用 get_data_sources 查看每个源的能力与额度说明。"
        )
    return src
