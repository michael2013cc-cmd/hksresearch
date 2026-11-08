from __future__ import annotations

from datetime import date

import pytest

from hkexradar.analyzers.governance import GovernanceAnalyzer

# 文本取自 2026-10-30 披露易真实公告（节选，保留原句式）。

CFO_RESIGN = (
    "Sunshine 100 China Holdings Ltd 陽光100中國控股有限公司 （股份代號：2608） "
    "首席財務官辭任陽光100中國控股有限公司（「本公司」）董事會（「董事會」）特此宣佈，"
    "韓斌先生（「韓先生」）已辭任本公司首席財務官職務，自2026年10月29日生效。 "
    "韓先生已確認，其與董事會之間並無分歧，且就其辭任一事，亦無其他事項需要提請本公司股東及聯交所注意。"
)

AUDITOR_REMOVAL = (
    "XXF GROUP 喜相逢集團控股有限公司 （股份代號：2473） 建議變更核數師 "
    "董事會建議解聘羅兵咸永道為本公司核數師，自股東於股東特別大會上通過相關普通決議案後生效。 "
    "建議解聘核數師 董事會現建議解聘羅兵咸永道為本公司核數師，惟須待股東於股東特別大會上通過普通決議案後，方可作實。 "
    "董事會強調，建議解聘並不反映對羅兵咸永道的誠信、專業勝任能力或其過往提供的審計服務質量有任何擔憂。 "
    "建議委任新核數師 董事會在審核委員會的建議下，建議委任國衛為本公司新核數師，以填補建議解聘後的臨時空缺。"
)

CHAIRMAN_RESIGN = (
    "BANK OF TIANJIN 天津銀行股份有限公司 （股份代號：1578） "
    "董事長辭任；建議委任執行董事；及選舉職工董事 "
    "1. 董事長辭任 天津銀行股份有限公司（「本行」）董事會近日收到于建忠先生的辭職申請，"
    "由於工作調整辭去本行董事長及執行董事職務。上述辭任自2026年10月30日生效。 "
    "經董事會審議批准，在董事會選舉下任董事長且其任職資格獲得核准前，由本行行長吳洪濤先生代行董事長職責。 "
    "2. 建議委任執行董事 董事會建議委任楊毅先生為本行第八屆董事會執行董事。"
)

CS_RESIGN_WITH_SUCCESSOR = (
    "FUTURE MACHINE LIMITED 未來機器有限公司 （股份代號：1401） "
    "變更公司秘書、授權代表及法律程式代理人 "
    "未來機器有限公司（「本公司」）董事會謹此宣佈，李燿匡先生已辭任本公司之公司秘書，"
    "自二零二六年十月三十日起生效。 "
    "董事會進一步宣佈，徐靜女士已獲委任為公司秘書、授權代表與法律程式代理人，自二零二六年十月三十日起生效。"
)

CEO_CHANGE = (
    "Yinsheng Digifavor 銀盛數惠數字有限公司 （股份代號：3773） 行政總裁變更 "
    "行政總裁退任 於其服務協議所載現任期屆滿後，關恒先生將不再擔任行政總裁職務，自二零二六年十一月二日起生效。 "
    "委任行政總裁 董事會欣然宣佈，肖蓉娟女士將獲委任為行政總裁，自二零二六年十一月二日起生效。"
)

INED_RESIGN = (
    "China CITIC Financial Asset Management 2799 獨立非執行董事辭任 "
    "中國中信金融資產管理股份有限公司的董事會收到陳遠玲女士的辭職函，"
    "陳女士因擔任本公司獨立非執行董事滿六年而辭去本公司獨立非執行董事職務，"
    "陳女士的辭任將自本公司股東會選舉產生的新任獨立非執行董事正式履職之日起生效。 "
    "陳女士已確認與董事會並無任何意見分歧。"
)

