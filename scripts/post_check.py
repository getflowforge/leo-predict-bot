"""اختبار إرسال حقيقي: يبعت رسالة قصيرة للجروب ويمسحها فورًا."""
from __future__ import annotations

import json
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")
TEXT = "test"


def call(method: str, **params):
    return requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=params, timeout=30).json()


def main() -> int:
    send = call("sendMessage", chat_id=CHAT, text=TEXT, disable_notification=True)
    print("SEND " + json.dumps({"ok": send.get("ok"), "error": send.get("description"),
                                "message_id": (send.get("result") or {}).get("message_id")}, ensure_ascii=False))
    mid = (send.get("result") or {}).get("message_id")
    if mid:
        dele = call("deleteMessage", chat_id=CHAT, message_id=mid)
        print("DELETE " + json.dumps({"ok": dele.get("ok"), "error": dele.get("description")}, ensure_ascii=False))
    me = call("getMe").get("result") or {}
    member = call("getChatMember", chat_id=CHAT, user_id=me.get("id"))
    print("MEMBER " + json.dumps({"ok": member.get("ok"), "status": (member.get("result") or {}).get("status"),
                                  "error": member.get("description")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
