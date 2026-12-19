"""يفحص أي الدوريات متاحة فعليًا على باقة API-Football الحالية (بعد تصفير الحصة)."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import api_football, store  # noqa: E402

LEAGUES = {
    233: "الدوري المصري",
    12: "CAF Champions League",
    20: "CAF Confederation Cup",
    307: "Saudi Pro League",
    203: "Turkish Super Lig",
    39: "Premier League",
    135: "Serie A",
    140: "La Liga",
    78: "Bundesliga",
    61: "Ligue 1",
    2: "UEFA Champions League",
}


def main() -> int:
    store.init_db()
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    out = {"date": day, "status": None, "leagues": {}, "date_endpoint_total": None}
    try:
        out["status"] = api_football.status()
    except Exception as exc:
        out["status"] = f"error: {exc}"
    try:
        items = api_football.fixtures_for_date(day)
        out["date_endpoint_total"] = len(items)
        leagues = sorted({(i.get("league") or {}).get("name") for i in items})
        out["date_endpoint_leagues"] = leagues
    except Exception as exc:
        out["date_endpoint_total"] = f"error: {exc}"
    for lid, name in LEAGUES.items():
        try:
            payload = api_football.get("fixtures", {"league": lid, "season": datetime.now().year})
            n = len(payload.get("response") or [])
            out["leagues"][f"{lid} {name}"] = f"ok ({n} fixtures)"
        except Exception as exc:
            out["leagues"][f"{lid} {name}"] = f"error: {str(exc)[:120]}"
    print("COVERAGE " + json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
