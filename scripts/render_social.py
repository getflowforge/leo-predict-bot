"""يرسم كارت ماتش النهاردة (أو ماتش محدد) ويحفظه في out/cards/ ويرفعه للريبو — لاستخدامه في ريل فيسبوك/شورتس."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import publisher, state_db  # noqa: E402


def slug(text: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")[:60]


def main() -> int:
    store.init_db()
    try:
        state_db.import_state()
    except Exception as exc:
        print("state import failed:", exc)
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    query = (os.environ.get("FIXTURE_QUERY") or "").strip().lower()
    preds = [p for p in store.predictions_by_status(None, limit=2000)
             if str(p.get("kickoff") or "").startswith(day) and (p.get("status") or "") != "skipped"]
    if query:
        preds = [p for p in preds if query in f"{p.get('home_name')} {p.get('away_name')} {p.get('league_name')}".lower()]
    preds.sort(key=lambda p: p.get("kickoff") or "")
    if not preds:
        print("NO_MATCH")
        return 1
    made = []
    for pred in preds[:3]:
        try:
            path = publisher.build_card(pred)
        except Exception as exc:
            print("render failed", pred.get("fixture_id"), exc)
            continue
        name = f"{pred['id']}-{slug(pred.get('home_name') or '')}-{slug(pred.get('away_name') or '')}.png"
        with open(path, "rb") as fh:
            data = fh.read()
        from services import repo_state

        ok = repo_state.put_binary(f"out/cards/{name}", data, f"card {name}")
        made.append({"id": pred["id"], "match": f"{pred.get('home_name')} × {pred.get('away_name')}",
                     "league": pred.get("league_name"), "kickoff": pred.get("kickoff"),
                     "file": f"out/cards/{name}", "bytes": len(data), "committed": ok,
                     "caption": publisher.caption_for(pred)})
    print("CARDS " + json.dumps(made, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
