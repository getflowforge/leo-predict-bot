"""يكتشف chat id لجروب LEO PREDICT من تحديثات البوت ويحفظه كـsecret — بدون طباعة القيمة."""
from __future__ import annotations

import base64
import os
import sys

import requests
from nacl import encoding, public

REPO = os.environ.get("GITHUB_REPOSITORY", "getflowforge/leo-predict-bot")
GH = os.environ.get("GH_PAT") or os.environ.get("GITHUB_TOKEN", "")
BOT = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TARGET_TITLE = "LEO PREDICT"


def set_secret(name: str, value: str) -> bool:
    h = {
        "Authorization": f"Bearer {GH}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    r = requests.get(f"https://api.github.com/repos/{REPO}/actions/secrets/public-key", headers=h, timeout=20)
    r.raise_for_status()
    key = r.json()
    pub = public.PublicKey(key["key"].encode(), encoding.Base64Encoder())
    sealed = public.SealedBox(pub).encrypt(value.encode())
    res = requests.put(
        f"https://api.github.com/repos/{REPO}/actions/secrets/{name}",
        headers=h,
        json={"encrypted_value": base64.b64encode(sealed).decode(), "key_id": key["key_id"]},
        timeout=20,
    )
    return res.status_code in (201, 204)


def main() -> int:
    r = requests.get(
        f"https://api.telegram.org/bot{BOT}/getUpdates",
        params={"limit": 100, "allowed_updates": '["message","my_chat_member"]'},
        timeout=30,
    )
    data = r.json()
    if not data.get("ok"):
        print("getUpdates failed:", data.get("description"))
        return 1
    found = {}
    for u in data.get("result", []):
        msg = u.get("message") or {}
        chat = msg.get("chat") or {}
        if chat.get("type") in ("group", "supergroup"):
            found[chat.get("id")] = chat.get("title")
    print("groups seen:", len(found))
    for cid, title in found.items():
        print(f"  - title={title!r} type=group")
    match = [cid for cid, title in found.items() if (title or "").strip().lower() == TARGET_TITLE.lower()]
    if not match:
        print("لم أجد جروب باسم", TARGET_TITLE)
        return 2
    ok = set_secret("TELEGRAM_CHANNEL_ID", str(match[0]))
    print("secret TELEGRAM_CHANNEL_ID:", "set" if ok else "failed")
    return 0 if ok else 3


if __name__ == "__main__":
    raise SystemExit(main())
