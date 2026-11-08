from __future__ import annotations

import re

from .base import AnalyzerEvent, AnalyzerFact, AnalyzerResult, Evidence, quote_around

TRADING_TAGS = {
    "須予披露的交易",
    "主要交易",
    "非常重大收購或出售",
    "關連交易",
    "持續關連交易",
    "收購守則相關",
}

_TITLE_KEYWORDS = ("主要交易", "須予披露", "關連交易", "持續關連", "非常重大", "收購守則")

# 交易类型按特异度排序：理财/贷款先于收购（「認購結構性存款」不是股权收购）；
# 增资先于出售（「增資之視作出售」的主行动是增资）。
_DEAL_TYPES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("理財", ("認購理財產品", "贖回理財產品", "結構性存款", "理財產品", "認購存款")),
    ("財務資助", ("財務資助", "貸款協議", "授出貸款", "授出本金", "提供貸款")),
    ("證券投資", ("購買上市證券", "買賣上市證券", "購入上市證券", "出售上市證券")),
    ("增資", ("增資",)),
    ("收購", ("收購事項", "收購", "買賣協議", "競拍", "購買股權")),
    ("出售", ("出售事項", "出售", "視作出售")),
    ("租賃", ("租賃協議", "重續租賃", "租賃物業")),
    ("持續關連協議", ("持續關連交易", "框架協議", "年度上限", "供應協議", "服務協議", "總代理協議")),
)

# 标题/标签直接指明持续关连性质时，不因正文提述「收購/出售」而误判。
_CC_TITLE_WORDS = ("年度上限", "持續關連", "框架協議", "總代理協議", "供應協議", "重續")
_CC_SUBSTANTIVE = ("收購", "出售", "認購理財", "財務資助", "貸款", "增資", "競拍")

# 「投票表決結果」公告只回填决议，不建交易事件。
_VOTE_RESULT_WORDS = ("投票表決結果", "表決結果")

# 上市规则分级按重要性排序（高 → 低）；獲豁免先于關連——「持續關連交易」
# 含「關連交易」子串，豁免状态优先于类别标签。
_CLASSIFICATIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("非常重大收購或出售", ("非常重大收購事項", "非常重大出售事項", "非常重大收購或出售")),
    ("主要交易", ("主要交易",)),
    ("獲豁免", ("獲豁免",)),
    ("關連交易", ("關連交易",)),
    ("須予披露", ("須予披露交易", "須予披露的交易", "須予披露事項")),
    ("持續關連", ("持續關連交易", "持續關連")),
    ("收購守則", ("收購守則",)),
)

_MATERIALITY = {
    "非常重大收購或出售": 100.0,
    "主要交易": 80.0,
    "關連交易": 70.0,
    "收購守則": 70.0,
    "須予披露": 40.0,
    "持續關連": 25.0,
    "獲豁免": 20.0,
}

_UNITS = {"百萬": 1e6, "千萬": 1e7, "萬": 1e4, "億": 1e8, "千": 1e3}

_CURRENCY_GROUP = r"(港元|人民幣|美元|人民元|元)?"
_UNIT_GROUP = r"(百萬|千萬|萬|億|千)?"
# 金额尾部必须有货币词——「年度上限…2026 年」这类年份语境才会被挡掉。
_CURRENCY_TAIL = r"(港元|人民幣|美元|人民元|元)"

