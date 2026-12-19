"""تشخيص خدمة النتايج: توزيع الدوريات، حالات الماتشات، ومطابقة التوقعات."""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data import api_football, store  # noqa: E402


def main() -> int:
    store.init_db()
    day = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    items = api_football.fixtures_for_date(day)
    leagues = Counter((i.get("league") or {}).get("name") for i in items)
    statuses = Counter(((i.get("fixture") or {}).get("status") or {}).get("short") for i in items)
    print("DAY", day, "items", len(items))
    print("STATUSES", json.dumps(dict(statuses), ensure_ascii=False))
    print("LEAGUES_TOP", json.dumps(leagues.most_common(15), ensure_ascii=False))
    ids = {f"football:{(i.get('fixture') or {}).get('id')}" for i in items}
    preds = store.predictions_by_status(None, limit=2000)
    mine = [p for p in preds if str(p.get("kickoff") or "").startswith(day)]
    matched = [p for p in mine if p.get("fixture_id") in ids]
    print("MY_PREDS", len(mine), "MATCHED", len(matched))
    sample = []
    for p in mine[:5]:
        sample.append({"fx": p.get("fixture_id"), "match": f"{p.get('home_name')} × {p.get('away_name')}",
                       "status": p.get("status"), "actual": p.get("actual"), "hit": p.get("hit")})
    print("SAMPLE", json.dumps(sample, ensure_ascii=False))
    with store.connect() as con:
        rows = con.execute("SELECT status, count(*) c FROM fixtures WHERE substr(kickoff,1,10)=? GROUP BY status",
                           (day,)).fetchall()
    print("STORED_STATUS", json.dumps({r["status"]: r["c"] for r in rows}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
