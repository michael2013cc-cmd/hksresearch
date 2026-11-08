from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from hkexradar.dashboard import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
