# HKEX 公告雷达

抓取港交所每日全部公告，剔除例常文件，精读候选公告，按影响力排序生成 Markdown 日报。

**新接手先读 [HANDOFF.md](HANDOFF.md)**：包含当前完成度、两条运行链路、已知限制、下一阶段路线与 15 分钟验证步骤。

## 项目状态（2026-11-08）

- 测试 **253 passed**（全离线，1 秒级）｜ 最新：P4 业绩事件族
- **七个事件族全部实现**：NDR、资本动作、停复牌（P3a）、治理（P3b）、交易/关连（P3c）、股息（P3d）、业绩/盈警（P4）+ 20 日 ADV 归一（P2c）+ 全市场日报
- 下一项：**P5（收尾：兜底族 + 跨族日报 + 定时任务）**
- 路线图：[docs/ROADMAP.md](docs/ROADMAP.md) ｜ 待办清单：[TODO.md](TODO.md)

## 安装

无需安装包，直接使用系统 Python（`pyproject.toml` 声明 >=3.11，Python 3.10 实测全部测试通过，未用到 3.11 特有语法）：

```bash
pip install httpx pydantic PyYAML pymupdf pytest
```

PDF 文本用 PyMuPDF 抽取（比 Xpdf 自带的 `pdftotext` 更能处理港交所常用的 CID 字体）；抽取后若中文字符占比过低会判定为乱码并降级为规则摘要。

## 配置

```bash
cp config/settings.example.yaml config/settings.yaml
export DEEPSEEK_API_KEY=sk-...
```

不配 key 时自动降级为规则摘要（等同 `--no-llm`）。

MiniMax 国际版示例（`config/settings.yaml`）：

```yaml
llm:
  base_url: https://api.minimax.io/v1
  model: MiniMax-M3.1-Flash
  api_key_env: MINIMAX_API_KEY
  reasoning_effort: low   # low / max；low 约 5 秒/条，max 约 30 秒/条
```

```bash
export MINIMAX_API_KEY=sk-...
```

## 运行

```bash
# 实时抓取指定日期
python -m hkexradar.run --date 2026-09-08

# 离线回放冻结快照（不联网）
python -m hkexradar.run --date 2026-09-08 --offline data/fixtures/2026-09-08.json --no-pdf

# 只精读前 10 条
python -m hkexradar.run --date 2026-09-08 --limit 10
```

产物：`reports/YYYY-MM-DD-hkex-daily.md` 与同名 `.json`。Top 20 每条都标注具体发布时间，另附全部候选的发布时间时间线。每次实时抓取的原始响应快照保存在 `data/raw/YYYY-MM-DD/announcements*.json`，PDF 保存在同目录 `pdf/`。

## 翌日披露报表专项分析

只处理 `doc_group == "翌日披露报表"` 的公告，逐份解析 FF305 表格的股份变动、購回報告、庫存股份出售，按内容而非交易所标签分类：

```bash
PYTHONPATH=. python scripts/ndr_analysis.py --date 2026-10-30
```

产物：`reports/YYYY-MM-DD-ndr-analysis.md`（分类分布、回購金额、註銷、发行事件、全部明细）与同名 `.json`。PDF 并发下载（8 线程），解析逻辑在 `hkexradar/analyzers/ndr.py`，统一的事件/事实契约在 `hkexradar/analyzers/base.py`。

同一命令还会：

- 把每份公告写成 `documents` / `events` / `facts` 记录，落入 `data/events.db`（SQLite，已 gitignore）。每条事实带页码与原文引文，重复运行按 `news_id` 幂等覆盖，类型变化会清掉旧事件。
- 按 `config/analyzers/ndr.yaml` 的阈值生成 `reports/YYYY-MM-DD-ndr-brief.md`：稀释（发行股数/期初股本）、待註銷股本、回購强度、註銷强度；P0/P1 排序并附证据引文。
- `內資股轉H股` 与 `股份合併/資本重組` 视为非稀释类别，不触发稀释告警（总股本未变）。

```bash
# 调整告警阈值后重跑即可
cat config/analyzers/ndr.yaml

# 直接查事件库
sqlite3 data/events.db "select code,type,summary from events where substr(created_at,1,10)='2026-10-30'"
```

## 資本動作專項分析

掃描「公告及通告」中的配售、供股、認購、可換股、股份合併類公告，逐份抽取發行股數、價格、募資總額/淨額、發行前/後佔比、供股認購率與未獲認購股數：

```bash
PYTHONPATH=. python scripts/capital_analysis.py --date 2026-10-30
```

