"""يمسح كروت منشورة غلط (مجموع النسب مش ١٠٠) وينشر نسخة جديدة بالتقريب الصح."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import publisher, repo_state, state_db  # noqa: E402

IDS = [int(x) for x in (os.environ.get("FIX_IDS") or "").replace(" ", "").split(",") if x]


def call(method: str, **params):
    import requests

    return requests.post(f"https://api.telegram.org/bot{config.BOT_TOKEN}/{method}",
                         json=params, timeout=30).json()


def main() -> int:
    store.init_db()
    print("state import rows:", state_db.import_state())
    store.set_setting("publish_enabled", "1")
    store.set_setting("auto_publish_enabled", "1")
    out = []
    for pid in IDS:
        pred = store.get_prediction(pid)
        if not pred:
            print("missing", pid)
            continue
        old_mid = pred.get("channel_message_id")
        deleted = None
        if old_mid:
            res = call("deleteMessage", chat_id=config.CHANNEL_ID, message_id=old_mid)
            deleted = {"ok": res.get("ok"), "error": res.get("description")}
        with store.connect() as con:
            con.execute("DELETE FROM published WHERE fixture_id=?", (pred["fixture_id"],))
            con.execute("UPDATE predictions SET status='draft', channel_message_id=NULL, published_at=NULL WHERE id=?",
                        (pid,))
        data = repo_state.read_published() or {}
        fixtures = set(data.get("fixtures") or [])
        fixtures.discard(pred["fixture_id"])
        data["fixtures"] = sorted(fixtures)
        wrote = repo_state.write_json("data/published.json", data, "published log (fix)")
        after = set((repo_state.read_json("data/published.json") or {}).get("fixtures") or [])
        print("PUBLISHED_JSON", json.dumps({"wrote": wrote, "still_listed": pred["fixture_id"] in after}))

        res = publisher.publish(pid, auto=True)
        pct = publisher.pct_triple(pred)
        out.append({
            "id": pid,
            "match": f"{pred.get('home_name')} x {pred.get('away_name')}",
            "old_message_id": old_mid,
            "deleted": deleted,
            "new_message_id": res.get("message_id"),
            "published": bool(res.get("ok")),
            "error": res.get("error"),
            "pct": pct,
            "pct_sum": sum(pct),
        })
        print("FIXED " + json.dumps(out[-1], ensure_ascii=False))
    print("FIX_RESULT " + json.dumps(out, ensure_ascii=False))
    ok = False
    for _ in range(3):
        ok = state_db.commit_state("state snapshot (fix five cards)")
        if ok:
            break
    print("STATE_COMMIT", ok)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
