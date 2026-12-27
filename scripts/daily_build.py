"""بناء يومي: نداء واحد يجيب كل ماتشات اليوم، يخزّنها، ويعمل توقعات + كروت بدون نسب للمهم.

    python scripts/daily_build.py [--day YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import json
import sys
import os
from collections import Counter
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import api_football, store  # noqa: E402
from services import leagues, predictor  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=datetime.now(config.TZ).strftime("%Y-%m-%d"))
    args = ap.parse_args()
    day = args.day

    store.init_db()
    # استيراد تاريخ الدوريات من ملفات الريبو (2022–2024) — من غير أي طلب API.
    # من غير دي النموذج مش بيلاقي ٦٠ ماتش للدوري فيمتنع، والكروت بتطلع بدون نسب.
    try:
        from bootstrap import bootstrap

        print("BOOTSTRAP", bootstrap())
    except Exception as exc:
        print("bootstrap failed:", exc)
    try:
        from services import state_db

        state_db.import_state()
    except Exception as exc:
        print("state import failed:", exc)

    # المصدر: API-Football الأول، ولو رفض/وقف بنجيب من openfootball (بديل مجاني)
    from data import fixture_source

    stored, source, note = fixture_source.fetch_and_store(day)
    print(f"FIXTURES day={day} source={source or 'none'} stored={stored}" + (f" note={note}" if note else ""))
    print(f"SOURCE day={day} {fixture_source.describe(source)}")
    # تسجيل مصدر اليوم — الكابشن بيستخدمه لو معرّف المباراة مش واضح منه
    if source:
        try:
            store.set_setting(f"source_{day}", source)
        except Exception as exc:
            print("source setting failed:", exc)

    # توقعات من النماذج المتاحة (الدوريات اللي عندنا لها تاريخ)
    try:
        built = predictor.build_for_date(day)
        print("PREDICT_BUILD", json.dumps(built, ensure_ascii=False)[:300])
    except Exception as exc:
        print("build_for_date failed:", exc)

    # تنضيف تلقائي: أي صف لماتش مش في مطابقة المزوّد لنفس اليوم يتشال
    # (اليوم + اليومين اللي فاتوا)، ولو المزوّد رجّع صفر بنتخطى اليوم بدل ما نمسح.
    try:
        from datetime import timedelta

        from data import fallback_fixtures

        base = datetime.strptime(day, "%Y-%m-%d")
        for i in range(3):
            d = (base - timedelta(days=i)).strftime("%Y-%m-%d")
            try:
                rows_d = fallback_fixtures.fixture_rows_for_date(d)
            except Exception as exc:
                print("PRUNE_SKIP", d, exc)
                continue
            allowed = {r.get("id") for r in rows_d if r.get("id")}
            if not allowed:
                print("PRUNE_SKIP", d, "provider_empty")
                continue
            try:
                import json as _json
                import os as _os

                mdir = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "data", "matched")
                _os.makedirs(mdir, exist_ok=True)
                with open(_os.path.join(mdir, d + ".json"), "w", encoding="utf-8") as fh:
                    _json.dump({"day": d, "fixture_ids": sorted(allowed)}, fh, ensure_ascii=False, indent=1)
            except Exception as exc:
                print("MATCHED_WRITE_FAILED", d, exc)
            print("PRUNE", d, "allowed", len(allowed), "removed", store.prune_unmatched_fixtures(d, allowed))
    except Exception as exc:
        print("PRUNE_FAILED", exc)

    # ماتشات مهمة من غير توقع → صف توقع بدون أرقام (كارت "بيانات غير كافية")
    have = {p.get("fixture_id") for p in store.predictions_by_status(None, limit=5000)}
    added = 0
    important = 0
    for fx in store.fixtures_on(day):
        if not leagues.is_important(fx.get("league_name"), fx.get("home_name"), fx.get("away_name"),
                                    league_id=fx.get("league_id")):
            continue
        important += 1
        if fx["id"] in have:
            continue
        try:
            store.save_prediction({
                "fixture_id": fx["id"], "sport": "football",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "kickoff": fx["kickoff"], "league_name": fx.get("league_name"),
                "home_name": fx.get("home_name"), "away_name": fx.get("away_name"),
                "home_id": fx.get("home_id"), "away_id": fx.get("away_id"),
                "p_home": None, "p_draw": None, "p_away": None,
                "lambda_home": None, "lambda_away": None, "pick": None,
                "pick_confidence": None, "model_matches": 0,
                "data_note": "بيانات غير كافية", "status": "draft",
            })
            added += 1
        except Exception as exc:
            print("save failed", fx["id"], exc)
    print(f"IMPORTANT_MATCHES {important} NEW_NO_STATS {added}")

    # تنظيف: أي توقع لليوم لسه draft ومش مهم بالفلتر الحالي (بمعرّف الدوري) يتعلّم skipped
    stale = 0
    for pred in store.predictions_by_status(None, limit=5000):
        if (pred.get("status") or "") not in ("draft",):
            continue
        if not str(pred.get("kickoff") or "").startswith(day):
            continue
        fx = store.get_fixture(pred.get("fixture_id") or "") or {}
        if not fx:
            continue
        if leagues.is_important(fx.get("league_name"), fx.get("home_name"), fx.get("away_name"),
                                league_id=fx.get("league_id")):
            continue
        store.set_prediction_status(pred["id"], "skipped")
        stale += 1
    print(f"STALE_SKIPPED {stale}")

    # حفظ كل توقعات اليوم (بالأرقام والبدون أرقام) في data/today.json عشان دورات النشر
    # التلقائي تلاقيها من غير أي طلب API إضافي.
    try:
        predictor._save_today_to_repo(day)
        from services import repo_state

        cached = (repo_state.read_json(predictor.TODAY_CACHE) or {}).get("predictions") or []
        print(f"TODAY_CACHE_SAVED {len(cached)}")
    except Exception as exc:
        print("today cache save failed:", exc)

    # حفظ الحالة في الريبو (سجل النشر + التوقعات) — من غير كده السجل بيضيع بين الدورات
    try:
        from services import state_db

        print("STATE_COMMIT", state_db.commit_state("state snapshot (daily build)"))
    except Exception as exc:
        print("STATE_COMMIT_FAILED", exc)

    counts = Counter()
    for p in store.predictions_by_status(None, limit=5000):
        if str(p.get("kickoff") or "").startswith(day):
            counts[(p.get("league_name") or "?")] += 1
    print("PREDICTIONS_BY_LEAGUE", json.dumps(counts.most_common(20), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
