"""يضبط GitHub Actions secret في ريبو LEO PREDICT (بدون طباعة القيمة).

    python set_secret.py NAME < value.txt
"""
import base64
import os
import sys

import requests
from nacl import encoding, public

REPO = os.environ.get("GITHUB_REPOSITORY", "getflowforge/leo-predict-bot")
TOKEN = os.environ["GH_TOKEN"]
API = f"https://api.github.com/repos/{REPO}"
H = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}


def set_secret(name: str, value: str) -> bool:
    key_res = requests.get(f"{API}/actions/secrets/public-key", headers=H, timeout=20)
    key_res.raise_for_status()
    key = key_res.json()
    pub = public.PublicKey(key["key"].encode(), encoding.Base64Encoder())
    sealed = public.SealedBox(pub).encrypt(value.encode())
    payload = {"encrypted_value": base64.b64encode(sealed).decode(), "key_id": key["key_id"]}
    res = requests.put(f"{API}/actions/secrets/{name}", headers=H, json=payload, timeout=20)
    return res.status_code in (201, 204)


if __name__ == "__main__":
    name = sys.argv[1]
    value = sys.stdin.read().strip()
    ok = set_secret(name, value)
    print(f"secret {name}: {'set' if ok else 'failed'}")
