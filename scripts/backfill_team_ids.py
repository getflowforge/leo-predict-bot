"""يملأ home_id / away_id للتوقعات من ملفات المباريات المخزّنة (بدون أي طلب API).

    python scripts/backfill_team_ids.py

المصدر: data/fixtures/*.json (ردود API-Football الخام) — كل مباراة فيها
teams.home.id / teams.away.id مع الاسم. المطابقة بالاسم الرسمي للمزوّد.
"""
from __future__ import annotations

import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402

FIXTURE_DIR = os.path.join(config.BASE_DIR, "data", "fixtures")
TODAY_CACHE = os.path.join(config.BASE_DIR, "data", "today.json")


def name_to_id() -> dict:
    mapping: dict = {}
    for path in glob.glob(os.path.join(FIXTURE_DIR, "*.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            continue
        for item in data.get("response", []) or []:
            teams = item.get("teams") or {}
            for side in ("home", "away"):
                team = teams.get(side) or {}
                tid, name = team.get("id"), team.get("name")
                if tid and name:
                    mapping.setdefault(str(name).strip().lower(), str(tid))
    return mapping


def main() -> int:
    mapping = name_to_id()
    print("أسماء فرق معروفة:", len(mapping))
    if not mapping:
        print("مفيش ملفات مباريات — مش هعمل حاجة")
        return 1

    filled = missing = 0

    # 1) كاش اليوم في الريبو
    try:
        with open(TODAY_CACHE, encoding="utf-8") as fh:
            today = json.load(fh)
    except Exception:
        today = {"predictions": []}
    for item in today.get("predictions", []):
        h = mapping.get((item.get("home_name") or "").strip().lower())
        a = mapping.get((item.get("away_name") or "").strip().lower())
        if h and a:
            item["home_id"], item["away_id"] = h, a
            filled += 1
        else:
            missing += 1
            print("  مش لاقي معرّف:", item.get("home_name"), "×", item.get("away_name"))
    with open(TODAY_CACHE, "w", encoding="utf-8") as fh:
        json.dump(today, fh, ensure_ascii=False, indent=1)
    print("today.json — اتظبط:", filled, "| ناقص:", missing)

    # 2) قاعدة البيانات
    store.init_db()
    db_filled = 0
    with store.connect() as con:
        rows = con.execute("SELECT id, home_name, away_name, home_id, away_id FROM predictions").fetchall()
        for r in rows:
            h = r["home_id"] or mapping.get((r["home_name"] or "").strip().lower())
            a = r["away_id"] or mapping.get((r["away_name"] or "").strip().lower())
            if h and a and (h != r["home_id"] or a != r["away_id"]):
                con.execute("UPDATE predictions SET home_id=?, away_id=? WHERE id=?", (str(h), str(a), r["id"]))
                db_filled += 1
    print("قاعدة البيانات — اتحدّث:", db_filled)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
