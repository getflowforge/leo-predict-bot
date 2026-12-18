"""حالة مشتركة بين البوت (GitHub Actions) واللوحة (استضافة منفصلة) عبر الريبو.

الريبو هو المخزن المشترك:
  data/settings.json        ← اللوحة بتكتبه، والبوت بيقرأه ويطبّقه كل دورة نبض
  data/predictions_log.json ← البوت بيكتبه (توقعات منشورة + نتائجها)، واللوحة بتقرأه
"""
from __future__ import annotations

import base64
import json
import os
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


def read_json(path: str, timeout: int = 20) -> Optional[Any]:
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
