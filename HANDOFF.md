# Qinglong 交接 — 2026-12-15（v6.0.4）

## 当前状态

- 仓库：`/Users/laoniu/Projects/qinglong-mcp`
- 分支：`feat/data-sources-dragon` 已合并 `main` 并 push；tag `v6.0.0` 已发布
- 版本：**6.0.4**（v6.0.3 + 常驻服务 + 默认 60s 自动刷新）
- Release：https://github.com/niuheilong/stock-mcp-server/releases/tag/v6.0.4
- 仪表盘：`http://127.0.0.1:8765`（`uv run qinglong-dashboard`）
- Agensi 回信：已发 `joeri.brons@agensi.io`（2026-12-12 01:59），承诺 2–3 周内提交

## v6.0.4 新增（12-15）

- 仪表盘用 launchd 常驻：`com.laoniu.qinglong-dashboard`（Login 自启 + 崩溃自拉）
- 页面默认勾选 60s 自动刷新；刷新按钮刷新当前页签
- `scripts/install-dashboard-agent.sh` 一键安装
- 12-15 上午实测：页面自动/手动刷新正常，数据为当日盘中

## v6.0.3 新增（12-14 实盘数据测试）

- 东财 clist 不稳定时，`get_market_top` 自动回退新浪排行（`source="sina"`，无行业字段）
- 区分「休市/盘前」与「交易日收盘后」：收盘后的接口失败不再误报为休市
- 摘要不再把“板块龙头”误标为“总龙头”；无总龙头时显示“最高板：…（暂无总龙头）”
- 连板梯队每列最多显示 8 只，超出显示“还有 N 只”，前 200 表更靠前
- 测试 54 项通过

## v6.0.2 新增

- `qinglong/shortterm.py`：14:30 快照归档、尾盘候选打分、隔夜/次日基准概率
- `qinglong-shortterm` CLI：`snapshot` / `candidates` / `base-rate`
- MCP 工具 `get_late_session_candidates`（明确标注“非预测、未回测”）
- `docs/SHORTTERM_RESEARCH.md`：T+1、成本、walk-forward 回测协议、6 周计划
- 测试 50 项通过

## v6.0.1 新增

- `qinglong/market_calendar.py`：深交所官方月历 + 时段时钟
- 休市/盘前/午休/收盘时，排行接口失败标 `MarketClosedError`，不再一律说“限流”
- 仪表盘顶部显示「休市（周末）/上午交易/已收盘」+ 最近交易日
- 周末 `前200成交` 显示 `—`，不再显示 0
- `get_industry_flow` 回退同花顺时带上当前时段说明
- 测试 39 项通过

## v6.0.0 新增

### 全景层 `qinglong/analysis.py`
- `get_macro_snapshot`：CPI / PPI / PMI / M2 / GDP（东财 datacenter）
- `get_industry_flow`：行业板块主力净流入/流出；东财限流时自动回退同花顺
- `get_stock_profile` / `get_financials` / `get_fund_flow` / `get_industry_rank`
- `get_stock_analysis`：行情 + 技术 + 资金 + 财报 + 行业地位 + 五维观察分 + 风险旗标
- `get_market_overview`：指数 20/60 日 + 宏观 + 行业资金流 + 情绪 + 龙头

### 观察分（evidence-backed）
趋势 30 / 资金 25 / 盈利 20 / 成长 15 / 估值 10；每维返回 score、证据、
风险旗标。明确不构成买卖建议。

### 仪表盘
- 两个页签：龙头战法 / 全景视图
- `/api/overview`（120s 缓存）
- 个股抽屉新增：5/10/20 日资金、最近 4 期财报、行业排名、观察分、风险
- 自动打开个股：`http://127.0.0.1:8765/?stock=600519`
- 全景直链：`http://127.0.0.1:8765/#overview`

### 文档
- `docs/USER_GUIDE.md`：完整中文使用手册（两层体系、每日流程、指标读法、数据源、FAQ）
- `README.md` / `docs/DATA_SOURCES.md` / `docs/DASHBOARD.md` / `skill/SKILL.md` 同步
- `docs/dashboard.png` 已换成 v6 全景截图

## 验证

```bash
python3 -m unittest discover -s tests      # 27 项通过
uv run qinglong-dashboard --no-open        # http://127.0.0.1:8765
```

实测（2026-12-12 下午）：
- 指数：上证 3629.10 -0.65%，MA20 3598.44（上方）；沪深300 -0.68%
- 宏观：CPI 0.6%、PPI 5.3%、PMI 49.4、M2 4.4%、GDP 4.6%
- 行业资金流（同花顺回退）：电池 +25.93 亿、电力 +23.71 亿；半导体 -100.77 亿
- 个股：茅台 73.8 中性偏强；宁德 50.6 中性；平安银行 49.0 中性

## 已知问题 / 注意

1. **东财 push2 会按 IP 限流**：本轮开发中 `push2.eastmoney.com/api/qt/clist/get`
   多次被重置。`push2ex`（涨停池）与 `push2his`（资金流）仍可用。
   - 影响：前 200 排行榜可能为空；行业排名降级为“只有行业名，无排名”。
   - 处置：等几分钟重试；行业资金流已自动回退同花顺（`source=10jqka`）。
2. 行业资金流两个来源口径不同，**不要混排或相加**；返回里 `source` 已标明。
3. 财报是年初至今累计口径（三季报 = 1–9 月）。
4. 沪深300 等指数 K 线必须用带前缀的 `symbol`（`sh000300`），本轮已修。
5. 仪表盘后台进程在 exec 会话结束时可能被杀；需要常驻时用 `nohup` 或 launchd。

## 下一步

1. ~~Claude Code 审核~~ 已完成：`REVIEW-6.0.0-claude.md`；两轮复审无新 P0。
2. ~~push / 合并 main / tag v6.0.0~~ 已完成。
3. Agensi 上架 `skill/SKILL.md`，分类 Trading & Investing，定价 **$1** 试水（文案见 `docs/AGENSI_LISTING.md`）。
4. 第二期适配器：TDX（pytdx）/ 同花顺 iFinD（可选、用户自付配额）。
5. 可选：板块晋级率、昨日涨停今日表现、龙虎榜。

## 接续方式

新 thread 第一句：`先读 /Users/laoniu/Projects/qinglong-mcp/HANDOFF.md，然后继续`

```bash
cd ~/Projects/qinglong-mcp
uv run qinglong-dashboard --no-open
```