# 代价：跳过分项（代價A/代價B），优先合计口径；币种可前可后。
_P_CONSIDERATION = re.compile(
    r"(?:合計|總|現金)?代價(?![AB])[^。\d]{0,6}?(?:約為|為|是|將為)?\s*(?:約)?\s*"
    + _CURRENCY_GROUP + r"\s*([\d,.]+)\s*" + _UNIT_GROUP + r"\s*" + _CURRENCY_TAIL
)
# 财务资助/理财的本金；币种同样可前可后。
_P_PRINCIPAL = re.compile(
    r"本金(?:金額)?[為是]?\s*(?:約)?\s*" + _CURRENCY_GROUP + r"\s*([\d,.]+)\s*"
    + _UNIT_GROUP + r"\s*" + _CURRENCY_TAIL
)
# 「本金金額分別為7.0百萬美元和6.0百萬美元」双笔合并口径。
_P_PRINCIPAL_TWO = re.compile(
    r"本金(?:金額)?分別為\s*" + _CURRENCY_GROUP + r"\s*([\d,.]+)\s*" + _UNIT_GROUP
    + r"\s*" + _CURRENCY_TAIL + r"\s*和\s*" + _CURRENCY_GROUP + r"\s*([\d,.]+)\s*"
    + _UNIT_GROUP + r"\s*" + _CURRENCY_TAIL
)
# 证券投资的「總購入價為2,795,000港元」。
_P_PRICE = re.compile(
    r"(?:總|合共|平均)?(?:購入價|購買價|收購價|買入價|買賣價)[為是約]?\s*(?:約)?\s*"
    + _CURRENCY_GROUP + r"\s*([\d,.]+)\s*" + _UNIT_GROUP + r"\s*" + _CURRENCY_TAIL
)
# 持续关连年度上限；表格化文本里锚词与数字可能隔很远。
_P_CAP = re.compile(
    r"(?:建議)?年度上限[^。；\d]{0,60}?" + _CURRENCY_GROUP + r"\s*([\d,.]+)\s*"
    + _UNIT_GROUP + r"\s*" + _CURRENCY_TAIL
)
# 标的股权比例：只认「股本/股權」上下文，「適用百分比率超過25%」不会误配。
_P_STAKE = re.compile(
    r"([\d.]+)\s*%\s*(?:的)?(?:已發行股本|股本總額|股權|股本)"
    r"|(?:已發行股本總額|股本總額|已發行股本)的\s*([\d.]+)\s*%"
)
_P_PAYMENT = re.compile(
    r"(?:以|由)[^。；]{0,10}?(現金|承兌票據|承兌匯票|新股份|發行股份|內部資源)"
)
_P_RATE = re.compile(r"年利率\s*([\d.]+)\s*%")


def _to_number(raw: str) -> float:
    return float(raw.replace(",", ""))


def _detect(patterns: tuple[tuple[str, tuple[str, ...]], ...], text: str) -> str | None:
    for label, words in patterns:
        if any(word in text for word in words):
            return label
    return None


def _amount(match: re.Match, number_group: int) -> tuple[float, str | None]:
    """从代价/本金匹配中取 (数值化金额, 币种)；币种可能在数字前或后。"""
    currency = match.group(number_group - 1) or match.group(number_group + 2)
    value = _to_number(match.group(number_group)) * _UNITS.get(match.group(number_group + 1) or "", 1)
    return value, currency


