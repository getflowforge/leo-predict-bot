"""يجيب آخر صورة بعتها المستخدم للبوت ويحفظها assets/logo.png."""
from __future__ import annotations

import base64
import os
import sys

import requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
GH = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "getflowforge/leo-predict-bot")


def main() -> int:
    if not TOKEN:
        print("no bot token")
        return 1
    r = requests.get(f"https://api.telegram.org/bot{TOKEN}/getUpdates", params={"limit": 100}, timeout=30)
    data = r.json()
    photos = []
    for u in data.get("result", []):
        msg = u.get("message") or {}
        if msg.get("photo"):
            photos.append(msg["photo"][-1]["file_id"])
        doc = msg.get("document") or {}
        if doc.get("mime_type", "").startswith("image/"):
            photos.append(doc["file_id"])
    if not photos:
        print("مفيش صور في التحديثات")
        return 2
    file_id = photos[-1]
    f = requests.get(f"https://api.telegram.org/bot{TOKEN}/getFile", params={"file_id": file_id}, timeout=30).json()
    path = (f.get("result") or {}).get("file_path")
    if not path:
        print("getFile failed:", f.get("description"))
        return 3
    img = requests.get(f"https://api.telegram.org/file/bot{TOKEN}/{path}", timeout=60)
    if img.status_code != 200:
        print("download failed")
        return 4
    os.makedirs("assets", exist_ok=True)
    with open("assets/logo.png", "wb") as fh:
        fh.write(img.content)
    print("logo bytes:", len(img.content))
    # commit عبر GitHub API
    url = f"https://api.github.com/repos/{REPO}/contents/assets/logo.png"
    h = {"Authorization": f"Bearer {GH}", "Accept": "application/vnd.github+json"}
    sha = None
    cur = requests.get(url, headers=h, timeout=20)
    if cur.status_code == 200:
        sha = cur.json().get("sha")
    body = {
        "message": "assets: logo from user",
        "content": base64.b64encode(img.content).decode(),
        "branch": "main",
    }
    if sha:
        body["sha"] = sha
    res = requests.put(url, headers=h, json=body, timeout=40)
    print("commit:", res.status_code)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
