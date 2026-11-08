from __future__ import annotations

import re

from .base import AnalyzerEvent, AnalyzerFact, AnalyzerResult, Evidence, quote_around

RESULTS_TAGS = {
    "季度業績", "中期業績", "末期業績", "盈利警告", "盈利預喜",
    "海外監管公告-營運業績最新情況", "附屬公司的業績",
}

_TITLE_KEYWORDS = ("業績公告", "季度報告", "中期報告", "中期業績", "盈利警告", "盈利預喜", "經營數據")

_UNITS = {"百萬": 1e6, "千萬": 1e7, "萬": 1e4, "億": 1e8, "千": 1e3}

# 叙述句：溢利/亏损（本期 + 上期对照可能同句）。
_P_PROFIT = re.compile(
    r"(?:溢利|利潤|淨利潤|純利|盈利)(?:約為|為)\s*(?:約)?\s*([\d,.]+)\s*(百萬|千萬|萬|億|千)?\s*"
    r"(新加坡元|港元|人民幣|美元|元)"
)
_P_LOSS = re.compile(r"(?:溢利|利潤|淨利潤|純利|盈利)?[^。；]{0,12}為虧損約?\s*([\d,.]+)")
# 叙述句：收益/收入。「減少至 截至2026年…止年度 約本期值」的日期插入语含数字，
# 窗口放寬到 40 字，靠「金额后必带币种」回溯定位本期值（排除年份 2026）。
_P_REVENUE = re.compile(
    r"(?:收益|收入)[^。；]{0,44}?(?:減少至|增加至|上升至|下跌至|為|約為)[^。；]{0,40}?"
    r"([\d,.]+)\s*(百萬|千萬|萬|億|千)?\s*(新加坡元|港元|人民幣|美元|元)"
)
# 同比：按句子归属（该句含收入词 → revenue_yoy；含溢利词 → profit_yoy）；方向随动词。
_P_YOY = re.compile(
    r"(?:較|比)(?:上年|去年|上年同期|去年同期)[^。；%]{0,10}?"
    r"(減少|下跌|下降|上升|增長|增加)(?:約)?\s*([\d.]+)%"
)
# A 股/H 股表格行：捕获整行数字段。列序有两种（本期/同比/累计/累计同比 与
# 本期/上年调整前/调整后/同比），统一取「第一个带小数点的数」为同比列。
_P_TABLE_REVENUE = re.compile(r"(?:營業收入|营业收入)\s+([\d,.]+(?:\s+[\d,.]+){1,4})")
_P_TABLE_TOTAL_REVENUE = re.compile(r"(?:營業總收入|营业总收入)\s+([\d,.]+(?:\s+[\d,.]+){1,4})")
_P_TABLE_PROFIT = re.compile(
    r"(?:歸屬於上市公司股東的淨利潤|归属于上市公司股东的净利润|淨利潤|净利润)\s+([\d,.]+(?:\s+[\d,.]+){1,4})"
)
_P_UNIT = re.compile(r"單位[:：]?\s*(千元|萬元|百萬元)|(?:以)(人民币百万元|人民幣百萬元|人民幣千元)列示")
_P_REASON = re.compile(r"主要(?:由於|是由于)([^。；]{5,70})")
_P_TURNAROUND_WORD = re.compile(r"扭虧為盈|由盈轉虧|轉虧為盈|由虧轉盈")


def _sentences(text: str) -> list[str]:
    parts = re.split(r"[。；]", text)
    return [part.strip() for part in parts if part.strip()]


def _scaled(raw: str, unit: str | None) -> str:
    value = float(raw.replace(",", ""))
    if unit:
        value *= _UNITS.get(unit, 1)
    return str(int(value)) if value == int(value) else str(value)


def _table_value_and_yoy(segment: str) -> tuple[str | None, str | None]:
    """表格行：第一个不带小数点的数为本期值，第一个带小数点的数为同比%。

    个位数且无小数的值（PDF 表格切列截断产物，如「淨利潤 2」）视为垃圾丢弃。
    """
    tokens = segment.split()
    value = next((token for token in tokens if "." not in token), None)
    yoy = next((token for token in tokens if re.fullmatch(r"-?\d+\.\d+", token)), None)
    if value and "." not in value:
        try:
            if int(value.replace(",", "")) < 10:
                return None, yoy
        except ValueError:
            return None, yoy
    return (value.replace(",", "") if value else None), yoy


