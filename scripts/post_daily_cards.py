"""نشر كارت فردي لكل ماتشات اليوم على قالب مينا — رسالة لكل ماتش بترتيب الوقت.

قواعد التشغيل الآلي:
- الترتيب: وقت انطلاق الماتش (الأقرب الأول).
- منع التكرار: أي ماتش ليها كارت اتنشر (جدول card_posts) أو ظهرت في الجروب
  خلاص (جدول published) بتتخطى، فإعادة تشغيل الوركفلو أو تشغيله كذا مرة في اليوم
  مش بتنزّل نفس الماتش مرتين.
- ممنوع كارت لماتش بدأ خلاص: التوقع بيبقى بلا معنى بعد صافرة البداية.
- DRY_RUN=1: يعرض الطابور ويرندر الكروت من غير أي إرسال (للتجربة والمراجعة).
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import publisher, state_db, team_names  # noqa: E402

DAY = (os.environ.get("DAY") or "").strip() or datetime.now(config.TZ).strftime("%Y-%m-%d")
DRY_RUN = os.environ.get("DRY_RUN", "0") == "1"
PAUSE = float(os.environ.get("CARD_PAUSE_SECONDS", "2"))

# إسناد مصدر البيانات في الكابشن (قرار main: يتلزق في آخر السطر التاني بعد ·)
SOURCE_LABELS = {
    "football-data": "football-data.org",
    "api-football": "api-football.com",
}


def data_source(pred: dict, day: str) -> str:
    """مصدر بيانات الماتش ده — من معرّف المباراة نفسه (أدق من إعداد يوم)."""
    fid = str(pred.get("fixture_id") or "")
    if fid.startswith("football:fd:"):
        return SOURCE_LABELS["football-data"]
    parts = fid.split(":")
    if len(parts) >= 2 and parts[0] == "football" and parts[1].isdigit():
        return SOURCE_LABELS["api-football"]
    try:
        return SOURCE_LABELS.get(store.get_setting(f"source_{day}", ""), "")
    except Exception:
        return ""


def caption(pred: dict, source: str = "") -> str:
    home = team_names.arabic(pred.get("home_name") or "")
    away = team_names.arabic(pred.get("away_name") or "")
    ph, pd_, pa = publisher.pct_triple(pred)
    clock = publisher._clock(pred.get("kickoff"))
    lg = publisher.league_arabic(pred.get("league_name"))
    tail = f"{ph}% فوز {home} / {pd_}% تعادل / {pa}% فوز {away} — مش ترشيحات"
    if source:
        tail += f" · البيانات: {source}"
    return (f"👑 {home} × {away} — {lg}" + (f" · {clock}" if clock else "") + "\n" + tail)


def _kickoff_dt(pred: dict) -> datetime:
    """وقت الانطلاق كـ datetime UTC — الترتيب والمقارنة بالوقت الحالي."""
    raw = str(pred.get("kickoff") or "")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except Exception:
        return datetime.max.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def main() -> int:
    store.init_db()
    try:
        print("STATE_IMPORT", state_db.import_state())
    except Exception as exc:
        print("state import failed:", exc)

    now = datetime.now(timezone.utc)
    preds = [p for p in store.predictions_by_status(None, limit=3000)
             if str(p.get("kickoff") or "").startswith(DAY)
             and str(p.get("sport") or "") == "football"
             and publisher._has_enough_data(p)]
    # الدوري المصري الأول (جمهور الجروب)، وبعده باقي الدوريات بترتيب الوقت
    preds.sort(key=lambda p: (0 if "مصر" in str(p.get("league_name") or "") else 1,
                              _kickoff_dt(p), p.get("league_name") or ""))
    print(f"DAY {DAY} candidates={len(preds)} dry_run={int(DRY_RUN)}")

    target = config.CHANNEL_ID
    if not target and not DRY_RUN:
        print("NO_CHANNEL")
        return 1

    queue, skipped = [], []
    for p in preds:
        fid = p.get("fixture_id") or ""
        ko = _kickoff_dt(p)
        if store.is_card_posted(fid):
            skipped.append({"fixture_id": fid, "reason": "already_posted",
                            "match": f'{p.get("home_name")} x {p.get("away_name")}'})
            continue
        # الماتش اتنشر في الجروب خلاص (كارت مجمّع أو كارت فردي من تشغيل يدوي) → مفيش تكرار
        if store.is_published(fid):
            skipped.append({"fixture_id": fid, "reason": "already_published",
                            "match": f'{p.get("home_name")} x {p.get("away_name")}'})
            continue
        if ko < now:
            skipped.append({"fixture_id": fid, "reason": "kickoff_passed",
                            "match": f'{p.get("home_name")} x {p.get("away_name")}'})
            continue
        queue.append(p)

    print("SKIPPED " + json.dumps(skipped, ensure_ascii=False))
    print("QUEUE " + json.dumps(
        [{"order": i, "fixture_id": p.get("fixture_id"),
          "match": f'{p.get("home_name")} x {p.get("away_name")}',
          "kickoff_utc": _kickoff_dt(p).isoformat(),
          "kickoff_cairo": publisher._clock(p.get("kickoff")),
          "pct": publisher.pct_triple(p)} for i, p in enumerate(queue, 1)],
        ensure_ascii=False))

    sent = 0
    for i, p in enumerate(queue, 1):
        try:
            path = publisher.build_card(p)
        except Exception as exc:
            print("CARD_FAILED", p.get("id"), exc)
            continue
        if DRY_RUN:
            print("DRY_CARD", json.dumps({"order": i, "path": path,
                                          "match": f'{p.get("home_name")} x {p.get("away_name")}',
                                          "caption": caption(p, data_source(p, DAY))}, ensure_ascii=False))
            continue
        res = {}
        for attempt in (1, 2):
            try:
                with open(path, "rb") as fh:
                    res = publisher._call("sendPhoto",
                                          data={"chat_id": target, "caption": caption(p, data_source(p, DAY))},
                                          files={"photo": fh})
                break
            except Exception as exc:
                res = {"error": str(exc)}
                print(f"RETRY order={i} attempt={attempt} err={exc}")
                time.sleep(5)
        mid = res.get("message_id")
        if not mid:
            print("SEND_FAILED", json.dumps({"id": p.get("id"), "error": res.get("error")},
                                            ensure_ascii=False))
            continue
        sent += 1
        print("SENT", json.dumps({"order": i, "id": p.get("id"), "message_id": mid,
                                  "match": f'{p.get("home_name")} x {p.get("away_name")}',
                                  "kickoff": p.get("kickoff")}, ensure_ascii=False))
        store.set_prediction_status(p["id"], "published",
                                    published_at=datetime.utcnow().isoformat(),
                                    channel_message_id=mid, card_path=path)
        store.mark_published_db(p.get("fixture_id") or "", mid, str(target))
        store.mark_card_posted(p.get("fixture_id") or "", DAY, mid, str(target))
        if PAUSE:
            time.sleep(PAUSE)

    print("TOTAL_SENT", sent)
    if not DRY_RUN:
        try:
            print("STATE_COMMIT", state_db.commit_state(f"state snapshot (daily cards {DAY})"))
        except Exception as exc:
            print("STATE_COMMIT_FAILED", exc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