產物：`reports/YYYY-MM-DD-capital-actions.md` 與同名 `.json`；事件以 `family=capital` 寫入 `data/events.db`，事實帶頁碼與原文。

- 告警：攤薄（按發行前股本）≥10% 為 P0，5–10% 為 P1；供股認購率 <90% 為 P1。
- 「配售最多 X 股」標記為 `配售/認購（上限）`，比例按上限計算，避免把上限當成確定發行。
- 延遲寄發通函、澄清、條款調整歸入「其他命中」，不強行抽數字。
- 閾值在 `config/analyzers/capital.yaml`。

## 停復牌事件族（P3a）

掃描「公告及通告」中標籤為停牌/復牌/短暫停牌的公告，以及交易所發出的停復牌通告；同時處理 PDF 公司公告與 HTML 交易所通告：

```bash
PYTHONPATH=. python scripts/trading_status_analysis.py --date 2026-10-30
```

產物：`reports/YYYY-MM-DD-trading-status.md` 與同名 `.json`；事件以 `family=trading_status` 寫入 `data/events.db`，事實帶頁碼與原文。

- 分類：`停牌`、`短暫停牌`、`復牌`、`繼續停牌`。標題優先，正文兜底；「復牌進展/季度更新」不會誤判為復牌。
- 全部事件直接 P0；「繼續停牌」是延續既有停牌，不代表當日新停牌。
- 同日同代碼同狀態去重：公司公告優先於交易所通告；「繼續停牌」歸一到「停牌」分組；保留公司公告的同時，從交易所通告補齊缺失的生效時間。
- 生效時間優先取與當前狀態匹配的日期，例如復牌公告同時提到原停牌日與復牌日時，只取復牌日。
- HTML 交易所通告正文抽取後緩存於 `data/raw/YYYY-MM-DD/html/`；PDF 公司公告緩存於 `pdf/`。

## 治理事件族（P3b）

掃描「公告及通告」中治理標籤（更換董事/重要行政職能、更換審核/薪酬/提名委員會成員、更換公司秘書、更換核數師、董事名單）以及標題含辭任/解任/核數師的公告：

```bash
PYTHONPATH=. python scripts/governance_analysis.py --date 2026-10-30
```

產物：`reports/YYYY-MM-DD-governance.md` 與同名 `.json`；事件以 `family=governance` 寫入 `data/events.db`，每個變動一個事件（複合公告拆多事件），事實帶頁碼與原文。

- 動作分類：`辭任`、`解任`、`委任`、`調任`、`退任`、`續聘`、`重選`、`名單`。一句含多職務時，角色取動作詞之後最靠前者。
- 角色類：核數師、董事長、CEO（行政總裁/總經理等）、CFO（首席財務官/財務總監/總會計師等）、公司秘書（含聯席/董事會秘書）、董事、委員會成員。
- 告警：核數師辭任/解聘 = P0；董事長/CEO/CFO/公司秘書離任且同公告無繼任 = P1；其餘 = P2；董事名單為 P2 例行。
- 事實欄位：person、role、role_class、effective_date（支援阿拉伯與中文數字日期）、reason、has_successor、acting（代行安排）、disagreement（有無意見分歧）。
- 免疫常見陷阱：確認/致意段、履歷段歷史職務（180 天前日期）、括號插入語、「繼X辭任後」銜接語、句尾提及動作與謂語的區分（「獲委任為…以填補辭任後空缺」算委任不算辭任）。
- 閾值在 `config/analyzers/governance.yaml`；簡報去重按同日同代碼同人同動作同角色。

## 交易事件族（P3c）

掃描「公告及通告」中交易標籤（須予披露的交易、主要交易、非常重大收購或出售、關連交易、持續關連交易、收購守則相關）以及標題含主要交易/須予披露/關連的公告：

```bash
PYTHONPATH=. python scripts/trading_analysis.py --date 2026-10-30
```

產物：`reports/YYYY-MM-DD-trading.md` 與同名 `.json`；事件以 `family=trading` 寫入 `data/events.db`。

- 交易類型：收購/出售/財務資助/理財/證券投資/增資/租賃/持續關連協議；「投票表決結果」公告不建事件。
- 告警：非常重大收購或出售 = P0；主要交易/關連交易（非豁免）/收購守則 = P1；須予披露/持續關連/獲豁免 = P2；理財一律 P2；進展/延遲/澄清類公告降為 P2（程序性）。
- 事實欄位：consideration（代價/本金/年度上限，單位換算含「1,600萬元」類寫法）、currency、stake_pct、payment、interest_rate、classification。
- 規模比率：現階段只做「代價/市值(推算)」近似（分母為股本×收市價 proxy，股本取事件庫 NDR 期末股本）；資產/利潤/收入三項比率待 P4 財務基數。
- 已知缺口見 `references/trading-playbook.md` §6（表格化上限、複合公告拆分）。

