"""يرسم أهم كروت اليوم (بالأسماء المطلوبة) ويحفظهم في out/cards مع الكابشن."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import publisher, repo_state, state_db  # noqa: E402

WANTED = [w.strip().lower() for w in (os.environ.get("WANTED_TEAMS") or
          "barcelona,liverpool,roma,leipzig,milan,manchester city,osasuna,valencia,sevilla").split(",")]


def slug(text: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in (text or "").lower()).strip("-")[:50]


def main() -> int:
    store.init_db()
    print("state import rows:", state_db.import_state())
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    preds = [p for p in store.predictions_by_status("published", limit=3000)
             if str(p.get("kickoff") or "").startswith(day)]
    print("published today:", len(preds))
    picked, used = [], set()
    for want in WANTED:
        for p in preds:
            names = f"{p.get('home_name')} {p.get('away_name')}".lower()
            if want in names and p["id"] not in used:
                picked.append(p)
                used.add(p["id"])
                break
    print("picked:", len(picked))
    out = []
    for p in picked:
        try:
            path = publisher.build_card(p)
        except Exception as exc:
            print("render failed", p["id"], exc)
            continue
        name = f"social-{slug(p.get('home_name'))}-{slug(p.get('away_name'))}.png"
        with open(path, "rb") as fh:
            data = fh.read()
        ok = repo_state.put_binary(f"out/cards/{name}", data, f"social card {name}")
        pct = publisher.pct_triple(p)
        out.append({"id": p["id"], "match": f"{p.get('home_name')} x {p.get('away_name')}",
                    "league": publisher.league_arabic(p.get("league_name")),
                    "kickoff": p.get("kickoff"), "file": f"out/cards/{name}", "bytes": len(data),
                    "committed": ok, "pct": pct, "caption": publisher.caption_for(p)})
        print("CARD " + json.dumps(out[-1], ensure_ascii=False))
    print("TOP9_RESULT " + json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
