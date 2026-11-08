from datetime import datetime

import pytest

from hkexradar.marketdata import Quote
from hkexradar.ndr_brief import attach_market, build_alerts, render_brief

THRESHOLDS = {
    "dilution_p0_pct": 10.0,
    "dilution_p1_pct": 5.0,
    "pipeline_p1_pct": 5.0,
    "buyback_p1_pct": 1.0,
    "cancellation_p1_pct": 2.0,
}


def _row(**overrides):
    row = {
        "time": "18:00",
        "code": "00700",
        "name": "測試公司",
        "category": "新增購回",
        "start_shares": 1_000_000,
        "end_shares": 1_000_000,
        "issued_new": 0,
        "cancelled": 0,
        "pending_shares": 0,
        "buyback_shares": 0,
        "buyback_amounts": {},
        "issue_note": "",
        "note": "",
    }
    row.update(overrides)
    return row


def test_dilution_of_ten_percent_or_more_is_p0():
    alerts = build_alerts([_row(issued_new=120_000, category="配售/認購")], THRESHOLDS)
    assert len(alerts) == 1
    assert alerts[0]["level"] == "P0"
    assert alerts[0]["rule"] == "dilution"
    assert "12.0%" in alerts[0]["message"]


def test_dilution_between_five_and_ten_percent_is_p1():
    alerts = build_alerts([_row(issued_new=60_000, category="供股")], THRESHOLDS)
    assert [(alert["level"], alert["rule"]) for alert in alerts] == [("P1", "dilution")]


def test_pipeline_and_buyback_are_p1():
    alerts = build_alerts(
        [
            _row(code="00001", pending_shares=60_000),
            _row(code="00002", buyback_shares=15_000),
        ],
        THRESHOLDS,
    )
    assert {(alert["code"], alert["rule"]) for alert in alerts} == {
        ("00001", "pipeline"),
        ("00002", "buyback"),
    }
    assert all(alert["level"] == "P1" for alert in alerts)


def test_plain_buyback_below_threshold_has_no_alert():
    assert build_alerts([_row(buyback_shares=5_000)], THRESHOLDS) == []


def test_domestic_to_h_conversion_is_not_dilution():
    alerts = build_alerts(
        [_row(issued_new=207_102_914, start_shares=762_000_000, category="內資股轉H股")],
        THRESHOLDS,
    )
    assert alerts == []


def test_alerts_are_sorted_p0_before_p1():
    alerts = build_alerts(
        [
            _row(code="00001", buyback_shares=15_000),
            _row(code="00002", issued_new=200_000),
        ],
        THRESHOLDS,
    )
    assert [alert["level"] for alert in alerts] == ["P0", "P1"]


def test_render_brief_contains_alerts_and_quality():
    rows = [_row(issued_new=120_000, category="配售/認購", issue_note="配售 120,000 股")]
    alerts = build_alerts(rows, THRESHOLDS)
    text = render_brief(rows, alerts, {"total": 1, "text_failures": []}, datetime(2026, 10, 30, 21, 0))
    assert "2026-10-30" in text
    assert "P0" in text
    assert "00700" in text
    assert "配售 120,000 股" in text


def test_attach_market_scales_buyback_by_cap_and_turnover():
    row = _row(code="01378", end_shares=1_000_000_000, buyback_shares=30_000_000,
               buyback_amounts={"HKD": 100_000_000})
    quotes = {
        "01378": Quote(code="01378", name="CHINAHONGQIAO", currency="HKD",
                       prev_close=1.98, close=2.0, high=2.05, low=1.95,
                       shares_traded=25_000_000, turnover=50_000_000.0),
    }

    attach_market([row], quotes)

    assert row["market_cap"] == 2_000_000_000
    assert row["buyback_to_cap"] == 5.0
    assert row["buyback_to_turnover"] == 2.0


def test_attach_market_computes_turnover_to_adv():
    row = _row(code="01378", end_shares=1_000_000_000, buyback_shares=30_000_000)
    quiet = _row(code="00001", end_shares=1_000_000_000)
    no_turnover = _row(code="00033", end_shares=1_000_000_000)
    unknown_code = _row(code="09999", end_shares=1_000_000_000)
    quotes = {
        "01378": Quote(code="01378", name="CHINAHONGQIAO", currency="HKD",
                       prev_close=1.98, close=2.0, high=2.05, low=1.95,
                       shares_traded=25_000_000, turnover=50_000_000.0),
        "00001": Quote(code="00001", name="QUIET", currency="HKD",
                       prev_close=1.0, close=1.0, high=1.0, low=1.0,
                       shares_traded=None, turnover=None),
    }
    adv = {"01378": 10_000_000.0, "00001": 5_000_000.0}

    attach_market([row, quiet, no_turnover, unknown_code], quotes, adv=adv)

    assert row["turnover_to_adv"] == pytest.approx(5.0)  # 当日成交额 5000 万 / ADV 1000 万
    assert quiet["turnover_to_adv"] is None  # 当日无成交（停牌等），不做除法
    assert no_turnover["turnover_to_adv"] is None  # ADV 表无此代码
    assert unknown_code["turnover_to_adv"] is None


def test_render_brief_notes_adv_normalization():
    row = _row(code="01378", end_shares=1_000_000_000, buyback_shares=30_000_000,
               buyback_amounts={"HKD": 100_000_000}, market_cap=2_000_000_000,
               buyback_to_cap=5.0, buyback_to_turnover=2.0, turnover_to_adv=5.0)
    alerts = build_alerts([row], THRESHOLDS)

    text = render_brief([row], alerts, {"total": 1, "text_failures": [],
                                        "market_quotes": 17_102, "adv_days": 20,
                                        "adv_missing": 2},
                        datetime(2026, 10, 30, 21, 0))

    assert "當日成交額/ADV 5.0x" in text
    assert "20 日 ADV" in text and "缺 2 個工作日" in text


def test_render_brief_shows_buyback_market_impact():
    row = _row(code="01378", end_shares=1_000_000_000, buyback_shares=30_000_000,
               buyback_amounts={"HKD": 100_000_000}, market_cap=2_000_000_000,
               buyback_to_cap=5.0, buyback_to_turnover=2.0)
    alerts = build_alerts([row], THRESHOLDS)

    text = render_brief([row], alerts, {"total": 1, "text_failures": [],
                                        "market_quotes": 17_102},
                        datetime(2026, 10, 30, 21, 0))

    assert "佔市值 5.00%" in text
    assert "成交額 2.0x" in text