class TradingAnalyzer:
    family = "trading"

    def matches(self, ann) -> bool:
        if ann.doc_group != "公告及通告":
            return False
        if set(ann.headline_tags or []) & TRADING_TAGS:
            return True
        title = ann.title or ""
        return any(word in title for word in _TITLE_KEYWORDS)

    def analyze(self, ann, text: str, ctx=None,
                pages: list[tuple[int, str]] | None = None) -> AnalyzerResult:
        title = ann.title or ""
        if any(word in title for word in _VOTE_RESULT_WORDS):
            return AnalyzerResult(
                analyzer=self.family, warnings=["表決結果公告，只回填決議，不建交易事件"]
            )
        deal_type = self._deal_type(ann, text)
        if deal_type is None:
            return AnalyzerResult(
                analyzer=self.family, warnings=["未識別出交易類型，需人工復核原文"]
            )

        classification = self._classify(ann, text, deal_type)
        consideration, currency, evidence_quote = self._consideration(text, deal_type)
        facts: list[AnalyzerFact] = []
        if consideration is not None:
            facts.append(self._fact("consideration", str(int(consideration)), evidence_quote, pages))
            if currency:
                facts.append(self._fact("currency", currency, evidence_quote, pages))
        stake = _P_STAKE.search(text)
        if stake:
            value = stake.group(1) or stake.group(2)
            facts.append(self._fact("stake_pct", value, stake.group(0), pages))
        payment = _P_PAYMENT.search(text)
        if payment:
            facts.append(self._fact("payment", payment.group(1), payment.group(0), pages))
        rate = _P_RATE.search(text)
        if rate:
            facts.append(self._fact("interest_rate", rate.group(1), rate.group(0), pages))
        facts.append(self._fact("classification", classification, text[:200], pages))

        warnings = []
        if consideration is None:
            if self._is_quiet(ann.title or ""):
                warnings.append("進展/完成類公告，代價見先前公告")
            else:
                warnings.append("未抽取到代價/本金，需人工復核原文")

        event = AnalyzerEvent(
            family=self.family,
            type=deal_type,
            code=ann.primary_code,
            news_id=ann.news_id,
            direction="neutral" if deal_type in ("理財", "持續關連協議", "租賃") else "unclear",
            materiality=self._materiality(classification, deal_type, ann.title or ""),
            summary=self._summary(deal_type, classification, consideration, currency, stake),
            facts=facts,
        )
        return AnalyzerResult(analyzer=self.family, events=[event], warnings=warnings)

    # ---- 分类 ----

    def _deal_type(self, ann, text: str) -> str | None:
        title = ann.title or ""
        tags = set(ann.headline_tags or [])
        # 持续关连的标题/标签直接指明性质，正文提述「收購/出售」多为背景或业务描述。
        cc_by_title = any(word in title for word in _CC_TITLE_WORDS)
        cc_by_tag = "持續關連交易" in tags and not any(
            word in title for word in _CC_SUBSTANTIVE)
        if cc_by_title or cc_by_tag:
            return "持續關連協議"
        return _detect(_DEAL_TYPES, text)

    def _classify(self, ann, text: str, deal_type: str) -> str:
        # 理财类无论挂什么标签都按低风险处理。
        if deal_type == "理財":
            return "須予披露"
        for label, words in _CLASSIFICATIONS:
            tag_hit = label in (ann.headline_tags or []) if label in TRADING_TAGS else False
            if tag_hit or any(word in text for word in words):
                return label
        return "須予披露"

    def _materiality(self, classification: str, deal_type: str, title: str = "") -> float:
        if deal_type == "理財":
            return 20.0
        materiality = _MATERIALITY.get(classification, 40.0)
        # 进展/延迟/澄清是程序性公告，不改变交易实质；非常重大事项除外。
        if materiality < 100.0 and self._is_quiet(title):
            return min(materiality, 40.0)
        return materiality

    @staticmethod
    def _is_quiet(title: str) -> bool:
        """进展/完成/延迟类公告的代价在先前公告，缺失不算抽取失败。"""
        return any(word in title for word in
                   ("延遲", "延長", "進展", "補充", "澄清", "更新", "最新資料", "完成"))

    # ---- 数字抽取 ----

    def _consideration(self, text: str, deal_type: str) -> tuple[float | None, str | None, str]:
        """代价/本金/年度上限：按交易类型选抽取词，返回 (金额, 币种, 引文来源)。"""
        match = _P_CONSIDERATION.search(text)
        if match:
            value, currency = _amount(match, 2)
            return value, currency, match.group(0)
        if deal_type == "證券投資":
            match = _P_PRICE.search(text)
            if match:
                value, currency = _amount(match, 2)
                return value, currency, match.group(0)
        if deal_type in ("財務資助", "理財"):
            match = _P_PRINCIPAL_TWO.search(text)
            if match:
                first, _ = _amount(match, 2)
                second = (_to_number(match.group(6))
                          * _UNITS.get(match.group(7) or "", 1))
                value = first + second
                currency = match.group(1) or match.group(4) or match.group(5) or match.group(8)
                return value, currency, match.group(0)
            match = _P_PRINCIPAL.search(text)
            if match:
                value, currency = _amount(match, 2)
                return value, currency, match.group(0)
        if deal_type in ("持續關連協議", "租賃"):
            match = _P_CAP.search(text)
            if match:
                value = (_to_number(match.group(2))
                         * _UNITS.get(match.group(3) or "", 1))
                currency = match.group(1) or match.group(4)
                return value, currency, match.group(0)
        return None, None, ""

    def _summary(self, deal_type: str, classification: str, consideration: float | None,
                 currency: str | None, stake: re.Match | None) -> str:
        parts = [f"{deal_type}（{classification}）"]
        if consideration is not None:
            money = f"{int(consideration):,}"
            if currency:
                money = f"{currency} {money}"
            parts.append(f"代價 {money}")
        if stake:
            value = stake.group(1) or stake.group(2)
            parts.append(f"標的 {value}%")
        return "，".join(parts)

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
