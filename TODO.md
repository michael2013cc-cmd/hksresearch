# 待办清单

> 按优先级排序，勾选即完成；每个任务都有明确的「完成标准」。
> 路线图的阶段划分与依赖关系见 [docs/ROADMAP.md](docs/ROADMAP.md)；接手与运行细节见 [HANDOFF.md](HANDOFF.md)。

## 0. 立即可做（P2c：20 日 ADV 接入，下一项）

- [ ] **`marketdata.fetch_history()`**：按日期区间循环抓取官方行情进缓存（`data/cache/market/quotes-*.json`），抓不到的日期跳过并在返回值中记录缺失。
  - 完成标准：`fetch_history(start, end)` 单测覆盖「首次抓取走网络、二次全走缓存、缺日降级」三个场景。
- [ ] **NDR 简报接入 ADV**：`scripts/ndr_analysis.py --no-market=false` 时取 20 日 ADV，简报新增「当日成交额 / ADV」倍数列。
  - 完成标准：低成交个股（当日成交额 ≫ ADV）在简报中一眼可见；`--no-market` 时列留空并标注未归一。
- [ ] **资本动作简报接入 ADV**：募资额/ADV 与募资额/当日成交额并排展示（分母口径写明）。
  - 完成标准：两列分母不同且有表头注释；测试覆盖 ADV 缺失时的降级。
- [ ] **交易日历策略落文档**：不猜假日，按日期循环抓取、缺失即缺席；写进 README 行情口径段。
  - 完成标准：README 有明确口径；连续 20 个日历日抓取在港股长假时行为可预期。
- [ ] **P2c 收尾**：全量测试 + 密钥扫描 + 文档（README/SKILL/decision-rules 数据缺口段）+ 一族一提交。
  - 完成标准：`pytest` 全绿；10-30 复跑两次验证缓存。

## 1. 事件族（按 ROADMAP 顺序）

### P3c 交易族（未覆盖族中量级最大，10-30 约 80 条）

- [ ] **拉样本定模式**：拉 3-5 天快照，筛 `須予披露/主要/非常重大/關連/持續關連/收購守則` 标签公告，下载代表性 PDF 归纳文本模式（先于写码）。
- [ ] **TDD 实现 `analyzers/trading.py`**：交易类型（收购/出售/财务资助/合营）、标的、代价、支付方式、关连方；代价/市值比率（P2b 市值，分母写明）。
- [ ] **告警分级**：非常重大 = P0；主要/关连 = P1；须予披露 = P2；阈值进 `config/analyzers/trading.yaml`。
- [ ] **脚本 + 简报 + playbook**：`scripts/trading_analysis.py`、`trading_brief.py`、`references/trading-playbook.md`。
- [ ] **验收**：10-30 人工核对 ≥90%；四项规模比率（资产/利润/收入/代价）只做「代价/市值」近似并显式标注「待 P4 财务基数」。

### P3d 股息族

- [ ] **TDD 实现 `analyzers/dividend.py`**：每股股息（中期/末期/特别）、总额、除净日、派付日、币种；跨期同比用 `store.latest_fact()`。
- [ ] **告警分级**：削减/取消 = P1；特别股息/例行 = P2；股息率 = 每股股息 ÷ 收市价（无行情留空）。
- [ ] **脚本 + 简报 + playbook + 验收 ≥90%**。

### P4 业绩 + 财务事实库

- [ ] **TDD 实现 `analyzers/results.py`**：季度/中期/末期业绩、盈警/盈喜；收入/利润/EPS/毛利率同比、指引句。
- [ ] **财务事实库**：按 code+key 跨期查询（events/facts 已支持），供 P3c 升级四项规模比率。
- [ ] **告警分级**：盈警 = P0；盈喜 = P1；利润同比超阈值（yaml）= P1；同比分母口径写明（持续经营 vs 全口径）。

### P5 收尾

- [ ] **兜底族**：未被路由的內幕消息写 `data/unclassified/YYYY-MM-DD.json`，每周人工归类回流（taxonomy 规则第 5 条，不静默丢弃）。
- [ ] **跨族日报**：合并七族当日大事记，主族优先级排序（停复牌 110 → … → 内幕 10）。
- [ ] **定时任务**：每日 HKT 22:00 左右自动跑全链路；失败显式告警不静默。
- [ ] **links 表启用**：停牌→复牌跨天关联、修订版→原公告挂链（表已建未写）。

## 2. 质量与基建（穿插做）

- [ ] **CI**：GitHub Actions——`pip install … && pytest` + 密钥扫描（`git diff | grep sk-`）+ 9-08 fixture 离线回放冒烟；PR 必绿。
- [ ] **fixture 补新**：`scripts/fetch_fixture.py` 补一个近期（P3c 开工前）全天快照，覆盖新公告版式；旧 fixture 保留做回归。
- [ ] **Python 版本声明**：`pyproject.toml` 声明 >=3.11 但本机 3.10.11 实测 184 项全过——确认后放宽 `>=3.10` 或 README 注明。
- [ ] **HTML 通告进日报**：日报链路对交易所 HTML 通告挂链接（正文抽取已由停复牌/治理族验证过）。
- [ ] **事件库自动备份**：每日跑完复制 `data/events.db` 到 `data/backup/`（随 P5 定时任务）。
- [ ] **README 状态区**：测试数、最新族、路线图链接（本次已加，后续每族完成时同步数字）。

## 3. 每日运维习惯（已可用，无需开发）

- [ ] 每日收盘后：`python -m hkexradar.run --date <day> --from-time 16:00`（可配 DEEPSEEK_API_KEY 提升摘要质量）
- [ ] 族简报按需：`governance_analysis.py` / `trading_status_analysis.py` / `capital_analysis.py` / `ndr_analysis.py`（均需 `PYTHONPATH=.`）
- [ ] Windows 终端乱码：`export PYTHONIOENCODING=utf-8`；事件库出错可删 `data/events.db*` 重建（快照与 PDF 缓存保留，重跑秒级）
- [ ] 提交纪律：测试全绿 + `git diff | grep sk-` 无泄漏 + 一族一提交

## 4. 已知限制备忘（不阻塞，改前先看 HANDOFF「已知限制与坑」）

- [ ] 披露易 API 单日 1000 行上限——采集层已双向分页，**不要**退化为单次拉取
- [ ] PDF 只读前 5 页，长公告关键条款可能遗漏（治理族实测摘要基本在前 3 页，暂可接受）
- [ ] 市值是 proxy（股本 × 收市价），H 股口径可能低估
- [ ] 标题分类为主：改 routine_rules/triage 规则必须补测试
