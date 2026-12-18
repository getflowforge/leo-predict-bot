"""ينزّل صور لاعبي التنس من Wikipedia — باسم اللاعب نفسه، ومفيش تخمين.

    python scripts/fetch_players.py [--min-matches 3] [--limit 200]

القاعدة:
- البحث بصفحة ويكيبيديا الإنجليزية بنفس الاسم بالظبط (redirects مسموحة).
- لازم الصفحة تكون موجودة **وفيها صورة**، والاسم في عنوان الصفحة يطابق الاسم.
- كل صورة بتتسجل في assets/players/manifest.json مع رابط المصدر — عشان يبقى فيه دليل.
- أي لاعب مالوش صفحة أو مالوش صورة، مفيش له ملف (والكارت بيرجع للحرف).
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from services.logos import PLAYER_DIR, PLAYER_MANIFEST, player_slug  # noqa: E402

HISTORY = os.path.join(config.BASE_DIR, "data", "tennis_history.json")
API = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "LeoPredictBot/1.0 (asset fetch; contact: bot owner)"}


def load_manifest() -> dict:
    try:
        with open(PLAYER_MANIFEST, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def players_by_matches() -> collections.Counter:
    try:
        with open(HISTORY, encoding="utf-8") as fh:
            history = json.load(fh)
    except Exception:
        return collections.Counter()
    counter: collections.Counter = collections.Counter()
    for match in history:
        for key in ("winner_name", "loser_name"):
            name = (match.get(key) or "").strip()
            if name:
                counter[name] += 1
    return counter


def fetch_photo(name: str):
    """يرجّع (bytes, source_url, page_title) أو None."""
    params = {
        "action": "query",
        "format": "json",
        "redirects": "1",
        "prop": "pageimages",
        "piprop": "thumbnail|original",
        "pithumbsize": "500",
        "titles": name,
    }
    try:
        resp = requests.get(API, params=params, headers=UA, timeout=25)
        data = resp.json()
    except Exception:
        return None
    pages = (data.get("query") or {}).get("pages") or {}
    for page in pages.values():
        title = page.get("title") or ""
        if page.get("missing"):
            return None
        # لازم الاسم يكون في عنوان الصفحة (مش صفحة شخص تاني)
        if player_slug(name) not in player_slug(title):
            return None
        thumb = (page.get("thumbnail") or {}).get("source")
        if not thumb:
            return None
        try:
            img = requests.get(thumb, headers=UA, timeout=30)
            if img.status_code != 200 or len(img.content) < 3000:
                return None
        except Exception:
            return None
        src = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
        return img.content, src, title
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-matches", type=int, default=3)
    ap.add_argument("--limit", type=int, default=200)
    args = ap.parse_args()

    os.makedirs(PLAYER_DIR, exist_ok=True)
    manifest = load_manifest()
    counter = players_by_matches()
    print("لاعبين في السجل:", len(counter))

    targets = [(n, c) for n, c in counter.most_common() if c >= args.min_matches][: args.limit]
    print("هنحاول لـ:", len(targets))
    saved = skipped = missing = 0
    for name, _count in targets:
        slug = player_slug(name)
        path = os.path.join(PLAYER_DIR, f"{slug}.png")
        if slug in manifest and os.path.exists(path):
            skipped += 1
            continue
        got = fetch_photo(name)
        if not got:
            missing += 1
            continue
        data, src, title = got
        try:
            from PIL import Image  # noqa: F401  (للتأكد إن الصورة سليمة)
            import io

            Image.open(io.BytesIO(data)).verify()
        except Exception:
            missing += 1
            continue
        with open(path, "wb") as fh:
            fh.write(data)
        manifest[slug] = {"name": name, "source": src, "wikipedia_title": title}
        saved += 1
        time.sleep(0.1)

    with open(PLAYER_MANIFEST, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"اتحفظ: {saved} | موجود قبل كده: {skipped} | مفيش صورة/صفحة: {missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
