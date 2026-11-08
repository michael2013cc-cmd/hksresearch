from __future__ import annotations

from datetime import datetime

DEFAULT_THRESHOLDS = {"profit_yoy_p1_pct": 30.0}


def _level(materiality: float) -> str:
    if materiality >= 90:
        return "P0"
    if materiality >= 70:
        return "P1"
    return "P2"


def _rule(row: dict) -> str:
    result_type = row.get("result_type", "")
    if result_type == "盈警":
        return "profit_warning"
    if result_type == "盈喜":
        return "profit_hint"
    return "results_change"


def build_alerts(rows: list[dict], thresholds: dict | None = None) -> list[dict]:
    del thresholds  # materiality 已按 results.yaml 口径在 analyzer 内计算
    alerts: list[dict] = []
    for row in rows:
        level = _level(float(row.get("materiality") or 0.0))
        message = row.get("result_type", "")
        if row.get("revenue"):
            message += f"，收入 {row.get('currency') or ''} {row['revenue']}"
            if row.get("revenue_yoy_pct"):
                message += f"（同比 {row['revenue_yoy_pct']}%）"
        if row.get("profit"):
            message += f"，溢利 {row.get('currency') or ''} {row['profit']}"
            if row.get("profit_yoy_pct"):
                message += f"（同比 {row['profit_yoy_pct']}%）"
        if row.get("turnaround"):
            message += f"，{row['turnaround']}"
        if row.get("unit"):
            message += f"，單位 {row['unit']}"
        if row.get("reason"):
            message += f"，主要由於{row['reason'][:40]}"
        evidence = row.get("quote") or ""
        if row.get("page"):
            evidence = f"第 {row['page']} 頁｜{evidence}"
        alerts.append({
            "level": level,
            "rule": _rule(row),
            "time": row.get("time", ""),
            "code": row.get("code", ""),
            "name": row.get("name", ""),
            "category": row.get("result_type", ""),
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
        "| 時間 | 代碼 | 公司 | 類型 | 收入(同比) | 溢利(同比) | 單位 | 事件 | 證據 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        revenue = "—"
        if row.get("revenue"):
            revenue = f"{row.get('currency') or ''} {row['revenue']}"
            if row.get("revenue_yoy_pct"):
                revenue += f" ({row['revenue_yoy_pct']}%)"
        profit = "—"
        if row.get("profit"):
            profit = f"{row.get('currency') or ''} {row['profit']}"
            if row.get("profit_yoy_pct"):
                profit += f" ({row['profit_yoy_pct']}%)"
        lines.append(
            f"| {_cell(row.get('time'), 8)} | {_cell(row.get('code'), 8)} | "
            f"{_cell(row.get('name'), 16)} | {_cell(row.get('result_type'), 10)} | "
            f"{_cell(revenue, 26)} | {_cell(profit, 26)} | {_cell(row.get('unit'), 12)} | "
            f"{_cell(row.get('turnaround'), 10)} | {_cell(row.get('quote'), 44)} |"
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

    lines = [f"# 業績事件簡報 · {day}", ""]
    lines.append(
        f"> 共 {stats.get('total', len(rows))} 份命中；"
        f"P0 {level_counts.get('P0', 0)}、P1 {level_counts.get('P1', 0)}、"
        f"P2 {level_counts.get('P2', 0)}。"
    )
    lines.append("")
    lines.append("- 口徑：盈利警告 = P0；盈利預喜 = P1；溢利同比 ±30% 或扭虧/轉虧 = P1；其餘 = P2。")
    lines.append("- 同比為公告披露值或表格同比列，未按持續經營/全口徑區分；金額單位以 unit 欄為準，")
    lines.append("  幣種不做折算；附屬公司業績為上市附屬公司自身數據，不等同母公司口徑。")
    lines.append("")

    lines.append("## 一、P0 盈利警告")
    lines.append("")
    p0_alerts = [alert for alert in alerts if alert["level"] == "P0"]
    lines.extend(_alert_table(p0_alerts) if p0_alerts else ["無。"])
    lines.append("")

    lines.append("## 二、P1 盈喜 / 重大變動 / 扭虧")
    lines.append("")
    p1_alerts = [alert for alert in alerts if alert["level"] == "P1"]
    lines.extend(_alert_table(p1_alerts) if p1_alerts else ["無。"])
    lines.append("")

    lines.append("## 三、P2 例行業績（按時間）")
    lines.append("")
    p2 = [row for row in rows if _level(float(row.get("materiality") or 0.0)) == "P2"]
    lines.extend(_event_table(p2) if p2 else ["無。"])
    lines.append("")

    lines.append("## 四、數據質量")
    lines.append("")
    failures = stats.get("text_failures") or []
    lines.append(f"- 文字抽取失敗：{len(failures)} 份" + (f"（{', '.join(failures)}）" if failures else ""))
    lines.append(f"- 未抽取到收入/溢利（需人工復核）：{stats.get('no_amount', 0)} 份")
    lines.append(f"- 落庫事件：{stats.get('stored', 0)} 個")
    lines.append("- 口徑：同比為公告披露值或表格同比列；金額未換算為统一單位，跨公司比較需先看 unit 欄。")
    lines.append("")
    return "\n".join(lines)
