"""تنضيف صفوف الاختبار من قاعدة الحالة (test:*)."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data import store  # noqa: E402
from services import state_db  # noqa: E402

TABLES = ("predictions", "published", "card_posts")


def main() -> int:
    store.init_db()
    print("STATE_IMPORT", state_db.import_state())
    removed = {}
    with store.connect() as con:
        for table in TABLES:
            try:
                cur = con.execute(f"DELETE FROM {table} WHERE fixture_id LIKE 'test:%'")
                removed[table] = cur.rowcount or 0
            except Exception as exc:
                removed[table] = f"error: {exc}"
    print("REMOVED " + json.dumps(removed, ensure_ascii=False))
    print("COMMIT", state_db.commit_state("cleanup test rows"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
