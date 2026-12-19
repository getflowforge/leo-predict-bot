"""مصدر واحد لجلب مباريات يوم: API-Football الأول، ولو رفض/وقف → football-data.org.

كل بناء بيسجّل مين اللي خدمه (api-football ولا football-data.org) عشان يبان في اللوج.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from data import api_football, fallback_fixtures, store

SOURCE_API = "api-football"
SOURCE_FALLBACK = "football-data"


def fetch_and_store(day: str) -> Tuple[int, str, str]:
    """يجيب مباريات اليوم ويخزّنها. بيرجع (العدد، المصدر، ملاحظة/سبب الفشل)."""
    note = ""
    try:
        items = api_football.fixtures_for_date(day)
        if items:
            n = api_football.store_fixtures(items)
            store.log("info", f"{n} مباراة ليوم {day} من API-Football", "fixtures")
            return n, SOURCE_API, ""
        note = "API-Football رجع صفر مباريات"
    except Exception as exc:  # حساب موقوف / حد الطلبات / أي خطأ شبكة
        note = f"API-Football فشل: {exc}"
        store.log("warn", f"{note} — بنجرب المصدر البديل ليوم {day}", "fixtures")

    rows = fallback_fixtures.fixture_rows_for_date(day)
    if rows:
        n = fallback_fixtures.store_rows(rows)
        store.log("warn", f"{n} مباراة ليوم {day} من football-data.org (بديل). {note}", "fixtures")
        return n, SOURCE_FALLBACK, note

    store.log("error", f"مفيش مباريات ليوم {day} من أي مصدر. {note}", "fixtures")
    return 0, "", note


def describe(source: str) -> str:
    if source == SOURCE_FALLBACK:
        return fallback_fixtures.coverage_note()
    if source == SOURCE_API:
        return "API-Football (المصدر الأساسي)"
    return "مفيش مصدر"
