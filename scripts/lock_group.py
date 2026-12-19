"""يقفل دعوة الأعضاء العاديين، يلغي اللينك القديم، ويعمل لينك دعوة أدمن جديد."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402

import requests  # noqa: E402

OLD_LINK = os.environ.get("OLD_INVITE_LINK", "https://t.me/+F3lfnUhqr4plYTQ0")
NEW_NAME = os.environ.get("NEW_LINK_NAME", "LEO PREDICT")


def call(method: str, **params):
    return requests.post(f"https://api.telegram.org/bot{config.BOT_TOKEN}/{method}", json=params, timeout=30).json()


def main() -> int:
    chat = (call("getChat", chat_id=config.CHANNEL_ID).get("result") or {})
    perms = dict(chat.get("permissions") or {})
    print("PERMS_BEFORE " + json.dumps(perms, ensure_ascii=False))

    # ١) قفل دعوة الأعضاء العاديين (مع الحفاظ على باقي الصلاحيات)
    new_perms = dict(perms)
    new_perms["can_invite_users"] = False
    res = call("setChatPermissions", chat_id=config.CHANNEL_ID, permissions=new_perms)
    print("SET_PERMS " + json.dumps({"ok": res.get("ok"), "error": res.get("description")}, ensure_ascii=False))

    # ٢) إلغاء اللينك القديم
    rev = call("revokeChatInviteLink", chat_id=config.CHANNEL_ID, invite_link=OLD_LINK)
    print("REVOKE_OLD " + json.dumps({"ok": rev.get("ok"), "error": rev.get("description"),
                                      "link": OLD_LINK}, ensure_ascii=False))

    # ٣) لينك دعوة جديد باسم LEO PREDICT (من غير حد أقصى ولا انتهاء)
    new = call("createChatInviteLink", chat_id=config.CHANNEL_ID, name=NEW_NAME)
    r = new.get("result") or {}
    print("NEW_LINK " + json.dumps({"ok": new.get("ok"), "error": new.get("description"),
                                    "invite_link": r.get("invite_link"), "name": r.get("name"),
                                    "member_limit": r.get("member_limit"),
                                    "expire_date": r.get("expire_date")}, ensure_ascii=False))

    # ٤) تأكيد بالـAPI بعد التغيير
    chat2 = (call("getChat", chat_id=config.CHANNEL_ID).get("result") or {})
    print("PERMS_AFTER " + json.dumps({"can_invite_users": (chat2.get("permissions") or {}).get("can_invite_users"),
                                       "invite_link_field": chat2.get("invite_link")}, ensure_ascii=False))
    check = call("getChat", chat_id=OLD_LINK)
    print("OLD_LINK_CHECK " + json.dumps({"ok": check.get("ok"), "error": check.get("description")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
