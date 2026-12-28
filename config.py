"""إعدادات LEO PREDICT — كل القيم من متغيرات البيئة، ومفيش أي سر داخل الكود."""
from __future__ import annotations

import os
from zoneinfo import ZoneInfo

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

try:  # تحميل .env محليًا (في الاستضافة القيم بتيجي من Secrets)
    from dotenv import load_dotenv

    load_dotenv(os.path.join(BASE_DIR, ".env"))
except Exception:  # pragma: no cover
    pass


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


# --- Telegram ---
BOT_TOKEN = _env("TELEGRAM_BOT_TOKEN")
CHANNEL_ID = _env("TELEGRAM_CHANNEL_ID")          # قناة النشر (اختياري)
ADMIN_IDS = [int(x) for x in _env("ADMIN_IDS", "").replace(" ", "").split(",") if x.lstrip("-").isdigit()]

# --- مزودو البيانات ---
API_FOOTBALL_KEY = _env("API_FOOTBALL_KEY")
API_FOOTBALL_HOST = _env("API_FOOTBALL_HOST", "https://v3.football.api-sports.io")
TENNIS_API_KEY = _env("TENNIS_API_KEY")
# مصدر بديل للماتشات (football-data.org) — مجاني، بيشتغل بس لو API-Football رفض
FOOTBALL_DATA_KEY = _env("FOOTBALL_DATA_KEY")
# الدوري المصري: TheSportsDB (مجاني). المفتاح التجريبي العام "123" كافٍ للقراءة.
THESPORTSDB_KEY = _env("THESPORTSDB_KEY", "123")
# API-Football متوقف (حساب suspended) — مقفول من المسار افتراضيًا، وبيتفتح بالفلاج ده لو الحساب رجع
USE_API_FOOTBALL = _env("USE_API_FOOTBALL", "0") == "1"
TENNIS_API_HOST = _env("TENNIS_API_HOST", "https://api.tennisapi.dev/v1")

# --- قاعدة البيانات ---
DATABASE_PATH = _env("DATABASE_PATH", os.path.join(BASE_DIR, "data", "leo.db"))
BACKTEST_PATH = os.path.join(BASE_DIR, "data", "backtest_football.json")

# --- التوقيت ---
TZ_NAME = _env("TZ_NAME", "Africa/Cairo")
TZ = ZoneInfo(TZ_NAME)

# --- النشر ---
AUTO_PUBLISH_HOUR = int(_env("AUTO_PUBLISH_HOUR", "8"))     # ٨ صباحًا بتوقيت القاهرة
AUTO_PUBLISH_MINUTE = int(_env("AUTO_PUBLISH_MINUTE", "0"))
MIN_CONFIDENCE_TO_PUBLISH = float(_env("MIN_CONFIDENCE_TO_PUBLISH", "0.40"))

# --- الداشبورد ---
DASHBOARD_PASSWORD = _env("DASHBOARD_PASSWORD", "")
DASHBOARD_PORT = int(_env("PORT", _env("DASHBOARD_PORT", "8000")))
PUBLIC_URL = _env("PUBLIC_URL")                 # لاستخدام keep-alive على الاستضافات المجانية

# --- الأكواد الترويجية من البيئة ---
PROMO_CODE = _env("PROMO_CODE", "LEO70").upper()
PROMO_CODE_ACTIVE = _env("PROMO_CODE_ACTIVE", "1") == "1"
PROMO_CODE_VALUE = float(_env("PROMO_CODE_VALUE", "70"))
# نسبة البونص المعروضة في الكارت والكابشن (قابلة للتغيير من غير كود)
PROMO_BONUS_PCT = _env("PROMO_BONUS_PCT", "300")

# --- الحالة ---
MODE = _env("LEO_MODE", "all")                  # all | bot | web
