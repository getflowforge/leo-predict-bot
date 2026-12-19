"""شعارات الفرق الحقيقية — من CDN مزوّد البيانات نفسه (API-Sports).

ترتيب البحث (مهم عشان GitHub Actions):
1. assets/badges/  — ملفات متحفوظة في الريبو نفسه (متاحة في أي بيئة نضيفة، بدون إنترنت).
2. data/badges/    — كاش محلي على الديسك (بيتولد وقت التحميل).
3. التحميل من CDN  — آخر حل، وبيتحفظ في data/badges/.

لو كله فشل بيرجع None والبوت بيستخدم البديل المحايد.
مطابقة الفريق بالمعرّف الرسمي من المزوّد، مش بالاسم — عشان مفيش شعار غلط.
"""
from __future__ import annotations

import os
from typing import Optional

import requests

import config

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_BADGE_DIR = os.path.join(REPO_ROOT, "assets", "badges")
# شعارات بدقة عالية (٩٦٠px) — بتتستخدم الأول عشان الكارت يطلع حاد مش مبلول
REPO_CREST_DIR = os.path.join(REPO_ROOT, "assets", "crests")
CACHE_BADGE_DIR = os.path.join(config.BASE_DIR, "data", "badges")
os.makedirs(CACHE_BADGE_DIR, exist_ok=True)

FOOTBALL_CDN = "https://media.api-sports.io/football/teams/{team_id}.png"
MIN_BYTES = 800


def _names(sport: str, team_id: str) -> list:
    return [f"{sport}_{team_id}.png", f"{team_id}.png"]


def _read_bytes(path: str) -> Optional[bytes]:
    try:
        if os.path.exists(path) and os.path.getsize(path) > MIN_BYTES:
            with open(path, "rb") as fh:
                return fh.read()
    except Exception:
        return None
    return None


def football_logo(team_id: Optional[str]) -> Optional[bytes]:
    if team_id in (None, ""):
        return None
    team_id = str(team_id).strip()
    if not team_id.isdigit():
        return None

    # 0) شعار عالي الدقة محفوظ في الريبو
    hd = _read_bytes(os.path.join(REPO_CREST_DIR, f"{team_id}.png"))
    if hd:
        return hd

    # 1) ملفات الريبو (متحفوظة ومضمونة في Actions)
    for name in _names("football", team_id):
        data = _read_bytes(os.path.join(REPO_BADGE_DIR, name))
        if data:
            return data

    # 2) الكاش المحلي
    for name in _names("football", team_id):
        data = _read_bytes(os.path.join(CACHE_BADGE_DIR, name))
        if data:
            return data

    # 3) التحميل (آخر حل) + تخزين في الكاش
    try:
        resp = requests.get(FOOTBALL_CDN.format(team_id=team_id), timeout=25)
        if resp.status_code != 200 or len(resp.content) < MIN_BYTES:
            return None
        if not resp.content.startswith(b"\x89PNG"):
            return None
        try:
            with open(os.path.join(CACHE_BADGE_DIR, f"football_{team_id}.png"), "wb") as fh:
                fh.write(resp.content)
        except Exception:
            pass
        return resp.content
    except Exception:
        return None


def logo_from_url(url: Optional[str]) -> Optional[bytes]:
    """شعار من رابط مباشر (المصدر الإضافي) مع كاش على الديسك."""
    if not url:
        return None
    import hashlib

    name = "url_" + hashlib.sha1(url.encode()).hexdigest()[:16] + ".png"
    cached = _read_bytes(os.path.join(CACHE_BADGE_DIR, name))
    if cached:
        return cached
    try:
        resp = requests.get(url, timeout=25)
        if resp.status_code != 200 or len(resp.content) < MIN_BYTES:
            return None
        try:
            with open(os.path.join(CACHE_BADGE_DIR, name), "wb") as fh:
                fh.write(resp.content)
        except Exception:
            pass
        return resp.content
    except Exception:
        return None


def repo_badge_count() -> int:
    try:
        return len([f for f in os.listdir(REPO_BADGE_DIR) if f.lower().endswith(".png")])
    except Exception:
        return 0


# --- صور لاعبي التنس -------------------------------------------------------
# نفس المبدأ: ملفات محفوظة في الريبو (assets/players/) + manifest فيه مصدر كل صورة.
# مفيش تخمين: اللاعب لازم يكون له ملف متحفظ بمصدر موثّق (Wikipedia/Wikidata/Commons).

PLAYER_DIR = os.path.join(REPO_ROOT, "assets", "players")
PLAYER_MANIFEST = os.path.join(PLAYER_DIR, "manifest.json")


def player_slug(name: str) -> str:
    out = []
    for ch in (name or "").strip().lower():
        if ch.isalnum():
            out.append(ch)
        elif ch in " -_.":
            out.append("_")
    return "".join(out).strip("_")


def player_photo(name: str) -> Optional[bytes]:
    slug = player_slug(name)
    if not slug:
        return None
    for cand in (slug, slug.replace("_", "")):
        data = _read_bytes(os.path.join(PLAYER_DIR, f"{cand}.png"))
        if data:
            return data
    return None


def player_manifest() -> dict:
    try:
        import json

        with open(PLAYER_MANIFEST, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}
