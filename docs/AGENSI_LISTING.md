# Agensi listing copy — Qinglong (draft)

> 用途：Agensi.io 上架文案。价格 **$1**（试水，不为赚钱）。
> 分类：Trading & Investing。非独家。创作者分成 70%。
> 上架内容：`skill/SKILL.md` + 本仓库说明；数据由用户自带（BYO）。

## English listing

**Title:** Qinglong — A-share Panorama + Dragon-Leader Research

**Short description (≤160 chars):**
Macro, industry flow, fundamentals and short-term 龙头战法 in one MCP server. Evidence-backed scores, local dashboard, bring-your-own data.

**Long description:**

Most A-share tools give you either a macro report or a limit-up list. Qinglong
connects the two.

It is an MCP server + local dashboard for mainland China A-shares:

1. **Panorama layer** — CPI/PPI/PMI/M2/GDP, industry capital flow, stock
   valuation, financial statements, industry position, technicals and 5/10/20-day
   capital flow.
2. **Short-term layer** — market sentiment, limit-up pool, sector breadth,
   consecutive-board ladder, and an explainable 龙头战法 leader score.
3. **One chain** — macro → industry → stock → short-term sentiment. A leader
   candidate can be checked against its industry flow and fundamentals in the
   same conversation.

**Why $1?** This is a paid pilot. The price is deliberately low so you can test
whether the workflow fits your research. You are paying for the packaged
analysis layer and the agent skill — not for a data subscription. Data quotas
and paid plans remain with your own provider account.

**What you get**

- MCP server (`qinglong-mcp`) with 18 tools, works with Claude Code, Cursor,
  Codex CLI, VS Code, Windsurf, Cline, Zed.
- Local dashboard (`qinglong-dashboard`): 龙头战法 + 全景视图 tabs, stock drawer
  with capital flow, financials, industry rank and an evidence-backed score.
- Agent skill (`SKILL.md`) that tells the model when and how to use each tool,
  including hard rules against fabricated data and buy/sell advice.
- Chinese user guide (`docs/USER_GUIDE.md`) and data-source matrix
  (`docs/DATA_SOURCES.md`).

**Requirements**

- Python 3.10+ and `uv`.
- An MCP-capable client.
- Your own data access. The bundled adapters use public Eastmoney/Tencent
  endpoints with per-IP limits; for guaranteed throughput use your own TDX,
  iFinD or Tushare plan.

**Honest limits**

- Seconds-delayed public data, not exchange-grade or Level-2.
- No news, announcements, order execution or target prices.
- Scores are rule-based observations with visible evidence, not return
  predictions.
- Research only. Not investment advice.

**Support**

Open an issue at https://github.com/niuheilong/stock-mcp-server. Refund policy
follows Agensi's 30-day rule.

## 中文备注（不上架，给牛哥看）

- 标题不要写“荐股”“稳赚”“AI 选股”，会触发平台合规风险；
- 卖点是“两层打通 + 证据可查 + 本地运行 + 数据自带”，不是“预测涨跌”；
- $1 的定位是“付费意愿测试”，文案里已明确“不是数据订阅”；
- 上架前把 `skill/SKILL.md` 的 frontmatter `description` 再压到 200 字符内，
  并确认 `license: MIT`；
- 若 Agensi 要求提供 demo，用 `docs/dashboard.png` + 一段 30 秒录屏即可。
