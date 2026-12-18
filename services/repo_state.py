"""حالة مشتركة بين البوت (GitHub Actions) واللوحة (استضافة منفصلة) عبر الريبو.

الريبو هو المخزن المشترك:
  data/settings.json        ← اللوحة بتكتبه، والبوت بيقرأه ويطبّقه كل دورة نبض
  data/predictions_log.json ← البوت بيكتبه (توقعات منشورة + نتائجها)، واللوحة بتقرأه
"""
from __future__ import annotations

import base64
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import requests

REPO = os.environ.get("GITHUB_REPOSITORY", "getflowforge/leo-predict-bot")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
SETTINGS_PATH = "data/settings.json"
LOG_PATH = "data/predictions_log.json"
RAW_BASE = f"https://raw.githubusercontent.com/{REPO}/main"


def _headers() -> Dict[str, str]:
    h = {"Accept": "application/vnd.github+json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    return h


def _read_via_api(path: str, timeout: int = 20) -> Optional[Any]:
    if not TOKEN:
        return None
    try:
        r = requests.get(f"https://api.github.com/repos/{REPO}/contents/{path}", headers=_headers(), timeout=timeout)
        if r.status_code == 200:
            payload = r.json()
            if payload.get("content"):
                return json.loads(base64.b64decode(payload["content"]).decode())
    except Exception:
        pass
    return None


def read_json(path: str, timeout: int = 20) -> Optional[Any]:
    fresh = _read_via_api(path, timeout)
    if fresh is not None:
        return fresh
    try:
        r = requests.get(f"{RAW_BASE}/{path}?t={os.urandom(4).hex()}", timeout=timeout)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def write_json(path: str, data: Any, message: str = "state update") -> bool:
    if not TOKEN:
        return False
    url = f"https://api.github.com/repos/{REPO}/contents/{path}"
    sha = None
    try:
        r = requests.get(url, headers=_headers(), timeout=20)
        if r.status_code == 200:
            sha = r.json().get("sha")
    except Exception:
        pass
    body = {
        "message": message,
        "content": base64.b64encode(json.dumps(data, ensure_ascii=False, indent=1).encode()).decode(),
        "branch": "main",
    }
    if sha:
        body["sha"] = sha
    try:
        r = requests.put(url, headers=_headers(), json=body, timeout=25)
        return r.status_code in (200, 201)
    except Exception:
        return False


def read_settings() -> Dict[str, Any]:
    return read_json(SETTINGS_PATH) or {}


def write_settings(settings: Dict[str, Any]) -> bool:
    return write_json(SETTINGS_PATH, settings, "settings update")


def read_predictions_log() -> Dict[str, Any]:
    return read_json(LOG_PATH) or {}


PUBLISHED_PATH = "data/published.json"


def read_published() -> Dict[str, Any]:
    return read_json(PUBLISHED_PATH) or {"fixtures": []}


def mark_published(fixture_id: str) -> bool:
    data = read_published()
    fixtures = set(data.get("fixtures") or [])
    if fixture_id in fixtures:
        return False
    fixtures.add(fixture_id)
    data["fixtures"] = sorted(fixtures)[-500:]
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    return write_json(PUBLISHED_PATH, data, "published log")


def put_binary(path: str, data: bytes, message: str = "upload") -> bool:
    """يرفع ملف ثنائي للريبو (زي اللوجو)."""
    if not TOKEN:
        return False
    url = f"https://api.github.com/repos/{REPO}/contents/{path}"
    sha = None
    try:
        r = requests.get(url, headers=_headers(), timeout=20)
        if r.status_code == 200:
            sha = r.json().get("sha")
    except Exception:
        pass
    body = {"message": message, "content": base64.b64encode(data).decode(), "branch": "main"}
    if sha:
        body["sha"] = sha
    try:
        return requests.put(url, headers=_headers(), json=body, timeout=60).status_code in (200, 201)
    except Exception:
        return False
