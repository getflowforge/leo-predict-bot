"""ينشر فيديو (ريل) في الجروب من ملف في الريبو — فيديو + كابشن."""
from __future__ import annotations

import json
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")
VIDEO = os.environ.get("VIDEO_PATH", "")
CAPTION = os.environ.get("VIDEO_CAPTION", "")


def main() -> int:
    if not (TOKEN and CHAT and VIDEO) or not os.path.exists(VIDEO):
        print("MISSING " + json.dumps({"token": bool(TOKEN), "chat": bool(CHAT),
                                       "video": VIDEO, "exists": os.path.exists(VIDEO)}))
        return 1
    with open(VIDEO, "rb") as fh:
        resp = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendVideo",
            data={"chat_id": CHAT, "caption": CAPTION, "supports_streaming": "true"},
            files={"video": fh},
            timeout=120,
        ).json()
    print("VIDEO " + json.dumps({"ok": resp.get("ok"),
                                 "message_id": (resp.get("result") or {}).get("message_id"),
                                 "error": resp.get("description")}, ensure_ascii=False))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
