from __future__ import annotations

from datetime import datetime

from hkexradar.analyzers.trading import TradingAnalyzer

# 文本取自 2026-10-30 披露易真实公告（节选，保留原句式）。

ACQUISITION = (
    "Chong Fai 創輝珠寶集團控股有限公司 （股份代號：8537） 主要及關連交易收購目標公司的55%已發行股本 "
    "於2026年10月30日（交易時段後），買方與賣方A及賣方B訂立買賣協議，本公司同意收購而賣方A及賣方B同意"
    "以合計代價19.4百萬港元出售銷售股份A及銷售股份B，合共佔目標公司已發行股本總額的55%。 "
    "代價基準 代價19.4百萬港元將於交割時由買方以現金支付予賣方A及賣方B。 "
    "經合併計算後，由於相關適用百分比率超過25%但少於100%，收購事項根據GEM上市規則第19章構成本公司一項主要交易。"
)

DISPOSAL = (
    "PRIME INTELLIGENCE 盈證國際控股有限公司 （股份代號：08379） 須予披露交易出售一間附屬公司之100%股權 "
    "根據出售協議，賣方同意出售，而買方同意購買出售公司之100%股權，現金代價為5,000,000 港元。 "
    "代價基準 出售事項之代價為5,000,000港元，由買方於完成日期以現金支付。 "
    "由於出售事項的一項或多項適用百分比率超過5%，但所有該等百分比率均低於25%，故出售事項構成本公司之須予披露交易。"
)

FINANCING = (
    "香港信貸集團有限公司 須予披露交易提供財務資助 "
    "根據新貸款協議，香港信貸已同意向借款人授出本金金額為10,000,000 港元之新貸款。 "
    "本金金額：10,000,000 港元 利率：每月1.5%（即年利率18.0%） 年期：自提款日期起計12 個月。"
)

WEALTH_PRODUCT = (
    "Tongdao Liepin 同道獵聘集團 須予披露交易認購理財產品 "
    "於2026年10月30日，本公司透過其全資附屬公司，向杭州銀行認購本金為人民幣160.0百萬元的添利寶結構性存款產品（認購事項）。 "
    "認購事項乃根據上市規則第14章須予披露交易。"
)

CC_EXEMPT = (
    "重續租賃協議 持續關連交易 "
    "年度上限下表載列重續租賃協議的年度上限：截至二零二七年四月三十日止六個月的年度上限 720,000 港元。 "
    "根據上市規則第14A章，訂立重續租賃協議及其項下擬進行的交易獲豁免遵守獨立股東批准規定。"
)

MAJOR_P0 = (
    "非常重大收購事項 本公司同意收購目標公司全部已發行股本，代價約為12.6億港元，將以發行承兌票據支付。 "
    "由於相關適用百分比率超過100%，故收購事項構成本公司之非常重大收購事項。"
)

NO_NUMBER = "澄清公告 有關傳媒報導，董事會確認並無須披露之未完成交易磋商。"


def _ann(title="公告", tags=None):
    from hkexradar.models import Announcement
    return Announcement(
        news_id="1234567",
        primary_code="01234",
        stock_name="測試公司",
        published_at=datetime(2026, 10, 30, 9, 0),
        title=title,
        doc_group="公告及通告",
        headline_tags=list(tags or ["須予披露的交易"]),
        category_label="公告及通告 - [" + "/".join(tags or ["須予披露的交易"]) + "]",
        file_url="https://www1.hkexnews.hk/x.pdf",
    )


def _analyze(text, ann=None):
    analyzer = TradingAnalyzer()
    return analyzer.analyze(ann or _ann(), text)


class TestMatches:
    def test_trading_tags_match(self):
        assert TradingAnalyzer().matches(_ann(tags=["主要交易"]))

    def test_title_matches_without_tag(self):
        ann = _ann("須予披露交易 - 購入上市證券", tags=["內幕消息"])
        assert TradingAnalyzer().matches(ann)

    def test_unrelated_no_match(self):
        ann = _ann("董事名單與其角色和職能", tags=["董事名單和他們的地位和作用"])
        assert not TradingAnalyzer().matches(ann)


