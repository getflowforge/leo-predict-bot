"""ينزّل شعارات الفرق مرة واحدة ويحفظها في الريبو (assets/badges/).

    python scripts/fetch_badges.py

الملفات دي بتتحفظ مع الكود عشان الكارت يطلع بشعارات في GitHub Actions
من غير ما يعتمد على إنترنت أو كاش مؤقت.
"""
from __future__ import annotations

import glob
import json
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402

FIXTURE_DIR = os.path.join(config.BASE_DIR, "data", "fixtures")
OUT_DIR = os.path.join(config.BASE_DIR, "assets", "badges")
CDN = "https://media.api-sports.io/football/teams/{tid}.png"
MIN_BYTES = 800


def team_ids() -> dict:
    ids: dict = {}
    for path in glob.glob(os.path.join(FIXTURE_DIR, "*.json")):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            continue
        for item in data.get("response", []) or []:
            teams = item.get("teams") or {}
            for side in ("home", "away"):
                team = teams.get(side) or {}
                tid, name = team.get("id"), team.get("name")
                if tid and name:
                    ids[str(tid)] = name
    return ids


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    ids = team_ids()
    print("فرق:", len(ids))
    ok = skipped = failed = 0
    for tid, name in sorted(ids.items(), key=lambda kv: int(kv[0])):
        path = os.path.join(OUT_DIR, f"football_{tid}.png")
        if os.path.exists(path) and os.path.getsize(path) > MIN_BYTES:
            skipped += 1
            continue
        try:
            resp = requests.get(CDN.format(tid=tid), timeout=25)
            if resp.status_code == 200 and len(resp.content) > MIN_BYTES and resp.content.startswith(b"\x89PNG"):
                with open(path, "wb") as fh:
                    fh.write(resp.content)
                ok += 1
            else:
                failed += 1
                print("  فشل:", tid, name, resp.status_code, len(resp.content))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("  خطأ:", tid, name, exc)
        time.sleep(0.05)
    print(f"اتحمّل: {ok} | موجود قبل كده: {skipped} | فشل: {failed}")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
