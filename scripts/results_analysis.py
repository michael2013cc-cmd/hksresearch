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

from hkexradar.analyzers.results import ResultsAnalyzer
from hkexradar.collector import latest_snapshot_path, load_snapshot, parse_payload
from hkexradar.normalizer import normalize_all
from hkexradar.pdf import download_pdf, extract_pages, pdf_filename
from hkexradar.store import EventStore
from hkexradar.results_brief import build_alerts, render_brief

ROOT = Path(__file__).resolve().parents[1]


def load_pdf(url: str, news_id: str, pdf_dir: Path) -> tuple[list[tuple[int, str]], str, str]:
    path = pdf_dir / pdf_filename(news_id)
    if not download_pdf(url, path):
        return [], "", "unavailable"
    return extract_pages(path)


def analyse(day: str) -> tuple[list[dict], dict]:
    raw = parse_payload(load_snapshot(latest_snapshot_path(ROOT / "data" / "raw" / day)))
    analyzer = ResultsAnalyzer()
    anns = [ann for ann in normalize_all(raw) if analyzer.matches(ann)]
    pdf_dir = ROOT / "data" / "raw" / day / "pdf"

    store = EventStore(ROOT / "data" / "events.db")
    rows: list[dict] = []
    stored = 0
    store_errors: list[str] = []
    no_amount = 0
    for ann in anns:
        pages, text, status = load_pdf(ann.file_url, ann.news_id, pdf_dir)
        result = analyzer.analyze(ann, text[:30000], pages=pages)
        if not result.events:
            if not result.warnings:
                continue
        for event in result.events:
            facts = {fact.key: fact.value for fact in event.facts}
            rev_evidence = next(
                (f.evidence for f in event.facts if f.key == "revenue"), None)
            profit_evidence = next(
                (f.evidence for f in event.facts if f.key == "profit"), None)
            evidence = rev_evidence or profit_evidence
            if not facts.get("revenue") and not facts.get("profit"):
                no_amount += 1
            rows.append({
                "time": ann.published_at.strftime("%H:%M"),
                "code": ann.primary_code,
                "name": ann.stock_name,
                "title": ann.title,
                "result_type": event.type,
                "revenue": facts.get("revenue", ""),
                "revenue_yoy_pct": facts.get("revenue_yoy_pct", ""),
                "profit": facts.get("profit", ""),
                "profit_yoy_pct": facts.get("profit_yoy_pct", ""),
                "currency": facts.get("currency", ""),
                "unit": facts.get("unit", ""),
                "turnaround": facts.get("turnaround", ""),
                "reason": facts.get("reason", ""),
                "page": evidence.page if evidence else None,
                "quote": evidence.quote if evidence else "",
                "materiality": event.materiality,
                "direction": event.direction,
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

    stats = {
        "date": day,
        "total": len(rows),
        "stored": stored,
        "store_errors": store_errors,
        "no_amount": no_amount,
        "text_failures": sorted({row["code"] for row in rows if row["text_status"] != "ok"}),
        "title_only": sum(1 for row in rows if row["text_status"] != "ok"),
    }
    return rows, stats


def main() -> int:
    parser = argparse.ArgumentParser(description="HKEX results / profit alert analysis")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()
    day = args.date

    rows, stats = analyse(day)
    alerts = build_alerts(rows)
    stats["level_counts"] = dict(Counter(alert["level"] for alert in alerts))

    now = datetime.now()
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    json_path = reports / f"{day}-results.json"
    md_path = reports / f"{day}-results.md"
    json_path.write_text(
        json.dumps({"stats": stats, "alerts": alerts, "events": rows},
                   ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    md_path.write_text(render_brief(rows, alerts, stats, now), encoding="utf-8")

    print(f"announcements={stats['total']} "
          f"p0={stats['level_counts'].get('P0', 0)} "
          f"p1={stats['level_counts'].get('P1', 0)} stored={stats['stored']}")
    print(f"brief: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