class TestAcquisition:
    def test_core_facts(self):
        result = _analyze(ACQUISITION, _ann("主要及關連交易 收購目標公司的55%已發行股本",
                                            ["主要交易", "關連交易"]))
        assert result.events, "应抽出一个交易事件"
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "收購"
        assert facts["consideration"] == "19400000"
        assert facts["stake_pct"] == "55"
        assert facts["payment"] == "現金"
        assert facts["classification"] == "主要交易"

    def test_major_transaction_is_p1(self):
        result = _analyze(ACQUISITION, _ann(tags=["主要交易"]))
        assert result.events[0].materiality >= 70.0

    def test_evidence_quotes_in_text(self):
        result = _analyze(ACQUISITION)
        for event in result.events:
            for fact in event.facts:
                assert fact.evidence.quote in ACQUISITION


class TestDisposal:
    def test_disposal_facts(self):
        result = _analyze(DISPOSAL, _ann("須予披露交易出售一間附屬公司之100%股權"))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "出售"
        assert facts["consideration"] == "5000000"
        assert facts["stake_pct"] == "100"
        assert facts["classification"] == "須予披露"

    def test_disclose_transaction_is_p2(self):
        result = _analyze(DISPOSAL)
        assert result.events[0].materiality < 70.0


class TestFinancing:
    def test_loan_principal_and_rate(self):
        result = _analyze(FINANCING, _ann("須予披露交易提供財務資助"))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "財務資助"
        assert facts["consideration"] == "10000000"
        assert facts["interest_rate"] == "18.0"


class TestWealthProduct:
    def test_subscription_principal(self):
        result = _analyze(WEALTH_PRODUCT, _ann("須予披露交易認購理財產品"))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "理財"
        assert facts["consideration"] == "160000000"
        assert facts["currency"] == "人民幣"


class TestContinuingConnected:
    def test_exempt_with_annual_cap(self):
        result = _analyze(CC_EXEMPT, _ann("重續租賃協議", tags=["持續關連交易"]))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert facts["classification"] == "獲豁免"
        assert facts["consideration"] == "720000"
        assert event.materiality < 70.0


class TestVerySubstantial:
    def test_vsa_is_p0(self):
        result = _analyze(MAJOR_P0, _ann("非常重大收購事項", tags=["非常重大收購或出售"]))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert facts["classification"] == "非常重大收購或出售"
        assert facts["consideration"] == "1260000000"
        assert facts["payment"] == "承兌票據"
        assert event.materiality >= 90.0


SECURITY_PURCHASE = (
    "永義國際集團有限公司 須予披露交易購入上市證券 "
    "本公司透過宇榮（本公司之一間直接全資附屬公司）於2026年10月30日在公開市場"
    "購入合共2,900,000股百福股份，總購入價為2,795,000港元（未計及印花稅及相關費用）。 "
    "購入事項連同先前購入百福股份事項構成本公司之須予披露交易。"
)

COMPLETION = (
    "完成有關出售目標公司全部股權的主要及關連交易 "
    "本公司已於完成日期向買方移交出售公司之股權。"
)


class TestSecurityPurchase:
    def test_purchase_price_extracted(self):
        result = _analyze(SECURITY_PURCHASE, _ann("須予披露交易 - 購入上市證券"))
        event = result.events[0]
        facts = {f.key: f.value for f in event.facts}
        assert event.type == "證券投資"
        assert facts["consideration"] == "2795000"


class TestQuietTitles:
    def test_completion_notice_flags_quiet_warning(self):
        result = _analyze(COMPLETION, _ann("完成有關出售目標公司全部股權的主要及關連交易"))
        assert result.events
        assert any("進展/完成類公告" in w for w in result.warnings)


class TestNoNumbers:
    def test_clarify_yields_warning(self):
        result = _analyze(NO_NUMBER, _ann("澄清公告", tags=["收購守則相關"]))
        assert result.events == []
        assert result.warnings
