# HKEX 公告雷达 · 交接说明

> 状态时间：2026-11-08　｜　分支：`master`　｜　最新功能提交：可视化仪表盘　｜　测试：269 passed　｜　**路线图全部完成**

本文档面向第一次接手这个仓库的人。读完应能在 15 分钟内跑起来，并知道下一步该做什么。日常用法见 [README.md](README.md)，设计细节见 [架构设计](docs/superpowers/specs/2026-11-01-hkex-radar-architecture-design.md)。

## 1. 项目是什么

抓取港交所披露易（HKEXnews）每日公告 → 归一化 → 分诊 → 按事件族抽取事实 → 写入 SQLite → 生成日报、族简报与 P0/P1 告警。

明确不做：实时行情、买卖建议、非港交所公告、纯新闻摘要。

当前已跑通的闭环：

1. **全市场日报**：采集、归一、分诊、LLM/规则精读、评分、Markdown/JSON 日报。
2. **事件族专项**：NDR（回购/注销/发行）、资本动作（配售/供股/可转债）、停复牌（含交易所 HTML 通告）。每个族都能抽事实、写事件库、出决策简报。

## 2. 15 分钟接手

### 2.1 环境

- Python **3.11+**（Windows 上用 `python`，不要假设有 `python3`）。
- Git Bash / PowerShell 均可；命令示例按 Git Bash 写。

```bash
git clone https://github.com/michael2013cc-cmd/hksresearch.git
cd hksresearch
pip install httpx pydantic PyYAML pymupdf pytest

# 可选：配置 LLM。不配也能跑，自动降级为规则摘要
cp config/settings.example.yaml config/settings.yaml
export DEEPSEEK_API_KEY=...
# 或 MiniMax 国际版：编辑 settings.yaml 后 export MINIMAX_API_KEY=...
```

`config/settings.yaml` 已被 gitignore，只提交 `settings.example.yaml`。密钥只放环境变量，任何情况下不要写进仓库文件。

### 2.2 先验证，不联网

```bash
# 全量测试（约 3 秒，不触网；HTTP 用 MockTransport，LLM 用假客户端）
python -m pytest tests

# 用仓库自带的 590 条真实快照离线回放，不下载 PDF、不调 LLM
python -m hkexradar.run --date 2026-09-08 \
  --offline data/fixtures/2026-09-08.json --no-pdf --no-llm --limit 5
```

第二条命令应在 `reports/` 生成 `2026-09-08-hkex-daily.md` 与同名 `.json`。

Windows 终端若中文乱码，先设置：

```bash
export PYTHONIOENCODING=utf-8          # Git Bash
$env:PYTHONIOENCODING = "utf-8"        # PowerShell
```

### 2.3 跑一天真实数据

族分析脚本不负责抓公告列表，必须先有快照。首次运行：

```bash
# 1) 抓取当天公告快照（不下载 PDF 可加 --no-pdf；不调 LLM 加 --no-llm）
python -m hkexradar.run --date 2026-10-30 --no-pdf --no-llm

# 2) 再跑各族专项（脚本会自行下载/缓存 PDF 与 HTML）
PYTHONPATH=. python scripts/ndr_analysis.py --date 2026-10-30
PYTHONPATH=. python scripts/capital_analysis.py --date 2026-10-30
PYTHONPATH=. python scripts/trading_status_analysis.py --date 2026-10-30
```

`scripts/` 未安装为包，**所有脚本都要加 `PYTHONPATH=.`**。行情接口临时不可用时，NDR/资本脚本可加 `--no-market`。

## 3. 当前完成度

| 阶段 | 内容 | 状态 |
|---|---|---|
| P0 | 采集、归一、分诊、LLM 精读、评分、日报 | 已完成 |
| P0.1 | Analyzer 统一契约（事件/事实/证据） | 已完成 |
| P1 | SQLite 事件库、NDR 告警简报、hkex-radar 技能 | 已完成 |
| P2a | 资本动作分析器（配售/供股/可转债/合并） | 已完成 |
| P2b | 官方日行情、市值/成交额归一 | 已完成 |
| P3a | 停复牌（PDF 公司公告 + HTML 交易所通告） | 已完成 |
| P3b | 治理（董事/CFO/公司秘书/核数师/委员会） | 已完成 |
| P2c | 20 日 ADV 批量接入 | 已完成 |
| P3c | 交易（须予披露/关连） | 已完成 |
| P3d | 股息/分派 | 已完成 |
| P4 | 业绩/盈警 + 财务事实库 | 已完成 |
| P5 | 兜底清单、跨族日报、runner、links、备份、CI | 已完成 |

