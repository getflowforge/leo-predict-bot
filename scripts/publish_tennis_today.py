"""ينشر كروت تنس لماتشات النهاردة من مزود التنس — كارت لكل ماتش، مرتبين بوقت البداية.

    python scripts/publish_tennis_today.py
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store, tennis_api  # noqa: E402
from engines.tennis import build_ratings, predict_upcoming  # noqa: E402
from services import publisher  # noqa: E402

SLEEP_BETWEEN = 4


def _parse(ts: str):
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def main() -> int:
    store.init_db()
    store.set_setting("publish_enabled", "1")
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")

    try:
        matches = tennis_api.upcoming(page_size=100)
    except Exception as exc:
        print("TENNIS_FETCH_FAIL", exc)
        return 1
    print("عدد ماتشات التنس القادمة:", len(matches))
    if matches:
        print("SAMPLE_KEYS", sorted(matches[0].keys()))
        print("SAMPLE0", {k: matches[0].get(k) for k in ("id", "match_id", "scheduled_at", "match_date", "tournament_name", "surface")})

    history = tennis_api.history()
    table = build_ratings(history)

    rows = []
    for m in matches:
        when = _parse(m.get("scheduled_at") or m.get("match_date"))
        if not when:
            continue
        if when.astimezone(config.TZ).strftime("%Y-%m-%d") != today:
            continue
        p1 = m.get("player1") or {}
        p2 = m.get("player2") or {}
        if not p1.get("id") or not p2.get("id"):
            continue
        probs = predict_upcoming(table, p1.get("id"), p2.get("id"), m.get("surface"))
        if not probs:
            print("SKIP بيانات غير كافية:", p1.get("name"), "×", p2.get("name"))
            continue
        mid = m.get("id") or m.get("match_id")
        rows.append({
            "fixture_id": f"tennis:{mid}",
            "when": when,
            "league": m.get("tournament_name") or "",
            "a": p1.get("name"), "b": p2.get("name"),
            "a_id": p1.get("id"), "b_id": p2.get("id"),
            "surface": m.get("surface"),
            "probs": probs,
            "raw": m,
        })

    rows.sort(key=lambda r: r["when"])
    print("ماتشات تنس النهاردة القابلة للنشر:", len(rows))
    sent = skipped = failed = 0
    for r in rows:
        if store.is_published(r["fixture_id"]):
            skipped += 1
            continue
        store.upsert_fixture({
            "id": r["fixture_id"], "sport": "tennis", "league_id": None, "league_name": r["league"],
            "season": None, "kickoff": r["when"].astimezone(timezone.utc).isoformat(),
            "home_id": r["a_id"], "home_name": r["a"], "away_id": r["b_id"], "away_name": r["b"],
            "status": "scheduled", "source": "tennisapi", "raw": r["raw"],
        })
        pa, pb = r["probs"]["a"], r["probs"]["b"]
        store.save_prediction({
            "fixture_id": r["fixture_id"], "sport": "tennis",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "kickoff": r["when"].astimezone(timezone.utc).isoformat(),
            "league_name": r["league"], "home_name": r["a"], "away_name": r["b"],
            "home_id": str(r["a_id"]), "away_id": str(r["b_id"]),
            "p_home": pa, "p_draw": None, "p_away": pb,
            "lambda_home": None, "lambda_away": None,
            "pick": "a" if pa >= pb else "b", "pick_confidence": max(pa, pb),
            "model_matches": len(history), "data_note": r["surface"] or "", "status": "approved",
        })
        pred = next((p for p in store.predictions_by_status(None, limit=2000)
                     if p.get("fixture_id") == r["fixture_id"]), None)
        if not pred:
            failed += 1
            print("FAIL no pred row:", r["a"], "×", r["b"])
            continue
        try:
            res = publisher.publish(pred["id"])
        except Exception as exc:
            failed += 1
            print("FAIL", r["a"], "×", r["b"], exc)
            continue
        if res.get("ok"):
            sent += 1
            print("SENT", r["a"], "×", r["b"], "| message_id:", res.get("message_id"))
        else:
            failed += 1
            print("FAIL", r["a"], "×", r["b"], res)
        time.sleep(SLEEP_BETWEEN)

    print(f"TENNIS_RESULT sent={sent} skipped={skipped} failed={failed} total={len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
