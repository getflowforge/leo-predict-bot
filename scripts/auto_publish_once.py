"""دورة نشر تلقائي واحدة (بتشتغل من GitHub Actions كل ٣٠ دقيقة — أقرب من الاعتماد على عملية طويلة)."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import predictor, publisher  # noqa: E402


def main() -> int:
    store.init_db()
    try:
        from bootstrap import bootstrap

        print("BOOTSTRAP", bootstrap())
    except Exception as exc:
        print("bootstrap failed:", exc)
    try:
        from services import state_db

        n = state_db.import_state()
        print("state import rows:", n)
    except Exception as exc:
        print("state import failed:", exc)
    # قرار المستخدم: النشر التلقائي شغال. الإيقاف = AUTO_PUBLISH_ENABLED=0 في الوركفلو.
    store.set_setting("auto_publish_enabled", os.environ.get("AUTO_PUBLISH_ENABLED", "1"))
    store.set_setting("publish_enabled", os.environ.get("PUBLISH_ENABLED", "1"))
    print("settings:", "auto=" + str(store.get_setting("auto_publish_enabled", "0")),
          "publish=" + str(store.get_setting("publish_enabled", "0")))
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    loaded = predictor._load_today_from_repo(day)
    if not loaded:
        try:
            res = predictor.build_for_date(day)
            print("build_for_date:", res)
        except Exception as exc:
            print("build failed:", exc)
    if os.environ.get("DRY_RUN") == "1":
        print("TODAY " + json.dumps(publisher.today_summary(), ensure_ascii=False))
        print("DUE " + json.dumps(publisher.due_candidates(limit=10), ensure_ascii=False))
        print("DUE_TOTAL_TODAY " + json.dumps(len(publisher.due_candidates(limit=200)), ensure_ascii=False))
        return 0
    out = publisher.auto_publish_due()
    print("AUTO_PUBLISH " + json.dumps(out, ensure_ascii=False))
    # حفظ الحالة بعد كل دورة: من غير كده سجل «اللي اتنشر» بيضيع بين الدورات → كروت مكررة
    try:
        from services import state_db

        print("STATE_COMMIT", state_db.commit_state("state snapshot (auto publish tick)"))
    except Exception as exc:
        print("STATE_COMMIT_FAILED", exc)
    try:
        from services import repo_state

        report = store.accuracy_report(limit=200)
        print("PREDICTIONS_LOG", repo_state.write_json(
            "data/predictions_log.json",
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "accuracy": report["accuracy"],
                "graded": report["graded"],
                "hits": report["hits"],
                "pending": report["pending"],
                "items": report["items"][:200],
            },
            "predictions log",
        ))
    except Exception as exc:
        print("PREDICTIONS_LOG_FAILED", exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