COMMITTEE_CHANGE = (
    "RENHENG 仁恒實業控股有限公司 （股份代號：3628） 提名委員會組成變動 "
    "自二零二六年十月三十日起，本公司提名委員會作出以下變動： "
    "(a) 獨立非執行董事兼提名委員會成員林家禮博士不再擔任提名委員會成員；及 "
    "(b) 執行董事廖麗娟女士已獲委任為提名委員會成員。"
)

BOARD_LIST = "X LIMITED X有限公司 （股份代號：1234） 董事名單及其角色與職能 董事會成員如下："

NO_CHANGE_CLARIFY = "Y LIMITED 澄清公告 茲澄清若干媒體報導。本公司確認並無需要披露之其他事宜。"


def _analyze(text: str, title: str = "公告"):
    analyzer = GovernanceAnalyzer()
    ann = _ann(title)
    return analyzer.analyze(ann, text)


def _ann(title="公告"):
    from hkexradar.models import Announcement
    from datetime import datetime
    return Announcement(
        news_id="1234567",
        primary_code="01234",
        stock_name="測試公司",
        published_at=datetime(2026, 10, 30, 9, 0),
        title=title,
        doc_group="公告及通告",
        headline_tags=["更換董事或重要行政職能或職責的變更"],
        category_label="公告及通告 - [更換董事或重要行政職能或職責的變更]",
        file_url="https://www1.hkexnews.hk/x.pdf",
    )


class TestMatches:
    def test_governance_tags_match(self):
        analyzer = GovernanceAnalyzer()
        assert analyzer.matches(_ann("隨意標題"))

    def test_title_resignation_matches_without_tag(self):
        analyzer = GovernanceAnalyzer()
        ann = _ann("首席財務官辭任")
        ann.category_label = "公告及通告 - [內幕消息]"
        assert analyzer.matches(ann)

    def test_title_auditor_matches_without_tag(self):
        analyzer = GovernanceAnalyzer()
        ann = _ann("建議變更核數師")
        ann.category_label = "公告及通告 - [其他]"
        assert analyzer.matches(ann)

    def test_circular_excluded(self):
        analyzer = GovernanceAnalyzer()
        ann = _ann("建議重選退任董事")
        ann.doc_group = "通函"
        assert not analyzer.matches(ann)

    def test_unrelated_title_no_match(self):
        analyzer = GovernanceAnalyzer()
        ann = _ann("董事及主要股東出售股份")
        ann.headline_tags = ["內幕消息"]
        ann.category_label = "公告及通告 - [內幕消息]"
        assert not analyzer.matches(ann)


class TestCfoResign:
    def test_single_event_with_core_facts(self):
        result = _analyze(CFO_RESIGN, "首席財務官辭任")
        assert len(result.events) == 1
        event = result.events[0]
        assert event.type == "辭任"
        facts = {fact.key: fact.value for fact in event.facts}
        assert facts["person"] == "韓斌"
        assert facts["role"] == "首席財務官"
        assert facts["effective_date"] == "2026-10-29"
        assert "has_successor" not in facts
        assert facts["disagreement"] == "無"

    def test_p1_alert_level(self):
        result = _analyze(CFO_RESIGN, "首席財務官辭任")
        event = result.events[0]
        assert event.materiality >= 70.0

    def test_evidence_quote_in_text(self):
        result = _analyze(CFO_RESIGN, "首席財務官辭任")
        for fact in result.events[0].facts:
            assert fact.evidence.quote in CFO_RESIGN


class TestAuditor:
    def test_removal_is_p0(self):
        result = _analyze(AUDITOR_REMOVAL, "建議變更核數師")
        out = [e for e in result.events if e.type == "解任"]
        assert out, "应抽出解任核数师事件"
        assert out[0].facts[0].evidence.quote in AUDITOR_REMOVAL
        facts = {fact.key: fact.value for fact in out[0].facts}
        assert facts["role"] == "核數師"
        assert facts["person"] == "羅兵咸永道"

    def test_appointment_of_new_auditor(self):
        result = _analyze(AUDITOR_REMOVAL, "建議變更核數師")
        types = [e.type for e in result.events]
        assert "委任" in types
        new = [e for e in result.events if e.type == "委任"][0]
        facts = {fact.key: fact.value for fact in new.facts}
        assert facts["person"] == "國衛"
        assert facts["role"] == "核數師"


