"""يعرض ماتشات اليوم المهمة (فلتر الفرق/الدوريات) بمواعيد القاهرة."""
from __future__ import annotations

import sys
import os
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import api_football, store  # noqa: E402
from services import leagues  # noqa: E402


def main() -> int:
    store.init_db()
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    items = api_football.fixtures_for_date(day)
    rows = []
    for i in items:
        lg = (i.get("league") or {}).get("name") or ""
        home = ((i.get("teams") or {}).get("home") or {}).get("name") or ""
        away = ((i.get("teams") or {}).get("away") or {}).get("name") or ""
        if not leagues.is_important(lg, home, away):
            continue
        ko = (i.get("fixture") or {}).get("date") or ""
        try:
            local = datetime.fromisoformat(ko.replace("Z", "+00:00")).astimezone(config.TZ).strftime("%H:%M")
        except Exception:
            local = ko
        rows.append((ko, local, lg, home, away))
    rows.sort()
    print(f"IMPORTANT_TODAY {len(rows)}")
    for _, local, lg, home, away in rows:
        print(f"{local} | {lg} | {home} x {away}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
