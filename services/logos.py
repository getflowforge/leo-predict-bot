"""شعارات الفرق الحقيقية — من CDN مزوّد البيانات نفسه (API-Sports).

- الشعار بيتنزّل مرة واحدة وبيتخزن في data/badges/ (كاش على الديسك).
- لو التحميل فشل أو الملف تالف، بيرجع None والبوت بيستخدم البديل المحايد.
- مطابقة الفريق بالمعرّف الرسمي من المزوّد، مش بالاسم — عشان مفيش شعار غلط.
"""
from __future__ import annotations

import os
from typing import Optional

import requests

import config

BADGE_DIR = os.path.join(config.BASE_DIR, "data", "badges")
os.makedirs(BADGE_DIR, exist_ok=True)

FOOTBALL_CDN = "https://media.api-sports.io/football/teams/{team_id}.png"
MIN_BYTES = 800


def _path(sport: str, team_id: str) -> str:
    return os.path.join(BADGE_DIR, f"{sport}_{team_id}.png")


def football_logo(team_id: Optional[str]) -> Optional[bytes]:
    if not team_id:
        return None
    path = _path("football", str(team_id))
    if os.path.exists(path) and os.path.getsize(path) > MIN_BYTES:
        with open(path, "rb") as fh:
            return fh.read()
    try:
        resp = requests.get(FOOTBALL_CDN.format(team_id=team_id), timeout=25)
        if resp.status_code != 200 or len(resp.content) < MIN_BYTES:
            return None
        if not resp.content.startswith(b"\x89PNG"):
            return None
        with open(path, "wb") as fh:
            fh.write(resp.content)
        return resp.content
    except Exception:
        return None
