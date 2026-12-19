"""رندر تجريبي لكروت يوم معيّن على القالب الجديد — من غير أي نشر.

بيستخدم نفس مسار الدفعة الحقيقي (bootstrap → fixtures → build_for_date →
publisher.build_card) وبس بيحفظ الـ PNG في مجلد، عشان نتأكد إن كروت بكرة
بتطلع على القالب الجديد بالنسب والشعارات الصح قبل ما الدفعة تنشر.

    python scripts/test_render_day.py --day 2026-12-20 --out out/test-render
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import api_football, store  # noqa: E402
from services import leagues, predictor, publisher  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=(datetime.now(config.TZ) + timedelta(days=1)).strftime("%Y-%m-%d"))
    ap.add_argument("--out", default="out/test-render")
    ap.add_argument("--limit", type=int, default=10)
    args = ap.parse_args()
    day = args.day
    os.makedirs(args.out, exist_ok=True)

    store.init_db()
    try:
        from bootstrap import bootstrap

        print("BOOTSTRAP", bootstrap())
    except Exception as exc:
        print("bootstrap failed:", exc)
    try:
        from services import state_db

        print("STATE_IMPORT", state_db.import_state())
    except Exception as exc:
        print("state import failed:", exc)

    try:
        items = api_football.fixtures_for_date(day)
        print(f"FIXTURES {day} fetched={len(items)} stored={api_football.store_fixtures(items)}")
    except Exception as exc:
        print("fixtures fetch failed:", exc)

    try:
        print("PREDICT_BUILD", predictor.build_for_date(day))
    except Exception as exc:
        print("build_for_date failed:", exc)

    todo = []
    for pred in store.predictions_by_status(None, limit=5000):
        if (pred.get("status") or "") not in ("draft", "approved"):
            continue
        if not str(pred.get("kickoff") or "").startswith(day):
            continue
        if str(pred.get("sport") or "") != "football":
            continue
        if not publisher._has_enough_data(pred):
            continue
        fx = store.get_fixture(pred.get("fixture_id") or "") or {}
        if not leagues.is_important(pred.get("league_name"), pred.get("home_name"), pred.get("away_name"),
                                    league_id=fx.get("league_id")):
            continue
        if not publisher.has_badges(pred):
            continue
        todo.append(pred)
    todo.sort(key=lambda p: p.get("kickoff") or "")

    made = 0
    for pred in todo[: max(args.limit, 1)]:
        try:
            src = publisher.build_card(pred)
        except Exception as exc:
            print("CARD_FAILED", pred.get("id"), exc)
            continue
        dst = os.path.join(args.out, f"card_{pred['id']}.png")
        shutil.copyfile(src, dst)
        print(f"CARD {pred.get('id')} {pred.get('home_name')} - {pred.get('away_name')} "
              f"pcts={publisher.pct_triple(pred)} xg={pred.get('lambda_home')}/{pred.get('lambda_away')} -> {dst}")
        made += 1
    print(f"SUMMARY day={day} candidates={len(todo)} rendered={made}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
