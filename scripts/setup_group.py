"""يظبط بيانات جروب LEO PREDICT عبر Bot API: الوصف + الصورة (لو البوت أدمن)."""
from __future__ import annotations

import json
import os
import sys

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")
DESC = "تحليل احتمالي للمباريات بالأرقام — مش نصيحة مالية ولا مراهنات."
API = f"https://api.telegram.org/bot{TOKEN}"


def main() -> int:
    if not TOKEN or not CHAT:
        print("missing token/chat")
        return 1
    me = requests.get(f"{API}/getMe", timeout=20).json()
    print("bot:", (me.get("result") or {}).get("username"))
    chat = requests.get(f"{API}/getChat", params={"chat_id": CHAT}, timeout=20).json()
    if not chat.get("ok"):
        print("getChat failed:", chat.get("description"))
        return 2
    res = chat["result"]
    print("chat title:", res.get("title"), "| type:", res.get("type"), "| id ok")
    member = requests.get(
        f"{API}/getChatMember", params={"chat_id": CHAT, "user_id": (me.get("result") or {}).get("id")}, timeout=20
    ).json()
    status = (member.get("result") or {}).get("status")
    print("bot status in chat:", status)

    d = requests.post(f"{API}/setChatDescription", data={"chat_id": CHAT, "description": DESC}, timeout=20).json()
    print("setChatDescription:", d.get("ok"), d.get("description", ""))

    if os.path.exists("assets/logo.png"):
        with open("assets/logo.png", "rb") as fh:
            p = requests.post(
                f"{API}/setChatPhoto",
                data={"chat_id": CHAT},
                files={"photo": ("logo.png", fh, "image/png")},
                timeout=60,
            ).json()
        print("setChatPhoto:", p.get("ok"), p.get("description", ""))
    else:
        print("logo missing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
