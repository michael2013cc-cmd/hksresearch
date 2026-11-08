from __future__ import annotations

from datetime import datetime

from hkexradar.trading_brief import attach_market, build_alerts, render_brief


def _row(**overrides):
    row = {
        "time": "17:29",
        "code": "08537",
        "name": "創輝珠寶",
        "title": "主要及關連交易 收購目標公司的55%已發行股本",
        "deal_type": "收購",
        "classification": "主要交易",
        "consideration": "19400000",
        "currency": "港元",
        "stake_pct": "55",
        "payment": "現金",
        "interest_rate": "",
        "page": 1,
        "quote": "合計代價19.4百萬港元",
        "materiality": 80.0,
        "text_status": "ok",
        "news_id": "1234567",
        "warning": "",
    }
    row.update(overrides)
    return row


class TestAttachMarket:
    def test_consideration_to_cap(self):
        rows = [_row(market_cap=100_000_000.0), _row(), _row(market_cap=None)]
        attach_market(rows)
        assert rows[0]["consideration_to_cap"] == pytest_approx(19.4)
        assert rows[1]["consideration_to_cap"] is None  # 无市值
        assert rows[2]["consideration_to_cap"] is None  # 无代价


def pytest_approx(value):
    import pytest
    return pytest.approx(value)


class TestAlerts:
    def test_vs_acquisition_is_p0(self):
        alerts = build_alerts([_row(materiality=100.0, classification="非常重大收購或出售")])
        assert alerts[0]["level"] == "P0"
        assert alerts[0]["rule"] == "trading"

    def test_major_is_p1_disclose_is_p2(self):
        alerts = build_alerts([
            _row(materiality=80.0),
            _row(materiality=40.0, classification="須予披露", deal_type="出售"),
        ])
        assert [a["level"] for a in alerts] == ["P1", "P2"]

    def test_alert_message_carries_money_and_stake(self):
        alerts = build_alerts([_row()])
        assert "19,400,000" in alerts[0]["message"]
        assert "55%" in alerts[0]["message"]


class TestRender:
    def test_renders_all_sections(self):
        rows = [
            _row(materiality=100.0, classification="非常重大收購或出售",
                 consideration="1260000000"),
            _row(),
            _row(materiality=40.0, deal_type="理財", classification="須予披露",
                 consideration="160000000", currency="人民幣"),
        ]
        alerts = build_alerts(rows)
        stats = {"date": "2026-10-30", "total": 3, "stored": 3,
                 "text_failures": [], "title_only": 0,
                 "level_counts": {"P0": 1, "P1": 1, "P2": 1}}
        md = render_brief(rows, alerts, stats, datetime(2026, 10, 30, 22, 0))
        assert "交易事件簡報 · 2026-10-30" in md
        assert "P0" in md and "非常重大收購或出售" in md
        assert "理財" in md
        assert "代價/市值" in md  # 近似口径说明（待 P4 财务基数）

    def test_empty_day(self):
        md = render_brief([], [], {"date": "2026-10-30"}, datetime.now())
        assert "交易事件簡報" in md and "無。" in md
