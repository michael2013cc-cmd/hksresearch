from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import argparse
import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from hkexradar.analyzers.governance import GovernanceAnalyzer
from hkexradar.collector import latest_snapshot_path, load_snapshot, parse_payload
from hkexradar.normalizer import normalize_all
from hkexradar.pdf import download_pdf, extract_pages, pdf_filename
from hkexradar.store import EventStore
from hkexradar.governance_brief import build_alerts, dedupe_rows, render_brief

ROOT = Path(__file__).resolve().parents[1]


def load_pdf(url: str, news_id: str, pdf_dir: Path) -> tuple[list[tuple[int, str]], str, str]:
    path = pdf_dir / pdf_filename(news_id)
    if not download_pdf(url, path):
        return [], "", "unavailable"
    return extract_pages(path)


def analyse(day: str) -> tuple[list[dict], list[dict], dict]:
    raw = parse_payload(load_snapshot(latest_snapshot_path(ROOT / "data" / "raw" / day)))
    analyzer = GovernanceAnalyzer()
    anns = [ann for ann in normalize_all(raw) if analyzer.matches(ann)]
    pdf_dir = ROOT / "data" / "raw" / day / "pdf"

    rows: list[dict] = []
    store = EventStore(ROOT / "data" / "events.db")
    stored = 0
    store_errors: list[str] = []
    no_change = 0
    for ann in anns:
        pages, text, status = load_pdf(ann.file_url, ann.news_id, pdf_dir)
        result = analyzer.analyze(ann, text[:30000], pages=pages)
        if not result.events:
            no_change += 1
        for event in result.events:
            facts = {fact.key: fact.value for fact in event.facts}
            person_evidence = next((f.evidence for f in event.facts if f.key == "person"), None)
            rows.append({
                "time": ann.published_at.strftime("%H:%M"),
                "code": ann.primary_code,
                "name": ann.stock_name,
                "title": ann.title,
                "action": event.type,
                "role_text": facts.get("role", ""),
                "role_class": {
                    fact.key: fact.value for fact in event.facts
                }.get("role_class", ""),
                "person": facts.get("person", ""),
                "effective_date": facts.get("effective_date", ""),
                "reason": facts.get("reason", ""),
                "has_successor": facts.get("has_successor", ""),
                "acting": facts.get("acting", ""),
                "disagreement": facts.get("disagreement", ""),
                "page": person_evidence.page if person_evidence else None,
                "quote": person_evidence.quote if person_evidence else "",
                "materiality": event.materiality,
                "text_status": status,
                "news_id": ann.news_id,
                "warning": result.warnings[0] if result.warnings else "",
            })
            try:
                store.add_result(ann, result)
                stored += 1
            except Exception as exc:  # noqa: BLE001 - 单份归档失败不应中断整日分析
                store_errors.append(f"{ann.primary_code}: {exc}")
    store.close()

    kept, dropped = dedupe_rows(rows)
    stats = {
        "date": day,
        "total": len(rows),
        "unique": len(kept),
        "duplicates": len(dropped),
        "stored": stored,
        "store_errors": store_errors,
        "no_change": no_change,
        "text_failures": [row["code"] for row in rows if row["text_status"] != "ok"],
        "title_only": sum(1 for row in rows if row["text_status"] != "ok"),
    }
    return kept, dropped, stats


def main() -> int:
    parser = argparse.ArgumentParser(description="HKEX governance change analysis")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()
    day = args.date

    rows, dropped, stats = analyse(day)
    alerts = build_alerts(rows)
    stats["level_counts"] = dict(Counter(alert["level"] for alert in alerts))
    stats["alert_counts"] = stats["level_counts"]

    now = datetime.now()
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    json_path = reports / f"{day}-governance.json"
    md_path = reports / f"{day}-governance.md"
    json_path.write_text(
        json.dumps({"stats": stats, "alerts": alerts, "events": rows, "dropped": dropped},
                   ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    md_path.write_text(render_brief(rows, alerts, stats, now), encoding="utf-8")

    print(f"announcements={stats['total']} unique={stats['unique']} "
          f"p0={stats['level_counts'].get('P0', 0)} "
          f"p1={stats['level_counts'].get('P1', 0)} stored={stats['stored']}")
    print(f"brief: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
