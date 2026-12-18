"""LEO PREDICT — نقطة التشغيل الموحّدة.

LEO_MODE=all  → البوت + اللوحة + المجدول في عملية واحدة (مناسب لاستضافة واحدة)
LEO_MODE=web  → اللوحة بس
LEO_MODE=bot  → البوت بس (مناسب لـ GitHub Actions)
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

import requests

import config
from data import store

logging.basicConfig(format="%(asctime)s | %(levelname)s | %(name)s | %(message)s", level=logging.INFO)
logger = logging.getLogger("leo.app")


def _daily_job() -> None:
    """توليد توقعات اليوم ونشرها لو النشر التلقائي مفتوح."""
    from services import predictor, publisher

    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    try:
        res = predictor.build_for_date(day)
        store.set_setting("last_run", f"{datetime.now(config.TZ).isoformat()} (daily)")
        store.log("info", f"توليد يومي {day}: {res}", "scheduler")
        if store.get_setting("auto_publish_enabled", "0") == "1":
            if store.get_setting("review_required", "1") == "0":
                for pred in store.predictions_by_status("draft", limit=100):
                    if (pred.get("kickoff") or "")[:10] == day:
                        store.set_prediction_status(pred["id"], "approved")
            out = publisher.publish_pending()
            store.log("info", f"نشر تلقائي: {out}", "scheduler")
    except Exception as exc:  # pragma: no cover
        store.set_setting("last_error", f"{type(exc).__name__}: {exc}")
        store.log("error", f"فشل التوليد اليومي: {exc}", "scheduler")


def _scheduler_loop() -> None:
    logger.info("المجدول شغال — النشر التلقائي %02d:%02d %s", config.AUTO_PUBLISH_HOUR, config.AUTO_PUBLISH_MINUTE, config.TZ_NAME)
    while True:
        now = datetime.now(config.TZ)
        target = now.replace(hour=config.AUTO_PUBLISH_HOUR, minute=config.AUTO_PUBLISH_MINUTE, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        wait = (target - now).total_seconds()
        time.sleep(min(wait, 3600))
        now2 = datetime.now(config.TZ)
        if now2.hour == config.AUTO_PUBLISH_HOUR and now2.minute < config.AUTO_PUBLISH_MINUTE + 5:
            _daily_job()
            time.sleep(300)


def _keepalive_loop() -> None:
    """يمنع الاستضافات المجانية من تنييم الخدمة (طلب داخلي كل ١٠ دقايق)."""
    if not config.PUBLIC_URL:
        return
    url = config.PUBLIC_URL.rstrip("/") + "/healthz"
    while True:
        time.sleep(600)
        try:
            requests.get(url, timeout=20)
            logger.info("keep-alive ok")
        except Exception as exc:  # pragma: no cover
            logger.warning("keep-alive failed: %s", exc)


def _start_bot_thread() -> None:
    from bot import build_application

    def runner() -> None:
        try:
            app = build_application()
            store.log("info", "بدء البوت (thread)", "bot")
            app.run_polling(drop_pending_updates=False)
        except Exception as exc:  # pragma: no cover
            store.set_setting("last_error", f"bot: {exc}")
            store.log("error", f"البوت وقف: {exc}", "bot")

    threading.Thread(target=runner, name="telegram-bot", daemon=True).start()


def _sync_promo() -> None:
    try:
        store.sync_env_promo(config.PROMO_CODE, config.PROMO_CODE_ACTIVE, config.PROMO_CODE_VALUE)
        store.log("info", f"كود البيئة {config.PROMO_CODE}: {'مفعّل' if config.PROMO_CODE_ACTIVE else 'موقوف'}", "app")
    except Exception as exc:  # pragma: no cover
        store.log("error", f"مزامنة الكود الترويجي فشلت: {exc}", "app")


def main() -> None:
    store.init_db()
    _sync_promo()
    store.log("info", f"تشغيل LEO PREDICT — الوضع {config.MODE}", "app")
    mode = config.MODE

    if mode == "all":
        threading.Thread(target=_scheduler_loop, name="scheduler", daemon=True).start()
    if mode in ("all", "web"):
        threading.Thread(target=_keepalive_loop, name="keepalive", daemon=True).start()

    if mode in ("all", "bot"):
        _start_bot_thread()

    if mode in ("all", "web"):
        from web import app as web_app

        port = config.DASHBOARD_PORT
        try:
            from waitress import serve

            logger.info("تشغيل اللوحة على المنفذ %s (waitress)", port)
            serve(web_app.app, host="0.0.0.0", port=port, threads=8)
        except ImportError:
            logger.info("تشغيل اللوحة على المنفذ %s (flask)", port)
            web_app.app.run(host="0.0.0.0", port=port, threaded=True)
    else:
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    main()
