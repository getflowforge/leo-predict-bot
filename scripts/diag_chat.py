"""تشخيص: هل البوت في الجروب؟ وإيه الـchat ids اللي شايفها من getUpdates؟"""
from __future__ import annotations

import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402

TOKEN = config.BOT_TOKEN
CHAT = config.CHANNEL_ID
API = f"https://api.telegram.org/bot{TOKEN}"


def main() -> int:
    print("CONFIG chat_id:", CHAT)
    me = requests.get(f"{API}/getMe", timeout=20).json()
    print("ME", json.dumps(me.get("result", {}), ensure_ascii=False))
    chat = requests.post(f"{API}/getChat", json={"chat_id": CHAT}, timeout=20).json()
    print("GETCHAT", json.dumps(chat, ensure_ascii=False)[:400])
    member = requests.post(f"{API}/getChatMember", json={"chat_id": CHAT, "user_id": me.get("result", {}).get("id")},
                           timeout=20).json()
    print("GETMEMBER", json.dumps(member, ensure_ascii=False)[:300])
    ups = requests.post(f"{API}/getUpdates", json={"limit": 100, "timeout": 0}, timeout=25).json()
    chats = {}
    for u in ups.get("result", []):
        for key in ("message", "my_chat_member", "channel_post", "edited_message"):
            obj = u.get(key) or {}
            c = obj.get("chat") or {}
            if c.get("id"):
                chats[c["id"]] = {"title": c.get("title"), "type": c.get("type"), "username": c.get("username")}
    print("UPDATES_CHATS", json.dumps(chats, ensure_ascii=False)[:600])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
