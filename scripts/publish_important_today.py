"""ينشر كل ماتشات اليوم المهمة (فلتر الفرق/الدوريات) مرة واحدة — كارت + الكابشن المعتمد."""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import leagues, predictor, publisher  # noqa: E402


def main() -> int:
    store.init_db()
    store.set_setting("publish_enabled", "1")
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    loaded = predictor._load_today_from_repo(day)
    print("repo cache rows:", loaded)
    now = datetime.now(timezone.utc)
    preds = []
    for p in store.predictions_by_status(None, limit=2000):
        if not str(p.get("kickoff") or "").startswith(day):
            continue
        if str(p.get("fixture_id") or "").startswith("analysis:"):
            continue
        try:
            k = datetime.fromisoformat(str(p.get("kickoff")).replace("Z", "+00:00"))
        except Exception:
            continue
        if k <= now:
            continue
        if not leagues.is_important(p.get("league_name"), p.get("home_name"), p.get("away_name")):
            continue
        preds.append(p)
    preds.sort(key=lambda p: str(p.get("kickoff")))
    print("ماتشات مهمة باقية النهاردة:", len(preds))
    sent = skipped = failed = 0
    for p in preds:
        label = f"{p.get('home_name')} × {p.get('away_name')}"
        if store.is_published(p.get("fixture_id") or ""):
            skipped += 1
            print("SKIP منشور:", label)
            continue
        if not publisher.has_badges(p):
            skipped += 1
            print("SKIP شعار ناقص:", label)
            continue
        store.set_prediction_status(p["id"], "approved")
        try:
            res = publisher.publish(p["id"])
        except Exception as exc:
            failed += 1
            print("FAIL", label, exc)
            continue
        if res.get("ok"):
            sent += 1
            print("SENT", label, "message_id:", res.get("message_id"))
        else:
            skipped += 1
            print("SKIP", label, res.get("error"))
        time.sleep(4)
    print(f"IMPORTANT_RESULT sent={sent} skipped={skipped} failed={failed} total={len(preds)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
