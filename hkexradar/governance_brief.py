from __future__ import annotations

from datetime import datetime


def dedupe_rows(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """同日同代码同人同动作同角色视为同一事件；保留引文最全的一行。"""
    groups: dict[tuple[str, str, str, str], list[dict]] = {}
    for row in rows:
        key = (row.get("code", ""), row.get("action", ""),
               row.get("role_class", ""), row.get("person", ""))
        groups.setdefault(key, []).append(row)

    kept: list[dict] = []
    dropped: list[dict] = []
    for group in groups.values():
        best = max(group, key=lambda row: (len(row.get("quote") or ""),
                                           len(row.get("reason") or "")))
        merged = dict(best)
        for row in group:
            if row is best:
                continue
            for field in ("effective_date", "reason", "acting", "page", "quote"):
                if not merged.get(field) and row.get(field):
                    merged[field] = row[field]
            if not merged.get("warning") and row.get("warning"):
                merged["warning"] = row["warning"]
        kept.append(merged)
        dropped.extend(row for row in group if row is not best)

    kept.sort(key=lambda row: (row.get("time") or "", row.get("code") or ""))
    return kept, dropped


def _level(materiality: float) -> str:
    if materiality >= 90:
        return "P0"
    if materiality >= 70:
        return "P1"
    return "P2"


def _rule(row: dict) -> str:
    action = row.get("action", "")
    role_class = row.get("role_class", "")
    if role_class == "auditor" and action in ("辭任", "解任"):
        return "auditor_out"
    if role_class == "auditor" and action in ("委任", "續聘"):
        return "auditor_appoint"
    if role_class in ("chairman", "ceo", "cfo", "company_secretary") \
            and action in ("辭任", "解任", "退任") and not row.get("has_successor"):
        return "exec_out_no_successor"
    if action in ("辭任", "解任", "退任"):
        return "member_out"
    return "governance_change"


def build_alerts(rows: list[dict]) -> list[dict]:
    alerts: list[dict] = []
    for row in rows:
        level = _level(float(row.get("materiality") or 0.0))
        message = f"{row.get('person', '')} {row.get('action', '')} {row.get('role_text', '')}"
        if row.get("has_successor"):
            message += "（已有繼任）"
        if row.get("acting"):
            message += f"，由 {row['acting']} 代行"
        evidence = row.get("quote") or ""
        if row.get("page"):
            evidence = f"第 {row['page']} 頁｜{evidence}"
        alerts.append({
            "level": level,
            "rule": _rule(row),
            "time": row.get("time", ""),
            "code": row.get("code", ""),
            "name": row.get("name", ""),
            "category": row.get("role_text", ""),
            "message": message,
            "metric": float(row.get("materiality") or 0.0),
            "evidence": evidence,
        })
    alerts.sort(key=lambda alert: ({"P0": 0, "P1": 1, "P2": 2}[alert["level"]],
                                   alert["time"], alert["code"]))
    return alerts


def _cell(value: str | None, limit: int = 120) -> str:
    text = (value or "—").replace("|", "／")
    return text[:limit]


def _event_table(rows: list[dict]) -> list[str]:
    lines = [
        "| 時間 | 代碼 | 公司 | 動作 | 角色 | 人員/機構 | 生效日 | 原因 | 繼任 | 證據 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        successor = "是" if row.get("has_successor") else "—"
        if row.get("acting"):
            successor += f"（{row['acting']} 代行）"
        lines.append(
            f"| {_cell(row.get('time'), 8)} | {_cell(row.get('code'), 8)} | "
            f"{_cell(row.get('name'), 16)} | {_cell(row.get('action'), 6)} | "
            f"{_cell(row.get('role_text'), 14)} | {_cell(row.get('person'), 20)} | "
            f"{_cell(row.get('effective_date'), 12)} | {_cell(row.get('reason'), 16)} | "
            f"{successor} | {_cell(row.get('quote'), 60)} |"
        )
    return lines


def render_brief(rows: list[dict], alerts: list[dict], stats: dict,
                 generated_at: datetime) -> str:
    day = stats.get("date") or generated_at.strftime("%Y-%m-%d")
    level_counts = stats.get("level_counts") or {}

    lines = [f"# 治理事件簡報 · {day}", ""]
    lines.append(
        f"> 共 {stats.get('total', len(rows))} 份命中公告，去重後 {len(rows)} 個事件"
        f"（去重 {stats.get('duplicates', 0)} 份）；"
        f"P0 {level_counts.get('P0', 0)}、P1 {level_counts.get('P1', 0)}、"
        f"P2 {level_counts.get('P2', 0)}。"
    )
    lines.append("")
    lines.append("- 口徑：核數師辭任/解聘 = P0；董事長/CEO/CFO/公司秘書離任且無繼任 = P1；其餘人事變動 = P2。")
    lines.append("- 「繼任=是」只表示同公告已有繼任安排，不代表交接無風險；生效日缺失表示待股東/監管批准或公告未載。")
    lines.append("")

    lines.append("## 一、P0 核數師變動")
    lines.append("")
    p0_rows = [row for row in rows if _level(float(row.get("materiality") or 0.0)) == "P0"]
    if p0_rows:
        lines.extend(_event_table(p0_rows))
    else:
        lines.append("無。")
    lines.append("")

    lines.append("## 二、P1 高管離任且無繼任")
    lines.append("")
    p1_rows = [row for row in rows if _level(float(row.get("materiality") or 0.0)) == "P1"]
    if p1_rows:
        lines.extend(_event_table(p1_rows))
    else:
        lines.append("無。")
    lines.append("")

    lines.append("## 三、P2 例行變動（按時間）")
    lines.append("")
    p2_rows = [row for row in rows if _level(float(row.get("materiality") or 0.0)) == "P2"]
    if p2_rows:
        lines.extend(_event_table(p2_rows))
    else:
        lines.append("無。")
    lines.append("")

    lines.append("## 四、數據質量")
    lines.append("")
    failures = stats.get("text_failures") or []
    lines.append(f"- 文字抽取失敗：{len(failures)} 份" + (f"（{', '.join(failures)}）" if failures else ""))
    lines.append(f"- 僅標題判斷：{stats.get('title_only', 0)} 份")
    lines.append(f"- 未抽取到變動（需人工復核）：{stats.get('no_change', 0)} 份")
    lines.append(f"- 落庫事件：{stats.get('stored', 0)} 個")
    lines.append("")
    return "\n".join(lines)
