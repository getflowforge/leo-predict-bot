"""طبقة بيانات التنس — Cito / tennisapi.dev (api.citoapi.com).

الباقة المجانية: ٥٠٠ طلب في الشهر، نافذة ٣٠ يوم، بدون لايف.
كل الطلبات بتتخزن في data/tennis/ ككاش عشان منصرفش رصيد على نفس البيانات.
"""
from __future__ import annotations

import json
import os
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

import requests

import config

BASE = os.path.join(config.BASE_DIR, "data", "tennis")
os.makedirs(BASE, exist_ok=True)
BASE_URL = "https://api.citoapi.com/api/v1/tennis"
_last_call = 0.0
MIN_INTERVAL = 1.5


class TennisApiError(RuntimeError):
    pass


def configured() -> bool:
    return bool(config.TENNIS_API_KEY)


def _get(path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    global _last_call
    if not configured():
        raise TennisApiError("TENNIS_API_KEY غير مضبوط — التنس معطّل لحد ما يتضاف المفتاح.")
    wait = MIN_INTERVAL - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()
    resp = requests.get(
        f"{BASE_URL}/{path.lstrip('/')}",
        headers={"x-api-key": config.TENNIS_API_KEY},
        params=params or {},
        timeout=45,
    )
    if resp.status_code == 401:
        raise TennisApiError("مفتاح التنس غير صالح (401).")
    if resp.status_code == 403:
        raise TennisApiError(f"الباقة الحالية للتنس مش بتسمح بالطلب: {resp.text[:200]}")
    if resp.status_code == 429:
        raise TennisApiError("تجاوزت حد طلبات التنس (429).")
    if resp.status_code != 200:
        raise TennisApiError(f"HTTP {resp.status_code}: {resp.text[:200]}")
    payload = resp.json()
    if not payload.get("success", False):
        raise TennisApiError(f"خطأ من المزود: {json.dumps(payload.get('error', {}), ensure_ascii=False)[:300]}")
    return payload


def _cache_path(name: str) -> str:
    return os.path.join(BASE, name)


def _read_cache(name: str, max_age_hours: float = 12.0) -> Optional[Any]:
    path = _cache_path(name)
    if not os.path.exists(path):
        return None
    age = (time.time() - os.path.getmtime(path)) / 3600.0
    if age > max_age_hours:
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _write_cache(name: str, data: Any) -> None:
    with open(_cache_path(name), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)


def upcoming(page_size: int = 50) -> List[Dict[str, Any]]:
    cached = _read_cache("upcoming.json", max_age_hours=1.0)
    if cached is not None:
        return cached
    payload = _get("matches/upcoming", {"page_size": page_size})
    items = payload.get("items", [])
    _write_cache("upcoming.json", items)
    return items


def results_for_date(day: str, max_pages: int = 5) -> List[Dict[str, Any]]:
    """نتائج يوم كامل (day بصيغة YYYY-MM-DD). بتتخزن في الكاش للأبد."""
    name = f"results_{day}.json"
    cached = _read_cache(name, max_age_hours=10 ** 6)
    if cached is not None:
        return cached
    items: List[Dict[str, Any]] = []
    page = 1
    while page <= max_pages:
        payload = _get("matches/results", {"date": day, "page": page, "page_size": 100})
        items.extend(payload.get("items", []))
        total_pages = payload.get("total_pages") or 1
        if page >= total_pages:
            break
        page += 1
    _write_cache(name, items)
    return items


def last_days_results(days: int = 30, end: Optional[date] = None) -> List[Dict[str, Any]]:
    end = end or date.today()
    out: List[Dict[str, Any]] = []
    for i in range(days, 0, -1):
        day = (end - timedelta(days=i)).isoformat()
        try:
            out.extend(results_for_date(day))
        except TennisApiError:
            continue
    return out


def rankings(tour: str = "ATP") -> List[Dict[str, Any]]:
    name = f"rankings_{tour.lower()}.json"
    cached = _read_cache(name, max_age_hours=24)
    if cached is not None:
        return cached
    payload = _get(f"rankings/{tour.lower()}", {"page_size": 100})
    items = payload.get("items", [])
    _write_cache(name, items)
    return items


def history() -> List[Dict[str, Any]]:
    """سجل مباريات تنس مخزون (ملف في الريبو) — أساس تصنيفات إيلو."""
    rows: List[Dict[str, Any]] = []
    path = os.path.join(config.BASE_DIR, "data", "tennis_history.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                rows.extend(json.load(fh))
        except Exception:
            pass
    return rows


def to_match_row(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """تحويل مباراة من المزود لصف موحد (فائز/خاسر/أرضية/تاريخ)."""
    p1 = item.get("player1") or {}
    p2 = item.get("player2") or {}
    winner_side = item.get("winner_side_name") or item.get("winner_side")
    if not p1.get("id") or not p2.get("id"):
        return None
    if winner_side == "player1":
        winner, loser = p1, p2
    elif winner_side == "player2":
        winner, loser = p2, p1
    else:
        return None
    return {
        "id": item.get("id") or item.get("match_id"),
        "date": item.get("match_date") or (item.get("scheduled_at") or "")[:10],
        "scheduled_at": item.get("scheduled_at"),
        "tour": item.get("tour"),
        "tournament": item.get("tournament_name"),
        "surface": item.get("surface"),
        "level": item.get("level"),
        "round": item.get("round_name") or item.get("round"),
        "winner_id": winner.get("id"),
        "winner_name": winner.get("name"),
        "loser_id": loser.get("id"),
        "loser_name": loser.get("name"),
        "score": item.get("score"),
    }
