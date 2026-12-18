"""ينشر توقع واحد حقيقي على القناة/الجروب — للاختبار اليدوي.

    FIXTURE_QUERY="Lecce" python scripts/publish_one.py
"""
from __future__ import annotations

import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import predictor, publisher  # noqa: E402


def main() -> int:
    store.init_db()
    query = (os.environ.get("FIXTURE_QUERY") or "").strip().lower()
    day = datetime.now().strftime("%Y-%m-%d")

    preds = [p for p in store.predictions_by_status(None, limit=400) if (p.get("kickoff") or "")[:10] == day]
    if not preds:
        loaded = predictor._load_today_from_repo(day)
        print("loaded from repo cache:", loaded)
        preds = [p for p in store.predictions_by_status(None, limit=400) if (p.get("kickoff") or "")[:10] == day]
    if not preds:
        res = predictor.build_for_date(day)
        preds = [p for p in store.predictions_by_status(None, limit=400) if (p.get("kickoff") or "")[:10] == day]
        print("build_for_date:", res)
    if not preds:
        print("مفيش توقعات لليوم")
        return 1

    if query:
        preds = [p for p in preds if query in (p.get("home_name") or "").lower() or query in (p.get("away_name") or "").lower()]
    if not preds:
        print("مفيش توقع مطابق للبحث")
        return 1

    pred = max(preds, key=lambda p: p.get("pick_confidence") or 0)
    print("التوقع المختار:", pred["home_name"], "×", pred["away_name"], "|", pred.get("league_name"))
    print("chat:", "مظبوط" if config.CHANNEL_ID else "مش مظبوط")
    if not config.CHANNEL_ID:
        print("TELEGRAM_CHANNEL_ID مش موجود")
        return 2

    store.set_setting("publish_enabled", "1")
    store.set_setting("review_required", "1")
    store.set_prediction_status(pred["id"], "approved")
    result = publisher.publish(pred["id"])
    print("نتيجة النشر:", {k: v for k, v in result.items() if k != "card_path"})
    return 0 if result.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main())
