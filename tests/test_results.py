from __future__ import annotations

from datetime import datetime

from hkexradar.analyzers.results import ResultsAnalyzer

# 文本取自 2026-10-30 披露易真实公告（节选，保留原句式）。

ANNUAL_NARRATIVE = (
    "IVP Holdings 截至二零二六年七月三十一日止年度全年業績公告 "
    "本集團截至2026年7月31日止年度的年度溢利約為9,505,000新加坡元，而截至2025年7月31日止年度則為虧損約1,130,000新加坡元。 "
    "收益由截至2025年7月31日止年度約12,228,924新加坡元減少至截至2026年7月31日止年度約11,949,017新加坡元，"
    "較去年同期減少約2.3%。"
)

A_SHARE_TABLE = (
    "海外監管公告 2026年第三季度報告 （除特别注明外，以人民币百万元列示） "
    "截至2026 年 9 月30 日止三个月比上年同期增减(%) 截至2026 年 9 月30 日止九个月比上年同期增减(%) "
    "营业收入 202,410 12.81 638,939 11.37 利润总额 126,237 17.82 324,217 11.96 净利润 103,946 13.86 "
    "扣除非经常性损益的净利润 102,110 12.5"
)

H_SHARE_TABLE = (
    "2026年第三季度報告 單位：千元 幣種：人民幣 "
    "營業總收入 34,070,195 27,972,906 28,012,181 21.63 "
    "營業收入 33,937,722 27,780,869 27,913,905 21.87 "
    "歸屬於上市公司股東的淨利潤 3,940,000 3,100,000 3,050,000 27.10"
)

PROFIT_WARNING = (
    "盈利警告本公司謹此知會本公司股東及潛在投資者，根據對本集團未經審核綜合管理賬目的初步審閱，"
    "預計本集團截至2026年9月30日止六個月將錄得虧損，而去年同期則錄得溢利。 "
    "預計虧損主要由於本集團物業項目之銷售收入減少以及應佔聯營公司虧損增加。"
)

PROFIT_HINT = (
    "盈利預喜董事會謹此知會本公司股東，根據對未經審核綜合管理賬目之初步審閱，"
    "預期本集團截至2026年9月30日止六個月之純利將較去年同期錄得顯著增幅不少於50%。 "
    "預期增幅主要由於集團主要產品銷量上升及毛利率改善。"
)

OPERATING_DATA = (
    "2026年三季度主要經營數據公告 本集團於截至2026年9月30日止三個月之水泥熟料銷量為3,400萬噸，"
    "較去年同期上升5.2%。"
)


def _ann(title="公告", tags=None):
    from hkexradar.models import Announcement
    return Announcement(
        news_id="1234567",
        primary_code="01234",
        stock_name="測試公司",
        published_at=datetime(2026, 10, 30, 9, 0),
        title=title,
        doc_group="公告及通告",
        headline_tags=list(tags or ["季度業績"]),
        category_label="公告及通告 - [" + "/".join(tags or ["季度業績"]) + "]",
        file_url="https://www1.hkexnews.hk/x.pdf",
    )


def _analyze(text, ann=None):
    analyzer = ResultsAnalyzer()
    return analyzer.analyze(ann or _ann(), text)


class TestMatches:
    def test_results_tags_match(self):
        assert ResultsAnalyzer().matches(_ann(tags=["中期業績"]))

    def test_title_matches_without_tag(self):
        assert ResultsAnalyzer().matches(_ann("截至2026年7月31日止年度全年業績公告", tags=["內幕消息"]))
        assert ResultsAnalyzer().matches(_ann("2026年第三季度報告", tags=["其他"]))

    def test_unrelated_no_match(self):
        assert not ResultsAnalyzer().matches(_ann("董事名單與其角色和職能", tags=["其他"]))


class TestAnnualNarrative:
    def test_profit_and_turnaround(self):
        result = _analyze(ANNUAL_NARRATIVE, _ann("截至二零二六年七月三十一日止年度全年業績公告",
                                                 ["末期業績"]))
        assert result.events
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "末期業績"
        assert facts["profit"] == "9505000"
        assert facts["currency"] == "新加坡元"
        assert facts["turnaround"] == "扭虧為盈"

    def test_revenue_yoy_from_narrative(self):
        result = _analyze(ANNUAL_NARRATIVE)
        facts = {f.key: f.value for f in result.events[0].facts}
        assert facts["revenue"] == "11949017"
        assert facts["revenue_yoy_pct"] == "-2.3"

    def test_turnaround_is_p1(self):
        result = _analyze(ANNUAL_NARRATIVE)
        assert result.events[0].materiality >= 70.0

    def test_evidence_quotes_in_text(self):
        result = _analyze(ANNUAL_NARRATIVE)
        for event in result.events:
            for fact in event.facts:
                assert fact.evidence.quote in ANNUAL_NARRATIVE


class TestAShareTable:
    def test_revenue_profit_and_yoy(self):
        result = _analyze(A_SHARE_TABLE, _ann("2026年A股第三季度報告",
                                              ["海外監管公告-營運業績最新情況"]))
        facts = {f.key: f.value for f in result.events[0].facts}
        assert facts["revenue"] == "202410"
        assert facts["revenue_yoy_pct"] == "12.81"
        assert facts["profit"] == "103946"
        assert facts["profit_yoy_pct"] == "13.86"
        assert facts["unit"] == "人民币百万元"

    def test_table_extraction_below_threshold_is_p2(self):
        result = _analyze(H_SHARE_TABLE, _ann("2026年第三季度報告"))
        facts = {f.key: f.value for f in result.events[0].facts}
        assert facts["revenue"] == "33937722"
        assert facts["revenue_yoy_pct"] == "21.87"
        assert facts["profit"] == "3940000"
        assert facts["unit"] == "千元"
        assert result.events[0].materiality < 70.0  # 净利 +27% 未达 30% 阈值

    def test_yoy_above_threshold_is_p1(self):
        text = ("2026年第三季度報告 單位：千元 幣種：人民幣 "
                "營業收入 10,000,000 40.00 歸屬於上市公司股東的淨利潤 2,000,000 35.00")
        result = _analyze(text, _ann("2026年第三季度報告"))
        assert result.events[0].materiality >= 70.0


class TestProfitWarning:
    def test_warning_is_p0_negative(self):
        result = _analyze(PROFIT_WARNING, _ann("盈利警告", tags=["盈利警告"]))
        event = result.events[0]
        assert event.type == "盈警"
        assert event.direction == "negative"
        assert event.materiality >= 90.0

    def test_reason_captured(self):
        result = _analyze(PROFIT_WARNING, _ann("盈利警告", tags=["盈利警告"]))
        facts = {f.key: f.value for f in result.events[0].facts}
        assert facts["reason"]


class TestProfitHint:
    def test_hint_is_p1_positive(self):
        result = _analyze(PROFIT_HINT, _ann("盈利預喜", tags=["盈利預喜"]))
        event = result.events[0]
        assert event.type == "盈喜"
        assert event.direction == "positive"
        assert 70.0 <= event.materiality < 90.0


class TestOperatingData:
    def test_no_financial_facts(self):
        result = _analyze(OPERATING_DATA, _ann("2026年三季度主要經營數據公告",
                                               ["海外監管公告-營運業績最新情況"]))
        event = result.events[0]
        assert event.type == "營運數據"
        facts = {f.key: f.value for f in event.facts}
        assert "revenue" not in facts
        assert event.materiality < 70.0
