"""ينشر كل ماتشات اليوم (كورة + تنس) مرة واحدة — كارت لكل ماتش، مرتبين بوقت البداية.

    python scripts/publish_all_today.py
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import predictor, publisher  # noqa: E402

SLEEP_BETWEEN = 4  # ثواني بين الكروت (حدود تيليجرام)


def _today() -> str:
    return datetime.now(config.TZ).strftime("%Y-%m-%d")


def load_predictions(day: str):
    preds = [p for p in store.predictions_by_status(None, limit=2000)
             if str(p.get("kickoff") or "").startswith(day)]
    if not preds:
        n = predictor._load_today_from_repo(day)
        print("repo cache loaded:", n)
        preds = [p for p in store.predictions_by_status(None, limit=2000)
                 if str(p.get("kickoff") or "").startswith(day)]
    if not preds:
        print("build_for_date:", predictor.build_for_date(day))
        preds = [p for p in store.predictions_by_status(None, limit=2000)
                 if str(p.get("kickoff") or "").startswith(day)]
    return preds


def main() -> int:
    store.init_db()
    try:
        from services import state_db
        state_db.import_state()
    except Exception as exc:
        print("state import failed:", exc)
    store.set_setting("publish_enabled", "1")

    day = _today()
    preds = load_predictions(day)
    print("عدد توقعات اليوم:", len(preds))
    if not preds:
        return 1

    def kickoff_key(p):
        try:
            return datetime.fromisoformat(str(p.get("kickoff")).replace("Z", "+00:00"))
        except Exception:
            return datetime.max.replace(tzinfo=timezone.utc)

    preds.sort(key=kickoff_key)
    sent, skipped, failed = 0, 0, 0
    for p in preds:
        label = f"{p.get('home_name')} × {p.get('away_name')}"
        if (p.get("status") or "") == "published" or store.is_published(p.get("fixture_id")):
            skipped += 1
            print("SKIP منشور:", label)
            continue
        if not publisher._has_enough_data(p):
            skipped += 1
            store.set_prediction_status(p["id"], "skipped")
            print("SKIP بيانات غير كافية:", label)
            continue
        try:
            store.set_prediction_status(p["id"], "approved")
            res = publisher.publish(p["id"])
        except Exception as exc:
            failed += 1
            print("FAIL", label, exc)
            continue
        if res.get("ok"):
            sent += 1
            print("SENT", label, "| message_id:", res.get("message_id"))
        else:
            failed += 1
            print("FAIL", label, res)
        time.sleep(SLEEP_BETWEEN)

    print(f"RESULT sent={sent} skipped={skipped} failed={failed} total={len(preds)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
