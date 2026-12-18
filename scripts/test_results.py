"""اختبار حقيقي لخدمة النتايج — الستة أدلة المطلوبة.

بيتنفذ بعد تصفير حصة API-Football (00:00 UTC = 02:00 القاهرة).
كل رقم هنا من API حقيقي ومن قاعدة البيانات، مفيش أي mock.

    python scripts/test_results.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data import api_football, store  # noqa: E402
from services import results as results_service  # noqa: E402


def main() -> int:
    store.init_db()
    day = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    calls_start = store.api_requests_today()
    report = {"day": day, "started_at": datetime.now(timezone.utc).isoformat()}

    print("=" * 60)
    print("اختبار خدمة النتايج — يوم", day)
    print("=" * 60)

    # 1) جلب مباريات اليوم السابق
    print("\n[1] جلب مباريات اليوم السابق")
    try:
        items = api_football.fixtures_for_date(day)
        finished = [
            i
            for i in items
            if ((i.get("fixture") or {}).get("status") or {}).get("short") in ("FT", "AET", "PEN")
        ]
        print(f"    عدد المباريات: {len(items)} · منتهية: {len(finished)}")
        for i in finished[:5]:
            f = i.get("fixture") or {}
            lg = (i.get("league") or {}).get("name")
            h = ((i.get("teams") or {}).get("home") or {}).get("name")
            a = ((i.get("teams") or {}).get("away") or {}).get("name")
            g = i.get("goals") or {}
            print(f"    - {f.get('date','')[:10]} | {lg} | {h} {g.get('home')}-{g.get('away')} {a}")
        report["step1"] = {"total": len(items), "finished": len(finished), "ok": len(items) > 0}
        store.store_fixtures(items)
    except Exception as exc:
        print(f"    فشل: {exc}")
        report["step1"] = {"ok": False, "error": str(exc)}

    # 2) تحديث نتيجة مباراة كانت معلقة
    print("\n[2] تحديث نتيجة مباراة كانت معلقة")
    with store.connect() as con:
        pending = con.execute(
            "SELECT id, home_name, away_name, home_goals, away_goals FROM fixtures"
            " WHERE substr(kickoff,1,10)=? AND home_goals IS NULL LIMIT 1",
            (day,),
        ).fetchone()
    if pending:
        print(f"    قبل: {pending['home_name']} × {pending['away_name']} — النتيجة null")
    resolved_count = store.resolve_predictions()
    with store.connect() as con:
        row = con.execute(
            "SELECT id, home_name, away_name, home_goals, away_goals FROM fixtures"
            " WHERE substr(kickoff,1,10)=? AND home_goals IS NOT NULL LIMIT 1",
            (day,),
        ).fetchone()
    if row:
        print(f"    بعد: {row['home_name']} {row['home_goals']}-{row['away_goals']} {row['away_name']}")
    report["step2"] = {"pending_before": dict(pending) if pending else None, "after": dict(row) if row else None}

    # 3) حسم التوقعات
    print("\n[3] حسم التوقعات (صح/غلط) من النتيجة الفعلية")
    with store.connect() as con:
        preds = con.execute(
            "SELECT p.home_name, p.away_name, p.pick, p.actual, p.hit, f.home_goals, f.away_goals"
            " FROM predictions p JOIN fixtures f ON f.id=p.fixture_id"
            " WHERE p.hit IS NOT NULL ORDER BY p.resolved_at DESC LIMIT 5"
        ).fetchall()
    for p in preds:
        print(
            f"    {p['home_name']} × {p['away_name']} | التوقع: {p['pick']} | "
            f"النتيجة: {p['home_goals']}-{p['away_goals']} | الفعلي: {p['actual']} | "
            f"{'صح ✅' if p['hit'] else 'غلط ❌'}"
        )
    report["step3"] = {"resolved_now": resolved_count, "sample": [dict(p) for p in preds]}

    # 4) إحصائية الدقة
    print("\n[4] إحصائية الدقة")
    acc = store.accuracy_report()
    print(
        f"    محسوبة: {acc['graded']} · صح: {acc['hits']} · "
        f"الدقة: {(acc['accuracy']*100 if acc['accuracy'] is not None else 0):.1f}% · معلقة: {acc['pending']}"
    )
    report["step4"] = {"graded": acc["graded"], "hits": acc["hits"], "accuracy": acc["accuracy"], "pending": acc["pending"]}

    # 5) الكاش يمنع طلب مكرر
    print("\n[5] الكاش: طلب نفس اليوم مرتين")
    calls_before_cache = store.api_requests_today()
    stats1 = results_service.refresh_finished(day=day)
    stats2 = results_service.refresh_finished(day=day)
    print(f"    المحاولة ١: طلبات {stats1['api_calls']} · من الكاش: {stats1['used_cache']}")
    print(f"    المحاولة ٢: طلبات {stats2['api_calls']} · من الكاش: {stats2['used_cache']}")
    print(f"    إجمالي المستهلك في البند: {store.api_requests_today() - calls_before_cache}")
    report["step5"] = {"first": stats1, "second": stats2}

    # 6) عدّاد الطلبات الكلي
    calls_end = store.api_requests_today()
    print(f"\n[6] عدّاد طلبات API خلال الاختبار: {calls_end - calls_start} (من {calls_start} لـ {calls_end})")
    report["step6"] = {"calls_start": calls_start, "calls_end": calls_end, "used": calls_end - calls_start}

    log = store.write_predictions_log()
    print(f"\nالسجل مكتوب: {len(log.get('items', []))} توقع · دقة {log.get('accuracy')}")
    report["log"] = {"items": len(log.get("items", [])), "accuracy": log.get("accuracy")}

    print("\n" + "=" * 60)
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
