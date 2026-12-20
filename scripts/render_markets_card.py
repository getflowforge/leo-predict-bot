"""كارت الأسواق لماتش واحد — نفس قالب مينا، بس الصفوف التلاتة بأسواق تانية.

    python scripts/render_markets_card.py --match Arsenal --day 2026-12-20 --out /tmp/x.png
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import markets, publisher, state_db, team_names  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", default="", help="جزء من اسم الفريق (فاضي = أول ماتش في اليوم)")
    ap.add_argument("--day", default=datetime.now(config.TZ).strftime("%Y-%m-%d"))
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    store.init_db()
    try:
        state_db.import_state()
    except Exception as exc:
        print("state import failed:", exc)

    preds = [p for p in store.predictions_by_status(None, limit=3000)
             if str(p.get("kickoff") or "").startswith(args.day)
             and str(p.get("sport") or "") == "football"
             and publisher._has_enough_data(p)]
    preds.sort(key=lambda p: p.get("kickoff") or "")
    pick = None
    for p in preds:
        name = f'{p.get("home_name")} {p.get("away_name")}'.lower()
        if not args.match or args.match.lower() in name:
            pick = p
            break
    if not pick:
        print("NO_MATCH")
        return 1

    out = args.out or os.path.join("/tmp", f"markets_{pick['id']}.png")
    path = publisher.build_markets_card(pick, out)
    mk = markets.markets(pick.get("lambda_home") or 0, pick.get("lambda_away") or 0, 0.0,
                         (store.get_fixture(pick.get("fixture_id")) or {}).get("league_id"))
    rows = markets.pick_markets(mk, team_names.arabic(pick.get("home_name") or ""),
                                team_names.arabic(pick.get("away_name") or ""))
    print("CARD", path)
    print("MATCH", pick.get("home_name"), "x", pick.get("away_name"), pick.get("kickoff"))
    print("ROWS", rows)
    print("MARKETS", mk)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
