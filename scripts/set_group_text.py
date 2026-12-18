"""يحدّث وصف الجروب من البوت ويطبع النتيجة."""
from __future__ import annotations

import json
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")

DESC = "تحليل بالأرقام والإحصائيات — مش نصيحة مالية ولا راهنات."


def call(method: str, **params):
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=params, timeout=30)
    return r.json()


def main() -> int:
    res = call("setChatDescription", chat_id=CHAT, description=DESC)
    print("SET_RESULT " + json.dumps(res, ensure_ascii=False))
    chat = call("getChat", chat_id=CHAT).get("result", {})
    print("VERIFY " + json.dumps({"description": chat.get("description"), "invite_link": chat.get("invite_link")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
