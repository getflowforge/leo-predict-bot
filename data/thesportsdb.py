"""مصدر الدوري المصري الممتاز من TheSportsDB (مجاني، مفتاح تجريبي).

ليه؟ API-Football موقوف، وfootball-data.org ما بيغطيش الدوري المصري.
TheSportsDB عنده الدوري المصري (idLeague=4829) — بس المفتاح المجاني بيرجّع عدد
محدود من الصفوف، فبنجيب الدورات (rounds) حوالين تاريخ اليوم بدل الموسم كله.

قواعد ثابتة:
- مفيش رقم مخترع: أي فريق مش موجود في تاريخنا المخزّن بيتخطى (بيتحسب unmapped).
- معرّفات الفرق بتاخد من تاريخنا (API-Football ids) عشان الموديل والشعارات تشتغل.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import requests

import config
from data import fallback_fixtures, store

BASE_URL = "https://www.thesportsdb.com/api/v1/json"
LEAGUE_ID = "4829"          # Egyptian Premier League
LEAGUE_NAME_AR = "الدوري المصري الممتاز"
API_LEAGUE_ID = 233         # معرّف الدوري في تاريخنا المخزّن
TIMEOUT = 25

# أسماء TheSportsDB ← الأسماء المخزّنة عندنا (اللي المطابقة الآلية ما بتوصلها)
ALIASES = {
    "ghazl el mahalla": "Ghazl El Mehalla",
    "baladiyat el mahalla": "Baladiyyat Al Mehalla",
    "tala ea el gaish": "El Geish",
    "tala'ea el gaish": "El Geish",
    "el gaish": "El Geish",
    "al mokawloon al arab": "El Mokawloon",
    "mokawloon": "El Mokawloon",
    "el mokawloon el arab": "El Mokawloon",
    "haras el hodoud": "Haras El Hodood",
    "haras el hodood": "Haras El Hodood",
    "future": "Future FC",
    "modern future": "Future FC",
    "ismaily": "Ismaily SC",
    "smouha": "Smouha SC",
    "zamalek": "Zamalek SC",
    "pyramids": "Pyramids FC",
    "el gouna": "El Gouna FC",
    "enppi": "Enppi",
    "al masry": "AL Masry",
    "masry": "AL Masry",
    "al ittihad alexandria": "Al Ittihad",
    "ittihad alexandria": "Al Ittihad",
}


def _key() -> str:
    return str(getattr(config, "THESPORTSDB_KEY", "") or "123").strip()


def _get(path: str) -> Dict[str, Any]:
    url = f"{BASE_URL}/{_key()}/{path}"
    resp = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": "leo-predict/1.0"})
    if resp.status_code != 200:
        raise RuntimeError(f"TheSportsDB HTTP {resp.status_code}")
    return resp.json() or {}


def _events(path: str) -> List[Dict[str, Any]]:
    try:
        return _get(path).get("events") or []
    except Exception as exc:
        store.log("warn", f"TheSportsDB {path}: {exc}", "fixtures")
        return []


def _season_for(day: str) -> str:
    d = datetime.strptime(day, "%Y-%m-%d")
    start = d.year if d.month >= 8 else d.year - 1
    return f"{start}-{start + 1}"


def _current_round(season: str) -> Optional[int]:
    for path in (f"eventsnextleague.php?id={LEAGUE_ID}", f"eventspastleague.php?id={LEAGUE_ID}"):
        for ev in _events(path):
            try:
                return int(ev.get("intRound"))
            except (TypeError, ValueError):
                continue
    return None


def fixture_rows_for_date(day: str) -> List[Dict[str, Any]]:
    """ماتشات الدوري المصري في اليوم المطلوب (بنفس شكل صفوف المخزن)."""
    season = _season_for(day)
    rnd = _current_round(season)
    if not rnd:
        print(f"TSDB day={day} round=unknown events=0 matched=0 unmapped=0")
        return []

    events: Dict[str, Dict[str, Any]] = {}
    for r in (rnd - 1, rnd, rnd + 1):
        if r < 1:
            continue
        for ev in _events(f"eventsround.php?id={LEAGUE_ID}&r={r}&s={season}"):
            eid = str(ev.get("idEvent") or "")
            if eid:
                events[eid] = ev

    index = fallback_fixtures.team_index()
    rows: List[Dict[str, Any]] = []
    unmapped = 0
    for eid, ev in events.items():
        if str(ev.get("dateEvent") or "") != day:
            continue
        home_raw = ev.get("strHomeTeam") or ""
        away_raw = ev.get("strAwayTeam") or ""
        home = fallback_fixtures.find_team(home_raw, index, ALIASES)
        away = fallback_fixtures.find_team(away_raw, index, ALIASES)
        if not home or not away:
            unmapped += 1
            continue
        # TheSportsDB بيرجّع التوقيت UTC من غير لاحقة منطقة زمنية — لازم نثبّتها،
        # وإلا أي تحويل بعد كده هيفتكرها بتوقيت الجهاز اللي شغّال (UTC في Actions،
        # القاهرة عندي) والكارت يطلع بساعة غلط.
        ts = str(ev.get("strTimestamp") or f"{day}T{ev.get('strTime') or '00:00:00'}")
        if not (ts.endswith("Z") or "+" in ts[10:]):
            ts = ts + "Z"
        status = (ev.get("strStatus") or "NS").upper()
        rows.append({
            "id": f"football:tsdb:{eid}",
            "sport": "football",
            "league_id": API_LEAGUE_ID,
            "league_name": LEAGUE_NAME_AR,
            "season": int(day[:4]),
            "kickoff": ts,
            "home_id": home[0],
            "home_name": home[1],
            "away_id": away[0],
            "away_name": away[1],
            "status": "SCHEDULED" if status in ("NS", "NOT STARTED") else status[:8],
            "home_goals": ev.get("intHomeScore"),
            "away_goals": ev.get("intAwayScore"),
            "source": "thesportsdb",
            "raw": {"thesportsdb": {"idEvent": eid, "round": ev.get("intRound")}},
        })
    rows.sort(key=lambda r: str(r.get("kickoff") or ""))
    print(f"TSDB day={day} round={rnd} events={len(events)} matched={len(rows)} unmapped={unmapped}")
    return rows


def store_rows(rows: List[Dict[str, Any]]) -> int:
    for row in rows:
        store.upsert_fixture(row)
    return len(rows)
