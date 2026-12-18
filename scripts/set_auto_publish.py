"""يفتح النشر التلقائي ويحفظ الحالة في الريبو.

    python scripts/set_auto_publish.py on|off
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data import store  # noqa: E402
from services import state_db  # noqa: E402


def main() -> int:
    want = (sys.argv[1] if len(sys.argv) > 1 else "on").lower()
    store.init_db()
    n = state_db.import_state()
    print("imported state rows:", n)
    value = "1" if want == "on" else "0"
    store.set_setting("publish_enabled", value)
    store.set_setting("auto_publish_enabled", value)
    print("publish_enabled =", store.get_setting("publish_enabled", "0"))
    print("auto_publish_enabled =", store.get_setting("auto_publish_enabled", "0"))
    ok = state_db.commit_state(f"settings: auto publish {value}")
    print("state committed:", ok)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
