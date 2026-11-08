from __future__ import annotations

"""本地可视化仪表盘（零新增依赖）：标准库 http.server + 事件库 SQLite。

按事件族分类组织（taxonomy 主族优先级 110→50），与 run_daily.py 产出联动。
仅绑定 127.0.0.1；启动：python scripts/dashboard.py [--port 8321] [--no-browser]
"""

import argparse
import json
import re
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .digest import FAMILY_ORDER
from .store import EventStore

ROOT = Path(__file__).resolve().parents[1]
_LEVELS = (("P0", 90), ("P1", 70), ("P2", 0))
_REPORT_NAME = re.compile(r"^[A-Za-z0-9._-]+\.md$")


def level_of(materiality) -> str:
    try:
        value = float(materiality)
    except (TypeError, ValueError):
        return "P2"
    for label, floor in _LEVELS:
        if value >= floor:
            return label
    return "P2"


def available_dates(store: EventStore) -> list[str]:
    rows = store.conn.execute(
        "SELECT DISTINCT substr(published_at, 1, 10) AS day FROM documents "
        "ORDER BY day DESC"
    ).fetchall()
    return [row["day"] for row in rows if row["day"]]


def _family_label(family: str) -> str:
    return next((label for name, label, _ in FAMILY_ORDER if name == family), family)


def _event_view(event: dict) -> dict:
    return {
        "event_id": event["event_id"],
        "family": event["family"],
        "type": event["type"],
        "code": event["code"],
        "name": event["name"],
        "title": event.get("title") or "",
        "summary": event.get("summary") or "",
        "time": (event.get("published_at") or "")[11:16],
        "level": level_of(event.get("materiality")),
        "materiality": event.get("materiality"),
        "url": event.get("url") or "",
        "news_id": event.get("news_id") or "",
    }


def build_day_payload(store: EventStore, day: str, unclassified_dir: Path | None) -> dict:
    events = store.events_for_day(day)

    families = []
    for family, _, _ in FAMILY_ORDER:
        family_events = sorted(
            (event for event in events if event["family"] == family),
            key=lambda event: (event.get("published_at") or "", event.get("code") or ""),
        )
        if not family_events:
            continue
        families.append({
            "family": family,
            "label": _family_label(family),
            "total": len(family_events),
            "p0": sum(1 for event in family_events if level_of(event["materiality"]) == "P0"),
            "p1": sum(1 for event in family_events if level_of(event["materiality"]) == "P1"),
            "events": [_event_view(event) for event in family_events],
        })

    p0_events = [_event_view(event) for event in events
                 if level_of(event["materiality"]) == "P0"]
    p0_events.sort(key=lambda event: (event["time"], event["code"]))

    unclassified = []
    if unclassified_dir is not None:
        path = Path(unclassified_dir) / f"{day}.json"
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
            unclassified = payload.get("unclassified", [])

    return {
        "date": day,
        "overview": {
            "total": len(events),
            "p0": sum(1 for event in events if level_of(event["materiality"]) == "P0"),
            "p1": sum(1 for event in events if level_of(event["materiality"]) == "P1"),
            "families": len(families),
            "unclassified": len(unclassified),
        },
        "families": families,
        "p0_events": p0_events,
        "unclassified": unclassified,
    }


def event_detail(store: EventStore, event_id: str) -> dict | None:
    row = store.conn.execute(
        "SELECT e.*, d.name, d.published_at, d.title, d.url FROM events e "
        "JOIN documents d ON d.news_id = e.news_id WHERE e.event_id = ?",
        (event_id,),
    ).fetchone()
    if row is None:
        return None
    event = dict(row)
    facts = [
        {
            "key": fact["key"],
            "value": fact["value"],
            "page": fact["page"],
            "quote": fact["quote"],
        }
        for fact in store.facts_for_event(event_id)
    ]
    return {
        "event": {
            "event_id": event_id,
            "family": event["family"],
            "type": event["type"],
            "code": event["code"],
            "name": event["name"],
            "title": event.get("title") or "",
            "summary": event.get("summary") or "",
            "time": (event.get("published_at") or "")[11:16],
            "level": level_of(event.get("materiality")),
            "url": event.get("url") or "",
        },
        "facts": facts,
    }


class DashboardHandler(BaseHTTPRequestHandler):
    store_path: Path = ROOT / "data" / "events.db"
    unclassified_dir: Path = ROOT / "data" / "unclassified"
    reports_dir: Path = ROOT / "reports"

    def log_message(self, *args):  # 静默访问日志
        pass

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path, content_type: str) -> None:
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 - 标准库命名
        parsed = urlparse(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)

        if route == "/":
            return self._file(Path(__file__).with_name("dashboard.html"),
                              "text/html; charset=utf-8")

        try:
            with EventStore(self.store_path) as store:
                if route == "/api/dates":
                    return self._json({"dates": available_dates(store)})
                if route == "/api/day":
                    day = (query.get("date") or [None])[0]
                    dates = available_dates(store)
                    day = day if day in dates else (dates[0] if dates else day)
                    return self._json(build_day_payload(store, day, self.unclassified_dir))
                if route == "/api/event":
                    event_id = (query.get("id") or [""])[0]
                    detail = event_detail(store, event_id)
                    if detail is None:
                        return self._json({"error": "not found"}, 404)
                    return self._json(detail)
        except Exception as exc:  # noqa: BLE001 - 任何库错误都以 JSON 显式返回
            return self._json({"error": str(exc)}, 500)

        if route.startswith("/report/"):
            name = route[len("/report/"):]
            if not _REPORT_NAME.match(name):
                return self._json({"error": "invalid name"}, 400)
            path = (self.reports_dir / name).resolve()
            if path.parent != self.reports_dir.resolve() or not path.exists():
                return self._json({"error": "not found"}, 404)
            return self._file(path, "text/markdown; charset=utf-8")

        return self._json({"error": "not found"}, 404)


def serve(port: int = 8321, open_browser: bool = True) -> None:
    address = ("127.0.0.1", port)
    server = ThreadingHTTPServer(address, DashboardHandler)
    url = f"http://127.0.0.1:{port}/"
    print(f"仪表盘: {url}  (Ctrl+C 退出)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n退出")
    finally:
        server.server_close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HKEX radar local dashboard")
    parser.add_argument("--port", type=int, default=8321)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    serve(port=args.port, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
