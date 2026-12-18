"""يغيّر صورة الجروب/البوت من البوت نفسه (setChatPhoto)."""
from __future__ import annotations

import json
import os
import sys

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")
PATH = sys.argv[1] if len(sys.argv) > 1 else "assets/logo_avatar.png"


def main() -> int:
    with open(PATH, "rb") as fh:
        files = {"photo": (os.path.basename(PATH), fh, "image/png")}
        res = requests.post(f"https://api.telegram.org/bot{TOKEN}/setChatPhoto",
                            data={"chat_id": CHAT}, files=files, timeout=60).json()
    print("SET_PHOTO " + json.dumps(res, ensure_ascii=False))
    chat = requests.post(f"https://api.telegram.org/bot{TOKEN}/getChat", json={"chat_id": CHAT}, timeout=30).json()
    res2 = chat.get("result", {})
    print("CHAT " + json.dumps({"id": res2.get("id"), "title": res2.get("title"), "username": res2.get("username"),
                                "has_photo": bool(res2.get("photo"))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
