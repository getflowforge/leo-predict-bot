"""يضمن شعار الفريقين قبل النشر: يجيب معرّفات الفرق الناقصة، ويتخطى أي كارت بلا شعارين.

    python scripts/fix_badges_and_republish.py --audit      # بس فحص
    python scripts/fix_badges_and_republish.py --republish  # يمسح الكروت القديمة وينشر المصححة
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import api_football, store  # noqa: E402
from services import logos, predictor, publisher  # noqa: E402

OLD_MESSAGE_IDS = list(range(4, 27))  # الكروت اللي نزلت في دورة 12:05


def _today() -> str:
    return datetime.now(config.TZ).strftime("%Y-%m-%d")


def fill_team_ids(day: str) -> int:
    """يجيب معرّفات الفرق من API-Football لماتشات اليوم ويكمّل الناقص."""
    try:
        items = api_football.fixtures_for_date(day)
    except Exception as exc:
        print("FIXTURES_FETCH_FAIL", exc)
        return 0
    print("fixtures from api:", len(items))
    by_id = {}
    for it in items:
        fx = it.get("fixture") or {}
        if fx.get("id"):
            by_id[f"football:{fx['id']}"] = it
    fixed = 0
    for pred in store.predictions_by_status(None, limit=2000):
        if not str(pred.get("kickoff") or "").startswith(day):
            continue
        if pred.get("home_id") and pred.get("away_id"):
            continue
        it = by_id.get(pred.get("fixture_id") or "")
        if not it:
            continue
        home = (it.get("teams") or {}).get("home") or {}
        away = (it.get("teams") or {}).get("away") or {}
        if not home.get("id") or not away.get("id"):
            continue
        with store.connect() as con:
            con.execute("UPDATE predictions SET home_id=?, away_id=? WHERE id=?",
                        (str(home["id"]), str(away["id"]), pred["id"]))
        store.upsert_fixture({
            "id": pred["fixture_id"], "sport": "football",
            "league_id": pred.get("league_id"), "league_name": pred.get("league_name"),
            "season": None, "kickoff": pred.get("kickoff"),
            "home_id": str(home["id"]), "home_name": pred.get("home_name"),
            "away_id": str(away["id"]), "away_name": pred.get("away_name"),
            "status": "scheduled", "source": "api-football", "raw": it,
        })
        fixed += 1
    return fixed


def audit(day: str):
    rows = []
    for pred in store.predictions_by_status(None, limit=2000):
        if not str(pred.get("kickoff") or "").startswith(day):
            continue
        hb = logos.football_logo(pred.get("home_id"))
        ab = logos.football_logo(pred.get("away_id"))
        rows.append((pred, bool(hb), bool(ab)))
    return rows


def main() -> int:
    store.init_db()
    day = _today()
    n = predictor._load_today_from_repo(day)
    print("cache rows:", n)
    print("team ids fixed:", fill_team_ids(day))
    rows = audit(day)
    missing = [r for r in rows if not (r[1] and r[2])]
    print(f"AUDIT total={len(rows)} with_both_badges={len(rows)-len(missing)} missing={len(missing)}")
    for pred, hb, ab in missing:
        print("  MISSING", pred.get("home_name"), "×", pred.get("away_name"), "| ids:", pred.get("home_id"), pred.get("away_id"))

    if "--republish" not in sys.argv:
        return 0

    # امسح الكروت القديمة (اللي نزلت بدون شعار) قبل إعادة النشر
    for mid in OLD_MESSAGE_IDS:
        try:
            res = publisher._call("deleteMessage", {"chat_id": config.CHANNEL_ID, "message_id": mid})
            print("DEL", mid, res.get("ok"), res.get("description", ""))
        except Exception as exc:
            print("DEL FAIL", mid, exc)
        time.sleep(0.6)

    # صفّر حالة النشر عشان إعادة النشر
    with store.connect() as con:
        con.execute("DELETE FROM published")
    for pred, hb, ab in rows:
        store.set_prediction_status(pred["id"], "approved")

    sent = skipped = failed = 0
    rows.sort(key=lambda r: str(r[0].get("kickoff") or ""))
    for pred, hb, ab in rows:
        label = f"{pred.get('home_name')} × {pred.get('away_name')}"
        if not (hb and ab):
            store.set_prediction_status(pred["id"], "skipped")
            skipped += 1
            print("SKIP شعار ناقص:", label)
            continue
        try:
            res = publisher.publish(pred["id"])
        except Exception as exc:
            failed += 1
            print("FAIL", label, exc)
            continue
        if res.get("ok"):
            sent += 1
            print("SENT", label, "| message_id:", res.get("message_id"))
        else:
            failed += 1
            print("FAIL", label, res)
        time.sleep(4)
    print(f"REPUBLISH_RESULT sent={sent} skipped={skipped} failed={failed} total={len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
