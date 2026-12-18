"""LEO PREDICT — بوت تليجرام.

الأوامر العامة: /start /help /today /football /tennis /analyze /status /backtest
أوامر الإدارة: /publish /pause /resume /queue /approve /promo /generate

كل الأرقام اللي بتظهر جاية من النموذج على بيانات حقيقية مخزنة.
لو مفيش بيانات كافية، البوت بيقول كده صريح — مفيش توقع وهمي.
"""
from __future__ import annotations

import html
import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

import config
from data import store, tennis_api
from services import heartbeat, predictor, publisher

logging.basicConfig(format="%(asctime)s | %(levelname)s | %(name)s | %(message)s", level=logging.INFO)
logger = logging.getLogger("leo")

KEYBOARD = ReplyKeyboardMarkup(
    [
        ["📅 مباريات اليوم", "⚽ كرة القدم"],
        ["🎾 التنس", "📊 حالة البوت"],
        ["📈 أرقام الباكست", "⚙️ الإعدادات"],
        ["ℹ️ المساعدة"],
    ],
    resize_keyboard=True,
)

LEAGUE_BUTTONS = InlineKeyboardMarkup(
    [
        [InlineKeyboardButton("🏴 الإنجليزي", callback_data="lg:39"), InlineKeyboardButton("🇪🇸 الإسباني", callback_data="lg:140")],
        [InlineKeyboardButton("🇮🇹 الإيطالي", callback_data="lg:135"), InlineKeyboardButton("🇩🇪 الألماني", callback_data="lg:78")],
        [InlineKeyboardButton("🇫🇷 الفرنسي", callback_data="lg:61"), InlineKeyboardButton("🇪🇬 المصري", callback_data="lg:233")],
    ]
)


def is_admin(user_id: Optional[int]) -> bool:
    return bool(config.ADMIN_IDS) and user_id in config.ADMIN_IDS


def _now() -> datetime:
    return datetime.now(config.TZ)


def _fixture_time_text(iso: Optional[str]) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(config.TZ)
        return dt.strftime("%d/%m %H:%M")
    except Exception:
        return iso[:16]


# ---------------------------------------------------------------------------
# الأوامر العامة
# ---------------------------------------------------------------------------


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👑 <b>LEO PREDICT</b>\n"
        "منصة تحليل احتمالي للكورة والتنس — بالأرقام مش بالكلام.\n\n"
        "كل توقع مبني على نموذج إحصائي متدرب على نتائج مباريات حقيقية، "
        "وبنعرض الاحتمالات الثلاثة كاملة مش توقع واحد مخفي.\n\n"
        "اختار من الأزرار تحت 👇",
        parse_mode=ParseMode.HTML,
        reply_markup=KEYBOARD,
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📖 <b>الأوامر</b>\n\n"
        "/today — مباريات النهاردة وتوقعاتها\n"
        "/football — توقعات دوري معيّن\n"
        "/tennis — مباريات التنس القادمة\n"
        "/analyze — تحليل مباراة (مثال: /analyze ليفربول vs مانشستر سيتي)\n"
        "/status — حالة البوت والبيانات\n"
        "/backtest — أرقام اختبار الدقة الحقيقية\n"
        "/settings — لوحة التحكم (النشر، الكود، الرياضة، الدقة)\n\n"
        "الإدارة: /publish /pause /resume /queue /generate /promo",
        parse_mode=ParseMode.HTML,
        reply_markup=KEYBOARD,
    )


