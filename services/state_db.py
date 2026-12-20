"""قاعدة حالة دائمة تُحفظ في الريبو (SQLite حقيقي، مش JSON).

الملف `data/leo_state.db` فيه الجداول اللي محتاجة تفضل موجودة بعد أي إعادة تشغيل:
  predictions · published · settings · promo_codes · logs

- على الاستضافة (GitHub Actions) نظام الملفات مؤقت، فالحالة بتتصدّر كل ١٥ دقيقة
  وتُستورد عند بدء التشغيل. المباريات نفسها مش محتاجة تتحفظ: بتُبنى من ملفات
  `data/fixtures/*.json` الموجودة في الريبو.
"""
from __future__ import annotations

import base64
import os
import sqlite3
import tempfile
from typing import Optional

import requests

import config
from data import store

PATH_IN_REPO = "data/leo_state.db"
REPO = os.environ.get("GITHUB_REPOSITORY", "getflowforge/leo-predict-bot")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
# settings مستثناة عن قصد: تصديرها كان بيرجّع مفاتيح التشغيل لقيمها الافتراضية (0)
STATE_TABLES = ["predictions", "published", "card_posts", "promo_codes", "logs"]


def _headers() -> dict:
    h = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    return h


def export_state() -> Optional[bytes]:
    """يبني ملف SQLite صغير بالحالة ويرجعه كبايتات."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    try:
        src = sqlite3.connect(config.DATABASE_PATH)
        src.row_factory = sqlite3.Row
        dst = sqlite3.connect(tmp.name)
        for table in STATE_TABLES:
            try:
                rows = src.execute(f"SELECT * FROM {table}").fetchall()
            except Exception:
                continue
            if not rows:
                continue
            cols = rows[0].keys()
            dst.execute(
                f"CREATE TABLE IF NOT EXISTS {table} (" + ", ".join(f'"{c}"' for c in cols) + ")"
            )
            dst.executemany(
                f'INSERT INTO {table} (' + ", ".join(f'"{c}"' for c in cols) + ") VALUES ("
                + ", ".join("?" for _ in cols) + ")",
                [tuple(r) for r in rows],
            )
        dst.commit()
        dst.close()
        src.close()
        with open(tmp.name, "rb") as fh:
            return fh.read()
    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


def commit_state(message: str = "state snapshot") -> bool:
    """يرفع الحالة للريبو عبر GitHub API."""
    data = export_state()
    if not data or not TOKEN:
        return False
    url = f"https://api.github.com/repos/{REPO}/contents/{PATH_IN_REPO}"
    sha = None
    try:
        r = requests.get(url, headers=_headers(), timeout=20)
        if r.status_code == 200:
            sha = r.json().get("sha")
    except Exception:
        pass
    body = {
        "message": message,
        "content": base64.b64encode(data).decode(),
        "branch": "main",
    }
    if sha:
        body["sha"] = sha
    try:
        return requests.put(url, headers=_headers(), json=body, timeout=40).status_code in (200, 201)
    except Exception:
        return False


def import_state() -> int:
    """يستورد الحالة المحفوظة عند بدء التشغيل. يرجّع عدد الصفوف المستوردة."""
    if not TOKEN:
        return 0
    url = f"https://api.github.com/repos/{REPO}/contents/{PATH_IN_REPO}"
    try:
        r = requests.get(url, headers=_headers(), timeout=25)
        if r.status_code != 200 or not r.json().get("content"):
            return 0
        raw = base64.b64decode(r.json()["content"])
    except Exception:
        return 0
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.write(raw)
    tmp.close()
    imported = 0
    try:
        src = sqlite3.connect(tmp.name)
        src.row_factory = sqlite3.Row
        with store.connect() as dst:
            for table in STATE_TABLES:
                try:
                    rows = src.execute(f"SELECT * FROM {table}").fetchall()
                except Exception:
                    continue
                if not rows:
                    continue
                cols = rows[0].keys()
                placeholders = ", ".join("?" for _ in cols)
                col_list = ", ".join(f'"{c}"' for c in cols)
                for row in rows:
                    try:
                        dst.execute(
                            f'INSERT OR REPLACE INTO {table} ({col_list}) VALUES ({placeholders})',
                            tuple(row),
                        )
                        imported += 1
                    except Exception:
                        continue
        src.close()
    except Exception:
        return imported
    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass
    return imported
