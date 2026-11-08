from __future__ import annotations

from hkexradar.digest import FAMILY_ORDER, build_digest


def _event(family="trading_status", type_="停牌", code="00700", name="騰訊",
           summary="騰訊 停牌", time="09:30", materiality=100.0):
    return {
        "family": family,
        "type": type_,
        "code": code,
        "name": name,
        "title": f"{type_}公告",
        "summary": summary,
        "effective_date": None,
        "published_at": f"2026-10-30T{time}:00",
        "materiality": materiality,
    }


class TestBuildDigest:
    def test_sections_follow_family_priority(self):
        events = [
            _event(family="ndr", type_="新增購回", summary="回購 545,000 股"),
            _event(family="results", type_="盈警", summary="預計虧損"),
            _event(),
            _event(family="trading", type_="收購", summary="收購目標公司 55% 股本"),
            _event(family="governance", type_="辭任", summary="韓斌 辭任 首席財務官"),
        ]
        md = build_digest("2026-10-30", events, [])
        present = [md.find(label) for family, label, _ in FAMILY_ORDER
                   if any(event["family"] == family for event in events)]
        assert all(position >= 0 for position in present)
        assert present == sorted(present)

    def test_counts_and_alert_markers(self):
        events = [_event(), _event(family="results", type_="盈警", summary="預計虧損")]
        md = build_digest("2026-10-30", events, [])
        assert "跨族大事記 · 2026-10-30" in md
        assert "共 2 個事件" in md
        assert "P0" in md

    def test_unclassified_not_dropped(self):
        md = build_digest("2026-10-30", [], [
            {"code": "01234", "name": "未路由公司", "title": "內幕消息公告",
             "headline_tags": ["內幕消息"]},
        ])
        assert "未路由" in md
        assert "內幕消息公告" in md

    def test_empty_day(self):
        md = build_digest("2026-10-30", [], [])
        assert "跨族大事記 · 2026-10-30" in md
        assert "無事件" in md
