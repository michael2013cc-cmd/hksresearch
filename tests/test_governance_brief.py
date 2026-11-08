from __future__ import annotations

from datetime import datetime

from hkexradar.governance_brief import build_alerts, dedupe_rows, render_brief


def _row(**overrides):
    row = {
        "time": "09:00",
        "code": "01234",
        "name": "測試公司",
        "title": "首席財務官辭任",
        "action": "辭任",
        "role_text": "首席財務官",
        "role_class": "cfo",
        "person": "韓斌",
        "effective_date": "2026-10-29",
        "reason": "",
        "has_successor": "",
        "acting": "",
        "disagreement": "無",
        "page": 1,
        "quote": "已辭任本公司首席財務官職務",
        "materiality": 80.0,
        "text_status": "ok",
        "news_id": "1234567",
        "warning": "",
    }
    row.update(overrides)
    return row


class TestDedupe:
    def test_same_code_same_person_keeps_richest(self):
        thin = _row(quote="", page=None, warning="未读取正文")
        rich = _row(quote="引文", page=2)
        kept, dropped = dedupe_rows([thin, rich])
        assert len(kept) == 1 and len(dropped) == 1
        assert kept[0]["quote"] == "引文" and kept[0]["page"] == 2

    def test_different_person_both_kept(self):
        kept, dropped = dedupe_rows([_row(person="甲"), _row(person="乙")])
        assert len(kept) == 2 and not dropped

    def test_sorted_by_time_then_code(self):
        kept, _ = dedupe_rows([
            _row(time="10:00", code="00002"),
            _row(time="09:00", code="00003"),
        ])
        assert [row["time"] for row in kept] == ["09:00", "10:00"]


class TestAlerts:
    def test_auditor_out_is_p0(self):
        alerts = build_alerts([_row(role_class="auditor", action="解任", materiality=100.0)])
        assert alerts[0]["level"] == "P0"
        assert alerts[0]["rule"] == "auditor_out"

    def test_exec_out_without_successor_is_p1(self):
        alerts = build_alerts([_row(role_class="cfo", action="辭任", materiality=80.0)])
        assert alerts[0]["level"] == "P1"
        assert alerts[0]["rule"] == "exec_out_no_successor"

    def test_appointment_is_p2(self):
        alerts = build_alerts([_row(action="委任", role_class="director", materiality=20.0)])
        assert alerts[0]["level"] == "P2"

    def test_evidence_includes_page(self):
        alerts = build_alerts([_row(page=3, quote="引文原句")])
        assert "第 3 頁" in alerts[0]["evidence"]

    def test_sorted_by_level_then_time(self):
        alerts = build_alerts([
            _row(time="09:00", action="委任", role_class="director", materiality=20.0),
            _row(time="10:00", role_class="cfo", action="辭任", materiality=80.0),
        ])
        assert [a["level"] for a in alerts] == ["P1", "P2"]


class TestRender:
    def test_renders_all_sections(self):
        rows = [_row(role_class="cfo", action="辭任", materiality=80.0)]
        alerts = build_alerts(rows)
        stats = {
            "date": "2026-10-30",
            "total": 1,
            "duplicates": 0,
            "stored": 1,
            "text_failures": [],
            "title_only": 0,
            "level_counts": {"P1": 1},
        }
        md = render_brief(rows, alerts, stats, datetime(2026, 10, 30, 18, 0))
        assert "治理事件簡報 · 2026-10-30" in md
        assert "P1" in md and "韓斌" in md
        assert "數據質量" in md

    def test_empty_day(self):
        md = render_brief([], [], {"date": "2026-10-30"}, datetime.now())
        assert "治理事件簡報" in md and "無。" in md
