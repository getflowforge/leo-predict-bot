"""قاعدة حالة دائمة تُحفظ في الريبو (SQLite حقيقي، مش JSON).

الملف `data/leo_state.db` فيه الجداول اللي محتاجة تفضل موجودة بعد أي إعادة تشغيل:
  predictions · published · settings · promo_codes · logs

- على الاستضافة (GitHub Actions) نظام الملفات مؤقت، فالحالة بتتصدّر كل ١٥ دقيقة
  وتُستورد عند بدء التشغيل. المباريات نفسها مش محتاجة تتحفظ: بتُبنى من ملفات
  `data/fixtures/*.json` الموجودة في الريبو.
"""
from __future__ import annotations

import base64
import json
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


MATCHED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "matched"
)


def matched_ids(day: str):
    """معرّفات الماتشات المطابقة اللي اتكتبت وقت البناء لليوم ده (لو موجودة)."""
    try:
        with open(os.path.join(MATCHED_DIR, f"{day}.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        return [str(i) for i in data.get("fixture_ids", []) if i]
    except Exception:
        return []


def prune_con(con, days=None) -> int:
    """يمسح أي صف لماتش مش في قائمة المطابقة لليوم نفسه.

    بيشتغل على الأيام اللي عندها ملف مطابقة بس، فسجل الأيام القديمة ما بيتلمسش.
    """
    if days is None:
        try:
            days = sorted(f[:-5] for f in os.listdir(MATCHED_DIR) if f.endswith(".json"))[-7:]
        except Exception:
            days = []
    removed = 0
    for table in ("predictions", "published", "card_posts"):
        try:
            removed += con.execute(f"DELETE FROM {table} WHERE fixture_id LIKE 'test:%'").rowcount or 0
        except Exception:
            pass
    for day in days:
        ids = matched_ids(day)
        if not ids:
            continue
        marks = ", ".join("?" for _ in ids)
        try:
            stale = [r[0] for r in con.execute(
                f"SELECT DISTINCT fixture_id FROM predictions WHERE kickoff LIKE ? AND fixture_id NOT IN ({marks})",
                [day + "%"] + ids,
            ).fetchall()]
        except Exception:
            stale = []
        for table, clause, params in (
            ("predictions", f"fixture_id IN ({', '.join('?' for _ in stale)})", stale),
            ("published", f"fixture_id IN ({', '.join('?' for _ in stale)})", stale),
            ("card_posts", f"fixture_id IN ({', '.join('?' for _ in stale)})", stale),
        ):
            if not stale:
                break
            try:
                removed += con.execute(f"DELETE FROM {table} WHERE {clause}", params).rowcount or 0
            except Exception:
                pass
        for table, col in (("published", "published_at"), ("card_posts", "day")):
            try:
                removed += con.execute(
                    f"DELETE FROM {table} WHERE {col} LIKE ? AND fixture_id NOT IN "
                    f"(SELECT fixture_id FROM predictions WHERE kickoff LIKE ?)",
                    [day + "%", day + "%"],
                ).rowcount or 0
            except Exception:
                pass
    return removed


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
            # صفوف الاختبار (fixture_id بيبدأ بـtest:) بتتكتب محليًا وقت تشغيل
            # الاختبارات — عمرها ما تطلع في snapshot متسجل في الريبو.
            rows = [r for r in rows if not str(r["fixture_id"] if "fixture_id" in r.keys() else "").startswith("test:")]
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
        try:
            removed = prune_con(dst)
            if removed:
                print("state prune removed", removed)
        except Exception as exc:
            print("state prune failed", exc)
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



def _merge_graded(local_bytes: bytes, remote_bytes: Optional[bytes]) -> bytes:
    """ما ينزّلش صف متقيّم لحالة غير متقيّمة.

    جوبات قديمة (شغالة على نسخة في الذاكرة) بترفع snapshot بعد التقييم فبترجّع
    الصفوف لـ"published" من غير نتيجة. هنا بنقرا النسخة اللي على الريبو، وأي صف
    عنده نتيجة هناك بنسيبها زي ما هي في النسخة الجديدة.
    """
    if not remote_bytes or not local_bytes:
        return local_bytes
    lt = rt = None
    try:
        lt = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        lt.write(local_bytes)
        lt.close()
        rt = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        rt.write(remote_bytes)
        rt.close()
        remote = sqlite3.connect(rt.name)
        remote.row_factory = sqlite3.Row
        try:
            remote_rows = {r["fixture_id"]: r for r in remote.execute("SELECT * FROM predictions")}
        except Exception:
            remote_rows = {}
        remote.close()

        con = sqlite3.connect(lt.name)
        con.row_factory = sqlite3.Row
        kept = 0
        for row in con.execute("SELECT * FROM predictions").fetchall():
            old = remote_rows.get(row["fixture_id"])
            if old is None:
                continue
            if old["actual"] not in (None, "") and row["actual"] in (None, ""):
                con.execute(
                    "UPDATE predictions SET actual=?, hit=?, resolved_at=?, status=? WHERE id=?",
                    (old["actual"], old["hit"], old["resolved_at"], old["status"], row["id"]),
                )
                kept += 1
        con.commit()
        con.close()
        if kept:
            print("state merge kept graded rows:", kept)
        with open(lt.name, "rb") as fh:
            return fh.read()
    except Exception as exc:
        print("state merge failed:", exc)
        return local_bytes
    finally:
        for tmp in (lt, rt):
            try:
                if tmp:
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
    remote_raw = None
    try:
        r = requests.get(url, headers=_headers(), timeout=20)
        if r.status_code == 200:
            payload = r.json()
            sha = payload.get("sha")
            if payload.get("content"):
                remote_raw = base64.b64decode(payload["content"])
    except Exception:
        pass
    data = _merge_graded(data, remote_raw)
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
        try:
            prune_con(store.connect())
        except Exception:
            pass
        src.close()
    except Exception:
        return imported
    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass
    return imported
