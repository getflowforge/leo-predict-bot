"""ينشر ملفات كروت جاهزة من الريبو (صورة + كابشن) مع سطر تمهيدي.

المانيفست: JSON فيه {"lead": "...", "items": [{"file": "out/cards/x.png", "caption": "..."}]}
المسار من متغير البيئة MANIFEST.
"""
from __future__ import annotations

import json
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")
MANIFEST = os.environ.get("MANIFEST", "")


def _post(method: str, data: dict, files=None) -> dict:
    resp = requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}",
                         data=data, files=files, timeout=60)
    return resp.json()


def main() -> int:
    if not (TOKEN and CHAT and MANIFEST):
        print("MISSING", json.dumps({"token": bool(TOKEN), "chat": bool(CHAT), "manifest": MANIFEST}))
        return 1
    spec = json.load(open(MANIFEST, encoding="utf-8"))

    lead = (spec.get("lead") or "").strip()
    if lead:
        res = _post("sendMessage", {"chat_id": CHAT, "text": lead, "disable_web_page_preview": True})
        print("LEAD " + json.dumps({"ok": res.get("ok"),
                                    "message_id": (res.get("result") or {}).get("message_id"),
                                    "error": res.get("description")}, ensure_ascii=False))

    failed = 0
    for item in spec.get("items") or []:
        path = item.get("file") or ""
        if not os.path.exists(path):
            print("SKIP " + json.dumps({"file": path, "reason": "missing"}, ensure_ascii=False))
            failed += 1
            continue
        with open(path, "rb") as fh:
            res = _post("sendPhoto", {"chat_id": CHAT, "caption": item.get("caption") or "",
                                      "parse_mode": "HTML"}, files={"photo": fh})
        ok = bool(res.get("ok"))
        failed += 0 if ok else 1
        print("PHOTO " + json.dumps({"ok": ok, "file": path,
                                     "message_id": (res.get("result") or {}).get("message_id"),
                                     "error": res.get("description")}, ensure_ascii=False))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
