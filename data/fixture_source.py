"""مصدر واحد لجلب مباريات يوم: football-data.org (أوروبا) + TheSportsDB (مصر).

API-Football مقفول من المسار لأن الحساب موقوف — بيتفتح بس بالفلاج
`USE_API_FOOTBALL=1` لو الحساب رجع. الأولوية للدوري المصري لأنه جمهور الجروب.
"""
from __future__ import annotations

from typing import List, Tuple

import config
from data import api_football, fallback_fixtures, store, thesportsdb

SOURCE_API = "api-football"
SOURCE_FOOTBALL_DATA = "football-data"
SOURCE_TSDB = "thesportsdb"

# معرّفات الماتشات المطابقة لآخر يوم اتجاب (اللي اتحفظ فعلًا) — البناء بيستخدمها
# عشان يمسح أي صف قديم لماتش مش في القائمة دي.
LAST_IDS: List[str] = []


def last_ids() -> List[str]:
    return list(LAST_IDS)


def fetch_and_store(day: str) -> Tuple[int, str, str]:
    """يجيب مباريات اليوم ويخزّنها. بيرجع (العدد، المصدر، ملاحظة/سبب الفشل)."""
    notes: List[str] = []
    used: List[str] = []
    rows = []

    # 1) الدوري المصري الأول — أهم دوري لجمهورنا
    try:
        egypt = thesportsdb.fixture_rows_for_date(day)
        if egypt:
            rows.extend(egypt)
            used.append(SOURCE_TSDB)
    except Exception as exc:
        notes.append(f"TheSportsDB فشل: {exc}")
        store.log("warn", f"TheSportsDB فشل ليوم {day}: {exc}", "fixtures")

    # 2) الدوريات الأوروبية + أبطال أوروبا
    try:
        europe = fallback_fixtures.fixture_rows_for_date(day)
        if europe:
            rows.extend(europe)
            used.append(SOURCE_FOOTBALL_DATA)
    except Exception as exc:
        notes.append(f"football-data فشل: {exc}")
        store.log("warn", f"football-data فشل ليوم {day}: {exc}", "fixtures")

    # 3) API-Football — مقفول افتراضيًا
    if getattr(config, "USE_API_FOOTBALL", False):
        try:
            items = api_football.fixtures_for_date(day)
            if items:
                n = api_football.store_fixtures(items)
                store.log("info", f"{n} مباراة ليوم {day} من API-Football", "fixtures")
                return n, SOURCE_API, "; ".join(notes)
            notes.append("API-Football رجع صفر مباريات")
        except Exception as exc:
            notes.append(f"API-Football فشل: {exc}")

    seen = set()
    unique = []
    for row in rows:
        fid = str(row.get("id") or "")
        if fid and fid not in seen:
            seen.add(fid)
            unique.append(row)

    global LAST_IDS
    LAST_IDS = [str(r.get("id")) for r in unique if r.get("id")]
    if unique:
        n = store_rows(unique)
        source = "+".join(used)
        store.log("info", f"{n} مباراة ليوم {day} من {source}", "fixtures")
        return n, source, "; ".join(notes)

    store.log("error", f"مفيش مباريات ليوم {day} من أي مصدر. {'; '.join(notes)}", "fixtures")
    return 0, "", "; ".join(notes)


def store_rows(rows) -> int:
    n = 0
    for row in rows:
        store.upsert_fixture(row)
        n += 1
    return n


def describe(source: str) -> str:
    if source == SOURCE_API:
        return "API-Football (المصدر الأساسي)"
    if not source:
        return "مفيش مصدر"
    parts = []
    if SOURCE_TSDB in source:
        parts.append("الدوري المصري: TheSportsDB (مجاني)")
    if SOURCE_FOOTBALL_DATA in source:
        parts.append(fallback_fixtures.coverage_note())
    return " + ".join(parts)