## 股息事件族（P3d）

掃描「公告及通告」中股息標籤（股息或分派、股息或分派（公告表格））以及標題含股息/分派公告/利潤分配的公告：

```bash
PYTHONPATH=. python scripts/dividend_analysis.py --date 2026-10-30
```

產物：`reports/YYYY-MM-DD-dividend.md` 與同名 `.json`；事件以 `family=dividend` 寫入 `data/events.db`。

- 覆蓋 EF001 標準表格（發行人現金股息公告/集體投資計劃分派公告）與 A 股式利潤分配方案兩類。
- 事實欄位：dps（統一換算為每股，每10股 → ÷10）、currency、basis、dividend_type、nature、ex_date/record_date/payment_date/period_end、total_amount；「有待公佈」留空不猜。
- 告警：股息削減/取消（較事件庫上期每股股息降幅 ≥ 閾值，默認 20%）= P1；特別分派/例行宣派 = P2。
- 股息率 = 每股股息 ÷ 當日收市價，僅在計價幣種為 HKD 時計算；RMB/USD 不折算，列留空。
- 閾值在 `config/analyzers/dividend.yaml`；細節見 `references/dividend-playbook.md`。

## 業績事件族（P4）

掃描「公告及通告」中業績標籤（季度/中期/末期業績、盈利警告、盈利預喜、海外監管公告-營運業績、附屬公司的業績）以及標題含業績公告/季度報告/盈利警告的公告：

```bash
PYTHONPATH=. python scripts/results_analysis.py --date 2026-10-30
```

產物：`reports/YYYY-MM-DD-results.md` 與同名 `.json`；事件以 `family=results` 寫入 `data/events.db`。

- 告警：盈利警告 = P0；盈利預喜 = P1；溢利同比 ±30% 或扭虧/轉虧 = P1；其餘 = P2。
- 事實欄位：revenue/profit（金額+幣種+unit）、revenue_yoy_pct/profit_yoy_pct（公告披露值）、turnaround、reason（盈警/盈喜）；同比**未按持續經營/全口徑區分**，金額**未換算統一單位**，跨公司比較先看 unit。
- 抽取免疫：表格兩種列序（統一取行內首個帶小數的數為同比）、表格切列垃圾（個位數無小數丟棄）、同比符號隨動詞、敘述句日期插入語、扭虧判定收緊。
- 已知缺口見 `references/results-playbook.md` §6（EPS/毛利率、跨期落庫同比展示）。

## 每日全鏈路與跨族大事記（P5）

```bash
# 一條命令跑完全鏈路：日报 + 七族专项 + 兜底清单 + 跨族大事记 + 事件库备份
PYTHONIOENCODING=utf-8 PYTHONPATH=. python scripts/run_daily.py --date 2026-10-30

# 也可以单步
PYTHONPATH=. python scripts/daily_digest.py --date 2026-10-30        # 跨族大事记（含 links 补链）
PYTHONPATH=. python scripts/unclassified_report.py --date 2026-10-30 # 未路由公告清单
```

- `reports/YYYY-MM-DD-digest.md`：**跨族大事記**——七族当日事件合并，主族优先级排序（停復牌 110 → … → NDR 50），P0/P1 标记。
- 未被任何族路由的公告写 `data/unclassified/YYYY-MM-DD.json` 并列入大事记兜底清單——**不静默丢弃**，每周人工归类回流分诊规则。
- `populate_day_links` 补链：修訂版→原公告（revises）、復牌→最近停牌跨天关联（resumes），幂等可重跑。
- runner 把每步结果写入事件库 `runs` 表（counts + errors），失败不中断其余步骤；每日完成自动备份 `data/backup/events-<date>.db`（sqlite backup API，WAL 安全）。
- 定时任务见 `scripts/run_daily.py` 文件头注释（Windows 任务计划程序 / cron 示例）；CI（GitHub Actions）在 push/PR 时跑测试 + 密钥扫描 + fixture 离线回放冒烟。

## 可视化仪表盘（P5）

```bash
python scripts/dashboard.py            # 默认 127.0.0.1:8321，自动开浏览器
python scripts/dashboard.py --port 9000 --no-browser
```

