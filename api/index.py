"""نقطة دخول Vercel (WSGI) — بتخدم نفس لوحة التحكم."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATABASE_PATH", "/tmp/leo.db")
os.environ.setdefault("LEO_MODE", "web")

from web.app import app  # noqa: E402

app.secret_key = os.environ.get("FLASK_SECRET", app.secret_key)
