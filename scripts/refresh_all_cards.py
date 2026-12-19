"""يمسح كل كروت النهاردة المنشورة وينشرها تاني بالقالب الحالي (سطور عربية)."""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import publisher, repo_state, state_db  # noqa: E402

BATCH = int(os.environ.get("BATCH_SIZE", "6"))
PAUSE = int(os.environ.get("BATCH_PAUSE_SECONDS", "60"))


def call(method: str, **params):
    import requests

    return requests.post(f"https://api.telegram.org/bot{config.BOT_TOKEN}/{method}",
                         json=params, timeout=30).json()


def main() -> int:
    store.init_db()
    print("state import rows:", state_db.import_state())
    store.set_setting("publish_enabled", "1")
    store.set_setting("auto_publish_enabled", "1")
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")

    rows = [p for p in store.predictions_by_status("published", limit=3000)
            if str(p.get("kickoff") or "").startswith(day)]
    print(f"TO_DELETE {len(rows)}")
    deleted, failed_del = 0, 0
    data = repo_state.read_published() or {}
    fixtures = set(data.get("fixtures") or [])
    for pred in rows:
        mid = pred.get("channel_message_id")
        if mid:
            res = call("deleteMessage", chat_id=config.CHANNEL_ID, message_id=mid)
            if res.get("ok"):
                deleted += 1
            else:
                failed_del += 1
                print("DEL_FAIL", pred["id"], res.get("description"))
        with store.connect() as con:
            con.execute("DELETE FROM published WHERE fixture_id=?", (pred["fixture_id"],))
            con.execute("UPDATE predictions SET status='draft', channel_message_id=NULL, published_at=NULL WHERE id=?",
                        (pred["id"],))
        fixtures.discard(pred["fixture_id"])
    data["fixtures"] = sorted(fixtures)
    print("PUBLISHED_JSON", repo_state.write_json("data/published.json", data, "published log (refresh)"))
    print(f"DELETED {deleted} FAILED_DELETE {failed_del}")

    todo = [p for p in store.predictions_by_status("draft", limit=3000)
            if str(p.get("kickoff") or "").startswith(day) and publisher._has_enough_data(p)
            and publisher.has_badges(p)]
    todo.sort(key=lambda p: p.get("kickoff") or "")
    print(f"REPUBLISH_QUEUE {len(todo)}")
    sent, failed = 0, []
    mapping = []
    for i, pred in enumerate(todo, 1):
        res = {}
        for attempt in (1, 2, 3):
            try:
                res = publisher.publish(pred["id"], auto=True)
                break
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
                time.sleep(5)
        if res.get("ok"):
            sent += 1
            pct = publisher.pct_triple(pred)
            mapping.append({"id": pred["id"], "match": f"{pred.get('home_name')} x {pred.get('away_name')}",
                            "message_id": res.get("message_id"), "pct": pct})
            print(f"SENT {i}/{len(todo)} msg={res.get('message_id')} {pred.get('home_name')} x {pred.get('away_name')}")
        else:
            failed.append({"id": pred["id"], "error": res.get("error")})
            print(f"SKIP {i}/{len(todo)} {res.get('error')}")
        if i % BATCH == 0 and i < len(todo):
            time.sleep(PAUSE)
    print("REFRESH_RESULT " + json.dumps({"sent": sent, "failed": failed, "mapping": mapping}, ensure_ascii=False))
    ok = False
    for _ in range(3):
        ok = state_db.commit_state("state snapshot (refresh cards arabic)")
        if ok:
            break
    print("STATE_COMMIT", ok)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