已验收基线：

- **261** 项测试全部通过。
- **2026-10-30 全链路**：runner 十步全部成功（七族 + 兜底清单 + 大事记 + 备份）；跨族大事记 454 事件（P0 21/P1 25），links 补链幂等；事件库备份 WAL 安全。
- **CI**：GitHub Actions（py3.10/3.11 矩阵：pytest + 密钥扫描 + fixture 离线回放冒烟）；`pyproject` 放宽至 >=3.10（实测通过）；新增 `data/fixtures/2026-10-30.json`（627KB 全天快照，覆盖七个新族的真实版式）。
- **可视化仪表盘**：`python scripts/dashboard.py` → 127.0.0.1:8321；按族分类（优先级排序）浏览当日事件、P0 跨族条、事件详情抽屉（facts 页码/引文/原文链接）；零新增依赖，只读库。
- **2026-10-30 交易族**：54 事件（32 标签命中 + 标题兜底，2 条表决结果公告跳过）；P0 = 順豐房託 VSA 建議出售（代价未定，真实缺失）+ 哈爾濱銀行出售 人民幣 929.57 億；P1 = 9（創輝珠寶 19.4 百萬收購 55%、兗礦美元 7.5 億上限修訂、哈工 4.248 億收購 51% 等）；分類抽查 ≥90% 正確，代价缺失均帶 warning（quiet 進展類 20 條不计失败）。
- **2026-10-30 股息族**：31 份命中 → 31 事件；P1×1 = 順豐房託中期股息較上期 -97%（VSA 出售連鎖，與特別分派 3.17 HKD 同結構）；股息率列 HKD 計價 7 條（AGX 1.40%、安碩中國 2.59%、中銀香港 0.57% 等），RMB/USD 留空；「有待公佈」金額 9 條顯式 warning。
- **2026-10-30 业绩族**：42 事件（37 有财务数字）；P0×2 盈警（02421 地产、08279 彩票，带原因句）；P1×6 全部真实（01030 +47%、01171 兗礦 +73%、03908 +125%、01528/08293 扭亏等）；表格切列垃圾与误判扭亏已修复并加免疫。
- **2026-10-30 停复牌**：15 份命中 → 12 个唯一事件，全部 P0；3 份交易所通告被同日同状态的公司公告去重；复牌日与原停牌日不再混淆。
- **2026-10-30 NDR**：128/128 份解析，分类与明细、回購金额、注销管道均落库。
- **2026-10-30 资本动作**：配售/供股/终止等事件出简报并写事件库。
- **2026-10-30 治理**：104 份命中 → 158 事件（含 34 份例行董事名单，P2）；P0 = 2 个核数师变动（01498 立信德豪辞任、02473 罗兵咸永道解聘，均带继任）、P1 = 6 个高管离任无继任（阳光 100 CFO 韓斌、天津银行董事长于建忠〔吴洪涛代行〕、中播数据行政总裁、南京熊猫总经理、有赞联席公司秘书、意力国际公司秘书），人员/生效日/继任/代行/分歧字段全部带原文引文与页码。
- **2026-10-29 / 10-28 行情**：主板约 16.8k 条、GEM 约 311 条，均可解析。

## 4. 目录地图