class ResultsAnalyzer:
    family = "results"

    def matches(self, ann) -> bool:
        if ann.doc_group != "公告及通告":
            return False
        if set(ann.headline_tags or []) & RESULTS_TAGS:
            return True
        title = ann.title or ""
        return any(word in title for word in _TITLE_KEYWORDS)

    def analyze(self, ann, text: str, ctx=None,
                pages: list[tuple[int, str]] | None = None) -> AnalyzerResult:
        title = ann.title or ""
        result_type = self._type_of(ann, title, text)
        if result_type == "盈警":
            return self._warning_event(ann, text, pages, "盈警", "negative", 100.0)
        if result_type == "盈喜":
            return self._warning_event(ann, text, pages, "盈喜", "positive", 80.0)

        facts: list[AnalyzerFact] = []
        unit = self._unit_of(text)
        revenue, revenue_yoy, revenue_currency = self._extract_revenue(text)
        profit, profit_yoy, profit_currency = self._extract_profit(text)
        turnaround = self._turnaround_of(text)

        if revenue is not None:
            facts.append(self._fact("revenue", revenue, text, pages))
            if revenue_currency:
                facts.append(self._fact("currency", revenue_currency, text, pages))
            if revenue_yoy is not None:
                facts.append(self._fact("revenue_yoy_pct", revenue_yoy, text, pages))
        if profit is not None:
            facts.append(self._fact("profit", profit, text, pages))
            if profit_currency and profit_currency != revenue_currency:
                currency_key = "currency" if revenue_currency is None else "profit_currency"
                facts.append(self._fact(currency_key, profit_currency, text, pages))
            if profit_yoy is not None:
                facts.append(self._fact("profit_yoy_pct", profit_yoy, text, pages))
        if unit:
            facts.append(self._fact("unit", unit, text, pages))
        if turnaround:
            facts.append(self._fact("turnaround", turnaround, text, pages))

        if not any(fact.key in ("revenue", "profit") for fact in facts) \
                and result_type != "營運數據":
            return AnalyzerResult(
                analyzer=self.family,
                warnings=["未抽取到收入/溢利數字（可能為表格版式），需人工復核"],
            )

        materiality = self._materiality(result_type, profit_yoy, turnaround)
        direction = "neutral"
        if profit_yoy is not None and float(profit_yoy) <= 0:
            direction = "negative"
        elif profit_yoy is not None and float(profit_yoy) >= 30:
            direction = "positive"

        summary_parts = [result_type]
        if profit is not None:
            summary_parts.append(f"溢利 {profit}")
        if revenue is not None:
            summary_parts.append(f"收入 {revenue}")
        if profit_yoy is not None:
            summary_parts.append(f"同比 {profit_yoy}%")
        if turnaround:
            summary_parts.append(turnaround)
        if unit:
            summary_parts.append(f"單位 {unit}")

        event = AnalyzerEvent(
            family=self.family,
            type=result_type,
            code=ann.primary_code,
            news_id=ann.news_id,
            direction=direction,
            materiality=materiality,
            summary="，".join(summary_parts),
            facts=facts,
        )
        return AnalyzerResult(analyzer=self.family, events=[event])

    # ---- 分类 ----

    def _type_of(self, ann, title: str, text: str) -> str:
        tags = set(ann.headline_tags or [])
        if "盈利警告" in tags or "盈利警告" in title:
            return "盈警"
        if "盈利預喜" in tags or "盈利預喜" in title:
            return "盈喜"
        if "附屬公司的業績" in tags:
            return "附屬公司業績"
        if "中期業績" in tags:
            return "中期業績"
        if "末期業績" in tags:
            return "末期業績"
        if "季度業績" in tags:
            return "季度業績"
        if "海外監管公告-營運業績最新情況" in tags or "海外監管" in title:
            if "經營數據" in title or "經營數據" in text[:200]:
                return "營運數據"
            return "季度業績"
        if "季度報告" in title:
            return "季度業績"
        if "中期" in title:
            return "中期業績"
        if "全年業績" in title or "年度業績" in title or "末期" in title:
            return "末期業績"
        return "業績"

    @staticmethod
    def _unit_of(text: str) -> str | None:
        match = _P_UNIT.search(text)
        return match.group(1) or match.group(2) if match else None

    # ---- 数字抽取 ----

    def _extract_revenue(self, text: str) -> tuple[str | None, str | None, str | None]:
        for sentence in _sentences(text):
            if "收入" not in sentence and "收益" not in sentence:
                continue
            match = _P_REVENUE.search(sentence)
            if match:
                value = _scaled(match.group(1), match.group(2))
                yoy = self._yoy_of(sentence)
                currency = self._currency_of(match.group(3), sentence)
                return value, yoy, currency
        for pattern in (_P_TABLE_REVENUE, _P_TABLE_TOTAL_REVENUE):
            match = pattern.search(text)
            if match:
                value, yoy = _table_value_and_yoy(match.group(1))
                return value, yoy, None
        return None, None, None

    def _extract_profit(self, text: str) -> tuple[str | None, str | None, str | None]:
        for sentence in _sentences(text):
            if not any(word in sentence for word in ("溢利", "利潤", "淨利潤", "純利", "盈利")):
                continue
            match = _P_PROFIT.search(sentence)
            if match:
                value = _scaled(match.group(1), match.group(2))
                yoy = self._yoy_of(sentence)
                currency = self._currency_of(match.group(3), sentence)
                return value, yoy, currency
        match = _P_TABLE_PROFIT.search(text)
        if match:
            value, yoy = _table_value_and_yoy(match.group(1))
            return value, yoy, None
        return None, None, None

    @staticmethod
    def _yoy_of(sentence: str) -> str | None:
        match = _P_YOY.search(sentence)
        if not match:
            return None
        value = match.group(2)
        if match.group(1) in ("減少", "下跌", "下降"):
            value = f"-{value}"
        return value

    @staticmethod
    def _currency_of(currency: str | None, sentence: str) -> str | None:
        # 「元」是弱币种（人民币口语），句内注明人民币时升级。
        if currency == "元" and "人民幣" in sentence:
            return "人民幣"
        return currency

    @staticmethod
    def _turnaround_of(text: str) -> str | None:
        word = _P_TURNAROUND_WORD.search(text)
        if word:
            return word.group(0)
        # 叙述句对比结构：「本期溢利約為 X … 而上期則為虧損約 Y」；
        # 解释句（「上年同期虧損較大，拉低了淨利潤」）没有本期溢利数字，不算扭亏。
        for sentence in _sentences(text):
            if "虧損" in sentence and _P_PROFIT.search(sentence):
                return "扭虧為盈"
        return None

    def _materiality(self, result_type: str, profit_yoy: str | None,
                     turnaround: str | None) -> float:
        if turnaround in ("扭虧為盈", "由虧轉盈", "轉虧為盈", "由盈轉虧"):
            return 70.0
        if profit_yoy is not None:
            try:
                if abs(float(profit_yoy)) >= 30.0:
                    return 70.0
            except ValueError:
                pass
        if result_type in ("季度業績", "中期業績", "末期業績"):
            return 20.0
        return 15.0

    def _warning_event(self, ann, text: str, pages,
                       event_type: str, direction: str, materiality: float) -> AnalyzerResult:
        reason_match = _P_REASON.search(text)
        facts: list[AnalyzerFact] = []
        if reason_match:
            facts.append(self._fact("reason", reason_match.group(1).strip(), text, pages))
        loss = "虧損" in text or "減少" in text
        summary = f"{event_type}：預計{'虧損' if loss and event_type == '盈警' else '溢利變動'}"
        if reason_match:
            summary += f"，主要由於{reason_match.group(1).strip()[:40]}"
        event = AnalyzerEvent(
            family=self.family,
            type=event_type,
            code=ann.primary_code,
            news_id=ann.news_id,
            direction=direction,
            materiality=materiality,
            summary=summary,
            facts=facts,
        )
        return AnalyzerResult(analyzer=self.family, events=[event])

    def _fact(self, key: str, value: str, source: str,
              pages: list[tuple[int, str]] | None) -> AnalyzerFact:
        needle = source[:12] or value
        quote = quote_around(source, needle)
        page = None
        if pages and quote:
            page = next((number for number, content in pages if quote in content), None)
        return AnalyzerFact(
            key=key,
            value=value,
            evidence=Evidence(page=page, quote=quote),
            confidence=1.0,
        )
