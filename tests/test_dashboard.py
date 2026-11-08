from __future__ import annotations

import json
from datetime import datetime

import pytest

from hkexradar.analyzers.base import AnalyzerEvent, AnalyzerFact, AnalyzerResult, Evidence
from hkexradar.dashboard import (
    available_dates,
    build_day_payload,
    event_detail,
)
from hkexradar.models import Announcement
from hkexradar.store import EventStore


def _announcement(news_id="n1", code="00700", day="2026-10-30") -> Announcement:
    published = datetime.fromisoformat(f"{day}T09:30:00")
    return Announcement(
        news_id=news_id,
        primary_code=code,
        stock_name="測試公司",
        published_at=published,
        title="測試公告",
        doc_group="公告及通告",
        headline_tags=["內幕消息"],
        category_label="公告及通告 - [內幕消息]",
        file_url=f"https://example.test/{news_id}.pdf",
    )


def _event(family="trading_status", type_="停牌", news_id="n1", code="00700",
           materiality=100.0, summary="測試摘要") -> AnalyzerResult:
    fact = AnalyzerFact(key="status", value=type_,
                        evidence=Evidence(page=1, quote="原文引文"))
    event = AnalyzerEvent(
        family=family,
        type=type_,
        code=code,
        news_id=news_id,
        summary=summary,
        materiality=materiality,
        facts=[fact],
    )
    return AnalyzerResult(analyzer=family, events=[event])


@pytest.fixture()
def store(tmp_path):
    store = EventStore(tmp_path / "events.db")
    store.add_result(_announcement("s1", "00700"),
                     _event(family="trading_status", type_="停牌", news_id="s1",
                            materiality=100.0))
    store.add_result(_announcement("t1", "08537"),
                     _event(family="trading", type_="收購", news_id="t1", code="08537",
                            materiality=80.0, summary="收購（主要交易），代價 港元 19,400,000"))
    store.add_result(_announcement("n1", "01618"),
                     _event(family="ndr", type_="新增購回", news_id="n1", code="01618",
                            materiality=20.0))
    yield store
    store.close()


class TestAvailableDates:
    def test_descending_unique_dates(self, store):
        store.add_result(_announcement("s2", "00700", day="2026-10-29"),
                         _event(family="trading_status", type_="繼續停牌", news_id="s2",
                                materiality=100.0))
        # UI 默认选最新日期，因此按日期倒序
        assert available_dates(store) == ["2026-10-30", "2026-10-29"]


class TestBuildDayPayload:
    def test_families_ordered_by_priority(self, store, tmp_path):
        payload = build_day_payload(store, "2026-10-30", tmp_path)
        families = [row["family"] for row in payload["families"]]
        assert families == ["trading_status", "trading", "ndr"]  # 110 → 100 → 50

    def test_overview_counts(self, store, tmp_path):
        payload = build_day_payload(store, "2026-10-30", tmp_path)
        assert payload["overview"]["total"] == 3
        assert payload["overview"]["p0"] == 1
        assert payload["overview"]["p1"] == 1
        assert payload["overview"]["unclassified"] == 0

    def test_p0_events_only(self, store, tmp_path):
        payload = build_day_payload(store, "2026-10-30", tmp_path)
        assert [event["news_id"] for event in payload["p0_events"]] == ["s1"]

    def test_events_carry_url_and_time(self, store, tmp_path):
        payload = build_day_payload(store, "2026-10-30", tmp_path)
        trading = payload["families"][1]
        event = trading["events"][0]
        assert event["url"] == "https://example.test/t1.pdf"
        assert event["time"] == "09:30"

    def test_unclassified_loaded(self, store, tmp_path):
        unclassified_dir = tmp_path / "unclassified"
        unclassified_dir.mkdir()
        (unclassified_dir / "2026-10-30.json").write_text(
            json.dumps({"unclassified": [{"code": "09999", "name": "未路由", "title": "x",
                                          "headline_tags": ["內幕消息"]}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        payload = build_day_payload(store, "2026-10-30", unclassified_dir)
        assert payload["overview"]["unclassified"] == 1
        assert payload["unclassified"][0]["code"] == "09999"


class TestEventDetail:
    def test_event_with_facts(self, store):
        events = store.events_for_day("2026-10-30")
        suspension = next(event for event in events if event["family"] == "trading_status")
        detail = event_detail(store, suspension["event_id"])
        assert detail is not None
        assert detail["event"]["type"] == "停牌"
        assert detail["facts"][0]["key"] == "status"
        assert detail["facts"][0]["page"] == 1

    def test_missing_event_returns_none(self, store):
        assert event_detail(store, "nope:family:type") is None