async def today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    day = _now().strftime("%Y-%m-%d")
    preds = [p for p in store.predictions_by_status(None, limit=300) if (p.get("kickoff") or "")[:10] == day]
    if not preds:
        await update.message.reply_text("⏳ بجيب مباريات النهاردة من المصدر... ثانية واحدة.")
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
        try:
            import asyncio

            result = await asyncio.to_thread(predictor.build_for_date, day)
        except Exception as exc:  # pragma: no cover
            await update.message.reply_text(f"تعذّر جلب مباريات اليوم: {exc}")
            return
        preds = [p for p in store.predictions_by_status(None, limit=300) if (p.get("kickoff") or "")[:10] == day]
        if not preds:
            await update.message.reply_text(
                "📅 <b>مباريات النهاردة</b>\n\n"
                f"{html.escape(result.get('reason') or 'مفيش مباريات متاحة.')}\n"
                f"{html.escape(result.get('hint') or '')}\n\n"
                "مش هعرض أي توقع من غير بيانات حقيقية.",
                parse_mode=ParseMode.HTML,
            )
            return

    lines = [f"📅 <b>مباريات {day}</b> — {len(preds)} توقع\n"]
    for p in preds[:12]:
        lines.append(
            f"• {html.escape(p['home_name'])} × {html.escape(p['away_name'])} — {_fixture_time_text(p.get('kickoff'))}\n"
            f"   {round(p['p_home']*100)}% / {round(p['p_draw']*100)}% / {round(p['p_away']*100)}%"
            f" · {html.escape((p.get('league_name') or '')[:28])}"
        )
    if len(preds) > 12:
        lines.append(f"\n+{len(preds)-12} مباراة تانية")
    lines.append("\nكروت لأقوى ٣ توقعات:")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)

    top = sorted(preds, key=lambda p: (p.get("pick_confidence") or 0), reverse=True)[:3]
    for p in top:
        try:
            import asyncio

            path = await asyncio.to_thread(publisher.build_card, p)
            caption = publisher.caption_for(p)
            await send_prediction_card(update, path, caption)
        except Exception as exc:
            store.log("error", f"كارت /today فشل: {exc}", "bot")


async def football(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "⚽ اختار الدوري:", reply_markup=LEAGUE_BUTTONS
    )


async def league_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    league_id = int(query.data.split(":")[1])
    league_name = predictor.LEAGUES.get(league_id, str(league_id))
    model = predictor.league_model(league_id)
    span = predictor.data_span(league_id)
    if not model:
        await query.message.reply_text(
            f"⚽ <b>{html.escape(league_name)}</b>\n\nمفيش تاريخ كافٍ لبناء نموذج لهذا الدوري.",
            parse_mode=ParseMode.HTML,
        )
        return
    await query.message.reply_text(
        f"⚽ <b>{html.escape(league_name)}</b>\n\n"
        f"متوسط الأهداف المتوقع: {model.mu:.2f} لكل فريق، أفضلية الأرض: ×{model.home_adv:.2f}\n\n"
        "تحليل مباراة معيّنة: /analyze اسم الفريق الأول vs اسم الفريق التاني",
        parse_mode=ParseMode.HTML,
    )


