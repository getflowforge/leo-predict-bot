"""طبقة بيانات كرة القدم — API-Football (API-Sports).

- كل طلب بيتسجل في قاعدة البيانات (عدد الطلبات اليومية).
- في حماية للحد اليومي (١٠٠ طلب على الباقة المجانية) وفاصل زمني بين الطلبات.
- الكاش: أي طلب ناجح بيتخزن، والمباريات بتتحول لصفوف في جدول fixtures.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

import config
from data import store

MIN_INTERVAL_SECONDS = 7.0
_last_call = 0.0
DAILY_LIMIT = int(getattr(config, "API_FOOTBALL_DAILY_LIMIT", 95))


class ApiFootballError(RuntimeError):
    pass


def _headers() -> Dict[str, str]:
    if not config.API_FOOTBALL_KEY:
        raise ApiFootballError("API_FOOTBALL_KEY غير مضبوط")
    return {"x-apisports-key": config.API_FOOTBALL_KEY}


def _guard() -> None:
    global _last_call
    elapsed = time.time() - _last_call
    if elapsed < MIN_INTERVAL_SECONDS:
        time.sleep(MIN_INTERVAL_SECONDS - elapsed)
    _last_call = time.time()


def get(endpoint: str, params: Optional[Dict[str, Any]] = None, allow_limit_overflow: bool = False) -> Dict[str, Any]:
    """طلب واحد للـ API مع كل الحمايات."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    used = store.api_requests_today()
    if not allow_limit_overflow and used >= DAILY_LIMIT:
        raise ApiFootballError(
            f"تم الوصول لحد الطلبات اليومي ({used}/{DAILY_LIMIT}). الطلبات المجانية ١٠٠ في اليوم."
        )
    _guard()
    url = f"{config.API_FOOTBALL_HOST}/{endpoint.lstrip('/')}"
    resp = requests.get(url, headers=_headers(), params=params or {}, timeout=45)
    store.count_api_request(day)
    if resp.status_code == 429:
        raise ApiFootballError("تجاوزت حد الطلبات في الدقيقة (429). لازم فاصل أطول بين الطلبات.")
    if resp.status_code != 200:
        raise ApiFootballError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    payload = resp.json()
    errors = payload.get("errors") or {}
    if errors:
        raise ApiFootballError(f"API errors: {json.dumps(errors, ensure_ascii=False)[:400]}")
    return payload


def status() -> Dict[str, Any]:
    return get("status")


def fixtures_for_date(date_str: str) -> List[Dict[str, Any]]:
    payload = get("fixtures", {"date": date_str})
    return payload.get("response", [])


def fixtures_for_league_season(league_id: int, season: int) -> List[Dict[str, Any]]:
    payload = get("fixtures", {"league": league_id, "season": season})
    return payload.get("response", [])


def leagues_by_country(country: str, season: Optional[int] = None) -> List[Dict[str, Any]]:
    params: Dict[str, Any] = {"country": country}
    if season:
        params["season"] = season
    return get("leagues", params).get("response", [])


def league_current_season(league_id: int) -> Optional[int]:
    try:
        rows = get("leagues", {"id": league_id}).get("response", [])
    except ApiFootballError:
        return None
    for row in rows:
        for season in row.get("seasons", []):
            if season.get("current"):
                return int(season["year"])
    return None


# --- تحويل بيانات المزود لصفوف مخزنة ---


def to_fixture_row(item: Dict[str, Any], league_id: Optional[int] = None,
                   league_name: Optional[str] = None, season: Optional[int] = None) -> Dict[str, Any]:
    fixture = item.get("fixture", {})
    teams = item.get("teams", {})
    goals = item.get("goals", {}) or {}
    league = item.get("league", {}) or {}
    return {
        "id": f"football:{fixture.get('id')}",
        "sport": "football",
        "league_id": league_id or league.get("id"),
        "league_name": league_name or league.get("name"),
        "season": season or league.get("season"),
        "kickoff": fixture.get("date"),
        "home_id": (teams.get("home") or {}).get("id"),
        "home_name": (teams.get("home") or {}).get("name"),
        "away_id": (teams.get("away") or {}).get("id"),
        "away_name": (teams.get("away") or {}).get("name"),
        "status": (fixture.get("status") or {}).get("short"),
        "home_goals": goals.get("home"),
        "away_goals": goals.get("away"),
        "source": "api-football",
        "raw": {"league": league, "fixture": fixture},
    }


def store_fixtures(items: List[Dict[str, Any]], league_id: Optional[int] = None,
                   league_name: Optional[str] = None, season: Optional[int] = None) -> int:
    n = 0
    for item in items:
        row = to_fixture_row(item, league_id, league_name, season)
        if not row["kickoff"] or not row["home_name"] or not row["away_name"]:
            continue
        store.upsert_fixture(row)
        n += 1
    return n


def import_local_files(data_dir: str, leagues: Dict[int, str], seasons: List[int]) -> int:
    """استيراد ملفات fixtures المحملة مسبقًا (بدون أي طلب جديد)."""
    import os

    total = 0
    for league_id, league_name in leagues.items():
        for season in seasons:
            path = os.path.join(data_dir, f"{league_id}_{season}.json")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
            total += store_fixtures(payload.get("response", []), league_id, league_name, season)
    return total
