"""LEO PREDICT — باكتست حقيقي على نتائج مواسم كاملة من API-Football.

الطريقة (walk-forward، بدون أي تسريب من المستقبل):
  - نمر على المباريات بالترتيب الزمني.
  - قبل توقع أي مباراة، النموذج يتدرّب على المباريات اللي انتهت قبلها فقط
    (بأوزان زمنية: نصف العمر 180 يوم، وموسم سابق يدخل بأقل وزن).
  - إعادة تقدير المعاملات كل 5 أيام (زي ما البوت هيعمل: تحديث دوري).
  - نقارن مع خط أساسين: "صاحب الأرض دايماً" و"توزيع نتائج الدوري".
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engines.football import Match, fit_model, predict  # noqa: E402

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fixtures")

LEAGUES = {
    39: "الدوري الإنجليزي الممتاز",
    140: "الدوري الإسباني",
    135: "الدوري الإيطالي",
    78: "الدوري الألماني",
    61: "الدوري الفرنسي",
    233: "الدوري المصري الممتاز",
}
SEASONS = [2022, 2023, 2024]


def load_league(league_id: int) -> List[Match]:
    out: List[Match] = []
    for season in SEASONS:
        path = os.path.join(DATA_DIR, f"{league_id}_{season}.json")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
        for item in payload.get("response", []):
            status = (item.get("fixture", {}).get("status") or {}).get("short")
            goals = item.get("goals") or {}
            if status != "FT" or goals.get("home") is None or goals.get("away") is None:
                continue
            date = datetime.fromisoformat(item["fixture"]["date"].replace("Z", "+00:00"))
            out.append(
                Match(
                    date=date,
                    home_id=item["teams"]["home"]["id"],
                    away_id=item["teams"]["away"]["id"],
                    home_goals=int(goals["home"]),
                    away_goals=int(goals["away"]),
                    home_name=item["teams"]["home"]["name"],
                    away_name=item["teams"]["away"]["name"],
                )
            )
    out.sort(key=lambda m: m.date)
    return out


def season_of(date: datetime) -> int:
    """موسم أوروبي: يبدأ في يوليو."""
    return date.year if date.month >= 7 else date.year - 1


def evaluate(league_id: int, name: str, min_history: int = 60, refit_days: int = 5, half_life: float = 180.0, prior: float = 4.0) -> dict:
    matches = load_league(league_id)
    if not matches:
        return {"league_id": league_id, "error": "no data"}

    rows = []
    params = None
    next_fit = None

    for i, m in enumerate(matches):
        history = matches[:i]
        if len(history) < min_history:
            continue
        if params is None or next_fit is None or m.date >= next_fit:
            params = fit_model(history, ref_date=m.date, half_life_days=half_life, prior_matches=prior)
            next_fit = m.date + timedelta(days=refit_days)
            if params is None:
                continue
        pred = predict(params, m.home_id, m.away_id)
        if pred is None:
            continue
        rows.append(
            {
                "date": m.date,
                "season": season_of(m.date),
                "league": league_id,
                "home": m.home_name,
                "away": m.away_name,
                "score": f"{m.home_goals}-{m.away_goals}",
                "actual": m.outcome,
                "p_home": pred["probs"]["home"],
                "p_draw": pred["probs"]["draw"],
                "p_away": pred["probs"]["away"],
                "lambda_home": pred["lambda_home"],
                "lambda_away": pred["lambda_away"],
            }
        )

    def summarize(subset: List[dict]) -> dict:
        if not subset:
            return {"n": 0}
        correct = 0
        logloss = 0.0
        brier = 0.0
        home_correct = 0
        home_only_ll = 0.0
        base_ll = 0.0
        hits = {"home": 0, "draw": 0, "away": 0}
        preds = {"home": 0, "draw": 0, "away": 0}
        conf_bands = {"0.33-0.40": [0, 0], "0.40-0.50": [0, 0], "0.50-0.60": [0, 0], "0.60+": [0, 0]}
        for r in subset:
            probs = {"home": r["p_home"], "draw": r["p_draw"], "away": r["p_away"]}
            pick = max(probs, key=probs.get)
            preds[pick] += 1
            hits[r["actual"]] += 1
            if pick == r["actual"]:
                correct += 1
            logloss += -math.log(max(probs[r["actual"]], 1e-12))
            brier += sum((probs[k] - (1.0 if k == r["actual"] else 0.0)) ** 2 for k in probs)
            if r["actual"] == "home":
                home_correct += 1
            home_only_ll += -math.log(0.46 if r["actual"] == "home" else 0.27)
            base_ll += -math.log(0.45 if r["actual"] == "home" else (0.25 if r["actual"] == "draw" else 0.30))
            p = probs[pick]
            band = "0.33-0.40" if p < 0.40 else ("0.40-0.50" if p < 0.50 else ("0.50-0.60" if p < 0.60 else "0.60+"))
            conf_bands[band][1] += 1
            if pick == r["actual"]:
                conf_bands[band][0] += 1
        n = len(subset)
        return {
            "n": n,
            "accuracy": correct / n,
            "logloss": logloss / n,
            "brier": brier / n,
            "home_baseline_accuracy": home_correct / n,
            "logloss_home_only_baseline": home_only_ll / n,
            "logloss_base_rate_baseline": base_ll / n,
            "outcome_share": {k: v / n for k, v in hits.items()},
            "pick_share": {k: v / n for k, v in preds.items()},
            "confidence_bands": {k: {"n": v[1], "accuracy": (v[0] / v[1] if v[1] else None)} for k, v in conf_bands.items()},
        }

    result = {
        "league_id": league_id,
        "league": name,
        "total_matches_loaded": len(matches),
        "evaluated": len(rows),
        "overall": summarize(rows),
        "by_season": {str(s): summarize([r for r in rows if r["season"] == s]) for s in SEASONS},
        "rows": rows,
    }
    return result


def main() -> None:
    all_results = {}
    for league_id, name in LEAGUES.items():
        res = evaluate(league_id, name)
        all_results[str(league_id)] = res
        o = res.get("overall", {})
        if o.get("n"):
            print(
                f"{name:28s} n={o['n']:5d} acc={o['accuracy']*100:5.1f}%  "
                f"logloss={o['logloss']:.3f}  brier={o['brier']:.4f}  "
                f"home_base={o['home_baseline_accuracy']*100:5.1f}%  "
                f"base_rate_ll={o['logloss_base_rate_baseline']:.3f}"
            )
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "backtest_football.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(all_results, fh, ensure_ascii=False, default=str, indent=1)
    print("saved", out)


if __name__ == "__main__":
    main()
