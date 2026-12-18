"""يعدّل نص رسالة الترحيب المثبتة (بدون مسح/إعادة تثبيت)."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from services import publisher  # noqa: E402

MESSAGE_ID = int(os.environ.get("WELCOME_MESSAGE_ID", "27"))
TEXT = """👑 <b>LEO PREDICT</b>
تحليل مباريات بالعربي — بالأرقام والإحصائيات، كورة وتنس.

🎟️ كود <b>LEO70</b> — بونص 300%
🔗 الجروب: @Leo70Predict — https://t.me/Leo70Predict"""


def main() -> int:
    res = publisher._call("editMessageText", {
        "chat_id": config.CHANNEL_ID, "message_id": MESSAGE_ID,
        "text": TEXT, "parse_mode": "HTML", "disable_web_page_preview": True,
    })
    print("EDIT ok:", bool(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
