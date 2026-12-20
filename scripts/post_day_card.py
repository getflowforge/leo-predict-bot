"""نشر كارت اليوم المجمّع (صورة واحدة لكل الماتشات) + رسالة مجمّعة للمنخفضة.

تشغيل يدوي بقرر الأب/المستخدم. بيعلّم كل توقعات اليوم "published" عشان
أي رن مجدول بعد كده ما يعيدش نشرها.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import publisher, state_db  # noqa: E402

DAY = os.environ.get("DAY", datetime.now(config.TZ).strftime("%Y-%m-%d"))
IMAGE = os.environ.get("IMAGE", f"assets/matchking-{DAY}.png")

CAPTION = (
    "👑 LEO PREDICT — تحليلات {day_ar}\n"
    "{n} مباراة في الدوريات الخمسة الكبرى.\n"
    "الأرقام: فوز صاحب الأرض / تعادل / فوز الضيف.\n\n"
    "احتمالات النموذج الإحصائي — مش ترشيحات ولا نصيحة مراهنات."
)


def day_ar(day: str) -> str:
    y, m, d = day.split("-")
    months = {"01": "يناير", "02": "فبراير", "03": "مارس", "04": "أبريل", "05": "مايو", "06": "يونيو",
              "07": "يوليو", "08": "أغسطس", "09": "سبتمبر", "10": "أكتوبر", "11": "نوفمبر", "12": "ديسمبر"}
    return f"{int(d)} {months.get(m, m)} {y}"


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
    if not os.path.exists(IMAGE):
        print(f"MISSING_IMAGE {IMAGE}")
        return 1

    preds = [p for p in store.predictions_by_status(None, limit=3000)
             if str(p.get("kickoff") or "").startswith(DAY)
             and str(p.get("sport") or "") == "football"
             and publisher._has_enough_data(p)]
    preds.sort(key=lambda p: p.get("kickoff") or "")
    print(f"DAY {DAY} preds={len(preds)}")
    if not preds:
        return 1

    low = [p for p in preds if max(publisher.pct_triple(p)) < publisher.CONF_MID]
    caption = CAPTION.format(day_ar=day_ar(DAY), n=len(preds))
    with open(IMAGE, "rb") as fh:
        photo = publisher._call("sendPhoto",
                                data={"chat_id": target, "caption": caption},
                                files={"photo": fh})
    print("PHOTO", json.dumps({"message_id": photo.get("message_id")}, ensure_ascii=False))

    digest = publisher.send_digest(low)
    print("DIGEST", json.dumps(digest, ensure_ascii=False))

    msg_id = photo.get("message_id")
    for p in preds:
        store.set_prediction_status(p["id"], "published",
                                    published_at=datetime.utcnow().isoformat(),
                                    channel_message_id=msg_id,
                                    card_path=IMAGE)
        store.mark_published_db(p.get("fixture_id") or "", msg_id, str(target))
    print("MARKED", len(preds))
    try:
        print("STATE_COMMIT", state_db.commit_state("state snapshot (post day card)"))
    except Exception as exc:
        print("STATE_COMMIT_FAILED", exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