- 零新增依赖（标准库 `http.server`），只读 `data/events.db` 与 `data/unclassified/`，不改动任何数据。
- 按事件族分类组织：**停復牌 110 → 交易 100 → 業績 90 → 資本動作 80 → 治理 70 → 股息 60 → NDR 50**，各族可折叠，表头显示 P0/P1/总数。
- 顶部概览卡（事件总数 / P0 / P1 / 覆盖族 / 未路由）+ **P0 必看跨族条**（红色 chip，点击直达详情）。
- 点击任意事件行 → 右侧抽屉展示**事实明细**（key/value/页码/原文引文）与披露易原文链接——所有族共用 `base.py` 证据契约。
- 日期下拉按库内日期倒序（跑完 `run_daily.py` 刷新即可看到新一天）；「當日報告」按钮直达日报 Markdown。
- 安全：仅绑定 127.0.0.1；`/report/` 白名单校验 + 目录穿越防护。

## 行情數據與市值/成交額歸一（P2b）

資本動作與 NDR 簡報默認會抓取港交所官方每日行情，把「募資額」「回購金額」換算成佔市值比例和當日成交額倍數：

```bash
PYTHONPATH=. python scripts/capital_analysis.py --date 2026-10-30
PYTHONPATH=. python scripts/ndr_analysis.py --date 2026-10-30

# 離線、或不想聯網時
PYTHONPATH=. python scripts/capital_analysis.py --date 2026-10-30 --no-market
```

- 行情來源：主機板 `https://www.hkex.com.hk/eng/stat/smstat/dayquot/dYYMMDDe.htm`，GEM `https://www.hkex.com.hk/eng/stat/smstat/dayquot/GEM/e_GYYMMDD.htm`。固定寬度兩行報價，代碼補齊 5 位，停牌行單獨標記。
- 快取：`data/cache/market/quotes-YYYY-MM-DD.json`（已 gitignore）。同一天重跑不重複下載；刪掉檔案可強制刷新。
- 市值(推算) = 股本 × 收市價（停牌或無成交時用前收市價）。這是代理指標，不是交易所官方市值。
- 股本優先序：公告明確披露的 `shares.outstanding` > 事件庫同/近日 NDR `shares.end`（僅當它不小於比例推算值）> 由 `ratio.existing` / `ratio.post` 反推 > 單獨 NDR 期末股本。
- 「募資/成交額」用當日成交額；低成交個股倍數會很大，只適合當日橫向對照，不能直接當成影響力結論。
- **20 日 ADV（P2c 已接入）**：`marketdata.fetch_history()` 按日曆日批量抓取分析日前 45 個日曆日（約 33 個工作日）的行情進緩存，計算截至**前一日**的 20 日平均成交額——「當日成交額/ADV」「募資/ADV」才是異動倍數。NDR 與資本簡報已接入；抓取不到的日期記錄缺失，不猜交易日曆（週末直接跳過，假日自然缺席）。二次運行全走緩存（秒級）。
- H 股發行人的 NDR 期末股本可能只涵蓋 H 股，市值可能低估；簡報的數據質量段會提示該口徑。

## 技能

`skills/hkex-radar/` 是可安装的 Qoder 技能（公告分类体系、NDR 操作手册、决策规则）。安装到用户级：

```bash
cp -r skills/hkex-radar ~/.qoder/skills/
```

安装后可用 `/hkex-radar` 触发，回答“昨天回购最多的三家公司”这类问题时按事件库 + 证据引文作答。

## 测试

```bash
python -m pytest -v
```

测试不触网：HTTP 用 `httpx.MockTransport`，LLM 用假客户端，全链路用 `data/fixtures/2026-09-08.json`（真实 590 条快照）回放。

## 处理链条

1. Collector：`titleSearchServlet` 单次拉取全天数据（`rowRange=1000`），失败指数退避重试。
2. Normalizer：多柜台代码拆分、HTML 反转义、修订版标记、按文件链接去重。
3. Triage：按 `config/routine_rules.yaml` 剔除月报表、ETF 交易资料等例常件，590 条压到约 121 条。
4. Reader：下载 PDF，PyMuPDF 抽前 5 页并去掉标准免责声明，LLM 输出摘要与事实；事实引文必须能在正文中原样找到，否则丢弃。
5. Scorer：`magnitude = 40×类别先验 + 20×规模 + 40×意外度`；`interest = 50×稀缺度 + 30×覆盖度 + 20×传播潜力`；`final = 0.6×magnitude + 0.4×interest`，S≥80、A≥65、B≥50、C<50。
6. Reporter：Markdown 日报 + JSON（含完整评分拆解与数据质量统计）。

详见 `../docs/superpowers/specs/2026-10-29-hkex-daily-radar-design.md`。
