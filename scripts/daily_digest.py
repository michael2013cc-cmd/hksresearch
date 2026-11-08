from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

"""跨族大事记（P5）：当日全部事件族合并为一份大事记，主族优先级排序。"""

import argparse
import json
from datetime import date, datetime
from pathlib import Path

from hkexradar.digest import build_digest
from hkexradar.store import EventStore

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description="HKEX cross-family daily digest")
    parser.add_argument("--date", default=date.today().isoformat())
    args = parser.parse_args()
    day = args.date

    store = EventStore(ROOT / "data" / "events.db")
    links_added = store.populate_day_links(day)
    events = store.events_for_day(day)
    store.close()

    unclassified_path = ROOT / "data" / "unclassified" / f"{day}.json"
    unclassified = []
    if unclassified_path.exists():
        payload = json.loads(unclassified_path.read_text(encoding="utf-8"))
        unclassified = payload.get("unclassified", [])

    md = build_digest(day, events, unclassified)

    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    md_path = reports / f"{day}-digest.md"
    md_path.write_text(md, encoding="utf-8")
    json_path = reports / f"{day}-digest.json"
    json_path.write_text(
        json.dumps({"date": day, "events": len(events), "links_added": links_added,
                    "unclassified": len(unclassified)},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    print(f"events={len(events)} links_added={links_added} unclassified={len(unclassified)}")
    print(f"digest: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
