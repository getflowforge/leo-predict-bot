"""نبض تشغيل دائم: البوت بيكتب حالة التشغيل في data/heartbeat.json ويحفظها في الريبو.

بيستخدم GITHUB_TOKEN اللي بيوفره Actions تلقائيًا (contents: write).
الملف ده دليل الاستقرار: آخر نبض، مدة التشغيل، عدد الرسائل الواردة، آخر خطأ.
"""
from __future__ import annotations

import base64
import json
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict

import requests

import config
from data import store

PATH_IN_REPO = "data/heartbeat.json"
STARTED = datetime.now(timezone.utc)
STATE: Dict[str, Any] = {"updates": 0, "last_update_at": None, "last_update_text": None, "last_error": None}


def note_update(user_id, text: str) -> None:
    STATE["updates"] += 1
    STATE["last_update_at"] = datetime.now(timezone.utc).isoformat()
    STATE["last_update_text"] = (text or "")[:200]


def note_error(err: str) -> None:
    STATE["last_error"] = err[:500]


def apply_repo_settings() -> None:
    """يقرأ إعدادات اللوحة من الريبو ويطبّقها على قاعدة البيانات المحلية."""
    try:
        from services import repo_state

        s = repo_state.read_settings()
        if not s:
            return
        for key in ("publish_enabled", "auto_publish_enabled", "review_required", "sport_filter"):
            if key in s:
                store.set_setting(key, str(s[key]))
        if "promo_active" in s:
            store.sync_env_promo(config.PROMO_CODE, bool(s["promo_active"]), config.PROMO_CODE_VALUE)
    except Exception:
        pass


def _publish_log() -> None:
    """يكتب سجل التوقعات المنشورة + نتائجها في الريبو (تقرأه اللوحة)."""
    try:
        from services import repo_state

        report = store.accuracy_report(limit=200)
        repo_state.write_json(
            "data/predictions_log.json",
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "accuracy": report["accuracy"],
                "graded": report["graded"],
                "hits": report["hits"],
                "pending": report["pending"],
                "items": report["items"][:200],
            },
            "predictions log",
        )
    except Exception:
        pass


LAST_RESULTS_REFRESH = {"at": None}


def refresh_results(force: bool = False) -> None:
    """تحديث نتايج أمس (طلب واحد كل ساعة) + حسم التوقعات + إعادة حساب الدقة + كتابة السجل."""
    now = datetime.now(timezone.utc)
    last = LAST_RESULTS_REFRESH["at"]
    if not force and last and (now - last).total_seconds() < 3600:
        return
    # بنسجّل المحاولة قبل التنفيذ: لو المصدر فشل، مينفعش نعيد المحاولة كل دورة نبض
    # (كانت بتضرب طلب API فاشل كل ~دقيقة وتاكل الحد اليومي قبل بناء الصبح).
    LAST_RESULTS_REFRESH["at"] = now
    try:
        from services import results as results_service

        stats = results_service.refresh_finished()
        LAST_RESULTS_REFRESH["at"] = now
        store.log(
            "info",
            f"نتايج {stats['day']}: جلب {stats['fetched']} · محسوم {stats['resolved']} · "
            f"دقة {stats['accuracy_before']} → {stats['accuracy_after']} · طلبات {stats['api_calls']}",
            "heartbeat",
        )
    except Exception as exc:
        store.log("error", f"تحديث نتايج أمس فشل: {exc}", "heartbeat")


def payload() -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    return {
        "ts": now.isoformat(),
        "started_at": STARTED.isoformat(),
        "uptime_minutes": round((now - STARTED).total_seconds() / 60, 1),
        "updates_received": STATE["updates"],
        "last_update_at": STATE["last_update_at"],
        "last_update_text": STATE["last_update_text"],
        "last_error": STATE["last_error"],
        "fixtures": store.count_fixtures(),
        "predictions": store.prediction_counts(),
        "publish_enabled": store.get_setting("publish_enabled", "0"),
        "auto_publish_enabled": store.get_setting("auto_publish_enabled", "0"),
        "sport_filter": store.get_setting("sport_filter", "both"),
        "api_requests_today": store.api_requests_today(),
    }


def _commit(data: Dict[str, Any]) -> None:
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return
    url = f"https://api.github.com/repos/{repo}/contents/{PATH_IN_REPO}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    sha = None
    try:
        r = requests.get(url, headers=headers, timeout=20)
        if r.status_code == 200:
            sha = r.json().get("sha")
    except Exception:
        pass
    body = {
        "message": "heartbeat",
        "content": base64.b64encode(json.dumps(data, ensure_ascii=False, indent=1).encode()).decode(),
        "branch": "main",
    }
    if sha:
        body["sha"] = sha
    try:
        requests.put(url, headers=headers, json=body, timeout=25)
    except Exception:
        pass


LAST_STATE_COMMIT = {"at": None}


def _maybe_commit_state() -> None:
    """حفظ قاعدة الحالة في الريبو كل ١٥ دقيقة."""
    now = datetime.now(timezone.utc)
    last = LAST_STATE_COMMIT["at"]
    if last and (now - last).total_seconds() < 900:
        return
    try:
        from services import state_db

        if state_db.commit_state("state snapshot"):
            LAST_STATE_COMMIT["at"] = now
    except Exception:
        pass


def _loop(interval_seconds: int = 300) -> None:
    while True:
        try:
            apply_repo_settings()
            refresh_results()
            data = payload()
            os.makedirs(os.path.join(config.BASE_DIR, "data"), exist_ok=True)
            with open(os.path.join(config.BASE_DIR, PATH_IN_REPO), "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1)
            _commit(data)
            _publish_log()
            _maybe_commit_state()
        except Exception:
            pass
        time.sleep(interval_seconds)


def start(interval_seconds: int = 60) -> None:
    threading.Thread(target=_loop, args=(interval_seconds,), name="heartbeat", daemon=True).start()
