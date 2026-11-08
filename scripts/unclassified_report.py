from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

"""兜底族（P5）：未被任何事件族路由的公告写入 unclassified 清单，不静默丢弃。

taxonomy 路由规则第 5 条：未知/未路由公告每周人工归类后回流分诊规则。
"""

import argparse
import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from hkexradar.analyzers.capital import CapitalActionsAnalyzer
from hkexradar.analyzers.dividend import DividendAnalyzer
from hkexradar.analyzers.governance import GovernanceAnalyzer
from hkexradar.analyzers.ndr import NdrAnalyzer
from hkexradar.analyzers.results import ResultsAnalyzer
from hkexradar.analyzers.trading import TradingAnalyzer
from hkexradar.analyzers.trading_status import TradingStatusAnalyzer
from hkexradar.collector import latest_snapshot_path, load_snapshot, parse_payload
from hkexradar.normalizer import normalize_all

ROOT = Path(__file__).resolve().parents[1]

FAMILY_MATCHERS = [
    ("trading_status", TradingStatusAnalyzer()),
    ("trading", TradingAnalyzer()),
    ("results", ResultsAnalyzer()),
    ("capital", CapitalActionsAnalyzer()),
    ("governance", GovernanceAnalyzer()),
    ("dividend", DividendAnalyzer()),
    ("ndr", NdrAnalyzer()),
]


def collect_unmatched(anns) -> list[dict]:
    rows = []
    for ann in anns:
        families = [name for name, matcher in FAMILY_MATCHERS if matcher.matches(ann)]
        if families:
            continue
        rows.append({
            "time": ann.published_at.strftime("%H:%M"),
            "code": ann.primary_code,
            "name": ann.stock_name,
            "title": ann.title,
            "headline_tags": list(ann.headline_tags or []),
            "doc_group": ann.doc_group,
            "news_id": ann.news_id,
        })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="HKEX unclassified announcements report")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()
    day = args.date

    raw = parse_payload(load_snapshot(latest_snapshot_path(ROOT / "data" / "raw" / day)))
    anns = normalize_all(raw)
    unmatched = collect_unmatched(anns)

    out_dir = ROOT / "data" / "unclassified"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{day}.json"
    json_path.write_text(
        json.dumps({"date": day, "total_announcements": len(anns),
                    "unclassified": unmatched},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    md_path = reports / f"{day}-unclassified.md"
    tag_counts = Counter(tag for row in unmatched for tag in row["headline_tags"]) or {}
    lines = [f"# 未路由公告清單 · {day}", ""]
    lines.append(
        f"> 全天 {len(anns)} 條公告，未命中任何事件族 {len(unmatched)} 條"
        f"（taxonomy 規則第 5 條：不靜默丟棄，每週人工歸類回流）。"
    )
    lines.append("")
    if tag_counts:
        lines.append("- 標籤分布：" + "、".join(
            f"{tag}×{count}" for tag, count in tag_counts.most_common(10)))
        lines.append("")
    if unmatched:
        lines.append("| 時間 | 代碼 | 公司 | 標題 | 標籤 |")
        lines.append("|---|---|---|---|---|")
        for row in unmatched:
            tags = "/".join(row["headline_tags"]) or "—"
            lines.append(
                f"| {row['time']} | {row['code']} | {row['name'][:14]} | "
                f"{row['title'][:60]} | {tags[:26]} |"
            )
    else:
        lines.append("無。")
    lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"announcements={len(anns)} unmatched={len(unmatched)}")
    print(f"list: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