```
hkexradar/                     # 包本体
  collector.py                 # 披露易 titleSearchServlet 采集、快照读写、1000 行上限处理
  normalizer.py                # 多柜台代码、HTML 反转义、修订标记、去重
  triage.py                    # 按 config/routine_rules.yaml 剔除例常文件
  reader.py / llm.py           # LLM 精读与规则摘要降级
  scorer.py / reporter.py      # 评分与日报
  pipeline.py / run.py         # 全市场日报编排与 CLI
  pdf.py                       # PDF 下载、前 5 页抽取、免责声明清理、乱码判定
  htmltext.py                  # HTML 通告正文抽取（P3a）
  marketdata.py                # 主板/GEM 官方日行情、市值 proxy、20 日 ADV 批量抓取（P2c）
  store.py                     # SQLite：documents / events / facts / links / runs
  analyzers/
    base.py                    # Analyzer 协议 + AnalyzerEvent/Fact/Evidence
    ndr.py                     # NDR 事件族
    capital.py                 # 资本动作事件族
    trading_status.py          # 停复牌事件族
    governance.py              # 治理事件族（P3b）
    trading.py                 # 交易/关连事件族（P3c）
    dividend.py                # 股息/分派事件族（P3d）
    results.py                 # 业绩/盈警事件族（P4）
    digest.py                  # 跨族大事记（P5）
    dashboard.py               # 本地可视化仪表盘（P5）
    dashboard.html             # 仪表盘单页 UI
  ndr_brief.py                 # NDR 告警与简报
  capital_brief.py             # 资本动作告警与简报
  trading_status_brief.py      # 停复牌去重、P0 告警与简报
  governance_brief.py          # 治理去重、P0/P1 告警与简报
  trading_brief.py             # 交易分级告警与简报
  dividend_brief.py            # 股息削减告警、股息率与简报
  results_brief.py             # 业绩分级告警与简报

scripts/                       # 薄封装，必须 PYTHONPATH=.
  ndr_analysis.py
  capital_analysis.py
  trading_status_analysis.py
  governance_analysis.py
  trading_analysis.py
  dividend_analysis.py
  results_analysis.py
  unclassified_report.py       # 未路由公告清单（P5 兜底）
  daily_digest.py              # 跨族大事记 + links 补链（P5）
  run_daily.py                 # 每日全链路 runner + 备份 + runs 日志（P5）
  dashboard.py                 # 可视化仪表盘启动器（P5）
  fetch_fixture.py             # 把某天快照写入 data/fixtures/

config/
  settings.example.yaml        # LLM + 采集 + 日报参数
  routine_rules.yaml           # 分诊规则
  category_prior.yaml          # 类别先验
  analyzers/ndr.yaml           # NDR 告警阈值
  analyzers/capital.yaml       # 资本动作告警阈值
  analyzers/governance.yaml    # 治理告警阈值
  analyzers/trading.yaml       # 交易告警阈值
  analyzers/dividend.yaml      # 股息告警阈值
  analyzers/results.yaml       # 业绩告警阈值

tests/                         # 261 项，全部离线
data/fixtures/2026-09-08.json  # 9-08 全天快照（590 条）
data/fixtures/2026-10-30.json  # 10-30 全天快照（1124 条，覆盖七个事件族版式）
skills/hkex-radar/             # 可安装的 Qoder 技能（SKILL.md + 8 份参考手册）
.github/workflows/ci.yml       # CI：pytest + 密钥扫描 + 离线回放冒烟（py3.10/3.11）

data/raw/                      # gitignored：快照、PDF、HTML 缓存
data/cache/                    # gitignored：行情与 LLM 缓存
data/events.db                 # gitignored：事件库
reports/                       # gitignored：日报与族简报
```

## 5. 两条运行链路

### 5.1 全市场日报

`run.py` → `pipeline.run_day()`：

1. 实时抓取或读取 `--offline` 快照；实时抓取会写 `data/raw/<day>/announcements*.json`。
2. 归一化 → 分诊（剔例行件）→ 按类别先验与文件大小排序。
3. 下载前 N 份 PDF，抽取正文；有 LLM 时逐条精读，否则用规则摘要。
4. 评分：`final = 0.6 × magnitude + 0.4 × interest`；S≥80、A≥65、B≥50。
5. 写 `reports/YYYY-MM-DD-hkex-daily.md/.json`。

### 5.2 事件族专项

`scripts/<family>_analysis.py`：

1. 读取 `data/raw/<day>/announcements.json`。
2. `normalize_all()` 后用 `analyzer.matches()` 筛公告。
3. PDF 用 `pdf.download_pdf/extract_pages`；HTML 通告用 `htmltext`（P3a）。
4. `analyzer.analyze()` 产出 `AnalyzerResult`，事实带页码与原文引文。
5. `EventStore.add_result()` 按 `family` 幂等写库（同一 `news_id` 重跑会覆盖旧事件）。
6. 族简报做去重、告警排序，写 `reports/`。

## 6. 事件族契约（新增族照这个做）

```python
# hkexradar/analyzers/base.py
class Analyzer(Protocol):
    family: str
    def matches(self, ann) -> bool: ...
    def analyze(self, ann, text: str, ctx=None,
                pages: list[tuple[int, str]] | None = None) -> AnalyzerResult: ...
```

