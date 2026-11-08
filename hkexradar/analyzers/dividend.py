from __future__ import annotations

import re

from .base import AnalyzerEvent, AnalyzerFact, AnalyzerResult, Evidence, quote_around

DIVIDEND_TAGS = {"股息或分派", "股息或分派（公告表格）"}

_TITLE_KEYWORDS = ("股息", "分派公告", "利潤分配")

# EF001 表格为「标签 + 值」连排；「有待公佈/不適用」不含数字，自然落空。
_P_DPS = re.compile(
    r"宣派股息每\s*(10\s*股|單位|股)\s*([\d.]+)\s*(港元|HKD|HK$|RMB|USD|人民幣|美元|人民幣元|元)"
)
_P_PLAN_DPS = re.compile(
    r"每\s*10\s*股派發現金紅利\s*(人民幣|港元|美元)?\s*([\d.]+)\s*元"
)
_P_PLAN_TOTAL = re.compile(r"共計派發現金紅利\s*(人民幣|港元|美元)?\s*([\d,.]+)\s*元")
_P_EX_DATE = re.compile(r"除淨日\s*(\d{4}年\d{1,2}月\d{1,2}日)")
_P_RECORD_DATE = re.compile(r"記錄日期\s*(\d{4}年\d{1,2}月\d{1,2}日)")
_P_PAYMENT_DATE = re.compile(r"股息派發日\s*(\d{4}年\d{1,2}月\d{1,2}日)")
_P_PERIOD_END = re.compile(r"宣派股息的報告期末\s*(\d{4}年\d{1,2}月\d{1,2}日)")
_P_TYPE = re.compile(r"股息類型\s*([^\s]{1,14})")
_P_NATURE = re.compile(r"股息性質\s*(普通股息|特別股息)")

_DATE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")


def _iso(text: str) -> str | None:
    match = _DATE.search(text)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    try:
        return f"{year:04d}-{month:02d}-{day:02d}"
    except ValueError:
        return None


def _normalized_type(raw: str) -> str:
    if "特別分派" in raw or "特別股息" in raw:
        return "特別分派"
    if "中期" in raw:
        return "中期"
    if "末期" in raw or "全年" in raw:
        return "末期"
    if "季度" in raw:
        return "第三季度" if "第三" in raw or "三季" in raw else "季度"
    if "月息" in raw:
        return "月息"
    return raw[:10] or "其他"


class DividendAnalyzer:
    family = "dividend"

    def matches(self, ann) -> bool:
        if ann.doc_group != "公告及通告":
            return False
        if set(ann.headline_tags or []) & DIVIDEND_TAGS:
            return True
        title = ann.title or ""
        return any(word in title for word in _TITLE_KEYWORDS)

    def analyze(self, ann, text: str, ctx=None,
                pages: list[tuple[int, str]] | None = None) -> AnalyzerResult:
        title = ann.title or ""
        facts: list[AnalyzerFact] = []
        warnings: list[str] = []

        dividend_type = self._type_of(title, text)
        dps, currency, basis = self._dps_of(text, title)
        if dps is None:
            warnings.append("未抽取到每股/每單位股息金額（可能有待公佈），需人工復核")

        if dps is not None:
            facts.append(self._fact("dps", dps, text, pages))
            if currency:
                facts.append(self._fact("currency", currency, text, pages))
            if basis:
                facts.append(self._fact("basis", basis, text, pages))

        nature = _P_NATURE.search(text)
        if nature:
            facts.append(self._fact("nature", nature.group(1), text, pages))

        for key, pattern in (("ex_date", _P_EX_DATE), ("record_date", _P_RECORD_DATE),
                             ("payment_date", _P_PAYMENT_DATE),
                             ("period_end", _P_PERIOD_END)):
            match = pattern.search(text)
            if match:
                iso = _iso(match.group(1))
                if iso:
                    facts.append(self._fact(key, iso, text, pages))

        plan_total = _P_PLAN_TOTAL.search(text)
        if plan_total:
            value = plan_total.group(2).replace(",", "")
            facts.append(self._fact("total_amount", value, text, pages))
            if plan_total.group(1) and not currency:
                facts.append(self._fact("currency", plan_total.group(1), text, pages))

        facts.append(self._fact("dividend_type", dividend_type, text, pages))

        special = any(
            fact.value == "特別股息" for fact in facts if fact.key == "nature"
        ) or dividend_type == "特別分派"
        materiality = 30.0 if special else 20.0

        summary = f"宣派股息（{dividend_type}）"
        if dps is not None:
            summary += f"：{basis or '每股'} {dps} {currency or ''}".rstrip()
        if plan_total:
            summary += f"，合計 {plan_total.group(2)} {plan_total.group(1) or ''}".rstrip()

        event = AnalyzerEvent(
            family=self.family,
            type=dividend_type,
            code=ann.primary_code,
            news_id=ann.news_id,
            direction="neutral",
            materiality=materiality,
            confidence=1.0 if dps is not None else 0.6,
            summary=summary,
            facts=facts,
        )
        return AnalyzerResult(analyzer=self.family, events=[event], warnings=warnings)

    # ---- 抽取 ----

    def _type_of(self, title: str, text: str) -> str:
        if "利潤分配" in title or "利潤分配" in text[:200]:
            if "前三季度" in title or "三季度" in title:
                return "第三季度"
            if "年度" in title or "末期" in title:
                return "末期"
            return "中期"
        match = _P_TYPE.search(text)
        if match:
            return _normalized_type(match.group(1))
        if "特別分派" in title:
            return "特別分派"
        if "中期" in title:
            return "中期"
        if "末期" in title or "年度" in title:
            return "末期"
        return "其他"

    def _dps_of(self, text: str, title: str) -> tuple[str | None, str | None, str | None]:
        del title  # 金额只从正文抽，标题里的「每股」多为描述
        match = _P_DPS.search(text)
        if match:
            basis_raw, value, currency = match.groups()
            basis = ("每10股" if "10" in basis_raw.replace(" ", "")
                     else "每單位" if "單位" in basis_raw else "每股")
            divisor = 10.0 if basis == "每10股" else 1.0
            return str(round(float(value) / divisor, 6)), currency, basis
        match = _P_PLAN_DPS.search(text)
        if match:
            return str(round(float(match.group(2)) / 10, 6)), match.group(1), "每10股"
        return None, None, None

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
