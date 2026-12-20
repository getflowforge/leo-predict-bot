"""فحص تشغيل تليجرام — يطبع حقائق بس، من غير أي توكن."""
import json
import os

import requests

T = os.environ["TELEGRAM_BOT_TOKEN"]
BASE = f"https://api.telegram.org/bot{T}"


def call(method, **params):
    try:
        r = requests.post(f"{BASE}/{method}", data=params, timeout=30).json()
    except Exception as exc:
        return {"exception": f"{type(exc).__name__}: {exc}"}
    return r


me = call("getMe")
if me.get("ok"):
    b = me["result"]
    print(f"ME id={b['id']} username=@{b.get('username')} name={b.get('first_name')} can_join_groups={b.get('can_join_groups')} privacy={b.get('can_read_all_group_messages')}")
else:
    print("ME FAILED", json.dumps(me, ensure_ascii=False)[:300])

wh = call("getWebhookInfo")
print("WEBHOOK", json.dumps(wh.get("result", wh), ensure_ascii=False)[:500])

chat = os.environ.get("TELEGRAM_CHANNEL_ID") or ""
print("CHANNEL_ID_SET", bool(chat))
if chat:
    c = call("getChat", chat_id=chat)
    if c.get("ok"):
        r = c["result"]
        print(f"CHAT id={r.get('id')} type={r.get('type')} title={r.get('title')} members={r.get('member_count')}")
    else:
        print("CHAT FAILED", json.dumps(c, ensure_ascii=False)[:300])
    m = call("getChatMember", chat_id=chat, user_id=me["result"]["id"] if me.get("ok") else 0)
    print("BOT_MEMBER", json.dumps(m.get("result", m), ensure_ascii=False)[:300])

up = call("getUpdates", timeout=0, limit=20, allowed_updates=json.dumps(["message", "callback_query", "my_chat_member"]))
if up.get("ok"):
    ups = up["result"]
    print(f"UPDATES {len(ups)}")
    for u in ups[-15:]:
        msg = u.get("message") or {}
        frm = msg.get("from") or {}
        ch = msg.get("chat") or {}
        print(f"  uid={u.get('update_id')} chat_id={ch.get('id')} chat_type={ch.get('type')} user={frm.get('id')} @{frm.get('username')} name={frm.get('first_name')} text={(msg.get('text') or '')[:120]!r} date={msg.get('date')}")
else:
    print("UPDATES FAILED", json.dumps(up, ensure_ascii=False)[:300])

print("ADMIN_IDS", os.environ.get("ADMIN_IDS") or "(empty)")
