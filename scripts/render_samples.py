"""يرسم كارتين (كورة + تنس) من نفس مسار السيرفر — للتحقق البصري.

    python scripts/render_samples.py [--out DIR]

بيشتغل من غير أي كاش محلي: بيقرأ الشعارات من assets/badges/ وصور اللاعبين من
assets/players/ (الاتنين متحفظين في الريبو)، وبيرسم بالكود اللي بينشر فعلًا.

كورة: توقع حقيقي موجود في data/today.json (أول مباراة ليها معرّفات فريقين).
تنس: مباراة حقيقية من data/tennis_history.json بين لاعبين عندهم صور — النسب
محسوبة من نفس جدول إيلو المستخدم في النشر (مش أرقام مزوّقة).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from cards.render import render_football_card, render_tennis_card  # noqa: E402
from engines.tennis import build_ratings  # noqa: E402
from services import logos  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = os.path.join(ROOT, "data", "today.json")
HISTORY = os.path.join(ROOT, "data", "tennis_history.json")


def kickoff_text(iso: str) -> str:
    """نفس الفانكشن اللي النشر بيستخدمها: عربي + توقيت القاهرة."""
    from services.publisher import _kickoff_text

    return _kickoff_text(iso)


def football_card() -> str:
    with open(TODAY, encoding="utf-8") as fh:
        data = json.load(fh)
    pred = None
    for item in data.get("predictions", []):
        if item.get("sport") == "football" and item.get("home_id") and item.get("away_id"):
            pred = item
            break
    if not pred:
        raise SystemExit("مفيش توقع كورة فيه معرّفات فريقين في data/today.json")

    home_badge = logos.football_logo(pred["home_id"])
    away_badge = logos.football_logo(pred["away_id"])
    png = render_football_card(
        league_name=pred.get("league_name") or "",
        home_name=pred.get("home_name") or "",
        away_name=pred.get("away_name") or "",
        kickoff_text=kickoff_text(pred.get("kickoff")),
        probs={"home": pred.get("p_home") or 0, "draw": pred.get("p_draw") or 0, "away": pred.get("p_away") or 0},
        lambda_home=pred.get("lambda_home") or 0,
        lambda_away=pred.get("lambda_away") or 0,
        home_badge=home_badge,
        away_badge=away_badge,
        promo_text="استخدم كود LEO70 واستفيد ببونص 300%",
    )
    print(
        "كورة:",
        pred["home_name"], "×", pred["away_name"],
        "| شعار الأرض:", bool(home_badge), "| شعار الضيف:", bool(away_badge),
        "| معرّفات:", pred["home_id"], pred["away_id"],
    )
    return png


def tennis_card() -> str:
    with open(HISTORY, encoding="utf-8") as fh:
        history = json.load(fh)
    table = build_ratings(history)
    manifest = logos.player_manifest()

    by_name = {}
    for match in history:
        by_name[(match.get("winner_name") or "").strip()] = match.get("winner_id")
        by_name[(match.get("loser_name") or "").strip()] = match.get("loser_id")

    pick = None
    for slug, info in manifest.items():
        name = info.get("name")
        if not name:
            continue
        pid = by_name.get(name)
        if pid and pid in table.players and table.players[pid].matches >= 5:
            pick = (name, pid)
            break
    if not pick:
        raise SystemExit("مفيش لاعب عنده صورة + تاريخ كافٍ")

    name_a, id_a = pick
    best = None
    for other, oid in by_name.items():
        if not oid or oid == id_a or oid not in table.players:
            continue
        if table.players[oid].matches < 5:
            continue
        if other not in [i.get("name") for i in manifest.values()]:
            continue
        best = (other, oid)
        break
    if not best:
        raise SystemExit("مفيش لاعب تاني عنده صورة")
    name_b, id_b = best

    pa = table.expected(id_a, id_b, None)
    png = render_tennis_card(
        tournament="WTA 125",
        surface="Clay",
        player_a=name_a,
        player_b=name_b,
        match_time_text=kickoff_text("2026-12-18T19:45:00+00:00"),
        small_sample="عينة صغيرة — بيانات حقيقية",
        probs={"a": pa, "b": 1 - pa},
        elo_a=table.get(id_a).blended(None),
        elo_b=table.get(id_b).blended(None),
        a_badge=logos.player_photo(name_a),
        b_badge=logos.player_photo(name_b),
        promo_text="استخدم كود LEO70 واستفيد ببونص 300%",
    )
    print(
        "تنس:",
        name_a, "×", name_b,
        "| صورة أ:", bool(logos.player_photo(name_a)), "| صورة ب:", bool(logos.player_photo(name_b)),
        "| p:", round(pa, 3),
    )
    return png


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/leo_samples")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    print("شعارات الريبو:", logos.repo_badge_count())

    fb = football_card()
    with open(os.path.join(args.out, "sample_football.png"), "wb") as fh:
        fh.write(fb)

    tn = tennis_card()
    with open(os.path.join(args.out, "sample_tennis.png"), "wb") as fh:
        fh.write(tn)

    print("المخرجات في:", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
