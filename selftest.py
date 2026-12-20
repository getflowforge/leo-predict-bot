"""LEO PREDICT — فحص تشغيل حقيقي (بيشتغل في CI قبل البوت).

بيتحقق من:
  1) توكن تليجرام: getMe (اسم البوت الحقيقي)
  2) مزود الكورة: /status (الخطة والحد اليومي)
  3) مزود التنس: مباريات قادمة حقيقية (لو المفتاح موجود)
  4) المحرك: تحميل البيانات المخزنة وبناء نموذج وتوقع
  5) الكارت: توليد صورة PNG فعليًا
  6) قاعدة البيانات: جدول التوقعات والأكواد
كل النتائج بتتطبع في اللوج، وأي فشل بيرجع كود خطأ.
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback

import requests

import config
from data import store, tennis_api
from services import predictor


def check(name: str, fn) -> bool:
    try:
        result = fn()
        print(f"[OK] {name}: {result}")
        return True
    except Exception as exc:
        print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
        traceback.print_exc(limit=2)
        return False


def telegram_check() -> str:
    if not config.BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN مش موجود في البيئة")
    last = None
    for attempt in range(3):
        try:
            resp = requests.get(f"https://api.telegram.org/bot{config.BOT_TOKEN}/getMe", timeout=30).json()
            if resp.get("ok"):
                me = resp["result"]
                return f"@{me['username']} (id={me['id']})"
            last = resp.get("description")
        except Exception as exc:
            last = f"{type(exc).__name__}: {exc}"
        time.sleep(3)
    raise RuntimeError(f"getMe فشل بعد 3 محاولات: {last}")
    me = resp["result"]
    return f"@{me['username']} (id={me['id']})"


def football_check() -> str:
    from datetime import date

    from data import api_football, fallback_fixtures

    try:
        status = api_football.status()
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        provider_down = any(k in low for k in ("limit", "429", "quota", "requests", "suspend", "access"))
        if provider_down:
            # المزود الأساسي مش متاح (حصة خلصت أو الحساب موقوف) — البديل لازم يشتغل،
            # وإلا البناء مش هيلاقي ماتشات خالص والفحص بيفشل.
            try:
                rows = fallback_fixtures.fixture_rows_for_date(date.today().isoformat())
            except Exception as fb_exc:
                raise RuntimeError(
                    f"المزود الأساسي مش متاح ({msg[:120]}) والبديل football-data.org فشل كمان: {fb_exc}"
                ) from exc
            print(f"[WARN] football-provider: {msg[:120]} — البديل football-data.org رد ({len(rows)} ماتش)")
            return f"المزود الأساسي مش متاح (non-fatal) — البديل شغال ({len(rows)} ماتش)"
        raise
    sub = status["response"]["subscription"]
    req = status["response"]["requests"]
    return f"خطة {sub['plan']} — مستخدم {req['current']}/{req['limit_day']}"


def tennis_check() -> str:
    if not tennis_api.configured():
        return "المفتاح مش متظبط — التنس هيفضل معطّل (مش خطأ)"
    matches = tennis_api.upcoming(page_size=5)
    return f"{len(matches)} مباراة قادمة، أولها: {matches[0].get('tournament_name') if matches else '—'}"


def engine_check() -> str:
    total = predictor.store_fixtures_count() if hasattr(predictor, "store_fixtures_count") else None
    counts = store.count_fixtures()
    league_id = 39
    model = predictor.league_model(league_id)
    if not model:
        raise RuntimeError("النموذج مش جاهز — مفيش تاريخ كافي في قاعدة البيانات")
    return f"مباريات مخزنة {counts}, نموذج الإنجليزي على {model.n_matches} مباراة، mu={model.mu:.3f}, home_adv={model.home_adv:.3f}"


def card_check() -> str:
    from cards.render import render_football_card

    png = render_football_card(
        league_name="فحص تشغيل",
        home_name="Home",
        away_name="Away",
        kickoff_text="CI",
        probs={"home": 0.5, "draw": 0.25, "away": 0.25},
        lambda_home=1.5,
        lambda_away=1.0,
        data_note="selftest",
    )
    path = "/tmp/selftest_card.png"
    with open(path, "wb") as fh:
        fh.write(png)
    return f"كارت {len(png)} بايت → {path}"


def db_check() -> str:
    store.init_db()
    store.create_promo("SELFTEST", "percent", 1)
    codes = [p["code"] for p in store.list_promos()]
    return f"قاعدة البيانات شغالة، أكواد: {len(codes)}"


def main() -> int:
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    print("=== LEO PREDICT selftest ===")
    store.init_db()
    try:
        import bootstrap

        print("bootstrap:", bootstrap.bootstrap())
    except Exception as exc:
        print("bootstrap فشل:", exc)
    print("python:", sys.version.split()[0])
    checks = [
        ("telegram", telegram_check),
        ("football-provider", football_check),
        ("tennis-provider", tennis_check),
        ("engine", engine_check),
        ("cards", card_check),
        ("database", db_check),
    ]
    results = [check(name, fn) for name, fn in checks]
    ok = all(results)
    print("=== النتيجة:", "كل الفحوصات نجحت" if ok else "فيه فحوصات فشلت", "===")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
