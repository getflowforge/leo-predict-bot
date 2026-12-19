"""تشخيص حالة البوت والجروب: getMe / getChat بالمعرّف وباليوزرنيم / getChatMember / آخر updates."""
from __future__ import annotations

import json
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")
USERNAME = os.environ.get("GROUP_USERNAME", "@Leo70Predict")


def call(method: str, **params):
    try:
        r = requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=params, timeout=30)
        return r.json()
    except Exception as exc:  # pragma: no cover
        return {"ok": False, "exception": str(exc)}


def main() -> int:
    me = call("getMe")
    bot_id = (me.get("result") or {}).get("id")
    print("GETME " + json.dumps(me, ensure_ascii=False))

    for label, chat in (("BY_ID", CHAT), ("BY_USERNAME", USERNAME)):
        res = call("getChat", chat_id=chat)
        r = res.get("result") or {}
        print(label + " " + json.dumps({
            "ok": res.get("ok"),
            "error": res.get("description"),
            "id": r.get("id"),
            "title": r.get("title"),
            "username": r.get("username"),
            "type": r.get("type"),
        }, ensure_ascii=False))

    if bot_id:
        for label, chat in (("MEMBER_BY_ID", CHAT), ("MEMBER_BY_USERNAME", USERNAME)):
            res = call("getChatMember", chat_id=chat, user_id=bot_id)
            r = res.get("result") or {}
            print(label + " " + json.dumps({
                "ok": res.get("ok"),
                "error": res.get("description"),
                "status": r.get("status"),
                "can_post_messages": r.get("can_post_messages"),
            }, ensure_ascii=False))

    cnt = call("getChatMemberCount", chat_id=CHAT)
    print("COUNT " + json.dumps({"ok": cnt.get("ok"), "count": cnt.get("result"), "error": cnt.get("description")}, ensure_ascii=False))

    ups = call("getUpdates", limit=20, timeout=1)
    chats = {}
    for u in ups.get("result", []) or []:
        for key in ("message", "my_chat_member", "channel_post"):
            obj = u.get(key) or {}
            c = obj.get("chat") or {}
            if c.get("id"):
                chats[str(c["id"])] = {"title": c.get("title"), "username": c.get("username"), "type": c.get("type")}
    print("UPDATES " + json.dumps({"ok": ups.get("ok"), "error": ups.get("description"), "chats": chats}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
