from __future__ import annotations

from datetime import datetime

from hkexradar.results_brief import build_alerts, render_brief


def _row(**overrides):
    row = {
        "time": "16:55",
        "code": "01234",
        "name": "測試公司",
        "title": "2026年第三季度報告",
        "result_type": "季度業績",
        "revenue": "202410",
        "revenue_yoy_pct": "12.81",
        "profit": "103946",
        "profit_yoy_pct": "13.86",
        "currency": "人民幣",
        "unit": "人民币百万元",
        "turnaround": "",
        "reason": "",
        "page": 1,
        "quote": "营业收入 202,410 12.81",
        "materiality": 20.0,
        "text_status": "ok",
        "news_id": "1234567",
        "warning": "",
    }
    row.update(overrides)
    return row


class TestAlerts:
    def test_warning_is_p0(self):
        alerts = build_alerts([_row(result_type="盈警", materiality=100.0,
                                    direction="negative", reason="銷售收入減少")])
        assert alerts[0]["level"] == "P0"
        assert alerts[0]["rule"] == "profit_warning"

    def test_hint_is_p1(self):
        alerts = build_alerts([_row(result_type="盈喜", materiality=80.0,
                                    direction="positive")])
        assert alerts[0]["level"] == "P1"
        assert alerts[0]["rule"] == "profit_hint"

    def test_yoy_drop_is_p1(self):
        alerts = build_alerts([_row(materiality=70.0, profit_yoy_pct="-35.0")])
        assert alerts[0]["level"] == "P1"
        assert alerts[0]["rule"] == "results_change"

    def test_routine_is_p2(self):
        alerts = build_alerts([_row()])
        assert alerts[0]["level"] == "P2"


class TestRender:
    def test_renders_sections_and_caliber(self):
        rows = [
            _row(result_type="盈警", materiality=100.0, direction="negative",
                 reason="銷售收入減少", profit=""),
            _row(),
            _row(code="09999", name="扭虧公司", materiality=70.0,
                 turnaround="扭虧為盈", profit="9505000", revenue="11949017",
                 revenue_yoy_pct="-2.3", currency="新加坡元"),
        ]
        alerts = build_alerts(rows)
        stats = {"date": "2026-10-30", "total": 3, "stored": 3,
                 "text_failures": [], "title_only": 0,
                 "level_counts": {"P0": 1, "P1": 1, "P2": 1}}
        md = render_brief(rows, alerts, stats, datetime(2026, 10, 30, 22, 0))
        assert "業績事件簡報 · 2026-10-30" in md
        assert "profit_warning" in md
        assert "扭虧為盈" in md
        assert "同比為公告披露值" in md  # 口径标注
        assert "持續經營" in md  # 未区分口径的说明

    def test_empty_day(self):
        md = render_brief([], [], {"date": "2026-10-30"}, datetime.now())
        assert "業績事件簡報" in md and "無。" in md