async def tennis(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not tennis_api.configured():
        await update.message.reply_text(
            "🎾 <b>التنس</b>\n\nمفتاح مزود بيانات التنس مش متظبط، فمفيش توقعات تنس دلوقتي.",
            parse_mode=ParseMode.HTML,
        )
        return
    try:
        matches = tennis_api.upcoming(page_size=10)
    except Exception as exc:
        await update.message.reply_text(f"🎾 تعذّر جلب مباريات التنس: {exc}")
        return
    if not matches:
        await update.message.reply_text("🎾 مفيش مباريات تنس قادمة في البيانات الحالية.")
        return
    from engines.tennis import build_ratings, predict_upcoming

    history = tennis_api.history()
    table = build_ratings(history)
    lines = [f"🎾 <b>مباريات تنس قادمة</b>\n"]
    for m in matches[:8]:
        p1 = (m.get("player1") or {})
        p2 = (m.get("player2") or {})
        pred = predict_upcoming(table, p1.get("id"), p2.get("id"), m.get("surface"))
        prob = f" · {pred['a']*100:.0f}% / {pred['b']*100:.0f}%" if pred else " · بيانات غير كافية"
        lines.append(
            f"• {html.escape(p1.get('name','?'))} × {html.escape(p2.get('name','?'))}\n"
            f"   {html.escape(m.get('tournament_name') or '')} · {html.escape(m.get('surface') or '')} · "
            f"{_fixture_time_text(m.get('scheduled_at'))}{prob}"
        )
    lines.append("\nتحليل بلاعبين: /analyze اسم اللاعب الأول vs التاني")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


def _ensure_analysis_fixture(result: Dict[str, Any]) -> str:
    """يضمن وجود صف مباراة للمعرّفات الحقيقية عشان الشعارات تتحل صح."""
    fixture_id = f"analysis:{result['league_id']}:{result['home_id']}:{result['away_id']}"
    if not store.get_fixture(fixture_id):
        store.upsert_fixture(
            {
                "id": fixture_id,
                "sport": "football",
                "league_id": result["league_id"],
                "league_name": result["league_name"],
                "season": None,
                "kickoff": _now().isoformat(),
                "home_id": result["home_id"],
                "home_name": result["home_name"],
                "away_id": result["away_id"],
                "away_name": result["away_name"],
                "status": "NS",
                "source": "analysis",
                "raw": {},
            }
        )
    return fixture_id


def build_analysis_card(result: Dict[str, Any]) -> str:
    """يبني توقع مؤقت + كارت من نفس مسار النشر بالحرف (نفس الكود، نفس الشعارات)."""
    fixture_id = _ensure_analysis_fixture(result)
    probs = result["probs"]
    pick = max(probs, key=probs.get)
    store.save_prediction(
        {
            "fixture_id": fixture_id,
            "sport": "football",
            "kickoff": _now().isoformat(),
            "league_name": result["league_name"],
            "home_name": result["home_name"],
            "away_name": result["away_name"],
            "p_home": probs["home"],
            "p_draw": probs["draw"],
            "p_away": probs["away"],
            "lambda_home": result["lambda_home"],
            "lambda_away": result["lambda_away"],
            "pick": pick,
            "pick_confidence": probs[pick],
            "model_matches": result["model_matches"],
            "data_note": f"نموذج إحصائي على {result['model_matches']} مباراة حقيقية",
            "status": "draft",
        }
    )
    pred = next((p for p in store.predictions_by_status(None, limit=200) if p["fixture_id"] == fixture_id), None)
    if not pred:
        return ""
    return publisher.build_card(pred)


async def send_prediction_card(update: Update, card_path: str, caption: str) -> None:
    with open(card_path, "rb") as fh:
        await update.message.reply_photo(photo=fh, caption=caption, parse_mode=ParseMode.HTML)


async def analyze_tennis(update: Update, first: str, second: str) -> None:
    """تحليل مباراة تنس بالاسمين — مطابقة مرنة + إيلو من مباريات حقيقية."""
    from data import tennis_api
    from engines.tennis import MIN_MATCHES_FOR_PREDICTION, build_ratings, predict_upcoming
    from services import detect as sport_detect

    cand_a = sport_detect.search_players(first, limit=3)
    cand_b = sport_detect.search_players(second, limit=3)

    missing = []
    if not cand_a:
        missing.append(first)
    if not cand_b:
        missing.append(second)
    if missing:
        names = " و".join(f"«{m}»" for m in missing)
        await update.message.reply_text(
            f"🎾 مش لاقي {names} في سجل التنس.\n\n"
            "السجل اللي عندي فيه مباريات آخر ٣٠ يوم بس (١٨ نوفمبر – ١٧ ديسمبر ٢٠٢٦) — "
            "ودي فترة توقف لمعظم لاعبي ATP، فبعض الأسماء الكبيرة مش موجودة فيه أصلًا.\n"
            "جرب اسم من المباريات المتاحة: /tennis"
        )
        return

    a_name, a_id = cand_a[0][1], cand_a[0][2]
    b_name, b_id = cand_b[0][1], cand_b[0][2]

    try:
        import asyncio

        hist = tennis_api.history()
        table = build_ratings(hist)

        def build():
            probs = predict_upcoming(table, a_id, b_id, None)
            return probs

        probs = await asyncio.to_thread(build)
        ra = table.players.get(a_id)
        rb = table.players.get(b_id)
        if not probs:
            note = ""
            if cand_a[0][1] != cand_a[0][1].strip() or len(cand_a) > 1:
                note = ""
            extra = ""
            if len(cand_a) > 1:
                extra += "\n(فيه أكتر من لاعب بالاسم ده: " + ", ".join(c[1] for c in cand_a[1:3]) + ")"
            await update.message.reply_text(
                f"🎾 {a_name} × {b_name}\n\n"
                f"لقيتهم في السجل بس مفيش بيانات كافية للتوقع: "
                f"{a_name} عنده {ra.matches if ra else 0} مباراة و{b_name} عنده {rb.matches if rb else 0} مباراة "
                f"(الحد الأدنى {MIN_MATCHES_FOR_PREDICTION} مباريات).{extra}"
            )
            return

        note = publisher.tennis_sample_note(
            ra.matches if ra else 0, rb.matches if rb else 0
        )
        card = await asyncio.to_thread(
            publisher.build_tennis_analysis_card, a_name, b_name, probs, len(hist), note
        )
        caption = (
            f"🎾 <b>LEO PREDICT</b> — تحليل تنس\n"
            f"<b>{html.escape(a_name)} × {html.escape(b_name)}</b>\n\n"
            f"فوز {html.escape(a_name)}: <b>{probs['a']*100:.0f}%</b> · "
            f"فوز {html.escape(b_name)}: <b>{probs['b']*100:.0f}%</b>\n"
            f"تصنيف إيلو: {(ra.blended(None) if ra else 0):.0f} — {(rb.blended(None) if rb else 0):.0f}\n"
            + (f"\n⚠️ <b>{html.escape(note)}</b> — التوقع ده أقل ثقة.\n" if note else "\n")
            + "تحليل احتمالي — مش نصيحة مالية ولا مراهنات."
        )
        if card:
            await send_prediction_card(update, card, caption)
        else:
            await update.message.reply_text(caption, parse_mode=ParseMode.HTML)
    except Exception as exc:
        store.log("error", f"تحليل تنس فشل: {exc}", "bot")
        await update.message.reply_text("حصل خطأ في تحليل التنس، جرّب تاني.")


async def analyze(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args
    if not args or "vs" not in " ".join(args).lower():
        await update.message.reply_text(
            "اكتب المباراة بالشكل ده:\n/analyze ليفربول vs مانشستر سيتي"
        )
        return
    text = " ".join(args)
    home = away = ""
    for sep in (" vs ", " VS ", " Vs ", " vs. ", " Vs. ", " ضد "):
        if sep in text:
            home, away = text.split(sep, 1)
            break
    if not home or not away:
        await update.message.reply_text("الصيغة: /analyze ليفربول vs مانشستر سيتي")
        return

    from services import detect as sport_detect

    sport = sport_detect.detect_sport(home, away)
    if sport == "tennis":
        await analyze_tennis(update, home, away)
        return

    result = predictor.analyze(home, away)
    if not result:
        await update.message.reply_text(
            f"مفيش بيانات كافية لـ«{home}» و«{away}» — لا في الكورة ولا في التنس، فمش هطلع توقع."
        )
        return
    probs = result["probs"]
    pick = max(probs, key=probs.get)
    pick_label = {"home": f"فوز {result['home_name']}", "draw": "تعادل", "away": f"فوز {result['away_name']}"}[pick]
    try:
        import asyncio

        card_path = await asyncio.to_thread(build_analysis_card, result)
        if card_path:
            caption = (
                f"👑 <b>LEO PREDICT</b> — {html.escape(result['league_name'])}\n"
                f"<b>{html.escape(result['home_name'])} × {html.escape(result['away_name'])}</b>\n\n"
                f"فوز صاحب الأرض: <b>\u200e{probs['home']*100:.0f}%\u200e</b> · تعادل: <b>\u200e{probs['draw']*100:.0f}%\u200e</b> · "
                f"فوز الضيف: <b>\u200e{probs['away']*100:.0f}%\u200e</b>\n"
                f"التوقع: <b>{html.escape(pick_label)}</b> (\u200e{probs[pick]*100:.0f}%\u200e)\n"
                f"الأهداف المتوقعة: {result['lambda_home']:.2f} — {result['lambda_away']:.2f}"
            )
            await send_prediction_card(update, card_path, caption)
            return
    except Exception as exc:
        store.log("error", f"كارت /analyze فشل: {exc}", "bot")
    await update.message.reply_text(
        f"👑 <b>LEO PREDICT</b> — {html.escape(result['league_name'])}\n"
        f"<b>{html.escape(result['home_name'])} × {html.escape(result['away_name'])}</b>\n\n"
        f"فوز صاحب الأرض: <b>{probs['home']*100:.0f}%</b>\n"
        f"تعادل: <b>{probs['draw']*100:.0f}%</b>\n"
        f"فوز الضيف: <b>{probs['away']*100:.0f}%</b>\n\n"
        f"التوقع: <b>{html.escape(pick_label)}</b> ({probs[pick]*100:.0f}%)\n"
        f"الأهداف المتوقعة: {result['lambda_home']:.2f} — {result['lambda_away']:.2f}\n\n"
        "تحليل احتمالي — مش نصيحة مالية ولا مراهنات.",
        parse_mode=ParseMode.HTML,
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    counts = store.count_fixtures()
    publish_state = "مفتوح" if store.get_setting("publish_enabled", "0") == "1" else "متوقف"
    auto_state = "مفتوح" if store.get_setting("auto_publish_enabled", "0") == "1" else "متوقف"
    review_state = "مطلوبة" if store.get_setting("review_required", "1") == "1" else "ملغية"
    pred_counts = store.prediction_counts()
    await update.message.reply_text(
        "📊 <b>حالة LEO PREDICT</b>\n\n"
        f"مباريات مخزنة: كورة {counts.get('football', 0)} · تنس {counts.get('tennis', 0)}\n"
        f"طلبات API-Football النهاردة: {store.api_requests_today()}/100\n"
        f"النشر: {publish_state} · النشر التلقائي: {auto_state} · المراجعة: {review_state}\n"
        f"التوقعات: {pred_counts}\n"
        f"التنس: {'متاح' if tennis_api.configured() else 'مش متظبط'}\n"
        f"آخر تشغيل: {store.get_setting('last_run') or '—'}\n"
        f"آخر خطأ: {html.escape(store.get_setting('last_error') or '—')[:200]}",
        parse_mode=ParseMode.HTML,
    )


async def backtest(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    summary = predictor.backtest_summary()
    if not summary:
        await update.message.reply_text("مفيش نتائج باكتست محفوظة.")
        return
    lines = ["📈 <b>باكتست حقيقي (walk-forward)</b>\n"]
    for lg in summary["leagues"]:
        lines.append(
            f"• {html.escape(lg['league'])}: {lg['accuracy']*100:.1f}% على {lg['n']} مباراة"
        )
    band = None
    for lg in summary["leagues"]:
        b = (lg.get("bands") or {}).get("0.60+")
        if b and b.get("n"):
            band = (band or 0)
    lines.append(f"\nالإجمالي: <b>{summary['accuracy']*100:.1f}%</b> على {summary['total_matches']} مباراة")
    lines.append("التفاصيل الكاملة في التقرير.")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


# ---------------------------------------------------------------------------
# أوامر الإدارة
# ---------------------------------------------------------------------------


def _settings_state() -> Dict[str, Any]:
    """حالة الإعدادات الحالية (من الريبو أولًا، وبعدين المحلي)."""
    remote = {}
    try:
        from services import repo_state

        remote = repo_state.read_settings() or {}
    except Exception:
        remote = {}
    if remote:
        for key in ("publish_enabled", "auto_publish_enabled", "review_required", "sport_filter"):
            if key in remote:
                store.set_setting(key, str(remote[key]))
        if "promo_active" in remote:
            store.sync_env_promo(config.PROMO_CODE, bool(remote["promo_active"]), config.PROMO_CODE_VALUE)
    return {
        "publish_enabled": store.get_setting("publish_enabled", "0"),
        "auto_publish_enabled": store.get_setting("auto_publish_enabled", "0"),
        "review_required": store.get_setting("review_required", "1"),
        "sport_filter": store.get_setting("sport_filter", "both"),
        "promo_active": store.get_setting("promo_active", "1") == "1",
    }


def _save_settings(state: Dict[str, Any]) -> bool:
    store.set_setting("publish_enabled", state["publish_enabled"])
    store.set_setting("auto_publish_enabled", state["auto_publish_enabled"])
    store.set_setting("review_required", state["review_required"])
    store.set_setting("sport_filter", state["sport_filter"])
    store.set_setting("promo_active", "1" if state["promo_active"] else "0")
    store.sync_env_promo(config.PROMO_CODE, state["promo_active"], config.PROMO_CODE_VALUE)
    try:
        from services import repo_state

        return repo_state.write_settings({**state, "updated_at": _now().isoformat()})
    except Exception:
        return False


def settings_panel(state: Dict[str, Any]) -> InlineKeyboardMarkup:
    on_off = lambda v: "🟢 مفتوح" if v == "1" else "🔴 متوقف"
    promo = ("🟢 " + (config.PROMO_CODE or "")) if state["promo_active"] else ("🔴 " + (config.PROMO_CODE or ""))
    rows = [
        [InlineKeyboardButton(f"النشر التلقائي: {on_off(state['auto_publish_enabled'])}", callback_data="set:auto")],
        [InlineKeyboardButton(f"النشر الأساسي: {on_off(state['publish_enabled'])}", callback_data="set:publish")],
        [InlineKeyboardButton(f"كود {config.PROMO_CODE}: {promo}", callback_data="set:promo")],
        [
            InlineKeyboardButton(("✅ " if state["sport_filter"] == "football" else "") + "كورة", callback_data="set:sport:football"),
            InlineKeyboardButton(("✅ " if state["sport_filter"] == "tennis" else "") + "تنس", callback_data="set:sport:tennis"),
            InlineKeyboardButton(("✅ " if state["sport_filter"] == "both" else "") + "الاتنين", callback_data="set:sport:both"),
        ],
        [InlineKeyboardButton("📊 دقة التوقعات السابقة", callback_data="set:accuracy")],
    ]
    return InlineKeyboardMarkup(rows)


def settings_text(state: Dict[str, Any]) -> str:
    from services import promo
    sport = {"both": "كورة + تنس", "football": "كورة بس", "tennis": "تنس بس"}.get(state["sport_filter"], "كورة + تنس")
    return (
        "⚙️ <b>إعدادات LEO PREDICT</b>\n\n"
        f"النشر التلقائي: <b>{'مفتوح' if state['auto_publish_enabled'] == '1' else 'متوقف'}</b>\n"
        f"النشر الأساسي: <b>{'مفتوح' if state['publish_enabled'] == '1' else 'متوقف'}</b>\n"
        f"{html.escape(promo.settings_line())}\n"
        f"الرياضة: <b>{sport}</b>\n\n"
        "أي تغيير بيتحفظ في الريبو والبوت بيطبّقه في الدورة الجاية (خلال دقيقة)."
    )


def accuracy_text() -> str:
    report = store.accuracy_report(limit=15)
    if not report["graded"]:
        try:
            from services import repo_state

            remote = repo_state.read_predictions_log() or {}
            if remote.get("items"):
                items = [i for i in remote["items"] if i.get("hit") is not None]
                if items:
                    report = {
                        "items": remote["items"],
                        "graded": len(items),
                        "hits": sum(1 for i in items if i.get("hit")),
                        "accuracy": sum(1 for i in items if i.get("hit")) / len(items),
                        "pending": len(remote["items"]) - len(items),
                    }
        except Exception:
            pass
    if not report["graded"]:
        return "📊 <b>دقة التوقعات</b>\n\nمفيش بيانات كفاية — لسه مفيش توقعات منشورة انتهت مبارياتها."
    lines = [f"📊 <b>دقة التوقعات المنشورة</b>\n{report['hits']} صح من {report['graded']} مباراة ({report['accuracy']*100:.1f}%)\n"]
    for r in report["items"][:10]:
        if r["hit"] is None:
            continue
        mark = "✅" if r["hit"] else "❌"
        score = f"{r['home_goals']}-{r['away_goals']}"
        lines.append(f"{mark} {html.escape(r['home_name'])} × {html.escape(r['away_name'])} — {score}")
    return "\n".join(lines)


async def save_logo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """أي صورة/ملف صورة يتبعت للبوت = لوجو LEO PREDICT → assets/logo.png في الريبو."""
    msg = update.message
    if not msg:
        return
    file_id = None
    if msg.photo:
        file_id = msg.photo[-1].file_id
    elif msg.document and (msg.document.mime_type or "").startswith("image/"):
        file_id = msg.document.file_id
    if not file_id:
        return
    try:
        tg_file = await context.bot.get_file(file_id)
        data = bytes(await tg_file.download_as_bytearray())
        os.makedirs(os.path.join(config.BASE_DIR, "assets"), exist_ok=True)
        with open(os.path.join(config.BASE_DIR, "assets", "logo.png"), "wb") as fh:
            fh.write(data)
        from services import repo_state

        ok = repo_state.put_binary("assets/logo.png", data, "assets: logo from user")
        from cards import render as cards_render

        cards_render._LOGO_CACHE["img"] = None  # نعيد تحميل اللوجو
        await msg.reply_text(
            ("✅ اللوجو اتسجل في الريبو — الكروت الجاية هتطلع بيه في الهيدر." if ok else
             "✅ اللوجو اتحفظ محليًا، لكن الرفع للريبو فشل."),
        )
    except Exception as exc:
        store.log("error", f"حفظ اللوجو فشل: {exc}", "bot")
        await msg.reply_text("تعذّر حفظ الصورة، جرّب تبعتها كملف.")


async def settings_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    state = _settings_state()
    await update.message.reply_text(settings_text(state), parse_mode=ParseMode.HTML, reply_markup=settings_panel(state))


async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    data = query.data or ""
    state = _settings_state()
    if data == "set:auto":
        state["auto_publish_enabled"] = "0" if state["auto_publish_enabled"] == "1" else "1"
    elif data == "set:publish":
        state["publish_enabled"] = "0" if state["publish_enabled"] == "1" else "1"
    elif data == "set:promo":
        state["promo_active"] = not state["promo_active"]
    elif data.startswith("set:sport:"):
        state["sport_filter"] = data.split(":")[-1]
    elif data == "set:accuracy":
        await query.answer()
        await query.edit_message_text(accuracy_text(), parse_mode=ParseMode.HTML, reply_markup=settings_panel(state))
        return

    ok = _save_settings(state)
    await query.answer("اتحفظ" if ok else "اتحفظ محليًا (الريبو مش متاح)")
    await query.edit_message_text(
        settings_text(state) + ("\n\n✅ اتزامن مع الريبو" if ok else "\n\n⚠️ الحفظ في الريبو فشل"),
        parse_mode=ParseMode.HTML,
        reply_markup=settings_panel(state),
    )
    store.log("info", f"settings change: {data} → {state}", "bot")


async def admin_generate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("الأمر ده للإدارة بس.")
        return
    day = _now().strftime("%Y-%m-%d")
    res = predictor.build_for_date(day)
    store.set_setting("last_run", f"{_now().isoformat()} (generate)")
    await update.message.reply_text(
        f"توليد توقعات {day}: {res.get('created', 0)} توقع، متخطى {res.get('skipped', 0)}.\n"
        f"{res.get('reason','')}"
    )


async def admin_publish(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("الأمر ده للإدارة بس.")
        return
    res = publisher.publish_pending()
    await update.message.reply_text(f"تم نشر {res.get('sent',0)} توقع. فشل: {len(res.get('failed',[]))}")


async def admin_pause(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("الأمر ده للإدارة بس.")
        return
    store.set_setting("publish_enabled", "0")
    await update.message.reply_text("⏸ النشر اتوقف.")


async def admin_resume(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("الأمر ده للإدارة بس.")
        return
    store.set_setting("publish_enabled", "1")
    await update.message.reply_text("▶️ النشر اتفتح.")


async def admin_queue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("الأمر ده للإدارة بس.")
        return
    rows = store.predictions_by_status("draft", limit=20)
    if not rows:
        await update.message.reply_text("مفيش توقعات في انتظار المراجعة.")
        return
    lines = ["🗂 <b>في انتظار المراجعة</b>\n"]
    for r in rows:
        lines.append(f"#{r['id']} {html.escape(r['home_name'])} × {html.escape(r['away_name'])} — "
                     f"{round(r['pick_confidence']*100)}%")
    lines.append("\nللموافقة: /approve رقم_التوقع")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def admin_approve(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("الأمر ده للإدارة بس.")
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("اكتب رقم التوقع: /approve 12")
        return
    pred_id = int(context.args[0])
    store.set_prediction_status(pred_id, "approved")
    await update.message.reply_text(f"✅ التوقع #{pred_id} اتعتمد. للنشر: /publish")


async def admin_promo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("الأمر ده للإدارة بس.")
        return
    args = context.args or []
    if not args or args[0] == "list":
        rows = store.list_promos()
        if not rows:
            await update.message.reply_text("مفيش أكواد. لإنشاء كود: /promo new CODE 20")
            return
        lines = ["🎟 <b>الأكواد</b>\n"]
        for r in rows[:20]:
            state = "مفعّل" if r["active"] else "موقوف"
            hidden = " · مخفي" if r["hidden"] else ""
            lines.append(f"• <code>{html.escape(r['code'])}</code> — {r['kind']} {r['value']:g} · {state}{hidden} · استُخدم {r['uses']}")
        await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)
        return
    if args[0] == "new" and len(args) >= 2:
        code = args[1]
        value = float(args[2]) if len(args) > 2 else 0
        store.create_promo(code, "percent", value)
        await update.message.reply_text(f"✅ الكود {code} اتعمل بقيمة {value:g}%.")
        return
    await update.message.reply_text("استخدم: /promo list أو /promo new CODE 20")


async def log_update(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """يسجل كل رسالة داخلة (مين + إيه) في اللوج وقاعدة البيانات — إثبات تشغيل حقيقي."""
    try:
        u = update.effective_user
        msg = update.effective_message
        text = (msg.text if msg else "") or ""
        logger.info("UPDATE from %s (%s): %s", getattr(u, "username", None), getattr(u, "id", None), text[:120])
        store.log("info", f"update user={getattr(u,'id',None)} text={text[:200]}", "bot")
        heartbeat.note_update(getattr(u, "id", None), text)
    except Exception:
        pass


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.message.text or ""
    if text == "📅 مباريات اليوم":
        await today(update, context)
    elif text == "⚽ كرة القدم":
        await football(update, context)
    elif text == "🎾 التنس":
        await tennis(update, context)
    elif text == "📊 حالة البوت":
        await status(update, context)
    elif text == "⚙️ الإعدادات":
        await settings_cmd(update, context)
    elif text == "📈 أرقام الباكست":
        await backtest(update, context)
    elif text == "ℹ️ المساعدة":
        await help_cmd(update, context)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("خطأ غير متوقع", exc_info=context.error)
    store.log("error", f"{type(context.error).__name__}: {context.error}", "bot")
    heartbeat.note_error(f"{type(context.error).__name__}: {context.error}")


def build_application() -> Application:
    if not config.BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN غير مضبوط")
    app = Application.builder().token(config.BOT_TOKEN).build()
    app.add_handler(MessageHandler(filters.ALL, log_update), group=-1)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("today", today))
    app.add_handler(CommandHandler("football", football))
    app.add_handler(CommandHandler("tennis", tennis))
    app.add_handler(CommandHandler("analyze", analyze))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("backtest", backtest))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, save_logo), group=-2)
    app.add_handler(CommandHandler("settings", settings_cmd))
    app.add_handler(CallbackQueryHandler(settings_callback, pattern=r"^set:"))
    app.add_handler(CommandHandler("generate", admin_generate))
    app.add_handler(CommandHandler("publish", admin_publish))
    app.add_handler(CommandHandler("pause", admin_pause))
    app.add_handler(CommandHandler("resume", admin_resume))
    app.add_handler(CommandHandler("queue", admin_queue))
    app.add_handler(CommandHandler("approve", admin_approve))
    app.add_handler(CommandHandler("promo", admin_promo))
    app.add_handler(CallbackQueryHandler(league_callback, pattern=r"^lg:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, menu))
    app.add_error_handler(error_handler)
    return app


def assert_single_poller() -> None:
    """يمنع تشغيل نسختين polling على نفس التوكن (تليجرام بيرجع 409 Conflict)."""
    import requests

    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{config.BOT_TOKEN}/getUpdates",
            data={"timeout": 0, "limit": 1, "offset": -1},
            timeout=20,
        ).json()
    except Exception as exc:
        logger.warning("تعذّر فحص النسخة المزدوجة: %s", exc)
        return
    if not resp.get("ok") and resp.get("error_code") == 409:
        store.log("error", "فيه نسخة poller تانية شغالة على نفس التوكن — تم إيقاف النسخة دي", "bot")
        raise SystemExit("نسخة poller تانية شغالة على نفس التوكن (409 Conflict) — البوت هيتوقف هنا.")


def _prefetch_today() -> None:
    """يجهّز مباريات اليوم في الخلفية عند التشغيل عشان /today ترد فورًا."""
    import threading

    def worker() -> None:
        try:
            day = _now().strftime("%Y-%m-%d")
            res = predictor.build_for_date(day)
            logger.info("prefetch %s: %s", day, res)
        except Exception as exc:  # pragma: no cover
            logger.warning("prefetch failed: %s", exc)

    threading.Thread(target=worker, name="prefetch", daemon=True).start()


def main() -> None:
    store.init_db()
    try:
        store.sync_env_promo(config.PROMO_CODE, config.PROMO_CODE_ACTIVE, config.PROMO_CODE_VALUE)
    except Exception as exc:
        logger.warning("مزامنة الكود الترويجي: %s", exc)
    try:
        from services import state_db

        n = state_db.import_state()
        if n:
            store.log("info", f"استيراد حالة محفوظة: {n} صف", "bot")
            print(f"imported {n} state rows")
    except Exception as exc:
        print("state import failed:", exc)
    assert_single_poller()
    heartbeat.start(interval_seconds=60)
    _prefetch_today()
    _start_auto_publisher()
    store.log("info", "بدء تشغيل البوت", "bot")
    app = build_application()
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=False)


if __name__ == "__main__":
    main()

AUTO_PUBLISH_INTERVAL_MIN = 30


def _start_auto_publisher() -> None:
    """دورة نشر تلقائي كل ٣٠ دقيقة — الحدود اليومية وساعات الهدوء جوه الدالة نفسها."""
    import threading
    import time as _time

    from services import publisher

    def worker() -> None:
        while True:
            try:
                out = publisher.auto_publish_due()
                if not out.get("skipped"):
                    logger.info("نشر تلقائي: %s", out)
            except Exception as exc:  # pragma: no cover
                logger.warning("فشل دورة النشر التلقائي: %s", exc)
                store.log("error", f"دورة النشر التلقائي: {exc}", "publisher")
            _time.sleep(AUTO_PUBLISH_INTERVAL_MIN * 60)

    threading.Thread(target=worker, name="auto-publish", daemon=True).start()

