"""نشر كروت فردية ليوم معيّن — رسالة لكل ماتش، بالترتيب المتفق عليه."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import publisher, state_db, team_names  # noqa: E402

DAY = os.environ.get("DAY", datetime.now(config.TZ).strftime("%Y-%m-%d"))
MANIFEST = os.environ.get("MANIFEST", f"assets/cards/{DAY}/manifest.json")


def caption(pred: dict) -> str:
    home = team_names.arabic(pred.get("home_name") or "")
    away = team_names.arabic(pred.get("away_name") or "")
    ph, pd_, pa = publisher.pct_triple(pred)
    clock = publisher._clock(pred.get("kickoff"))
    lg = publisher.league_arabic(pred.get("league_name"))
    head = f"👑 LEO PREDICT — {lg}\n{home} × {away}" + (f" · {clock}" if clock else "")
    return (f"{head}\n\nفوز {home}: {ph}% · تعادل: {pd_}% · فوز {away}: {pa}%\n\n"
            "احتمالات النموذج الإحصائي — مش ترشيحات ولا نصيحة مراهنات.")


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
    with open(MANIFEST, encoding="utf-8") as fh:
        items = json.load(fh)["cards"]
    preds = store.predictions_by_status(None, limit=3000)
    by_key = {}
    for p in preds:
        if str(p.get("kickoff") or "").startswith(DAY):
            by_key[(p.get("home_name"), p.get("away_name"))] = p
    sent = []
    for item in items:
        pred = by_key.get((item["home"], item["away"]))
        if not pred:
            print("SKIP_NO_PRED", item)
            continue
        if not os.path.exists(item["image"]):
            print("SKIP_NO_IMAGE", item["image"])
            continue
        text = caption(pred)
        with open(item["image"], "rb") as fh:
            res = publisher._call("sendPhoto",
                                  data={"chat_id": target, "caption": text},
                                  files={"photo": fh})
        print("SENT", json.dumps({"image": item["image"], "message_id": res.get("message_id"),
                                  "match": f'{item["home"]} x {item["away"]}'}, ensure_ascii=False))
        sent.append({"message_id": res.get("message_id"), "fixture_id": pred.get("fixture_id")})
        store.set_prediction_status(pred["id"], "published",
                                    published_at=datetime.utcnow().isoformat(),
                                    channel_message_id=res.get("message_id"),
                                    card_path=item["image"])
        store.mark_published_db(pred.get("fixture_id") or "", res.get("message_id"), str(target))
    print("TOTAL_SENT", len(sent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