class TestChairman:
    def test_chairman_resign_with_acting(self):
        result = _analyze(CHAIRMAN_RESIGN, "董事長辭任；建議委任執行董事；及選舉職工董事")
        events = result.events
        assert any(e.type == "辭任" for e in events)
        resign = [e for e in events if e.type == "辭任"][0]
        facts = {fact.key: fact.value for fact in resign.facts}
        assert facts["person"] == "于建忠"
        assert facts["role"] == "董事長"
        assert facts["acting"] == "吳洪濤"
        assert facts["effective_date"] == "2026-10-30"


class TestCompanySecretary:
    def test_resign_with_successor(self):
        result = _analyze(CS_RESIGN_WITH_SUCCESSOR, "變更公司秘書")
        assert any(e.type == "辭任" for e in result.events)
        assert any(e.type == "委任" for e in result.events)
        resign = [e for e in result.events if e.type == "辭任"][0]
        facts = {fact.key: fact.value for fact in resign.facts}
        assert facts["person"] == "李燿匡"
        assert facts["role"] == "公司秘書"
        assert facts["effective_date"] == "2026-10-30"
        appoint = [e for e in result.events if e.type == "委任"][0]
        appoint_facts = {fact.key: fact.value for fact in appoint.facts}
        assert appoint_facts["person"] == "徐靜"

    def test_resign_with_successor_is_p2(self):
        result = _analyze(CS_RESIGN_WITH_SUCCESSOR, "變更公司秘書")
        resign = [e for e in result.events if e.type == "辭任"][0]
        assert resign.materiality < 70.0


class TestCeoChange:
    def test_two_events(self):
        result = _analyze(CEO_CHANGE, "行政總裁變更")
        types = [e.type for e in result.events]
        assert "退任" in types
        assert "委任" in types
        outgoing = [e for e in result.events if e.type == "退任"][0]
        facts = {fact.key: fact.value for fact in outgoing.facts}
        assert facts["person"] == "關恒"
        assert facts["role"] == "行政總裁"
        assert facts["effective_date"] == "2026-11-02"
        incoming = [e for e in result.events if e.type == "委任"][0]
        in_facts = {fact.key: fact.value for fact in incoming.facts}
        assert in_facts["person"] == "肖蓉娟"


class TestInedResign:
    def test_cn_date_parsed(self):
        result = _analyze(INED_RESIGN, "獨立非執行董事辭任")
        assert result.events
        event = result.events[0]
        facts = {fact.key: fact.value for fact in event.facts}
        assert facts["person"] == "陳遠玲"
        assert facts["role"] == "獨立非執行董事"
        assert facts["reason"] == "任滿六年"


class TestCommittee:
    def test_member_change_two_events(self):
        result = _analyze(COMMITTEE_CHANGE, "提名委員會組成變動")
        types = [e.type for e in result.events]
        assert "退任" in types
        assert "委任" in types
        outgoing = [e for e in result.events if e.type == "退任"][0]
        facts = {fact.key: fact.value for fact in outgoing.facts}
        assert facts["person"] == "林家禮"


class TestBoardList:
    def test_routine_list_event(self):
        result = _analyze(BOARD_LIST, "董事名單及其角色與職能")
        assert len(result.events) == 1
        assert result.events[0].type == "名單"


class TestNoChange:
    def test_clarify_yields_warning_and_no_events(self):
        result = _analyze(NO_CHANGE_CLARIFY, "澄清公告")
        assert result.events == []
        assert result.warnings


class TestEvidence:
    def test_all_facts_have_quotes(self):
        for text, title in ((CFO_RESIGN, "首席財務官辭任"), (CEO_CHANGE, "行政總裁變更")):
            result = _analyze(text, title)
            for event in result.events:
                for fact in event.facts:
                    assert fact.evidence.quote, fact.key
                    assert fact.evidence.quote in text
