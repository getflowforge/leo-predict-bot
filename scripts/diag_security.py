"""فحص أمان البوت والجروب: إعدادات الإضافة، لينك الدعوة، صلاحيات الأعضاء، والأعضاء الجدد."""
from __future__ import annotations

import json
import os

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHANNEL_ID", "")


def call(method: str, **params):
    try:
        return requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=params, timeout=30).json()
    except Exception as exc:
        return {"ok": False, "exception": str(exc)}


def main() -> int:
    me = call("getMe").get("result") or {}
    print("ME " + json.dumps({k: me.get(k) for k in ("id", "username", "first_name", "can_join_groups",
                                                     "can_read_all_group_messages")}, ensure_ascii=False))

    chat = (call("getChat", chat_id=CHAT).get("result") or {})
    print("CHAT " + json.dumps({
        "id": chat.get("id"), "title": chat.get("title"), "type": chat.get("type"),
        "invite_link": chat.get("invite_link"),
        "has_hidden_members": chat.get("has_hidden_members"),
        "join_to_send": chat.get("join_to_send_messages"),
        "join_by_request": chat.get("join_by_request"),
        "permissions": chat.get("permissions"),
    }, ensure_ascii=False))

    cnt = call("getChatMemberCount", chat_id=CHAT)
    print("COUNT " + json.dumps({"ok": cnt.get("ok"), "count": cnt.get("result")}, ensure_ascii=False))

    admins = call("getChatAdministrators", chat_id=CHAT).get("result") or []
    print("ADMINS " + json.dumps([{"id": a.get("user", {}).get("id"),
                                   "name": a.get("user", {}).get("first_name"),
                                   "username": a.get("user", {}).get("username"),
                                   "status": a.get("status"),
                                   "is_bot": a.get("user", {}).get("is_bot")} for a in admins], ensure_ascii=False))

    ups = call("getUpdates", limit=100, timeout=1).get("result") or []
    joins = []
    for u in ups:
        for key in ("message", "channel_post"):
            m = u.get(key) or {}
            for key2 in ("new_chat_members", "new_chat_member", "left_chat_member"):
                if m.get(key2):
                    joins.append({"kind": key2, "date": m.get("date"),
                                  "user": (m.get(key2) or {}).get("first_name") if isinstance(m.get(key2), dict) else None})
    print("UPDATES " + json.dumps({"count": len(ups), "joins": joins[:10],
                                   "has_invite_link": bool(chat.get("invite_link"))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
