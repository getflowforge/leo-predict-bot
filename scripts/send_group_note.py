"""يبعت ملاحظة نصية قصيرة للجروب (تصحيح/تنبيه) — النص من متغير البيئة NOTE_TEXT."""
from __future__ import annotations

import json
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")
TEXT = os.environ.get("NOTE_TEXT", "").strip()


def main() -> int:
    if not (TOKEN and CHAT and TEXT):
        print("MISSING", json.dumps({"token": bool(TOKEN), "chat": bool(CHAT), "text": bool(TEXT)}))
        return 1
    resp = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={"chat_id": CHAT, "text": TEXT, "disable_web_page_preview": True},
        timeout=30,
    ).json()
    print("SENT " + json.dumps({"ok": resp.get("ok"), "error": resp.get("description"),
                                "message_id": (resp.get("result") or {}).get("message_id")},
                               ensure_ascii=False))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
