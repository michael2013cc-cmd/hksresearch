from __future__ import annotations

"""跨族大事记（P5）：合并当日全部事件族，按主族优先级排序。"""

from pathlib import Path

from .config import load_yaml

# 主族优先级（taxonomy §2）：只决定排序，不改变告警时效。
FAMILY_ORDER: list[tuple[str, str, int]] = [
    ("trading_status", "停復牌", 110),
    ("trading", "交易", 100),
    ("results", "業績", 90),
    ("capital", "資本動作", 80),
    ("governance", "治理", 70),
    ("dividend", "股息", 60),
    ("ndr", "NDR 回購", 50),
]


def load_family_priorities(root: Path | None = None) -> dict[str, int]:
    """从架构设计文档固化的优先级；如无配置文件则用内置顺序。"""
    if root is not None:
        loaded = load_yaml(root / "config" / "analyzers" / "families.yaml")
        if loaded.get("families"):
            return {row["family"]: int(row["priority"]) for row in loaded["families"]}
    return {family: priority for family, _, priority in FAMILY_ORDER}


def _level(materiality) -> str:
    try:
        value = float(materiality)
    except (TypeError, ValueError):
        return "P2"
    if value >= 90:
        return "P0"
    if value >= 70:
        return "P1"
    return "P2"


def _cell(value, limit: int = 110) -> str:
    text = str(value if value not in (None, "") else "—").replace("|", "／")
    return text[:limit]


def build_digest(day: str, events: list[dict], unclassified: list[dict]) -> str:
    """events: store.events_for_day(day) 的行；unclassified: 未路由公告。"""
    priorities = {family: index for index, (family, _, _) in enumerate(FAMILY_ORDER)}
    labels = {family: label for family, label, _ in FAMILY_ORDER}

    grouped: dict[str, list[dict]] = {}
    for event in events:
        grouped.setdefault(event.get("family", "other"), []).append(event)

    total_p0 = sum(1 for event in events if _level(event.get("materiality")) == "P0")
    total_p1 = sum(1 for event in events if _level(event.get("materiality")) == "P1")

    lines = [f"# 跨族大事記 · {day}", ""]
    lines.append(
        f"> 共 {len(events)} 個事件；P0 {total_p0}、P1 {total_p1}；"
        f"未路由公告 {len(unclassified)} 條（見兜底清單，不靜默丟棄）。"
    )
    lines.append("")
    lines.append("- 排序按主族優先級（停復牌 110 → … → NDR 50），族內按時間；P0/P1 為當日必看。")
    lines.append("- 各族的抽取口徑、告警閾值與已知缺口見 skills/hkex-radar/references/ 對應 playbook。")
    lines.append("")

    ordered_families = sorted(grouped, key=lambda family: priorities.get(family, 99))
    if not events:
        lines.append("今日無事件。")
        lines.append("")

    for family in ordered_families:
        family_events = sorted(
            grouped[family],
            key=lambda event: (event.get("published_at") or "", event.get("code") or ""),
        )
        lines.append(f"## {labels.get(family, family)}")
        lines.append("")
        lines.append("| 時間 | 級別 | 代碼 | 公司 | 類型 | 摘要 |")
        lines.append("|---|---|---|---|---|---|")
        for event in family_events:
            time = (event.get("published_at") or "")[11:16]
            lines.append(
                f"| {_cell(time, 8)} | {_level(event.get('materiality'))} | "
                f"{_cell(event.get('code'), 8)} | {_cell(event.get('name'), 16)} | "
                f"{_cell(event.get('type'), 12)} | {_cell(event.get('summary'), 80)} |"
            )
        lines.append("")

    lines.append("## 兜底清單（未路由公告，每週人工歸類）")
    lines.append("")
    if unclassified:
        lines.append("| 時間 | 代碼 | 公司 | 標題 | 標籤 |")
        lines.append("|---|---|---|---|---|")
        for row in unclassified:
            time = str(row.get("time") or "")[:8]
            lines.append(
                f"| {_cell(time, 8)} | {_cell(row.get('code'), 8)} | "
                f"{_cell(row.get('name'), 16)} | {_cell(row.get('title'), 60)} | "
                f"{_cell('/'.join(row.get('headline_tags') or []), 30)} |"
            )
    else:
        lines.append("無。")
    lines.append("")
    return "\n".join(lines)