- `Announcement` 在 `models.py`：`news_id / primary_code / stock_name / published_at / title / doc_group / headline_tags / file_url / text_status ...`
- `AnalyzerEvent`：`family, type, code, news_id, effective_date, direction, materiality, confidence, summary, facts`
- `AnalyzerFact`：`key, value, unit, currency, evidence{page, quote}, confidence`
- 事实必须有原文引文；引文应能在抽取文本中找到，否则降置信度或丢弃。

现有事实键前缀：

| 事件族 | 典型键 |
|---|---|
| NDR | `buyback.shares`、`buyback.amount.HKD`、`pending.shares`、`shares.start/end`、`issued.new`、`cancelled.shares` |
| 资本动作 | `issue.shares`、`issue.price`、`proceeds.gross/net`、`ratio.existing/post`、`shares.outstanding`、`rights.acceptance_pct`、`rights.undersubscribed.shares` |
| 停复牌 | `status`、`status.source`、`status.timing`、`status.reason`、`status.note` |

事件库表：`documents`（公告）、`events`（事件）、`facts`（事实）、`links`（事件关联，**已建表但尚未写入**）、`runs`（运行记录，尚简化）。核心查询：

```bash
PYTHONIOENCODING=utf-8 python -c "
import sqlite3
con = sqlite3.connect('data/events.db')
for row in con.execute('''
  select e.code, e.type, e.summary, d.published_at
  from events e join documents d on d.news_id = e.news_id
  order by d.published_at desc limit 10'''):
    print(row)
"
```

## 7. 产物与命令速查

| 命令 | 产物 |
|---|---|
| `python -m hkexradar.run --date D` | `reports/D-hkex-daily.md/.json` |
| `PYTHONPATH=. python scripts/ndr_analysis.py --date D` | `reports/D-ndr-analysis.md`、`D-ndr-brief.md`、`D-ndr.json` |
| `PYTHONPATH=. python scripts/capital_analysis.py --date D` | `reports/D-capital-actions.md/.json` |
| `PYTHONPATH=. python scripts/trading_status_analysis.py --date D` | `reports/D-trading-status.md/.json` |
| `python -m pytest tests` | 155 项离线测试 |
| `python scripts/fetch_fixture.py D` | `data/fixtures/D.json`（把某天固化为可回放快照） |

## 8. 已知限制与坑

1. **披露易 API 单日最多返回 1,000 行**。繁忙日需要按时间窗拆两次再合并；采集层已有处理，改动时别退化成单次拉取。
2. **交易所通告是 HTML，不是 PDF**。日报链路只给 PDF 精读，会跳过 HTML（`text_status=skipped`）；停复牌族专门支持 HTML。
3. **PDF 只读前 5 页**（`extract_pages(max_pages=5)`）。长文件的关键条款可能在后面；需要全文时改参数并评估耗时。
4. **市值是 proxy**：`股本 × 收市价`，不是交易所官方市值；停牌/无成交用前收市价。H 股发行人的 NDR 股本可能只含 H 股，市值会低估。
5. **20 日 ADV 已接入（P2c）**：`fetch_history()` 批量抓分析日前 45 个日历日的行情缓存；ADV 截至前一日；窗口内假日自然缺席并在简报「数据质量」显式计数。
6. **天数窗口 ≠ 交易日窗口**：行情缓存按自然日文件，缺失日跳过；ADV 按最近 20 个有数据的交易日取。
7. **事件去重只做同日同代码同状态**；跨天「停牌 → 复牌」关联、`links` 表写入尚未实现。
8. **分类以标题为主、正文兜底**。标题含「進展/更新/指引」时不判复牌；这类规则改动必须补测试，否则容易把「繼續停牌」误判为利好。
9. **报告与原始数据不入库**：`data/raw`、`data/cache`、`reports`、`data/events.db` 全部 gitignore。新机器需要重新采集或自备快照。
10. **没有 CI**。提交前本地跑全量测试与密钥扫描。

## 9. 安全与数据纪律

- 密钥只放环境变量：`DEEPSEEK_API_KEY` / `MINIMAX_API_KEY`；`config/settings.yaml` 已 gitignore。
- 提交前扫描：
  ```bash
  git diff | grep -nE "sk-[A-Za-z0-9_-]{10,}" || echo "no key"
  git status --short
  ```
