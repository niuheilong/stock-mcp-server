# Qinglong 5.1.0 — 夜间工作检查点

- 分支：`feat/data-sources-dragon`
- 提交：`676b890`（本地，**未 push**）
- 代码位置：`/Users/laoniu/Projects/qinglong-mcp`
- 完整 diff：`REVIEW-5.1.0.diff`

## 做了什么

1. **数据源适配层（BYO data）**
   - `qinglong/sources.py`：7 家数据源的覆盖/免费/付费/额度说明；`QINGLONG_SOURCE` 配置顺序；`get_data_sources()`。
   - `qinglong/eastmoney.py`：东方财富公开接口封装，含缓存、限速、重试、`QuotaError`。
   - `docs/DATA_SOURCES.md`：给用户自己选数据源的完整说明（东财/腾讯/新浪/通达信/同花顺/AKShare/Tushare）。

2. **5 个新分析工具**
   - `get_market_top`：每日前 200（涨幅/成交额/换手，主板/创业板/科创板/北交所）。
   - `get_limit_up_pool`：涨停池（连板数、首封/末封时间、封单额、炸板次数、行业）。
   - `get_dragon_leaders`：龙头战法评分（连板 30 + 板块 20 + 封单 20 + 首封 10 + 炸板 10 + 成交 10），按当日排名分总龙头/板块龙头/强势跟风/补涨。
   - `get_sector_strength`：基于涨停池的板块强度（涨停家数/最高板/封单）。
   - `get_market_sentiment`：涨停/跌停/炸板家数、炸板率、最高连板、0-100 热度。

3. **Skill / 文档 / 元数据**
   - `skill/SKILL.md`：数据源说明 + 龙头战法工作流 + 风险规则。
   - `README.md`：新工具表、数据源说明、示例。
   - `glama.json` / `pyproject.toml`：5.1.0，工具清单。

## 验证

- `python3 -m unittest discover -s tests`：9 项全部通过。
- `uv run` 冒烟测试（2026-12-11 数据）：
  - 全市场 5,935 只；涨停 57、跌停 6、炸板 15（炸板率 20.8%），最高 5 板，热度 68「偏暖」。
  - 总龙头：西安饮食（5 板，酒店餐饮，09:25 首封，0 炸板）。
  - 板块龙头：峨眉山Ａ（3 板，旅游及景）、浙大网新（2 板，IT 服务）。

## 没做什么（等你确认）

- **没有 push**，也没有合并 main。你 review 后执行：
  ```bash
  cd ~/Projects/qinglong-mcp
  git push -u origin feat/data-sources-dragon
  # 或合并到 main 后再 push
  ```
- 通达信（pytdx）和同花顺（iFinD）只写了文档，适配器还没实现（第二期）。
- `uv.lock` 是本地 `uv sync` 生成的，未提交。

## 下一步

1. 你 review diff；确认后 push。
2. 第二期：TDX / iFinD 可选适配器。
3. Agensi 上架：用 `skill/SKILL.md`，定价 **$1** 试水（等系统 merge 后提交）。
