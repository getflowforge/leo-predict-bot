"""تنضيف الجروب: يمسح رسايل البوت، يبعت رسالة ترحيب ويثبتها، وينشر أول كارت بالشكل الجديد."""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import leagues, logos, publisher  # noqa: E402

WELCOME = """👑 <b>LEO PREDICT</b>
تحليل مباريات بالعربي — بالأرقام والإحصائيات، كورة وتنس.

🎟️ كود <b>LEO70</b> — بونص 300%
🔗 الجروب: @Leo70Predict — https://t.me/Leo70Predict

كل كارت بينزل قبل بداية الماتش بساعتين."""


def delete_all(limit: int = 80) -> tuple:
    ok, fail = 0, 0
    for mid in range(1, limit + 1):
        try:
            publisher._call("deleteMessage", {"chat_id": config.CHANNEL_ID, "message_id": mid})
            ok += 1
            print("DELETED", mid)
        except Exception as exc:
            fail += 1
            msg = str(exc)
            if "not found" not in msg and "message can't be deleted" not in msg:
                print("SKIP", mid, msg[:120])
        time.sleep(0.5)
    return ok, fail


def main() -> int:
    store.init_db()
    store.set_setting("publish_enabled", "1")

    ok, fail = delete_all()
    print(f"DELETE_RESULT ok={ok} not_found_or_blocked={fail}")

    res = publisher._call("sendMessage", {"chat_id": config.CHANNEL_ID, "text": WELCOME,
                                          "parse_mode": "HTML",
                                          "disable_web_page_preview": True})
    welcome_id = res.get("message_id") if isinstance(res, dict) else None
    print("WELCOME message_id:", welcome_id)
    if welcome_id:
        try:
            publisher._call("pinChatMessage", {"chat_id": config.CHANNEL_ID, "message_id": welcome_id,
                                               "disable_notification": True})
            print("PINNED", welcome_id)
        except Exception as exc:
            print("PIN FAIL", exc)

    # أول كارت: أهم ماتش مهم النهاردة لسه ما بدأش
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    now = datetime.now(timezone.utc)
    cands = []
    for p in store.predictions_by_status(None, limit=2000):
        if not str(p.get("kickoff") or "").startswith(day):
            continue
        try:
            k = datetime.fromisoformat(str(p.get("kickoff")).replace("Z", "+00:00"))
        except Exception:
            continue
        if k <= now:
            continue
        if not leagues.is_important(p.get("league_name"), p.get("home_name"), p.get("away_name")):
            continue
        if not publisher.has_badges(p):
            continue
        cands.append(p)
    if not cands:
        print("NO_CANDIDATE — مفيش ماتش مهم بشعارات كاملة النهاردة")
        return 0
    cands.sort(key=lambda p: str(p.get("kickoff")))
    pred = cands[0]
    store.set_prediction_status(pred["id"], "approved")
    out = publisher.publish(pred["id"])
    print("PUBLISH", pred.get("home_name"), "×", pred.get("away_name"), "->", {k: v for k, v in out.items() if k != "card"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
