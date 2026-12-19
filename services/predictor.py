"""توليد التوقعات من بيانات حقيقية مخزنة.

القاعدة الأساسية: مفيش توقع من غير بيانات. لو مفيش مباريات أو تاريخ كافٍ،
الناتج بيقول كده صريح، ومفيش أي رقم عشوائي بيتحول لتوقع.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import config
from data import api_football, store
from engines.football import Match, ModelParams, fit_model, predict

_model_cache: Dict[int, Dict[str, Any]] = {}
_MODEL_TTL = timedelta(hours=6)

LEAGUES = {
    39: "الدوري الإنجليزي الممتاز",
    140: "الدوري الإسباني",
    135: "الدوري الإيطالي",
    78: "الدوري الألماني",
    61: "الدوري الفرنسي",
    233: "الدوري المصري الممتاز",
}

MIN_HISTORY = 60


def _to_match(row: Dict[str, Any]) -> Optional[Match]:
    if row.get("home_goals") is None or row.get("away_goals") is None:
        return None
    try:
        date = datetime.fromisoformat(row["kickoff"].replace("Z", "+00:00"))
    except Exception:
        return None
    try:
        home_id = int(row["home_id"])
        away_id = int(row["away_id"])
    except (TypeError, ValueError):
        return None
    return Match(date, home_id, away_id, int(row["home_goals"]), int(row["away_goals"]),
                 row.get("home_name", ""), row.get("away_name", ""))


def league_model(league_id: int, ref_date: Optional[datetime] = None) -> Optional[ModelParams]:
    """نموذج الدوري، مع كاش ٦ ساعات (عشان كل رسالة في البوت متنفّذش تدريب كامل)."""
    now = datetime.now(timezone.utc)
    cached = _model_cache.get(league_id)
    if cached and now - cached["at"] < _MODEL_TTL:
        return cached["model"]
    rows = store.fixtures_for_league(league_id)
    matches = [m for m in (_to_match(r) for r in rows) if m]
    if len(matches) < MIN_HISTORY:
        return None
    matches.sort(key=lambda m: m.date)
    model = fit_model(matches, ref_date=ref_date or now)
    if model:
        _model_cache[league_id] = {"model": model, "at": now}
    return model


def data_span(league_id: int) -> Dict[str, Any]:
    rows = store.fixtures_for_league(league_id)
    if not rows:
        return {"n": 0}
    dates = sorted(r["kickoff"] for r in rows)
    return {"n": len(rows), "first": dates[0][:10], "last": dates[-1][:10]}


def fetch_today_from_api(date_str: str) -> int:
    """جلب مباريات يوم معيّن من API-Football (متاح على الباقة المجانية عبر تاريخ اليوم)."""
    try:
        items = api_football.fixtures_for_date(date_str)
    except Exception as exc:
        store.log("error", f"جلب مباريات {date_str} فشل: {exc}", "predictor")
        return 0
    n = api_football.store_fixtures(items)
    store.log("info", f"جلب {n} مباراة ليوم {date_str} من API-Football", "predictor")
    return n


LEAGUE_FETCH_CAP = 5
TODAY_CACHE = "data/today.json"          # حماية للحد اليومي (١٠٠ طلب)
_league_fetch_attempts: Dict[int, bool] = {}


def ensure_league_model(league_id: int, league_name: str = "") -> Optional[ModelParams]:
    """لو الدوري مش في المخزن، بنجيب موسم 2024 أو 2023 (متاحين على الباقة المجانية) ونبني نموذج."""
    model = league_model(league_id)
    if model:
        return model
    if _league_fetch_attempts.get(league_id):
        return None
    if sum(1 for v in _league_fetch_attempts.values() if v) >= LEAGUE_FETCH_CAP:
        return None
    _league_fetch_attempts[league_id] = True
    for season in (2024, 2023):
        try:
            items = api_football.fixtures_for_league_season(league_id, season)
        except Exception as exc:
            store.log("error", f"جلب موسم {season} للدوري {league_id} فشل: {exc}", "predictor")
            continue
        if not items:
            continue
        store_fixtures = api_football.store_fixtures(items, league_id, league_name, season)
        if store_fixtures >= MIN_HISTORY:
            return league_model(league_id)
    return None


_POOLED: Dict[str, Any] = {}


def pooled_model():
    """نموذج مجمّع من كل الدوريات المخزنة — fallback للدوريات اللي مالهاش تاريخ كفاية."""
    if _POOLED.get("model"):
        return _POOLED["model"]
    matches = []
    for lid in LEAGUES:
        rows = store.fixtures_for_league(lid)
        matches += [m for m in (_to_match(r) for r in rows) if m]
    if len(matches) < MIN_HISTORY:
        return None
    model = fit_model(matches)
    if model:
        _POOLED["model"] = model
    return model


def build_for_date(date_str: str) -> Dict[str, Any]:
    """يبني توقعات كل مباريات يوم معين من المباريات المخزنة.

    لو مفيش مباريات متاحة (زي الباقة المجانية اللي مالهاش موسم حالي) بيرجع سبب واضح.
    """
    fixtures = store.fixtures_on(date_str)
    if not fixtures:
        fetch_today_from_api(date_str)
        fixtures = store.fixtures_on(date_str)
    if not fixtures:
        return {
            "ok": False,
            "reason": "لا توجد مباريات مخزنة لهذا التاريخ.",
            "hint": "الباقة المجانية في API-Football بتغطي مواسم 2022–2024 فقط. مباريات اليوم تحتاج باقة Pro.",
            "created": 0,
        }

    sport_filter = store.get_setting("sport_filter", "both")
    if sport_filter == "tennis":
        return {"ok": False, "reason": "الرياضة المختارة حاليًا هي التنس فقط.", "hint": "", "created": 0}

    created = 0
    skipped = 0
    for fx in fixtures:
        if fx.get("sport") != "football":
            continue
        league_id = fx.get("league_id")
        low_confidence = False
        model = league_model(int(league_id)) if league_id else None
        if not model and league_id:
            model = ensure_league_model(int(league_id), fx.get("league_name") or "")
        if not model:
            model = pooled_model()
            low_confidence = True
        if not model:
            skipped += 1
            continue
        try:
            home_id = int(fx["home_id"])
            away_id = int(fx["away_id"])
        except (TypeError, ValueError):
            skipped += 1
            continue
        pred = predict(model, home_id, away_id)
        if not pred:
            skipped += 1
            continue
        probs = pred["probs"]
        pick = max(probs, key=probs.get)
        store.save_prediction(
            {
                "fixture_id": fx["id"],
                "sport": "football",
                "kickoff": fx["kickoff"],
                "league_name": fx.get("league_name"),
                "home_name": fx.get("home_name"),
                "away_name": fx.get("away_name"),
                "home_id": home_id,
                "away_id": away_id,
                "p_home": probs["home"],
                "p_draw": probs["draw"],
                "p_away": probs["away"],
                "lambda_home": pred["lambda_home"],
                "lambda_away": pred["lambda_away"],
                "pick": pick,
                "pick_confidence": probs[pick],
                "model_matches": model.n_matches,
                "data_note": ("تقدير أقل ثقة — الدوري مالوش تاريخ كافي (نموذج مجمّع)"
                              if low_confidence else f"نموذج على {model.n_matches} مباراة حقيقية"),
                "status": "draft",
            }
        )
        created += 1
    _save_today_to_repo(date_str)
    return {"ok": created > 0, "created": created, "skipped": skipped, "reason": "" if created else "لا يوجد تاريخ كافٍ لأي من مباريات اليوم."}


def _load_today_from_repo(date_str: str) -> int:
    """يحمّل توقعات اليوم المحفوظة في الريبو (تفادي طلبات API عند كل تشغيل)."""
    try:
        from services import repo_state

        data = repo_state.read_json(TODAY_CACHE) or {}
        if data.get("date") != date_str:
            return 0
        n = 0
        for item in data.get("predictions", []):
            store.save_prediction({**item, "status": item.get("status") or "draft"})
            n += 1
        return n
    except Exception:
        return 0


def _save_today_to_repo(date_str: str) -> None:
    try:
        from services import repo_state

        rows = [p for p in store.predictions_by_status(None, limit=3000) if (p.get("kickoff") or "")[:10] == date_str]
        payload = {
            "date": date_str,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "predictions": [
                {
                    "fixture_id": r["fixture_id"],
                    "sport": r["sport"],
                    "kickoff": r["kickoff"],
                    "league_name": r["league_name"],
                    "home_name": r["home_name"],
                    "away_name": r["away_name"],
                    "home_id": r.get("home_id"),
                    "away_id": r.get("away_id"),
                    "p_home": r["p_home"],
                    "p_draw": r["p_draw"],
                    "p_away": r["p_away"],
                    "lambda_home": r["lambda_home"],
                    "lambda_away": r["lambda_away"],
                    "pick": r["pick"],
                    "pick_confidence": r["pick_confidence"],
                    "model_matches": r["model_matches"],
                    "data_note": r["data_note"],
                    "status": r["status"],
                }
                for r in rows
            ],
        }
        repo_state.write_json(TODAY_CACHE, payload, "today snapshot")
    except Exception:
        pass


def analyze(home_name: str, away_name: str) -> Dict[str, Any]:
    """تحليل مباراة بالاسم من بيانات مخزنة (بحث تقريبي في كل الدوريات)."""
    home_name = home_name.strip()
    away_name = away_name.strip()
    best = None
    for league_id in LEAGUES:
        model = league_model(league_id)
        if not model:
            continue
        # مطابقة الاسم على فرق النموذج
        rows = store.fixtures_for_league(league_id)
        names = {}
        for r in rows:
            names[(r.get("home_name") or "").lower()] = int(r["home_id"]) if r.get("home_id") else None
            names[(r.get("away_name") or "").lower()] = int(r["away_id"]) if r.get("away_id") else None
        home_id = _find_team(names, home_name)
        away_id = _find_team(names, away_name)
        if home_id and away_id:
            pred = predict(model, home_id, away_id)
            if pred:
                best = {
                    "league_id": league_id,
                    "home_id": home_id,
                    "away_id": away_id,
                    "league_name": LEAGUES[league_id],
                    "home_name": _name_of(names, home_id),
                    "away_name": _name_of(names, away_id),
                    "probs": pred["probs"],
                    "lambda_home": pred["lambda_home"],
                    "lambda_away": pred["lambda_away"],
                    "model_matches": model.n_matches,
                    "span": data_span(league_id),
                }
                break
    return best or {}


def _find_team(names: Dict[str, Optional[int]], query: str) -> Optional[int]:
    q = query.lower()
    if q in names:
        return names[q]
    for name, tid in names.items():
        if tid and (q in name or name in q):
            return tid
    return None


def _name_of(names: Dict[str, Optional[int]], team_id: int) -> str:
    for name, tid in names.items():
        if tid == team_id:
            return name.title()
    return str(team_id)


def backtest_summary() -> Optional[Dict[str, Any]]:
    """ملخص الباكتست الحقيقي المحفوظ (بدون أي تعديل على الأرقام)."""
    if not os.path.exists(config.BACKTEST_PATH):
        return None
    with open(config.BACKTEST_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    leagues = []
    total_n = 0
    total_correct = 0.0
    for lid, res in data.items():
        overall = res.get("overall", {})
        if not overall.get("n"):
            continue
        leagues.append(
            {
                "league": res.get("league"),
                "n": overall["n"],
                "accuracy": overall["accuracy"],
                "logloss": overall["logloss"],
                "home_baseline": overall.get("home_baseline_accuracy"),
                "bands": overall.get("confidence_bands", {}),
            }
        )
        total_n += overall["n"]
        total_correct += overall["accuracy"] * overall["n"]
    return {
        "leagues": leagues,
        "total_matches": total_n,
        "accuracy": (total_correct / total_n) if total_n else None,
    }