- 如果密钥曾经提交：先轮换密钥，再清理历史；只删文件不算解决。
- 不提交 PDF、行情缓存、事件库、报告；它们体积大且可重建。
- Git 身份：本仓库历史作者是 `qoder <qoder@local>`。新维护者请配置自己的身份；不要为提交去改全局 git config，可临时用：
  ```bash
  git -c user.name="Your Name" -c user.email="you@example.com" commit -m "..."
  ```

## 10. 下一步怎么做

> 阶段依赖与验收标准的完整视图见 [docs/ROADMAP.md](docs/ROADMAP.md)；可勾选的任务分解见根目录 [TODO.md](TODO.md)。本节只保留"下一项"的说明与固定流程。

### P3b 治理事件族（已完成，2026-11-08）

已实现 `hkexradar/analyzers/governance.py` + `governance_brief.py` + `scripts/governance_analysis.py`：

- 动作：辭任/解任/委任/調任/退任/續聘/重選/名單；复合公告每个变动一个事件。
- 告警：核数师辞任/解聘 P0；董事长/CEO/CFO/公司秘书离任无继任 P1；其余 P2。
- 抽取含别名映射（季蕾女士（「季女士」））、中文数字日期、代行、分歧确认、括号插入语与履历段免疫。
- 10-30 验收：104 份命中 → 158 事件；P0 = 01498 立信德豪辞任 + 02473 罗兵咸永道解聘；P1 = 韓斌(CFO)/于建忠(董事长，吴洪涛代行)/鄒藝峰(CEO)/胡大立(总经理)/鄭程傑(联席公司秘书)/廖翠芳(公司秘书)，全部带页码引文。
- 细节见 `references/governance-playbook.md`；改抽取规则前先过该手册第 5 节「免疫清单」。

### P2c 20 日 ADV（已完成，2026-11-08）

- `marketdata.fetch_history(start, end)`：日历日批量抓取（周末跳过、假日缺席、缓存优先），`adv_window(day)` 给出 45 日历日窗口（截至前一日），`adv_turnover(history, code)` 计算均值。
- NDR 简报新增「當日成交額/ADV」倍数；资本简报新增「募資/ADV(倍)」列；缺日在数据质量段显式计数。
- 10-30 实测：33 个交易日报价零缺失；家鄉互動当日成交额/ADV 14.6x 一眼可见异动；二次复跑 5.5 秒全走缓存。

### P3c 交易族（已完成，2026-11-08）

- `hkexradar/analyzers/trading.py` + `trading_brief.py` + `scripts/trading_analysis.py`：八种交易类型、上市规则分级（非常重大 P0 / 主要+關連 P1 / 其余 P2）、代价/本金/年度上限抽取（含「1,600萬元」单位换算、双笔本金求和、金额尾部货币词校验）。
- 进展/延迟/澄清类公告降 P2 且不算代价抽取失败；表决结果公告跳过。
- 10-30 验收：54 事件；P0×2（哈爾濱銀行 929.57 億出售、順豐房託 VSA 建議）；P1×9 全部人工核对正确。
- 已知缺口（表格化上限、复合公告拆分、代价/市值股本来源）见 `references/trading-playbook.md` §6。

### P3d 股息族（已完成，2026-11-08）

- `analyzers/dividend.py` + `dividend_brief.py` + `scripts/dividend_analysis.py`：EF001 标准表格 + A 股方案两类；每股口径统一换算；削减告警用事件库上期每股股息同比。
- 10-30 验收：31 事件；P1×1 = 順豐房託 -97%（VSA 连锁）；股息率列 HKD 计价 7 条，RMB/USD 留空不折算。
- 细节见 `references/dividend-playbook.md`。

### P4 业绩族（已完成，2026-11-08）

- `analyzers/results.py` + `results_brief.py` + `scripts/results_analysis.py`：盈警 P0 / 盈喜 P1 / 同比 ±30% 或扭亏 P1 / 其余 P2；收入、溢利、unit、同比（公告披露值，未按持续经营/全口径区分）。
- 抽取免疫：两种表格列序统一取首个小数列为同比、切列垃圾过滤、同比符号随动词、收入叙述句日期插入语回溯、扭亏判定收紧（解释句不算）。
- 10-30 验收：42 事件（37 有财务数字）；P0×2 盈警带原因句；P1×6 全部真实。
- 细节与已知缺口见 `references/results-playbook.md`。

### 下一项：P5（收尾）

