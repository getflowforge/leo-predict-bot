"""مصدر بديل للماتشات لما API-Football يرفض الطلب (حساب موقوف مثلًا).

المصدر: football-data.org (باقة Free / TIER_ONE) — مجاني، بيدي مواعيد UTC دقيقة
للدوريات الكبيرة. المفتاح من الإعدادات: FOOTBALL_DATA_KEY.

قواعد:
- مفيش أي رقم مخترع: الماتش اللي فيه فريق مش موجود في تاريخنا (يعني مفيش تقييم
  حقيقي له) بيتخطى، مش بيتقدّر.
- الفرق بتتربط بمعرّفات API-Football من تاريخنا المخزّن (نفس المعرّفات اللي الموديل
  والشعارات بيعتمدوا عليها)، مش بمعرّفات المزود البديل.
- المصدر الأساسي هو اللي بيحدد مين بيخدم البناء، والمصدر البديل بيشتغل بس لما
  الأساسي يرفض — ولما الأساسي يرجع، البناء بيرجع له تلقائي.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

import config
from data import store

# نداء واحد بيرجّع ماتشات اليوم في كل المسابقات المتاحة (أوفر للحد المجاني)
BASE_URL = "https://api.football-data.org/v4/matches"
TIMEOUT = 30
RETRIES = 2

# معرّفات API-Football للدوريات ← كود المسابقة عند football-data.org
# الباقة المجانية عند football-data.org بتغطي ١٢ مسابقة (مش الدوريات الخمسة بس)،
# فبناخد كل اللي الباقة بتسمح بيه عشان يوم من غير ماتشات كبيرة ما يطلعش فاضي.
COMPETITIONS = {
    39: "PL",     # الدوري الإنجليزي الممتاز
    140: "PD",    # الدوري الإسباني
    135: "SA",    # الدوري الإيطالي
    78: "BL1",    # الدوري الألماني
    61: "FL1",    # الدوري الفرنسي
    2: "CL",      # دوري أبطال أوروبا
    88: "DED",    # الدوري الهولندي
    94: "PPL",    # الدوري البرتغالي
    40: "ELC",    # دوري البطولة الإنجليزي (الدرجة التانية)
    71: "BSA",    # الدوري البرازيلي
}

LEAGUE_NAMES = {
    39: "الدوري الإنجليزي الممتاز",
    140: "الدوري الإسباني",
    135: "الدوري الإيطالي",
    78: "الدوري الألماني",
    61: "الدوري الفرنسي",
    2: "دوري أبطال أوروبا",
    88: "الدوري الهولندي",
    94: "الدوري البرتغالي",
    40: "دوري البطولة الإنجليزي",
    71: "الدوري البرازيلي",
}

# الدوريات اللي عندنا لها تاريخ مخزّن (اللي منه بنعرف معرّفات الفرق وأسماؤها).
# فهرس الفرق بيتبني من دي + المسابقات اللي فوق، عشان ماتشات الأبطال اللي فيها
# فرق من الدوريات الخمسة تتطابق مع التقييمات والشعارات المخزّنة.
HISTORY_LEAGUES = (39, 140, 135, 78, 61, 233)

# أسماء الفرق اللي المطابقة الآلية مش بتوصلها (اسم المزود ← الاسم المخزّن عندنا)
ALIASES = {
    "rcd espanyol de barcelona": "Espanyol",
    "espanyol de barcelona": "Espanyol",
    "real betis balompie": "Real Betis",
    "real sociedad de futbol": "Real Sociedad",
    "fc bayern munchen": "Bayern Munich",
    "bayern munchen": "Bayern Munich",
    "borussia monchengladbach": "Borussia Monchengladbach",
    "paris saint-germain fc": "Paris Saint Germain",
    "paris saint germain fc": "Paris Saint Germain",
    "olympique de marseille": "Marseille",
    "olympique lyonnais": "Lyon",
    "stade rennais fc 1901": "Rennes",
    "losc lille": "Lille",
    "as monaco": "Monaco",
    "as saint-etienne": "Saint-Etienne",
    "racing club de lens": "Lens",
    "stade brestois 29": "Brest",
    "le havre ac": "Le Havre",
    "inter milan": "Inter",
    "fc internazionale milano": "Inter",
    "ssc napoli": "Napoli",
    "as roma": "Roma",
    "ss lazio": "Lazio",
    "acf fiorentina": "Fiorentina",
    "atalanta bc": "Atalanta",
    "bologna fc 1909": "Bologna",
    "cagliari calcio": "Cagliari",
    "como 1907": "Como",
    "genoa cfc": "Genoa",
    "us lecce": "Lecce",
    "ac monza": "Monza",
    "parma calcio 1913": "Parma",
    "us sassuolo calcio": "Sassuolo",
    "torino fc": "Torino",
    "udinese calcio": "Udinese",
    "venezia fc": "Venezia",
    "hellas verona fc": "Verona",
    "empoli fc": "Empoli",
    "us cremonese": "Cremonese",
    "pisa sc": "Pisa",
    "athletic club": "Athletic Club",
    "club atletico de madrid": "Atletico Madrid",
    "atletico de madrid": "Atletico Madrid",
    "real madrid cf": "Real Madrid",
    "fc barcelona": "Barcelona",
    "deportivo alaves": "Alaves",
    "ca osasuna": "Osasuna",
    "villarreal cf": "Villarreal",
    "valencia cf": "Valencia",
    "getafe cf": "Getafe",
    "elche cf": "Elche",
    "rc celta de vigo": "Celta Vigo",
    "celta de vigo": "Celta Vigo",
    "rcd mallorca": "Mallorca",
    "girona fc": "Girona",
    "sevilla fc": "Sevilla",
    "real valladolid cf": "Valladolid",
    "rayo vallecano de madrid": "Rayo Vallecano",
    "real racing club de santander": "Racing Santander",
    "malaga cf": "Malaga",
    "levante ud": "Levante",
    "real oviedo": "Oviedo",
}

_DROP_TOKENS = {
    "fc", "cf", "ud", "ac", "sc", "cd", "club", "de", "the", "afc", "ssc", "as", "us",
    "calcio", "1907", "1909", "1913", "1899", "1893", "1905", "1912", "1927",
    "04", "05", "06", "07", "09", "1", "2", "ii", "29", "31", "1919", "1922",
    "rcd", "rc", "rsc", "ca", "sd", "ss", "cfc", "bc", "acf", "losc", "cf1",
}


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return " ".join(t for t in s.split() if t and t not in _DROP_TOKENS)


def _team_index() -> Dict[str, Tuple[int, str, int]]:
    """فهرس اسم فريق مطبَّع ← (معرّف API-Football، الاسم المخزّن، معرّف الدوري)."""
    index: Dict[str, Tuple[int, str, int]] = {}
    for league_id in list(COMPETITIONS) + [lid for lid in HISTORY_LEAGUES if lid not in COMPETITIONS]:
        for row in store.fixtures_for_league(league_id):
            for side in ("home", "away"):
                tid, name = row.get(f"{side}_id"), row.get(f"{side}_name")
                if tid and name:
                    try:
                        index[_norm(name)] = (int(tid), name, league_id)
                    except (TypeError, ValueError):
                        continue
    return index


def _find_team(name: str, index: Dict[str, Tuple[int, str, int]]) -> Optional[Tuple[int, str, int]]:
    raw = str(name or "").strip()
    direct = _norm(raw)
    alias = ALIASES.get(raw.lower()) or ALIASES.get(direct)
    alias_key = _norm(alias) if alias else ""
    # الاسم المطبَّع زي ما المزود باعته الأول، وبعده الألياس — التطابق المباشر أهم من الألياس
    # (الألياس القديم كان بيلغي التطابق المباشر: بايرن مثلًا كان بيتحوّل لاسم مش مخزّن عندنا)
    candidates = [k for k in (direct, alias_key) if k]
    if not candidates:
        return None
    for key in candidates:
        if key in index:
            return index[key]
    # مطابقة بالكلمات: اسمنا لازم يكون جزء من اسم المزود، والأطول بيفوز، والتساوي = تخطي
    # مطابقة بالكلمات: اسمنا لازم يكون بداية اسم المزوّد (مش أي جزء منه)،
    # والأطول بيفوز، والتساوي = تخطي. كده "Charlton Athletic" ما تتطابقش مع
    # "Athletic" (اللي بقت من "Athletic Club" بعد شيل كلمة club).
    for key in candidates:
        tokens = key.split()
        scored = []
        for cand_key, value in index.items():
            cand_tokens = cand_key.split()
            if cand_tokens and tokens[:len(cand_tokens)] == cand_tokens:
                scored.append((len(cand_tokens), cand_key, value))
        if not scored:
            continue
        scored.sort(reverse=True, key=lambda x: x[0])
        best = scored[0][0]
        winners = [s for s in scored if s[0] == best]
        if len(winners) > 1:
            continue
        return winners[0][2]
    return None



def team_index() -> Dict[str, Tuple[int, str, int]]:
    """فهرس الفرق (معرّف، اسم مخزّن، دوري) — متاح لمصادر تانية تستخدمه."""
    return _team_index()


def find_team(name: str, index: Dict[str, Tuple[int, str, int]],
              extra_aliases: Optional[Dict[str, str]] = None) -> Optional[Tuple[int, str, int]]:
    """مطابقة اسم فريق من مزوّد تاني، مع ألياس إضافية خاصة بالمصدر ده."""
    if extra_aliases:
        raw = str(name or "").strip().lower()
        norm = _norm(raw)
        alias = extra_aliases.get(raw) or extra_aliases.get(norm)
        if alias:
            hit = index.get(_norm(alias))
            if hit:
                return hit
    return _find_team(name, index)


def _headers() -> Dict[str, str]:
    key = str(getattr(config, "FOOTBALL_DATA_KEY", "") or "").strip()
    if not key:
        raise RuntimeError("FOOTBALL_DATA_KEY غير مضبوط")
    return {"X-Auth-Token": key}


# استعلام لكل بطولة لوحدها: الباقة المجانية بترفض استعلام "كل الماتشات في يوم"
# (بيرجع صفر)، والاستعلام لكل مسابقة هو اللي شغال.
COMP_URL = "https://api.football-data.org/v4/competitions/{code}/matches"
# الدوريات اللي عندنا لها تاريخ مخزّن + أبطال أوروبا (فرق من نفس الدوريات)
FETCH_LEAGUES = [39, 140, 135, 78, 61, 2]
GAP_SECONDS = 7  # الحد المجاني 10 طلبات/دقيقة


def _matches_for_competition(code: str, day: str) -> List[Dict[str, Any]]:
    import time as _time

    last = ""
    for attempt in range(RETRIES + 1):
        resp = requests.get(COMP_URL.format(code=code),
                            params={"dateFrom": day, "dateTo": day},
                            headers=_headers(), timeout=TIMEOUT)
        if resp.status_code == 200:
            return (resp.json() or {}).get("matches") or []
        if resp.status_code == 429:
            last = "تجاوز حد الطلبات (429)"
            if attempt < RETRIES:
                _time.sleep(20 * (attempt + 1))
                continue
        raise RuntimeError(f"{code} HTTP {resp.status_code}: {resp.text[:160]}")
    raise RuntimeError(f"{code}: {last}")


def _matches_for_date(day: str) -> List[Dict[str, Any]]:
    """ماتشات اليوم من football-data.org — نداء لكل بطولة على حدة."""
    import time as _time

    matches: List[Dict[str, Any]] = []
    errors: List[str] = []
    for i, league_id in enumerate(FETCH_LEAGUES):
        code = COMPETITIONS.get(league_id)
        if not code:
            continue
        try:
            matches.extend(_matches_for_competition(code, day))
        except Exception as exc:
            errors.append(str(exc))
        if i < len(FETCH_LEAGUES) - 1:
            _time.sleep(GAP_SECONDS)
    if not matches and errors:
        raise RuntimeError("; ".join(errors)[:300])
    return matches


def fixture_rows_for_date(day: str) -> List[Dict[str, Any]]:
    """صفوف مباريات يوم معيّن من football-data.org (بنفس شكل صفوف المخزن)."""
    try:
        matches = _matches_for_date(day)
    except Exception as exc:
        store.log("warn", f"football-data {day}: {exc}", "fixtures")
        return []

    index = _team_index()
    by_code = {code: lid for lid, code in COMPETITIONS.items()}
    rows: List[Dict[str, Any]] = []
    seen = set()
    unmapped = 0
    for match in matches:
        code = ((match.get("competition") or {}).get("code") or "").upper()
        league_id = by_code.get(code)
        if not league_id:
            continue
        home = _find_team((match.get("homeTeam") or {}).get("name"), index)
        away = _find_team((match.get("awayTeam") or {}).get("name"), index)
        if not home or not away:
            unmapped += 1
            continue
        fid = f"football:fd:{match.get('id')}"
        if fid in seen:
            continue
        seen.add(fid)
        rows.append({
            "id": fid,
            "sport": "football",
            "league_id": league_id,
            "league_name": LEAGUE_NAMES.get(league_id),
            "season": int(str(day)[:4]),
            "kickoff": match.get("utcDate") or day,
            "home_id": home[0],
            "home_name": home[1],
            "away_id": away[0],
            "away_name": away[1],
            "status": (match.get("status") or "SCHEDULED")[:8],
            "home_goals": (match.get("score") or {}).get("fullTime", {}).get("home"),
            "away_goals": (match.get("score") or {}).get("fullTime", {}).get("away"),
            "source": "football-data",
            "raw": {"football_data": {"id": match.get("id"), "competition": code}},
        })
    rows.sort(key=lambda r: (str(r.get("kickoff") or ""), str(r.get("league_id"))))
    # سطر تشخيص في لوج البناء: كام ماتش جه من المزود وكام واحد اتطابق فرقه
    print(f"FOOTBALL_DATA day={day} provider_matches={len(matches)} matched={len(rows)} unmapped={unmapped}")
    return rows


def store_rows(rows: List[Dict[str, Any]]) -> int:
    n = 0
    for row in rows:
        store.upsert_fixture(row)
        n += 1
    return n


def coverage_note() -> str:
    return ("football-data.org (الباقة المجانية): الدوريات الخمسة الكبيرة + دوري الأبطال + "
            "هولندا/البرتغال/دوري البطولة الإنجليزي/البرازيل — بمواعيد UTC دقيقة. "
            "الماتش اللي فيه فريق مش موجود في تاريخنا بيتخطى (من غير أرقام مخترعة) — "
            "ومفيش الدوري المصري ولا التنس.")


if __name__ == "__main__":
    import sys

    store.init_db()
    day = sys.argv[1] if len(sys.argv) > 1 else (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    got = fixture_rows_for_date(day)
    print(f"day={day} fixtures={len(got)}")
    for r in got:
        print(" ", r["league_name"], "|", r["home_name"], "vs", r["away_name"], "|", r["kickoff"])
