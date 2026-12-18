"""مصدر إضافي للماتشات (TheSportsDB المجاني) — يغطي مسابقات مش في باقة API-Football.

المصدر بيرجّع الماتشات القادمة لكل دوري بالـid بتاعه، من غير أي مفتاح مدفوع.
بنستخدمه للمواعيد والأسماء بس — الأرقام الإحصائية بتفضل من نموذجنا، ولو مش موجودة
الكارت بينزل بالفرق والوقت فقط (من غير نسب مخترعة).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

import config
from data import store

BASE = "https://www.thesportsdb.com/api/v1/json/123"
CACHE_DIR = os.path.join(config.BASE_DIR, "data", "cache")
os.makedirs(CACHE_DIR, exist_ok=True)

# مسابقات ناقصة عند API-Football المجاني — بتيجي من هنا
LEAGUES: Dict[int, str] = {
    4668: "Saudi Pro League",
    4339: "Turkish Super Lig",
    4829: "Egyptian Premier League",
    5649: "Saudi King Cup",
}


def _get(path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    resp = requests.get(f"{BASE}/{path}", params=params or {}, timeout=25)
    resp.raise_for_status()
    return resp.json()


def upcoming(league_id: int) -> List[Dict[str, Any]]:
    """الماتشات القادمة لدوري معيّن (مع كاش ساعة)."""
    cache = os.path.join(CACHE_DIR, f"tsdb_{league_id}.json")
    try:
        if os.path.exists(cache) and (datetime.now().timestamp() - os.path.getmtime(cache)) < 3600:
            with open(cache, encoding="utf-8") as fh:
                return json.load(fh)
    except Exception:
        pass
    try:
        data = _get("eventsnextleague.php", {"id": league_id})
    except Exception:
        return []
    events = data.get("events") or []
    try:
        with open(cache, "w", encoding="utf-8") as fh:
            json.dump(events, fh, ensure_ascii=False)
    except Exception:
        pass
    return events


def _parse(ts: str) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except Exception:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def fixtures_on(day: str) -> List[Dict[str, Any]]:
    """كل ماتشات اليوم من المصدر الإضافي (day بصيغة YYYY-MM-DD بتوقيت القاهرة)."""
    out: List[Dict[str, Any]] = []
    for league_id, league_name in LEAGUES.items():
        for ev in upcoming(league_id):
            when = _parse(ev.get("strTimestamp"))
            if not when or when.astimezone(config.TZ).strftime("%Y-%m-%d") != day:
                continue
            home = (ev.get("strHomeTeam") or "").strip()
            away = (ev.get("strAwayTeam") or "").strip()
            if not home or not away:
                continue
            out.append({
                "fixture_id": f"tsdb:{ev.get('idEvent')}",
                "kickoff": when.astimezone(timezone.utc).isoformat(),
                "league_name": ev.get("strLeague") or league_name,
                "home_name": home,
                "away_name": away,
                "badge_home": ev.get("strHomeTeamBadge"),
                "badge_away": ev.get("strAwayTeamBadge"),
                "source": "thesportsdb",
                "raw": ev,
            })
    return out


def store_today(day: str) -> Dict[str, Any]:
    """يخزّن ماتشات اليوم من المصدر الإضافي كـfixtures + predictions بدون أرقام."""
    items = fixtures_on(day)
    added = 0
    for fx in items:
        store.upsert_fixture({
            "id": fx["fixture_id"], "sport": "football", "league_id": None,
            "league_name": fx["league_name"], "season": None, "kickoff": fx["kickoff"],
            "home_id": "", "home_name": fx["home_name"], "away_id": "", "away_name": fx["away_name"],
            "status": "scheduled", "source": "thesportsdb", "raw": fx["raw"],
        })
        try:
            store.save_prediction({
                "fixture_id": fx["fixture_id"], "sport": "football",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "kickoff": fx["kickoff"], "league_name": fx["league_name"],
                "home_name": fx["home_name"], "away_name": fx["away_name"],
                "home_id": None, "away_id": None,
                "p_home": None, "p_draw": None, "p_away": None,
                "lambda_home": None, "lambda_away": None,
                "pick": None, "pick_confidence": None, "model_matches": 0,
                "data_note": "بيانات غير كافية", "status": "draft",
            })
            added += 1
        except Exception as exc:
            print("save_prediction failed", fx["fixture_id"], exc)
    return {"day": day, "found": len(items), "stored": added,
            "matches": [f"{i['home_name']} × {i['away_name']} — {i['league_name']} — {i['kickoff']}" for i in items]}
