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

from hkexradar.analyzers.dividend import DividendAnalyzer
from hkexradar.collector import latest_snapshot_path, load_snapshot, parse_payload
from hkexradar.marketdata import fetch_day
from hkexradar.normalizer import normalize_all
from hkexradar.pdf import download_pdf, extract_pages, pdf_filename
from hkexradar.store import EventStore
from hkexradar.dividend_brief import attach_market, build_alerts, load_thresholds, render_brief

ROOT = Path(__file__).resolve().parents[1]


def load_pdf(url: str, news_id: str, pdf_dir: Path) -> tuple[list[tuple[int, str]], str, str]:
    path = pdf_dir / pdf_filename(news_id)
    if not download_pdf(url, path):
        return [], "", "unavailable"
    return extract_pages(path)


def analyse(day: str) -> tuple[list[dict], dict]:
    raw = parse_payload(load_snapshot(latest_snapshot_path(ROOT / "data" / "raw" / day)))
    analyzer = DividendAnalyzer()
    anns = [ann for ann in normalize_all(raw) if analyzer.matches(ann)]
    pdf_dir = ROOT / "data" / "raw" / day / "pdf"

    quotes = {}
    market_error = ""
    try:
        quotes = fetch_day(date.fromisoformat(day), ROOT / "data" / "cache" / "market")
    except Exception as exc:  # noqa: BLE001 - 行情失败只影响股息率列
        market_error = str(exc)

    store = EventStore(ROOT / "data" / "events.db")
    rows: list[dict] = []
    stored = 0
    store_errors: list[str] = []
    no_amount = 0
    for ann in anns:
        pages, text, status = load_pdf(ann.file_url, ann.news_id, pdf_dir)
        result = analyzer.analyze(ann, text[:30000], pages=pages)
        if not result.events:
            continue
        for event in result.events:
            facts = {fact.key: fact.value for fact in event.facts}
            dps_evidence = next(
                (f.evidence for f in event.facts if f.key == "dps"), None)
            # 同比基準：事件庫上一期每股股息（analyzer 已统一为每股口径）。
            prev = store.latest_fact(ann.primary_code, "dps")
            row = {
                "time": ann.published_at.strftime("%H:%M"),
                "code": ann.primary_code,
                "name": ann.stock_name,
                "title": ann.title,
                "dividend_type": facts.get("dividend_type", ""),
                "dps": facts.get("dps", ""),
                "currency": facts.get("currency", ""),
                "basis": facts.get("basis", ""),
                "ex_date": facts.get("ex_date", ""),
                "record_date": facts.get("record_date", ""),
                "payment_date": facts.get("payment_date", ""),
                "period_end": facts.get("period_end", ""),
                "total_amount": facts.get("total_amount", ""),
                "nature": facts.get("nature", ""),
                "page": dps_evidence.page if dps_evidence else None,
                "quote": dps_evidence.quote if dps_evidence else "",
                "materiality": event.materiality,
                "text_status": status,
                "news_id": ann.news_id,
                "prev_dps": prev["value"] if prev else None,
                "warning": result.warnings[0] if result.warnings else "",
            }
            if not row["dps"]:
                no_amount += 1
            rows.append(row)
            try:
                store.add_result(ann, result)
                stored += 1
            except Exception as exc:  # noqa: BLE001 - 单份归档失败不应中断整日分析
                store_errors.append(f"{ann.primary_code}: {exc}")
    store.close()

    attach_market(rows, quotes)
    stats = {
        "date": day,
        "total": len(rows),
        "stored": stored,
        "store_errors": store_errors,
        "no_amount": no_amount,
        "market_quotes": len(quotes),
        "market_matched": sum(1 for row in rows if row.get("dividend_yield") is not None),
        "market_error": market_error,
        "text_failures": sorted({row["code"] for row in rows if row["text_status"] != "ok"}),
        "title_only": sum(1 for row in rows if row["text_status"] != "ok"),
    }
    return rows, stats


def main() -> int:
    parser = argparse.ArgumentParser(description="HKEX dividend / distribution analysis")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()
    day = args.date

    rows, stats = analyse(day)
    alerts = build_alerts(rows, load_thresholds(ROOT))
    stats["level_counts"] = dict(Counter(alert["level"] for alert in alerts))

    now = datetime.now()
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    json_path = reports / f"{day}-dividend.json"
    md_path = reports / f"{day}-dividend.md"
    json_path.write_text(
        json.dumps({"stats": stats, "alerts": alerts, "events": rows},
                   ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    md_path.write_text(render_brief(rows, alerts, stats, now), encoding="utf-8")

    print(f"announcements={stats['total']} "
          f"p1={stats['level_counts'].get('P1', 0)} stored={stats['stored']}")
    print(f"brief: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
