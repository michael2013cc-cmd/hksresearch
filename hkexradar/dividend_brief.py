from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .config import load_yaml

DEFAULT_THRESHOLDS = {"cut_p1_pct": 20.0}


def load_thresholds(root: Path) -> dict:
    loaded = load_yaml(root / "config" / "analyzers" / "dividend.yaml")
    return {**DEFAULT_THRESHOLDS, **loaded.get("thresholds", {})}


def attach_market(rows: list[dict], quotes) -> list[dict]:
    """股息率 = 每股股息 ÷ 收市价。

    仅当公告币种与行情币种同为 HKD 口径时计算；RMB/USD 计价不折算
    （decision-rules 第 4 条：多币种不做汇率折算）。
    """
    for row in rows:
        row["dividend_yield"] = None
        if not row.get("dps"):
            continue
        currency = (row.get("currency") or "")
        if currency not in ("HKD", "港元", "HK$"):
            continue
        quote = quotes.get(str(row.get("code", "")).zfill(5))
        if quote is None or not quote.close:
            continue
        row["dividend_yield"] = float(row["dps"]) / quote.close * 100
    return rows


def _level(materiality: float) -> str:
    if materiality >= 90:
        return "P0"
    if materiality >= 70:
        return "P1"
    return "P2"


DEFAULT_THRESHOLDS = {"cut_p1_pct": 20.0}


def build_alerts(rows: list[dict], thresholds: dict | None = None) -> list[dict]:
    limits = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    alerts: list[dict] = []
    for row in rows:
        level = _level(float(row.get("materiality") or 0.0))
        rule = "dividend"
        message = f"宣派{row.get('dividend_type', '')}股息"
        if row.get("dps"):
            message += f" {row.get('basis') or '每股'} {row['dps']} {row.get('currency') or ''}".rstrip()
        if row.get("total_amount"):
            message += f"，合計 {row['total_amount']}"
        special = row.get("nature") == "特別股息" or row.get("dividend_type") == "特別分派"
        if special:
            rule = "dividend_special"
            message = "特別分派：" + message

        # 同比削减：与事件库上一期每股股息比较（basis 已统一为每股）。
        prev, current = row.get("prev_dps"), row.get("dps")
        if prev and current:
            try:
                change = (float(current) - float(prev)) / float(prev) * 100
            except (TypeError, ValueError, ZeroDivisionError):
                change = None
            if change is not None and change <= -limits["cut_p1_pct"]:
                level, rule = "P1", "dividend_cut"
                message = f"股息較上期 {change:+.0f}%（上期每股 {float(prev):g}）：" + message

        evidence = row.get("quote") or ""
        if row.get("page"):
            evidence = f"第 {row['page']} 頁｜{evidence}"
        alerts.append({
            "level": level,
            "rule": rule,
            "time": row.get("time", ""),
            "code": row.get("code", ""),
            "name": row.get("name", ""),
            "category": row.get("dividend_type", ""),
            "message": message,
            "metric": float(row.get("materiality") or 0.0),
            "evidence": evidence,
        })
    alerts.sort(key=lambda alert: ({"P0": 0, "P1": 1, "P2": 2}[alert["level"]],
                                   alert["time"], alert["code"]))
    return alerts


def _cell(value, limit: int = 120) -> str:
    text = str(value if value not in (None, "") else "—").replace("|", "／")
    return text[:limit]


def _event_table(rows: list[dict]) -> list[str]:
    lines = [
        "| 時間 | 代碼 | 公司 | 類型 | 每股股息 | 除淨日 | 派發日 | 股息率 | 證據 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        dps = (f"{row.get('basis') or '每股'} {row.get('dps')} {row.get('currency') or ''}".strip()
               if row.get("dps") else "—")
        yield_text = f"{row['dividend_yield']:.2f}%" if row.get("dividend_yield") is not None else "—"
        lines.append(
            f"| {_cell(row.get('time'), 8)} | {_cell(row.get('code'), 8)} | "
            f"{_cell(row.get('name'), 18)} | {_cell(row.get('dividend_type'), 8)} | "
            f"{_cell(dps, 22)} | {_cell(row.get('ex_date'), 12)} | "
            f"{_cell(row.get('payment_date'), 12)} | {yield_text} | "
            f"{_cell(row.get('quote'), 56)} |"
        )
    return lines


def _alert_table(alerts: list[dict]) -> list[str]:
    lines = [
        "| 時間 | 代碼 | 公司 | 類型 | 觸發 | 內容 | 證據 |",
        "|---|---|---|---|---|---|---|",
    ]
    for alert in alerts:
        evidence = (alert["evidence"] or "—").replace("|", "／")
        lines.append(
            f"| {alert['time']} | {alert['code']} | {alert['name']} | "
            f"{alert['category']} | {alert['rule']} | {alert['message'][:110]} | {evidence[:60]} |"
        )
    return lines


def render_brief(rows: list[dict], alerts: list[dict], stats: dict,
                 generated_at: datetime) -> str:
    day = stats.get("date") or generated_at.strftime("%Y-%m-%d")
    level_counts = stats.get("level_counts") or {}

    lines = [f"# 股息事件簡報 · {day}", ""]
    lines.append(
        f"> 共 {stats.get('total', len(rows))} 份命中；"
        f"P0 {level_counts.get('P0', 0)}、P1 {level_counts.get('P1', 0)}、"
        f"P2 {level_counts.get('P2', 0)}。"
    )
    lines.append("")
    lines.append("- 口徑：股息削減/取消（較上期每股股息降幅達閾值）= P1；特別分派與例行宣派 = P2。")
    lines.append("- 每股股息統一換算為每股口徑（每10股 X 元 → 每股 X/10）；幣種不做折算，")
    lines.append("  股息率僅在計價幣種為 HKD 且有當日收市價時計算，其餘留空。")
    lines.append("- 「有待公佈」的除淨/記錄/派發日期留空，不以猜測值填充。")
    lines.append("")

    lines.append("## 一、P1 股息削減/取消")
    lines.append("")
    p1_alerts = [alert for alert in alerts if alert["level"] == "P1"]
    lines.extend(_alert_table(p1_alerts) if p1_alerts else ["無。"])
    lines.append("")

    lines.append("## 二、特別分派")
    lines.append("")
    special = [row for row in rows
               if row.get("nature") == "特別股息" or row.get("dividend_type") == "特別分派"]
    lines.extend(_event_table(special) if special else ["無。"])
    lines.append("")

    lines.append("## 三、例行宣派（按時間）")
    lines.append("")
    p1_keys = {(alert["code"], alert["time"]) for alert in p1_alerts}
    routine = [row for row in rows
               if (row.get("code"), row.get("time")) not in p1_keys
               and row not in special]
    lines.extend(_event_table(routine) if routine else ["無。"])
    lines.append("")

    lines.append("## 四、數據質量")
    lines.append("")
    failures = stats.get("text_failures") or []
    lines.append(f"- 文字抽取失敗：{len(failures)} 份" + (f"（{', '.join(failures)}）" if failures else ""))
    lines.append(f"- 僅標題判斷：{stats.get('title_only', 0)} 份")
    lines.append(f"- 金額有待公佈（需人工復核）：{stats.get('no_amount', 0)} 份")
    lines.append(f"- 落庫事件：{stats.get('stored', 0)} 個")
    lines.append("- 口徑：同比削減與事件庫上一期每股股息比較；上期無記錄時不做同比。")
    lines.append("")
    return "\n".join(lines)
