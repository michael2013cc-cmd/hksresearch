from __future__ import annotations

from datetime import datetime

from hkexradar.analyzers.dividend import DividendAnalyzer

# 文本取自 2026-10-30 披露易真实公告（EF001 表格与 A 股方案，节选保留原句式）。

FORM_INTERIM = (
    "股票發行人現金股息公告 發行人名稱中國冶金科工股份有限公司 股份代號 01618 "
    "公告標題截至2026年6月30日止六個月的中期股息 公告日期 2026年10月30日 公告狀態新公告 "
    "股息信息 股息類型中期（半年期） 股息性質普通股息 財政年末 2026年12月31日 "
    "宣派股息的報告期末 2026年6月30日 宣派股息每10 股0.56 RMB "
    "股東批准日期 2026年6月29日 派息金額及公司預設派發貨幣有待公佈 匯率有待公佈 "
    "除淨日有待公佈 記錄日期有待公佈 股息派發日有待公佈"
)

FORM_ETF = (
    "集體投資計劃現金股息公告 金融工具集體投資計劃 產品名稱 Global X 標普 500 備兌認購期權主動型 ETF "
    "股份代號 03415 多櫃檯股份代號及貨幣股份代號貨幣 09415 USD "
    "公告標題公告 - 股息或分派 公告日期 2026年10月28日 公告狀態新公告 "
    "股息信息 股息類型其他月息 股息性質普通股息 財政年末不適用 宣派股息的報告期末不適用 "
    "宣派股息每單位 1.1 HKD 單位持有人批准日期不適用 "
    "派息金額及公司預設派發貨幣每單位 1.1 HKD 匯率 HKD 1 : HKD 1 "
    "除淨日 2026年11月20日 為符合獲取股息分派而遞交證券轉讓之最後時限（香港時間） 有待公佈 "
    "暫停辦理單位過戶登記手續之日期不適用 記錄日期 2026年11月23日 股息派發日 2026年11月27日"
)

PLAN_A_SHARE = (
    "關於2026年中期利潤分配方案的公告 "
    "本公司制定2026年中期利潤分配方案，具體如下：公司擬向全體股東每10股派發現金紅利人民幣0.56元（含稅）。 "
    "以目前公司總股本20,691,619,170 股扣除上述已回購股份後的股本20,368,879,663 股為基數測算，"
    "共計派發現金紅利人民幣114,065,726.1元。 "
    "本公司將就與該股息分配方案有關的派發日期、暫停辦理股份過戶登記手續日期、記錄日期適時另行公告。"
)

FORM_SPECIAL = (
    "集體投資計劃現金股息公告 發行人名稱順豐房地產投資信託基金 股份代號 02191 "
    "公告標題有關順豐物流控股有限公司的全部已發行股份的建議非常重大出售事項的建議特別分派及關連人士交易 "
    "公告狀態新公告 股息信息 股息類型其他特別分派 股息性質特別股息 "
    "宣派股息每單位有待公佈 除淨日有待公佈 記錄日期有待公佈 股息派發日有待公佈"
)

FORM_Q3 = (
    "股票發行人現金股息公告 發行人名稱中銀香港（控股）有限公司 股份代號 02388 "
    "公告標題 2026年度第三次中期股息及暫停辦理股份過戶登記手續 公告狀態新公告 "
    "股息類型第三季度股息 股息性質普通股息 宣派股息每股 0.672 港元 "
    "除淨日 2026年11月12日 記錄日期 2026年11月14日 股息派發日 2026年11月27日"
)


def _ann(title="公告 - 股息或分派", tags=None):
    from hkexradar.models import Announcement
    return Announcement(
        news_id="1234567",
        primary_code="01618",
        stock_name="測試公司",
        published_at=datetime(2026, 10, 30, 9, 0),
        title=title,
        doc_group="公告及通告",
        headline_tags=list(tags or ["股息或分派（公告表格）"]),
        category_label="公告及通告 - [" + "/".join(tags or ["股息或分派（公告表格）"]) + "]",
        file_url="https://www1.hkexnews.hk/x.pdf",
    )


def _analyze(text, ann=None):
    analyzer = DividendAnalyzer()
    return analyzer.analyze(ann or _ann(), text)


class TestMatches:
    def test_dividend_tags_match(self):
        assert DividendAnalyzer().matches(_ann(tags=["股息或分派"]))

    def test_title_matches_without_tag(self):
        ann = _ann("宣派2027財年之現金股息", tags=["內幕消息"])
        assert DividendAnalyzer().matches(ann)

    def test_unrelated_no_match(self):
        ann = _ann("董事名單與其角色和職能", tags=["董事名單和他們的地位和作用"])
        assert not DividendAnalyzer().matches(ann)


class TestFormInterim:
    def test_core_facts(self):
        result = _analyze(FORM_INTERIM, _ann("截至2026年6月30日止六個月的中期股息"))
        assert result.events
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "中期"
        assert facts["dps"] == "0.056"
        assert facts["currency"] == "RMB"
        assert facts["basis"] == "每10股"
        assert facts["period_end"] == "2026-06-30"

    def test_pending_dates_left_blank(self):
        result = _analyze(FORM_INTERIM)
        facts = {f.key: f.value for f in result.events[0].facts}
        assert "ex_date" not in facts
        assert "payment_date" not in facts

    def test_routine_is_p2(self):
        result = _analyze(FORM_INTERIM)
        assert result.events[0].materiality < 70.0


class TestFormEtf:
    def test_monthly_distribution_with_dates(self):
        result = _analyze(FORM_ETF, _ann("公告 - 股息或分派"))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert facts["dps"] == "1.1"
        assert facts["currency"] == "HKD"
        assert facts["basis"] == "每單位"
        assert facts["ex_date"] == "2026-11-20"
        assert facts["record_date"] == "2026-11-23"
        assert facts["payment_date"] == "2026-11-27"


class TestPlanAShare:
    def test_cash_dividend_plan(self):
        result = _analyze(PLAN_A_SHARE, _ann("關於2026年中期利潤分配方案的公告",
                                             ["股息或分派"]))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "中期"
        assert facts["dps"] == "0.056"
        assert facts["currency"] == "人民幣"
        assert facts["total_amount"] == "114065726.1"

    def test_evidence_quotes_in_text(self):
        result = _analyze(PLAN_A_SHARE)
        for event in result.events:
            for fact in event.facts:
                assert fact.evidence.quote in PLAN_A_SHARE


class TestSpecial:
    def test_special_distribution(self):
        result = _analyze(FORM_SPECIAL, _ann("建議特別分派"))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "特別分派"
        assert facts["nature"] == "特別股息"


class TestQ3:
    def test_per_share_hkd(self):
        result = _analyze(FORM_Q3, _ann("2026年度第三次中期股息"))
        facts = {f.key: f.value for f in result.events[0].facts}
        assert facts["dps"] == "0.672"
        assert facts["currency"] == "港元"
        assert facts["basis"] == "每股"
        assert facts["ex_date"] == "2026-11-12"


class TestEvidence:
    def test_all_facts_have_quotes(self):
        for text in (FORM_INTERIM, FORM_ETF, FORM_Q3):
            result = _analyze(text)
            for event in result.events:
                for fact in event.facts:
                    assert fact.evidence.quote in text
