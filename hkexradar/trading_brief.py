from __future__ import annotations

from datetime import datetime


def attach_market(rows: list[dict], quotes=None) -> list[dict]:
    """代价/市值比率：分母是「股本×收市价」proxy，非交易所官方市值。

    四项规模比率（资产/利润/收入/代价）需 P4 财务基数，此处只做近似并显式标注。
    """
    for row in rows:
        cap = row.get("market_cap")
        consideration = row.get("consideration")
        row["consideration_to_cap"] = (
            float(consideration) / cap * 100
            if consideration and cap else None
        )
    return rows


def _level(materiality: float) -> str:
    if materiality >= 90:
        return "P0"
    if materiality >= 70:
        return "P1"
    return "P2"


def build_alerts(rows: list[dict]) -> list[dict]:
    alerts: list[dict] = []
    for row in rows:
        level = _level(float(row.get("materiality") or 0.0))
        currency = row.get("currency") or ""
        try:
            amount = f"{float(row.get('consideration')):,.0f}"
        except (TypeError, ValueError):
            amount = ""
        message = f"{row.get('deal_type', '')}（{row.get('classification', '')}）"
        if amount:
            message += f"，代價 {currency} {amount}"
        if row.get("stake_pct"):
            message += f"，標的 {row['stake_pct']}%"
        evidence = row.get("quote") or ""
        if row.get("page"):
            evidence = f"第 {row['page']} 頁｜{evidence}"
        alerts.append({
            "level": level,
            "rule": "trading",
            "time": row.get("time", ""),
            "code": row.get("code", ""),
            "name": row.get("name", ""),
            "category": row.get("classification", ""),
            "message": message,
            "metric": float(row.get("materiality") or 0.0),
            "evidence": evidence,
        })
    alerts.sort(key=lambda alert: ({"P0": 0, "P1": 1, "P2": 2}[alert["level"]],
                                   alert["time"], alert["code"]))
    return alerts


def _cell(value, limit: int = 120) -> str:
    text = str(value if value is not None else "—").replace("|", "／")
    return text[:limit]


def _event_table(rows: list[dict]) -> list[str]:
    lines = [
        "| 時間 | 代碼 | 公司 | 類型 | 分級 | 代價 | 標的 | 支付 | 證據 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        currency = row.get("currency") or ""
        try:
            money = f"{currency} {float(row.get('consideration')):,.0f}"
        except (TypeError, ValueError):
            money = "—"
        lines.append(
            f"| {_cell(row.get('time'), 8)} | {_cell(row.get('code'), 8)} | "
            f"{_cell(row.get('name'), 16)} | {_cell(row.get('deal_type'), 10)} | "
            f"{_cell(row.get('classification'), 12)} | {_cell(money, 22)} | "
            f"{_cell(row.get('stake_pct'), 8)} | {_cell(row.get('payment'), 10)} | "
            f"{_cell(row.get('quote'), 60)} |"
        )
    return lines


def render_brief(rows: list[dict], alerts: list[dict], stats: dict,
                 generated_at: datetime) -> str:
    day = stats.get("date") or generated_at.strftime("%Y-%m-%d")
    level_counts = stats.get("level_counts") or {}

    lines = [f"# 交易事件簡報 · {day}", ""]
    lines.append(
        f"> 共 {stats.get('total', len(rows))} 條命中，事件 {len(rows)} 個；"
        f"P0 {level_counts.get('P0', 0)}、P1 {level_counts.get('P1', 0)}、"
        f"P2 {level_counts.get('P2', 0)}。"
    )
    lines.append("")
    lines.append("- 口徑：非常重大收購或出售 = P0；主要交易/關連交易（非豁免）/收購守則 = P1；"
                 "須予披露/持續關連/獲豁免 = P2；理財產品一律 P2。")
    lines.append("- 規模比率：現階段只做「代價/市值(推算)」近似（分母為股本×收市價 proxy）；"
                 "資產/利潤/收入三項比率待 P4 財務基數。")
    lines.append("- 持續關連交易多為例行框架協議/租賃/供應，P2 按時間排列僅供追蹤年度上限變化。")
    lines.append("")

    lines.append("## 一、P0 非常重大收購或出售")
    lines.append("")
    p0 = [row for row in rows if _level(float(row.get("materiality") or 0.0)) == "P0"]
    lines.extend(_event_table(p0) if p0 else ["無。"])
    lines.append("")

    lines.append("## 二、P1 主要交易 / 關連交易 / 收購守則")
    lines.append("")
    p1 = [row for row in rows if _level(float(row.get("materiality") or 0.0)) == "P1"]
    lines.extend(_event_table(p1) if p1 else ["無。"])
    lines.append("")

    lines.append("## 三、P2 須予披露 / 持續關連 / 理財")
    lines.append("")
    p2 = [row for row in rows if _level(float(row.get("materiality") or 0.0)) == "P2"]
    lines.extend(_event_table(p2) if p2 else ["無。"])
    lines.append("")

    lines.append("## 四、數據質量")
    lines.append("")
    failures = stats.get("text_failures") or []
    lines.append(f"- 文字抽取失敗：{len(failures)} 份" + (f"（{', '.join(failures)}）" if failures else ""))
    lines.append(f"- 僅標題判斷：{stats.get('title_only', 0)} 份")
    lines.append(f"- 未抽取到代價（需人工復核）：{stats.get('no_amount', 0)} 個")
    lines.append(f"- 落庫事件：{stats.get('stored', 0)} 個")
    lines.append("- 口徑：代價/市值比率、支付方式與利率均須以原文引文核對；幣種不做折算。")
    lines.append("")
    return "\n".join(lines)
