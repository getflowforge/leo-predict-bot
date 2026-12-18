"""يمسح رسايل البوت من الجروب (message ids من MESSAGE_IDS كـ 5-23 أو 5,6,7)."""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from services import publisher  # noqa: E402


def _ids(spec: str):
    out = []
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main() -> int:
    ids = _ids(os.environ.get("MESSAGE_IDS", ""))
    print("targets:", ids)
    ok = fail = 0
    for mid in ids:
        try:
            res = publisher._call("deleteMessage", {"chat_id": config.CHANNEL_ID, "message_id": mid})
        except Exception as exc:
            print("FAIL", mid, exc)
            fail += 1
            continue
        if res.get("ok"):
            ok += 1
            print("DELETED", mid)
        else:
            fail += 1
            print("FAIL", mid, res.get("description"))
        time.sleep(0.7)
    print(f"DELETE_RESULT ok={ok} fail={fail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
