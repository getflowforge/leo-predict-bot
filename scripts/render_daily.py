"""يرندر كارتّين جامعين (دوريات كبيرة / دوريات تانية) + كروت أهم الماتشات.

    python scripts/render_daily.py --out /tmp/daily
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from cards.render import render_daily_card, render_football_card  # noqa: E402
from services import logos, promo, publisher  # noqa: E402

MAJOR_LEAGUES = {
    "serie a", "الدوري الإيطالي", "la liga", "laliga", "primera division", "الدوري الإسباني",
    "premier league (england)", "الدوري الإنجليزي", "premier league england",
    "bundesliga", "الدوري الألماني", "ligue 1", "الدوري الفرنسي",
    "egyptian premier league", "الدوري المصري", "الدوري المصري الممتاز",
    "uefa champions league", "champions league", "دوري أبطال أوروبا",
    "uefa europa league", "europa league", "الدوري الأوروبي",
    "egypt cup", "كأس مصر", "fa cup", "copa del rey", "coppa italia", "dfb pokal",
    "coupe de france", "uefa conference league",
    "atp", "wta", "grand slam", "australian open", "roland garros", "wimbledon", "us open",
}
# أسماء دوريات كبيرة لازم تتطابق بالكامل (أسماء زي "Premier League" بتتكرر لدول تانية)
MAJOR_EXACT = {"serie a", "bundesliga", "la liga", "ligue 1", "الدوري الإيطالي",
               "egyptian premier league", "الدوري المصري"}

AR_MONTHS = {1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو",
             7: "يوليو", 8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر"}


def _is_major(league: str) -> bool:
    name = (league or "").strip().lower()
    if name in MAJOR_LEAGUES:
        return True
    return any(k in name for k in ("champions league", "europa league", "grand slam", "atp", "wta"))


def _date_text(dt: datetime) -> str:
    return f"{dt.day} {AR_MONTHS[dt.month]} {dt.year}"


def _time_text(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(config.TZ)
    except Exception:
        return ""
    h = dt.strftime("%I").lstrip("0") or "12"
    return f"\u200e{h}:{dt.strftime('%M')} {dt.strftime('%p')}\u200e"


def build_rows(preds):
    order = {}
    for p in sorted(preds, key=lambda x: str(x.get("kickoff"))):
        order.setdefault((p.get("league_name") or "").strip(), str(p.get("kickoff")))
    preds = sorted(preds, key=lambda p: (order.get((p.get("league_name") or "").strip(), ""),
                                         (p.get("league_name") or "").strip(), str(p.get("kickoff"))))
    rows, no_badge = [], 0
    for p in preds:
        hb = logos.football_logo(p.get("home_id"))
        ab = logos.football_logo(p.get("away_id"))
        if not (hb and ab):
            no_badge += 1
        probs = {"home": p.get("p_home") or 0, "draw": p.get("p_draw") or 0, "away": p.get("p_away") or 0}
        fav_name, fav_prob = max(
            [(p.get("home_name"), probs["home"]), ("تعادل", probs["draw"]), (p.get("away_name"), probs["away"])],
            key=lambda x: x[1],
        )
        lg = (p.get("league_name") or "").strip()
        if not rows or rows[-1].get("league") != lg:
            rows.append({"type": "header", "text": lg, "league": lg})
        rows.append({
            "league": lg, "home_name": p.get("home_name"), "away_name": p.get("away_name"),
            "home_badge": hb, "away_badge": ab, "time_text": _time_text(p.get("kickoff")),
            "favorite_name": fav_name, "favorite_prob": fav_prob,
        })
    return rows, no_badge, len(preds)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/daily")
    ap.add_argument("--day", default=datetime.now(config.TZ).strftime("%Y-%m-%d"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    with open(os.path.join(config.BASE_DIR, "data", "today.json"), encoding="utf-8") as fh:
        data = json.load(fh)

    seen, preds = set(), []
    for p in data.get("predictions", []):
        if not str(p.get("kickoff") or "").startswith(args.day):
            continue
        if str(p.get("fixture_id") or "").startswith("analysis:"):
            continue
        key = f"{p.get('home_name')}|{p.get('away_name')}"
        if key in seen:
            continue
        seen.add(key)
        preds.append(p)

    major = [p for p in preds if _is_major(p.get("league_name"))]
    other = sorted(
        [p for p in preds if not _is_major(p.get("league_name"))],
        key=lambda p: p.get("pick_confidence") or 0, reverse=True,
    )[:6]
    day_dt = datetime.strptime(args.day, "%Y-%m-%d")

    for tag, subset, title in (("major", major, "الدوريات الكبيرة والبطولات"), ("other", other, "أهم ماتشات الدوريات التانية")):
        rows, no_badge, total = build_rows(subset)
        if not rows:
            print(f"{tag}: مفيش ماتشات")
            continue
        png = render_daily_card(
            date_text=_date_text(day_dt), rows=rows, promo_text=promo.card_line(),
            skipped_count=no_badge, match_count=total, subtitle=title,
        )
        path = os.path.join(args.out, f"daily_{tag}.png")
        with open(path, "wb") as fh:
            fh.write(png)
        print(f"{tag.upper()} {path} matches={total} no_badge={no_badge}")

    top = sorted(major, key=lambda p: p.get("pick_confidence") or 0, reverse=True)[:3]
    for i, p in enumerate(top, 1):
        hb = logos.football_logo(p.get("home_id"))
        ab = logos.football_logo(p.get("away_id"))
        card = render_football_card(
            league_name=p.get("league_name") or "", home_name=p.get("home_name") or "",
            away_name=p.get("away_name") or "", kickoff_text=publisher._kickoff_text(p.get("kickoff")),
            probs={"home": p.get("p_home") or 0, "draw": p.get("p_draw") or 0, "away": p.get("p_away") or 0},
            lambda_home=p.get("lambda_home") or 0, lambda_away=p.get("lambda_away") or 0,
            home_badge=hb, away_badge=ab, data_note=p.get("data_note") or "", promo_text=promo.card_line(),
        )
        path = os.path.join(args.out, f"top{i}.png")
        with open(path, "wb") as fh:
            fh.write(card)
        print("TOP", i, p.get("home_name"), "×", p.get("away_name"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
