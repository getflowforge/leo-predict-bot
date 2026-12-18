"""تهيئة قاعدة البيانات من الملفات المخزنة (بدون أي طلبات API).

بيتشغل تلقائيًا لو قاعدة البيانات فاضية، وكمان يدويًا: python bootstrap.py
"""
from __future__ import annotations

import os

import config
from data import api_football, store
from services.predictor import LEAGUES

DATA_DIR = os.path.join(config.BASE_DIR, "data", "fixtures")
SEASONS = [2022, 2023, 2024]


def bootstrap(force: bool = False) -> dict:
    store.init_db()
    counts = store.count_fixtures()
    if counts.get("football", 0) > 0 and not force:
        return {"skipped": True, "football": counts.get("football", 0)}
    n = api_football.import_local_files(DATA_DIR, LEAGUES, SEASONS)
    store.log("info", f"استيراد {n} مباراة من الملفات المحلية", "bootstrap")
    return {"imported": n, "football": store.count_fixtures().get("football", 0)}


if __name__ == "__main__":
    print(bootstrap(force="--force" in os.sys.argv))
