"""يطبع معلومات الجروب من Telegram (getChat + getChatMemberCount)."""
from __future__ import annotations

import json
import os
import sys

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID") or os.environ.get("TELEGRAM_GROUP_ID", "")


def call(method: str, **params):
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=params, timeout=30)
    return r.json()


def main() -> int:
    if not TOKEN or not CHAT:
        print("missing TOKEN or CHAT", file=sys.stderr)
        return 1
    chat = call("getChat", chat_id=CHAT)
    count = call("getChatMemberCount", chat_id=CHAT)
    out = {
        "chat": {k: chat.get("result", {}).get(k) for k in (
            "id", "title", "type", "description", "has_hidden_members",
            "has_aggressive_anti_spam_enabled", "has_protected_content",
            "has_visible_history", "invite_link", "permissions", "linked_chat_id")},
        "ok": chat.get("ok"),
        "member_count": count.get("result") if count.get("ok") else count,
    }
    print("CHAT_INFO_JSON " + json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
