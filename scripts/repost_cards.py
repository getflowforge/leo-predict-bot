"""إعادة نشر كروت يوم معيّن بعد تغيير القالب — بتتخطى منع التكرار عن قصد.

بتمسح سجلات النشر القديمة للماتشات المطلوبة، وبعدين ترندر وترسل من جديد.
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
from services import publisher, state_db, team_names  # noqa: E402

DAY = os.environ.get("DAY", datetime.now(config.TZ).strftime("%Y-%m-%d"))


def caption(pred: dict) -> str:
    home = team_names.arabic(pred.get("home_name") or "")
    away = team_names.arabic(pred.get("away_name") or "")
    ph, pd_, pa = publisher.pct_triple(pred)
    clock = publisher._clock(pred.get("kickoff"))
    lg = publisher.league_arabic(pred.get("league_name"))
    return (f"👑 {home} × {away} — {lg}" + (f" · {clock}" if clock else "") +
            f"\n{ph}% فوز {home} / {pd_}% تعادل / {pa}% فوز {away} — مش ترشيحات")


def main() -> int:
    store.init_db()
    try:
        print("STATE_IMPORT", state_db.import_state())
    except Exception as exc:
        print("state import failed:", exc)
    target = config.CHANNEL_ID
    if not target:
        print("NO_CHANNEL")
        return 1
    preds = [p for p in store.predictions_by_status(None, limit=3000)
             if str(p.get("kickoff") or "").startswith(DAY)
             and str(p.get("sport") or "") == "football"
             and publisher._has_enough_data(p)]
    preds.sort(key=lambda p: p.get("kickoff") or "")
    print(f"DAY {DAY} preds={len(preds)}")
    if not preds:
        return 1

    # نمسح سجلات النشر القديمة للماتشات دي عشان إعادة النشر تعدّي
    fids = [p.get("fixture_id") for p in preds if p.get("fixture_id")]
    with store.connect() as con:
        for fid in fids:
            for tbl in ("published", "card_posts"):
                try:
                    con.execute(f"DELETE FROM {tbl} WHERE fixture_id=?", (fid,))
                except Exception:
                    pass
    print("CLEARED", len(fids))

    sent = 0
    for p in preds:
        path = publisher.build_card(p)
        with open(path, "rb") as fh:
            res = publisher._call("sendPhoto",
                                  data={"chat_id": target, "caption": caption(p)},
                                  files={"photo": fh})
        mid = res.get("message_id")
        sent += 1
        print("SENT", json.dumps({"id": p.get("id"), "message_id": mid,
                                  "match": f'{p.get("home_name")} x {p.get("away_name")}'}, ensure_ascii=False))
        store.set_prediction_status(p["id"], "published",
                                    published_at=datetime.utcnow().isoformat(),
                                    channel_message_id=mid, card_path=path)
        store.mark_published_db(p.get("fixture_id") or "", mid, str(target))
        time.sleep(2)
    print("TOTAL_SENT", sent)
    try:
        print("STATE_COMMIT", state_db.commit_state(f"state snapshot (repost {DAY})"))
    except Exception as exc:
        print("STATE_COMMIT_FAILED", exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
