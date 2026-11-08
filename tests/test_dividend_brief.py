from __future__ import annotations

from datetime import datetime

from hkexradar.marketdata import Quote
from hkexradar.dividend_brief import attach_market, build_alerts, render_brief

THRESHOLDS = {"cut_p1_pct": 20.0}


def _row(**overrides):
    row = {
        "time": "16:30",
        "code": "01618",
        "name": "中國冶金科工",
        "title": "截至2026年6月30日止六個月的中期股息",
        "dividend_type": "中期",
        "dps": "0.056",
        "currency": "RMB",
        "basis": "每10股",
        "ex_date": "",
        "record_date": "",
        "payment_date": "",
        "period_end": "2026-06-30",
        "total_amount": "",
        "nature": "普通股息",
        "page": 1,
        "quote": "宣派股息每10 股0.56 RMB",
        "materiality": 20.0,
        "text_status": "ok",
        "news_id": "1234567",
        "prev_dps": None,
        "warning": "",
    }
    row.update(overrides)
    return row


class TestAttachMarket:
    def test_yield_only_for_matching_currency(self):
        hkd = _row(code="03415", dps="1.1", currency="HKD")
        rmb = _row(code="01618", dps="0.056", currency="RMB")
        no_quote = _row(code="09999", dps="0.1", currency="港元")
        quotes = {
            "03415": Quote(code="03415", name="GLOBAL X", currency="HKD",
                           prev_close=7.0, close=7.5, high=7.5, low=7.0,
                           shares_traded=None, turnover=None),
        }

        attach_market([hkd, rmb, no_quote], quotes)

        assert hkd["dividend_yield"] == pytest_approx(1.1 / 7.5 * 100)
        assert rmb["dividend_yield"] is None  # RMB 计价不与 HKD 股价相除（不折算）
        assert no_quote["dividend_yield"] is None


def pytest_approx(value):
    import pytest
    return pytest.approx(value)


class TestAlerts:
    def test_cut_is_p1(self):
        alerts = build_alerts([_row(prev_dps="0.10", dps="0.056")], THRESHOLDS)
        assert alerts[0]["level"] == "P1"
        assert alerts[0]["rule"] == "dividend_cut"
        assert "-44%" in alerts[0]["message"]

    def test_small_change_is_p2(self):
        alerts = build_alerts([_row(prev_dps="0.058", dps="0.056")], THRESHOLDS)
        assert alerts[0]["level"] == "P2"

    def test_special_is_p2_flagged(self):
        alerts = build_alerts([_row(nature="特別股息", materiality=30.0)], THRESHOLDS)
        assert alerts[0]["level"] == "P2"
        assert alerts[0]["rule"] == "dividend_special"

    def test_routine_is_p2(self):
        alerts = build_alerts([_row()], THRESHOLDS)
        assert alerts[0]["level"] == "P2"
        assert alerts[0]["rule"] == "dividend"


class TestRender:
    def test_renders_sections(self):
        rows = [
            _row(prev_dps="0.10", dps="0.056", materiality=80.0,
                 dividend_yield=None),
            _row(code="03415", name="GLOBAL X ETF", dps="1.1", currency="HKD",
                 basis="每單位", dividend_type="月息", ex_date="2026-11-20",
                 payment_date="2026-11-27", dividend_yield=14.67),
        ]
        alerts = build_alerts(rows, THRESHOLDS)
        stats = {"date": "2026-10-30", "total": 2, "stored": 2,
                 "text_failures": [], "title_only": 0,
                 "level_counts": {"P1": 1, "P2": 1}}
        md = render_brief(rows, alerts, stats, datetime(2026, 10, 30, 22, 0))
        assert "股息事件簡報 · 2026-10-30" in md
        assert "dividend_cut" in md
        assert "股息率" in md
        assert "幣種不做折算" in md

    def test_empty_day(self):
        md = render_brief([], [], {"date": "2026-10-30"}, datetime.now())
        assert "股息事件簡報" in md and "無。" in md
