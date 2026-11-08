# 待办清单

> 按优先级排序，勾选即完成；每个任务都有明确的「完成标准」。
> 路线图的阶段划分与依赖关系见 [docs/ROADMAP.md](docs/ROADMAP.md)；接手与运行细节见 [HANDOFF.md](HANDOFF.md)。

## 0. 立即可做（P2c：20 日 ADV 接入）✅ 已完成（2026-11-08）

- [x] **`marketdata.fetch_history()`**：日历日批量抓取 + 周末跳过 + 缺日降级 + 缓存优先（5 项新测试）。
- [x] **NDR 简报接入 ADV**：新增「當日成交額/ADV」倍数（10-30 实测家鄉互動 14.6x 异动可见）。
- [x] **资本动作简报接入 ADV**：表格新增「募資/ADV(倍)」列；当日停牌时 ADV 列仍有效（不依赖当日行情）。
- [x] **交易日历策略落文档**：不猜假日、周末跳过、45 日历日窗口；README/SKILL/decision-rules 已写明。
- [x] **P2c 收尾**：193 项测试全绿；10-30 复跑两次验证缓存（5.5 秒）。

## 1. 事件族（按 ROADMAP 顺序）

### P3c 交易族 ✅ 已完成（2026-11-08）

- [x] **拉样本定模式**：10 份代表性 PDF，归纳代价/本金/年度上限/标的比例/支付方式模式。
- [x] **TDD 实现 `analyzers/trading.py`**：八种交易类型 + 上市规则分级 + 代价抽取（单位换算、双笔求和、货币词尾部校验）。
- [x] **告警分级**：非常重大 P0 / 主要+關連（非豁免）P1 / 其余 P2 / 理财一律 P2；进展类降 P2。
- [x] **脚本 + 简报 + playbook**：`trading_analysis.py`、`trading_brief.py`、`references/trading-playbook.md`。
- [x] **验收**：10-30 共 54 事件，P0×2、P1×9 全部人工核对正确；分类抽查 ≥90%；代价缺失带 warning；四项规模比率只做「代价/市值」近似并标注待 P4。

### P3d 股息族 ✅ 已完成（2026-11-08）

- [x] **TDD 实现 `analyzers/dividend.py`**：EF001 表格 + A 股方案两类；每股口径统一换算；除净/记录/派发日「有待公佈」留空。
- [x] **告警分级**：削减/取消（同比 ≥20%）= P1；特别分派/例行 = P2；股息率仅 HKD 计价计算。
- [x] **脚本 + 简报 + playbook**：`dividend_analysis.py`、`dividend_brief.py`、`references/dividend-playbook.md`。
- [x] **验收**：10-30 共 31 事件；P1×1 = 順豐房託中期股息 -97%（VSA 连锁，真实事件）；股息率 7 条正确、RMB/USD 留空。

### P4 业绩 + 财务事实库 ✅ 已完成（2026-11-08）

- [x] **TDD 实现 `analyzers/results.py`**：盈警/盈喜/季度/中期/末期/附属/营运数据；收入/溢利/同比/扭亏；两种表格列序与切列垃圾免疫。
- [x] **告警分级**：盈警 P0、盈喜 P1、同比 ±30% 或扭亏 P1；同比口径标注（公告披露值，未区分持续经营）。
- [x] **脚本 + 简报 + playbook**：`results_analysis.py`、`results_brief.py`、`references/results-playbook.md`。
- [x] **验收**：10-30 共 42 事件（37 有数字）；P0×2 盈警带原因句；P1×6 全部真实；EPS/毛利率与跨期落库同比记录为已知缺口。

### P5 收尾（**下一项**）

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
