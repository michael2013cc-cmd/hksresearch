from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

"""每日全链路 runner（P5）：日报 + 七族专项 + 兜底清单 + 跨族大事记 + 事件库备份。

失败显式记录（runs 表 + 控制台汇总），不中断其余步骤、不静默。

定时任务示例（每日 22:05 HKT，公告基本发完）：
  Windows 任务计划程序:  python scripts\run_daily.py --date 2026-11-08
  cron:                  5 22 * * 1-5  cd /path/to/hksreach && python scripts/run_daily.py --date $(date +\%F)
"""

import argparse
import shutil
import sqlite3
import os
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

from hkexradar.store import EventStore

ROOT = Path(__file__).resolve().parents[1]

# (脚本, 说明)；日报在最前，族专项随后，digest/backup 由 runner 自己做。
STEPS = [
    ("hkexradar.run", "全市场日报", ["--no-pdf"]),
    ("scripts/trading_status_analysis.py", "停复牌", []),
    ("scripts/trading_analysis.py", "交易", []),
    ("scripts/results_analysis.py", "业绩", []),
    ("scripts/capital_analysis.py", "资本动作", []),
    ("scripts/governance_analysis.py", "治理", []),
    ("scripts/dividend_analysis.py", "股息", []),
    ("scripts/ndr_analysis.py", "NDR", []),
    ("scripts/unclassified_report.py", "兜底清单", []),
]


def _run_step(script: str, day: str, extra: list[str]) -> tuple[bool, str]:
    if script.endswith(".py") and script.startswith("scripts"):
        command = [sys.executable, script, "--date", day, *extra]
    else:
        command = [sys.executable, "-m", script, "--date", day, *extra]
    # 子进程环境：UTF-8 打印 + 仓库根入 path（Windows cp950 控制台打印中文会崩）。
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(ROOT)
    try:
        completed = subprocess.run(
            command, cwd=ROOT, capture_output=True, text=True,
            timeout=1800, encoding="utf-8", errors="replace", env=env,
        )
    except subprocess.TimeoutExpired:
        return False, "timeout 1800s"
    if completed.returncode != 0:
        tail = (completed.stderr or completed.stdout or "").strip().splitlines()
        detail = tail[-1] if tail else "no output"
        return False, f"exit {completed.returncode}: {detail}"
    return True, (completed.stdout or "").strip().splitlines()[-1] if completed.stdout else "ok"


def _backup_events_db(day: str) -> Path | None:
    source = ROOT / "data" / "events.db"
    if not source.exists():
        return None
    backup_dir = ROOT / "data" / "backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    destination = backup_dir / f"events-{day}.db"
    # WAL 模式下用 sqlite backup API，保证拷贝时的一致性。
    with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
        src.backup(dst)
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="HKEX radar full daily chain runner")
    parser.add_argument("--date", default=date.today().isoformat())
    parser.add_argument("--skip", nargs="*", default=[],
                        help="skip step labels (全市场日报/停复牌/交易/业绩/资本动作/治理/股息/NDR/兜底清单)")
    args = parser.parse_args()
    day = args.date

    started_at = datetime.now().isoformat(timespec="seconds")
    counts: dict[str, int] = {}
    errors: list[str] = []

    for script, label, extra in STEPS:
        if label in args.skip:
            counts[label] = -1
            continue
        ok, detail = _run_step(script, day, extra)
        print(f"[{'OK' if ok else 'FAIL'}] {label}: {detail[:100]}")
        if ok:
            counts[label] = 0
        else:
            counts[label] = 0
            errors.append(f"{label}: {detail[:200]}")

    # 跨族大事记（含 links 表补链）
    digest_ok, digest_detail = _run_step("scripts/daily_digest.py", day, [])
    print(f"[{'OK' if digest_ok else 'FAIL'}] 跨族大事记: {digest_detail[:100]}")
    if not digest_ok:
        errors.append(f"跨族大事记: {digest_detail[:200]}")

    # 事件库备份
    backup = _backup_events_db(day)
    print(f"[{'OK' if backup else 'SKIP'}] 事件库备份: {backup or 'events.db 不存在'}")

    finished_at = datetime.now().isoformat(timespec="seconds")
    store = EventStore(ROOT / "data" / "events.db")
    run_id = store.log_run(day, started_at=started_at, finished_at=finished_at,
                           counts=counts, errors=errors)
    latest = store.latest_run(day)
    store.close()

    print(f"\nrun {run_id}: {'全部成功' if not errors else f'{len(errors)} 步失败'}")
    if latest and latest["errors"]:
        for error in latest["errors"]:
            print(f"  ! {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