1. **P5**：剩余内幕消息兜底（unclassified）、跨族日报（七族合并大事记）、定时任务、links 表启用、事件库备份。

### 新增一个事件族的固定流程（TDD）

1. 读 [架构设计](docs/superpowers/specs/2026-11-01-hkex-radar-architecture-design.md) 的族设计与 [决策口径](skills/hkex-radar/references/decision-rules.md)。
2. **先写失败测试**：`tests/test_<family>.py` 覆盖 `matches()`、分类、关键事实、证据页码、无正文降级。
3. 实现 `hkexradar/analyzers/<family>.py`；需要去重/告警就加 `hkexradar/<family>_brief.py`。
4. 加 `scripts/<family>_analysis.py`：读快照 → matches → PDF/HTML → analyze → `store.add_result` → 简报。
5. 阈值放 `config/analyzers/<family>.yaml`，代码只读配置。
6. 更新 README、`skills/hkex-radar/SKILL.md`、`references/decision-rules.md`、架构文档。
7. 同步用户级技能（可选）：
   ```bash
   cp -r skills/hkex-radar/. ~/.qoder/skills/hkex-radar/
   ```
8. 全量测试 → 密钥扫描 → 提交（小步、一族一提交）。

## 11. 排障

| 现象 | 处理 |
|---|---|
| `ModuleNotFoundError: hkexradar` | 脚本前加 `PYTHONPATH=.`，或在仓库根目录运行 |
| 中文输出乱码 | `export PYTHONIOENCODING=utf-8` |
| pytest 崩溃于 `pyreadline` / `collections.Callable` | 本机装的 pyreadline 在 Python 3.9+ 必崩（`pip uninstall pyreadline`），与本项目无关 |
| Python 3.10 报 `requires-python >=3.11` | 不用 `pip install -e .`，直接 `pip install httpx pydantic PyYAML pymupdf pytest` + `PYTHONPATH=.` 即可；3.10 实测 184 项全过 |
| `data/raw/<day>/announcements.json` 不存在 | 先跑 `python -m hkexradar.run --date <day> --no-pdf --no-llm` |
| 行情抓取失败/为空 | 加 `--no-market`；报告会标注未归一 |
| PDF 抽取 `unavailable` | 检查网络、文件是否为扫描件；单份失败只降级该条 |
| 同一天重跑很慢 | PDF/HTML 已缓存会跳过；删 `data/raw/<day>/pdf|html` 可强制刷新 |
| 事件库想重来 | 停进程后删 `data/events.db*`，下次运行自动建表 |
| `Author identity unknown` | 按第 9 节用 `git -c user.name=... -c user.email=... commit` |
| 测试通过但功能不对 | 测试只保证契约与解析；UI/报告类改动需用真实一天数据人工复核 |

## 12. 接手检查表

- [ ] `python -m pytest tests` → 184 passed。
- [ ] 离线回放命令能生成日报。
- [ ] 能说清「全市场日报」与「事件族专项」两条链路的区别。
- [ ] 知道族脚本依赖 `data/raw/<day>/announcements.json`，需要先采集。
- [ ] 知道密钥只放环境变量，提交前扫描。
- [ ] 读过 `skills/hkex-radar/references/decision-rules.md` 的 P0/P1 口径。
- [ ] 选定下一项（建议 P3b 治理），按 TDD 流程开新分支或直接小步提交。

## 13. 关键文档索引

| 文档 | 用途 |
|---|---|
| [README.md](README.md) | 安装、命令、各族用法、产物 |
| [HANDOFF.md](HANDOFF.md) | 本文档：接手、状态、限制、路线 |
| [架构设计](docs/superpowers/specs/2026-11-01-hkex-radar-architecture-design.md) | 事件族架构、表结构、阶段计划 |
| [SKILL.md](skills/hkex-radar/SKILL.md) | 给 AI 助手的使用流程与硬性护栏 |
| [decision-rules.md](skills/hkex-radar/references/decision-rules.md) | P0/P1 级别、公式、证据规则 |
| [taxonomy.md](skills/hkex-radar/references/taxonomy.md) | 14 大类、7 事件族、路由与标签陷阱 |
| [ndr-playbook.md](skills/hkex-radar/references/ndr-playbook.md) | NDR 表格结构与口径 |
| [capital-playbook.md](skills/hkex-radar/references/capital-playbook.md) | 配售/供股/可转债口径 |
