"""دفعة الصبح: تنشر كل توقعات اليوم (اللي ليها نسب) مرة واحدة على دفعات صغيرة.

قرار المستخدم: التوقعات كلها تنزل الصبح ٨ص القاهرة، مش كارت كل شوية قبل ماتشه.
- كل كارت لازم يكون له نسب حقيقية (الفلتر في publisher.publish بيرفض غير كده).
- ٦ كروت كل دقيقة عشان الجروب مايتخنقش.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import leagues, predictor, publisher, state_db  # noqa: E402

BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "6"))
BATCH_PAUSE = int(os.environ.get("BATCH_PAUSE_SECONDS", "60"))

# قرار المستخدم (١٩ ديسمبر): الكروت اللي أعلى نسبة فيها ٥٠٪ وطالع تتنشر فردية
# بدرجة ثقتها، والباقي يتجمّع في رسالة واحدة. وسقف الكروت الفردية ١٢ في اليوم.
MAX_INDIVIDUAL = int(os.environ.get("MAX_INDIVIDUAL_CARDS", "12"))


def main() -> int:
    store.init_db()
    try:
        from bootstrap import bootstrap

        print("BOOTSTRAP", bootstrap())
    except Exception as exc:
        print("bootstrap failed:", exc)
    try:
        print("state import rows:", state_db.import_state())
    except Exception as exc:
        print("state import failed:", exc)

    store.set_setting("publish_enabled", os.environ.get("PUBLISH_ENABLED", "1"))
    store.set_setting("auto_publish_enabled", "1")

    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    loaded = predictor._load_today_from_repo(day)
    if not loaded:
        print("build_for_date:", predictor.build_for_date(day))
    else:
        print("today loaded:", loaded)

    # نجيب ماتشات اليوم مرة واحدة عشان نعرف league_id بتاع كل ماتش
    try:
        from data import api_football

        items = api_football.fixtures_for_date(day)
        print("FIXTURES", len(items), api_football.store_fixtures(items))
    except Exception as exc:
        print("fixtures fetch failed:", exc)

    todo = []
    for pred in store.predictions_by_status(None, limit=3000):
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
        if store.is_published(pred.get("fixture_id") or ""):
            continue
        todo.append(pred)
    todo.sort(key=lambda p: p.get("kickoff") or "")
    print(f"MORNING_QUEUE {len(todo)}")

    def _top(pred):
        ph, pd, pa = publisher.pct_triple(pred)
        return max(ph, pd, pa)

    confident = [p for p in todo if _top(p) >= publisher.CONF_MID]
    low_conf = [p for p in todo if _top(p) < publisher.CONF_MID]
    confident.sort(key=_top, reverse=True)
    individual = confident[:MAX_INDIVIDUAL]
    overflow = confident[MAX_INDIVIDUAL:]
    digest_items = low_conf + overflow
    print("PARTITION " + json.dumps({"individual": len(individual), "low": len(low_conf),
                                     "overflow": len(overflow), "max_individual": MAX_INDIVIDUAL},
                                    ensure_ascii=False))

    if os.environ.get("DRY_RUN") == "1":
        print("QUEUE_PREVIEW " + json.dumps(
            [{"id": p["id"], "match": f"{p.get('home_name')} x {p.get('away_name')}",
              "kickoff": (p.get("kickoff") or "")[11:16],
              "pct": [round((p.get("p_home") or 0) * 100), round((p.get("p_draw") or 0) * 100),
                      round((p.get("p_away") or 0) * 100)]} for p in todo[:5]], ensure_ascii=False))
        return 0

    sent, failed = 0, []
    for i, pred in enumerate(individual, 1):
        res = {}
        for attempt in (1, 2, 3):
            try:
                res = publisher.publish(pred["id"], auto=True)
                break
            except Exception as exc:  # شبكة اتحلت: نعيد المحاولة بدل ما الدفعة كلها تقع
                res = {"ok": False, "error": f"exception: {exc}"}
                print(f"RETRY {i} attempt={attempt} err={exc}")
                time.sleep(5)
        if res.get("ok"):
            sent += 1
            print(f"SENT {i}/{len(individual)} id={pred['id']} msg={res.get('message_id')} "
                  f"{pred.get('home_name')} x {pred.get('away_name')}")
        else:
            failed.append({"id": pred["id"], "match": f"{pred.get('home_name')} x {pred.get('away_name')}",
                           "error": res.get("error")})
            print(f"SKIP {i}/{len(individual)} id={pred['id']} reason={res.get('error')}")
        if i % BATCH_SIZE == 0 and i < len(individual):
            time.sleep(BATCH_PAUSE)
    digest = {"ok": True, "message_ids": [], "count": 0}
    if digest_items:
        try:
            digest = publisher.send_digest(digest_items)
        except Exception as exc:  # الرسالة المجمّعة ما تقعش الدفعة
            digest = {"ok": False, "error": str(exc)}
            print("DIGEST_FAILED", exc)
        if digest.get("ok"):
            first_msg = (digest.get("message_ids") or [None])[0]
            for pred in digest_items:
                store.set_prediction_status(pred["id"], "skipped",
                                            channel_message_id=first_msg,
                                            published_at=datetime.utcnow().isoformat())
        print("DIGEST " + json.dumps(digest, ensure_ascii=False))
    print("MORNING_RESULT " + json.dumps({"sent": sent, "failed": len(failed), "failed_items": failed[:10],
                                         "digest": digest.get("count", 0),
                                         "digest_messages": digest.get("message_ids", []),
                                         "individual_cap": MAX_INDIVIDUAL},
                                        ensure_ascii=False))
    try:
        print("STATE_COMMIT", state_db.commit_state("state snapshot (morning batch)"))
    except Exception as exc:
        print("STATE_COMMIT_FAILED", exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
