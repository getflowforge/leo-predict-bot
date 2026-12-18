"""بوست تجريبي على الجروب الجديد (سوبر جروب) للتأكد إن النشر شغال."""
from __future__ import annotations

import json
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")

TEXT = "✅ اختبار نشر من LEO PREDICT — القناة الجديدة شغالة."


def main() -> int:
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                      json={"chat_id": CHAT, "text": TEXT}, timeout=30).json()
    print("SEND_RESULT " + json.dumps(r, ensure_ascii=False))
    chat = requests.post(f"https://api.telegram.org/bot{TOKEN}/getChat", json={"chat_id": CHAT}, timeout=30).json()
    res = chat.get("result", {})
    print("CHAT " + json.dumps({"id": res.get("id"), "title": res.get("title"), "type": res.get("type"),
                                "username": res.get("username"), "description": res.get("description")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
