"""النشر على تليجرام — عبر Bot API مباشرة، عشان يشتغل من البوت ومن الداشبورد.

- مفيش نشر إلا لو النشر مفتوح (settings.publish_enabled) والتوقع معتمد (approved).
- الكارت بيتولد من بيانات حقيقية، والنص بيلخص الاحتمالات.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests

import config
from cards.render import render_football_card, render_tennis_card
from services import leagues, logos, team_names
from data import store

API = "https://api.telegram.org/bot{token}/{method}"
CARD_DIR = os.path.join(config.BASE_DIR, "data", "cards")
os.makedirs(CARD_DIR, exist_ok=True)


def _call(method: str, data: Optional[Dict[str, Any]] = None, files: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not config.BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN غير مضبوط")
    resp = requests.post(API.format(token=config.BOT_TOKEN, method=method), data=data or {}, files=files, timeout=60)
    payload = resp.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram {method} فشل: {payload.get('description')}")
    return payload.get("result", {})


_AR_MONTHS = {1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو",
              7: "يوليو", 8: "أغسطس", 9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر"}


def _kickoff_text(iso: Optional[str]) -> str:
    """تاريخ ووقت المباراة بتوقيت القاهرة وبشكل عربي مقروء.

    لو المصدر مش عارف وقت المباراة (زي المصدر البديل openfootball) بنكتب التاريخ
    بس من غير ساعة — ممنوع نطلع ساعة مخترعة.
    """
    if not iso:
        return ""
    try:
        # ٢٤ ساعة بأرقام عربية (19:30) — قرار المستخدم
        def _ar_num(v, width=2):
            return "".join("٠١٢٣٤٥٦٧٨٩"[int(c)] for c in str(v).zfill(width))

        raw = str(iso)
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:  # وقت من غير منطقة زمنية = UTC، مش توقيت الجهاز
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(config.TZ)
        date_part = f"{_ar_num(dt.day)} {_AR_MONTHS[dt.month]} {_ar_num(dt.year, 4)}"
        if "T" not in raw:
            return date_part
        return f"{date_part} · {_ar_num(dt.hour)}:{_ar_num(dt.minute)}"
    except Exception:
        return iso[:16].replace("T", " ")


LEAGUE_AR = {
    "segunda división": "الدرجة الثانية الإسبانية",
    "segunda division": "الدرجة الثانية الإسبانية",
    "la liga": "الدوري الإسباني",
    "premier league": "الدوري الإنجليزي",
    "bundesliga": "الدوري الألماني",
    "serie a": "الدوري الإيطالي",
    "ligue 1": "الدوري الفرنسي",
    "coupe de france": "كأس فرنسا",
    "championship": "دوري البطولة الإنجليزي",
    "süper lig": "الدوري التركي",
    "caf champions league": "دوري أبطال أفريقيا",
    "primera división rfef": "الدرجة الأولى الإسبانية",
    "primera division rfef": "الدرجة الأولى الإسبانية",
    "segunda división rfef": "الدرجة الثانية الإسبانية",
    "segunda division rfef": "الدرجة الثانية الإسبانية",
    "tercera división rfef": "الدرجة الثالثة الإسبانية",
    "tercera division rfef": "الدرجة الثالثة الإسبانية",
    "j1 league": "الدوري الياباني",
    "liga mx": "الدوري المكسيكي",
    "major league soccer": "الدوري الأمريكي",
    "pro league": "الدوري البلجيكي",
    "division di honor": "دوري الشرف",
    "trofeo de campeones de la superliga": "كأس السوبر الأرجنتيني",
    "premiership": "الدوري الاسكتلندي",
    "league one": "الدرجة الأولى الإنجليزي",
    "league two": "الدرجة الثانية الإنجليزي"
}


def league_arabic(name: Optional[str]) -> str:
    """اسم الدوري بالعربي لو معروف، وإلا نطق صوتي عربي."""
    if not name:
        return ""
    from services.team_names import _translit

    key = " ".join((name or "").strip().lower().split())
    if key in LEAGUE_AR:
        return LEAGUE_AR[key]
    return _translit(name)


def _fmt_pct(value: Optional[float]) -> str:
    """نسبة مئوية بعلامات LTR عشان تليجرام ما يقلبهاش في سياق عربي."""
    return f"\u200e{round((value or 0) * 100)}%\u200e"


def _pick_label(pick: str, home: str, away: str) -> str:
    return {"home": f"فوز {home}", "draw": "تعادل", "away": f"فوز {away}"}.get(pick, pick)


def _no_stats(pred: Dict[str, Any]) -> bool:
    return pred.get("p_home") is None and pred.get("p_away") is None


def pct_triple(pred: Dict[str, Any]):
    """النسب المعروضة كأعداد صحيحة مجموعها ١٠٠ بالظبط (largest remainder)."""
    vals = [float(pred.get("p_home") or 0), float(pred.get("p_draw") or 0), float(pred.get("p_away") or 0)]
    total = sum(vals) or 1.0
    raw = [v / total * 100 for v in vals]
    floors = [int(x) for x in raw]
    rem = 100 - sum(floors)
    order = sorted(range(3), key=lambda i: raw[i] - floors[i], reverse=True)
    for i in order[: max(rem, 0)]:
        floors[i] += 1
    return floors


CONF_HIGH = 60
CONF_MID = 50


def confidence(pred: Dict[str, Any]) -> Dict[str, Any]:
    """درجة الثقة من أعلى نسبة معروضة على الكارت.

    الحدود من باكتست المحرك نفسه (walk-forward 2022-2024، 5784 مباراة):
    60%+ دقتها 69% · 50-59% دقتها 55% · أقل من 50% دقتها 43%.
    """
    if _no_stats(pred):
        return {"tier": "", "name": "", "top": 0, "label": ""}
    ph, pd, pa = pct_triple(pred)
    top = max(ph, pd, pa)
    if top >= CONF_HIGH:
        tier, name = "high", "عالية"
    elif top >= CONF_MID:
        tier, name = "mid", "متوسطة"
    else:
        tier, name = "low", "منخفضة"
    pct = _fmt_pct(top / 100.0)  # علامات LTR عشان النسبة ما تتقلبش في السياق العربي
    return {"tier": tier, "name": name, "top": top, "label": f"درجة الثقة: {name} ({pct})"}


def caption_for(pred: Dict[str, Any]) -> str:
    """قالب الكابشن المعتمد من المستخدم — نفس الترتيب حرفيًا لكل كارت."""
    home_raw = pred.get("home_name") or ""
    away_raw = pred.get("away_name") or ""
    home = team_names.arabic(home_raw)
    away = team_names.arabic(away_raw)
    is_tennis = str(pred.get("sport") or "") == "tennis"
    lines = [
        f"👑 LEO PREDICT — {league_arabic(pred.get('league_name')) or 'تحليل'}",
        f"{home} × {away}",
        "",
    ]
    if _no_stats(pred):
        lines.append("بيانات غير كافية — مفيش نسب لهذا الماتش")
        try:
            from services import promo

            line = promo.short_line()
            if line:
                lines += ["", line]
        except Exception:
            pass
        return "\n".join(lines)
    if is_tennis:
        lines += [
            f"فوز {home}: {_fmt_pct(pred.get('p_home'))}",
            f"فوز {away}: {_fmt_pct(pred.get('p_away'))}",
            "",
            f"التوقع: {_pick_label(pred.get('pick', ''), home, away)} ({_fmt_pct(pred.get('pick_confidence'))})",
        ]
        elo_a, elo_b = _tennis_elos(home_raw, away_raw)
        if elo_a or elo_b:
            lines.append(f"تصنيف إيلو: {elo_a:.0f} — {elo_b:.0f}" if (elo_a and elo_b) else f"تصنيف إيلو: {elo_a or elo_b:.0f}")
    else:
        ph, pd, pa = pct_triple(pred)
        lines += [
            f"فوز {home}: {ph}%",
            f"تعادل: {pd}%",
            f"فوز {away}: {pa}%",
            "",
            f"التوقع: {_pick_label(pred.get('pick', ''), home, away)} ({_fmt_pct(pred.get('pick_confidence'))})",
            confidence(pred)["label"] + (" — تحليل احتمالي، مش ترشيح قوي"
                                         if confidence(pred)["tier"] == "low" else ""),
            f"الأهداف المتوقعة: {pred.get('lambda_home') or 0:.2f} — {pred.get('lambda_away') or 0:.2f}",
        ]

    try:
        from services import promo

        line = promo.short_line()
        if line:
            lines += ["", line]
    except Exception:
        pass
    return "\n".join(lines)


def _tennis_elos(player_a: str, player_b: str):
    """تصنيف إيلو الحقيقي للاعبين من سجل المباريات المخزون (لو متاح)."""
    try:
        from data import tennis_api
        from engines.tennis import build_ratings

        hist = tennis_api.history()
        table = build_ratings(hist)
        names = {}
        for m in hist:
            names[(m.get("winner_name") or "").lower()] = m.get("winner_id")
            names[(m.get("loser_name") or "").lower()] = m.get("loser_id")
        a_id = names.get((player_a or "").lower())
        b_id = names.get((player_b or "").lower())
        ra = table.players[a_id].blended(None) if a_id in table.players else None
        rb = table.players[b_id].blended(None) if b_id in table.players else None
        return ra, rb
    except Exception:
        return None, None


def build_card(pred: Dict[str, Any]) -> str:
    """يبني كارت PNG ويحفظه، ويرجع المسار."""
    path = os.path.join(CARD_DIR, f"pred_{pred['id']}.png")
    fixture = store.get_fixture(pred.get("fixture_id")) or {}
    home_badge = logos.football_logo(pred.get("home_id") or fixture.get("home_id")) if pred.get("sport") == "football" else None
    away_badge = logos.football_logo(pred.get("away_id") or fixture.get("away_id")) if pred.get("sport") == "football" else None
    if pred.get("sport") == "football" and not (home_badge and away_badge):
        try:
            import json as _json

            raw = fixture.get("raw") or "{}"
            data = _json.loads(raw) if isinstance(raw, str) else (raw or {})
            home_badge = home_badge or logos.logo_from_url(data.get("strHomeTeamBadge"))
            away_badge = away_badge or logos.logo_from_url(data.get("strAwayTeamBadge"))
        except Exception:
            pass
    try:
        from services import promo

        promo_text = promo.card_line()
    except Exception:
        promo_text = ""

    if pred.get("sport") == "tennis":
        elo_a, elo_b = _tennis_elos(pred.get("home_name", ""), pred.get("away_name", ""))
        png = render_tennis_card(
            tournament=pred.get("league_name") or "",
            surface=(store.get_fixture(pred.get("fixture_id")) or {}).get("raw_surface") or "",
            player_a=pred.get("home_name", ""),
            player_b=pred.get("away_name", ""),
            a_badge=logos.player_photo(pred.get("home_name", "")),
            b_badge=logos.player_photo(pred.get("away_name", "")),
            match_time_text=_kickoff_text(pred.get("kickoff")),
            probs={"a": pred.get("p_home") or 0, "b": pred.get("p_away") or 0},
            elo_a=elo_a or 0, elo_b=elo_b or 0,
            promo_text=promo_text,
            small_sample=tennis_sample_note(
                (store.get_fixture(pred.get("fixture_id")) or {}).get("home_matches") or 0,
                (store.get_fixture(pred.get("fixture_id")) or {}).get("away_matches") or 0,
            )
            if pred.get("sport") == "tennis"
            else "",
        )
    else:
        card_kwargs = dict(
            league_name=league_arabic(pred.get("league_name")),
            home_name=team_names.arabic(pred.get("home_name") or ""),
            away_name=team_names.arabic(pred.get("away_name") or ""),
            kickoff_text=_kickoff_text(pred.get("kickoff")),
            probs=({"home": pct_triple(pred)[0] / 100, "draw": pct_triple(pred)[1] / 100,
                    "away": pct_triple(pred)[2] / 100} if not _no_stats(pred) else
                   {"home": 0, "draw": 0, "away": 0}),
            pcts=tuple(pct_triple(pred)) if not _no_stats(pred) else None,
            lambda_home=pred.get("lambda_home") or 0,
            lambda_away=pred.get("lambda_away") or 0,
            home_badge=home_badge,
            away_badge=away_badge,
            data_note=pred.get("data_note") or "",
            confidence_label=confidence(pred)["label"],
            confidence_tier=confidence(pred)["tier"],
            promo_text=promo_text,
            no_stats=_no_stats(pred),
        )
        # الكارت على قالب مينا الجديد (render_template_v3) — وأي خطأ بيرجع للقالب
        # المعتمد القديم (render_template) وبعده للستايل القديم، بدل ما الكارت يفشل.
        # سطر البونص بيجي من services/promo.card_line (كود + نسبة من الإعدادات).
        try:
            from cards.render_template_v3 import render_template_v3_card

            png = render_template_v3_card(**card_kwargs)
        except Exception as exc:
            # رجوع صامت ممنوع: لازم يبان في اللوج إن القالب الجديد فشل وليه
            store.log("error", f"render_template_v3 فشل ({type(exc).__name__}: {exc}) — رجوع للقالب القديم", "cards")
            try:
                from cards.render_template import render_template_card

                png = render_template_card(**card_kwargs)
            except Exception as exc2:
                store.log("error", f"render_template فشل ({type(exc2).__name__}: {exc2}) — رجوع للستايل القديم", "cards")
                png = render_football_card(**card_kwargs)
    with open(path, "wb") as fh:
        fh.write(png)
    return path


def build_markets_card(pred: Dict[str, Any], path: Optional[str] = None) -> str:
    """كارت الأسواق: نفس قالب مينا بالحرف، والصفوف التلاتة بتاعة النسب بتتعرض
    فيها أسواق تانية (فرصة مزدوجة / أكثر من ٢.٥ هدف / الفريقين يسجلوا).
    مفيش أي تغيير في القالب ولا في أماكن العناصر.
    """
    from cards.render_template_v3 import render_template_v3_card
    from services import markets, promo

    fixture = store.get_fixture(pred.get("fixture_id")) or {}
    league_id = fixture.get("league_id") or pred.get("league_id")
    mk = markets.markets(pred.get("lambda_home") or 0, pred.get("lambda_away") or 0, 0.0, league_id)
    if not mk:
        raise RuntimeError("مفيش أرقام كفاية لأسواق الماتش")
    home_ar = team_names.arabic(pred.get("home_name") or "")
    away_ar = team_names.arabic(pred.get("away_name") or "")
    rows = markets.pick_markets(mk, home_ar, away_ar)
    home_badge = logos.football_logo(pred.get("home_id")) if pred.get("sport") == "football" else None
    away_badge = logos.football_logo(pred.get("away_id")) if pred.get("sport") == "football" else None
    try:
        promo_text = promo.card_line()
    except Exception:
        promo_text = ""
    png = render_template_v3_card(
        league_name=league_arabic(pred.get("league_name")),
        home_name=home_ar,
        away_name=away_ar,
        kickoff_text=_kickoff_text(pred.get("kickoff")),
        probs={"home": pct_triple(pred)[0] / 100, "draw": pct_triple(pred)[1] / 100,
               "away": pct_triple(pred)[2] / 100},
        lambda_home=pred.get("lambda_home") or 0,
        lambda_away=pred.get("lambda_away") or 0,
        home_badge=home_badge,
        away_badge=away_badge,
        promo_text=promo_text,
        rows3=rows,
    )
    path = path or os.path.join(CARD_DIR, f"markets_{pred.get('id')}.png")
    with open(path, "wb") as fh:
        fh.write(png)
    return path


def publish(pred_id: int, chat_id: Optional[str] = None, auto: bool = False) -> Dict[str, Any]:
    """ينشر توقع واحد بعد التأكد من الحالة والإعدادات.

    auto=True: دورة النشر التلقائي (قرار المستخدم: الكروت المهمة تتنشر قبل الماتش بساعتين
    من غير مراجعة يدوية) — فبتتخطى شرط المراجعة بس، وكل الفحوص التانية زي ما هي.
    """
    pred = store.get_prediction(pred_id)
    if not pred:
        return {"ok": False, "error": "التوقع غير موجود"}
    if store.get_setting("publish_enabled", "0") != "1":
        return {"ok": False, "error": "النشر متوقف من لوحة التحكم"}
    if (not auto) and store.get_setting("review_required", "1") == "1" and pred["status"] not in ("approved",):
        return {"ok": False, "error": "التوقع محتاج موافقة قبل النشر (المراجعة مطلوبة)"}

    target = chat_id or config.CHANNEL_ID
    if not target:
        return {"ok": False, "error": "مفيش قناة نشر متظبطة (TELEGRAM_CHANNEL_ID)"}

    if not has_badges(pred):
        store.set_prediction_status(pred_id, "skipped")
        return {"ok": False, "error": "شعار فريق ناقص — الكارت مش هينشر"}

    if _no_stats(pred):
        # قرار المستخدم: الكارت من غير نسب مينشرش — الفاضي أسوأ من مفيش كارت.
        return {"ok": False, "error": "كارت بدون نسب — مش هينشر"}

    if store.is_published(pred.get("fixture_id") or ""):
        store.set_prediction_status(pred_id, "published")
        return {"ok": False, "error": "already published (database)", "already_published": True}

    try:
        from services import repo_state

        published = set((repo_state.read_published() or {}).get("fixtures") or [])
        if pred.get("fixture_id") in published:
            store.set_prediction_status(pred_id, "published")
            return {"ok": False, "error": "المباراة دي اتنشرت قبل كده (سجل الريبو)", "already_published": True}
    except Exception:
        pass

    try:
        min_conf = float(store.get_setting("min_confidence", "0") or 0)
    except Exception:
        min_conf = 0.0
    if min_conf > 0 and not _no_stats(pred) and confidence(pred)["top"] < min_conf:
        store.set_prediction_status(pred_id, "skipped")
        return {"ok": False, "error": f"ثقة منخفضة ({confidence(pred)['top']}% < {min_conf:.0f}%) — مش هينشر كتوقع",
                "low_confidence": True}

    card_path = build_card(pred)
    try:
        with open(card_path, "rb") as fh:
            result = _call(
                "sendPhoto",
                data={"chat_id": target, "caption": caption_for(pred), "parse_mode": "HTML"},
                files={"photo": fh},
            )
    except Exception as exc:  # فشل شبكة/تيليجرام: نرجّع خطأ بدل ما نكسر الدفعة
        store.log("error", f"فشل إرسال توقع #{pred_id}: {exc}", "publisher")
        return {"ok": False, "error": f"send failed: {exc}"}
    store.set_prediction_status(
        pred_id, "published",
        published_at=datetime.utcnow().isoformat(),
        channel_message_id=result.get("message_id"),
        card_path=card_path,
    )
    store.mark_published_db(pred.get("fixture_id") or "", result.get("message_id"), str(target))
    try:
        from services import repo_state

        repo_state.mark_published(pred.get("fixture_id") or "")
    except Exception:
        pass
    store.log("info", f"نشر توقع #{pred_id} على {target}", "publisher")
    return {"ok": True, "message_id": result.get("message_id"), "card": card_path}


def publish_pending(chat_id: Optional[str] = None) -> Dict[str, Any]:
    pending = store.predictions_by_status("approved", limit=50)
    sent, failed = 0, []
    for pred in pending:
        try:
            res = publish(pred["id"], chat_id=chat_id, auto=True)
            if res.get("ok"):
                sent += 1
            else:
                failed.append(res.get("error"))
        except Exception as exc:  # pragma: no cover
            failed.append(str(exc))
            store.log("error", f"فشل نشر توقع #{pred['id']}: {exc}", "publisher")
    return {"ok": True, "sent": sent, "failed": failed}


def send_text(text: str, chat_id: Optional[str] = None) -> Dict[str, Any]:
    target = chat_id or config.CHANNEL_ID
    if not target:
        return {"ok": False, "error": "مفيش قناة"}
    result = _call("sendMessage", data={"chat_id": target, "text": text})
    return {"ok": True, "message_id": result.get("message_id")}


def tennis_sample_note(matches_a: int, matches_b: int) -> str:
    """سطر العينة الصغيرة (لو أي لاعب أقل من ٥ مباريات)."""
    low = min(matches_a or 0, matches_b or 0)
    if low >= 5:
        return ""
    return f"عينة صغيرة ({matches_a} و{matches_b} مباراة)"


DIGEST_TITLE = "مباريات بثقة منخفضة — تحليل احتمالي"
_AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"


def _clock(iso: Optional[str]) -> str:
    """ساعة الماتش بأرقام عربية (١٤:٣٠)."""
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:  # وقت من غير منطقة زمنية = UTC، مش توقيت الجهاز
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(config.TZ)
        hh = "".join(_AR_DIGITS[int(c)] for c in f"{dt.hour:02d}")
        mm = "".join(_AR_DIGITS[int(c)] for c in f"{dt.minute:02d}")
        return f"{hh}:{mm}"
    except Exception:
        return ""


def digest_lines(preds: List[Dict[str, Any]], title: str = DIGEST_TITLE) -> List[str]:
    """سطور الرسالة المجمّعة للمباريات اللي مش هتنزل كارت فردي."""
    lines = [f"📊 {title}",
             "الأرقام: فوز صاحب الأرض / تعادل / فوز الضيف",
             ""]
    for pred in preds:
        home = team_names.arabic(pred.get("home_name") or "")
        away = team_names.arabic(pred.get("away_name") or "")
        lg = league_arabic(pred.get("league_name"))
        ph, pd_, pa = pct_triple(pred)
        clock = _clock(pred.get("kickoff"))
        head = f"• {lg} — {home} × {away}" + (f" · {clock}" if clock else "")
        lines.append(head)
        lines.append("   \u200e%d%%\u200e / \u200e%d%%\u200e / \u200e%d%%\u200e" % (ph, pd_, pa))
    lines += ["", "الفرق بين الاحتمالات ضعيف — دي أرقام النموذج، مش ترشيحات قوية."]
    return lines


def _chunk(lines: List[str], limit: int = 3500) -> List[str]:
    chunks, cur = [], ""
    for line in lines:
        if cur and len(cur) + len(line) + 1 > limit:
            chunks.append(cur)
            cur = line
        else:
            cur = (cur + "\n" + line) if cur else line
    if cur:
        chunks.append(cur)
    return chunks


def send_digest(preds: List[Dict[str, Any]], chat_id: Optional[str] = None,
                title: str = DIGEST_TITLE) -> Dict[str, Any]:
    """رسالة واحدة مجمّعة بدل كروت فردية (قرار المستخدم: المنخفض يتجمّع)."""
    if not preds:
        return {"ok": True, "message_ids": [], "count": 0}
    target = chat_id or config.CHANNEL_ID
    if not target:
        return {"ok": False, "error": "مفيش قناة"}
    ids = []
    for chunk in _chunk(digest_lines(preds, title)):
        result = _call("sendMessage", data={"chat_id": target, "text": chunk,
                                            "disable_web_page_preview": True})
        ids.append(result.get("message_id"))
    return {"ok": True, "message_ids": ids, "count": len(preds)}


def build_tennis_analysis_card(player_a: str, player_b: str, probs: Dict[str, float], history_matches: int, small_sample: str = "") -> str:
    """كارت تنس لتحليل بالاسمين — نفس هوية الكروت (أسود/ذهبي) وبدون أي رقم مخترع."""
    from cards.render import render_tennis_card
    from data import tennis_api
    from engines.tennis import build_ratings

    elo_a, elo_b = _tennis_elos(player_a, player_b)
    png = render_tennis_card(
        tournament="تحليل مباشر",
        surface="كل الأرضيات",
        player_a=player_a,
        player_b=player_b,
        match_time_text=_kickoff_text(datetime.now(timezone.utc).isoformat()),
        probs={"a": probs["a"], "b": probs["b"]},
        elo_a=elo_a or 0,
        elo_b=elo_b or 0,
        data_note="",
        small_sample=small_sample or "",
    )
    out = os.path.join(CARD_DIR, f"tennis_analysis_{abs(hash((player_a, player_b))) % 100000}.png")
    os.makedirs(CARD_DIR, exist_ok=True)
    with open(out, "wb") as fh:
        fh.write(png)
    return out

# --- النشر التلقائي المنظّم -------------------------------------------------
# سياسة المستخدم: كارت لكل ماتش النهاردة (كورة + تنس)، مرتبين بوقت البداية،
# كل كارت قبل بداية الماتش بساعتين، من غير حد يومي، ومن غير دفعة كبيرة واحدة.
# اللي بياناته مش كافية أو شعاره ناقص يتخطى، ومفيش نشر مكرر لنفس الماتش.
QUIET_START_HOUR = 24      # 24 = ساعات الهدوء متقفلة (النشر شغال ٢٤ ساعة)
QUIET_END_HOUR = 24
PUBLISH_LEAD_HOURS = 2     # ينشر الكارت قبل بداية الماتش بساعتين
MAX_PER_CYCLE = 3          # أقصى عدد كروت في الدورة الواحدة (منع الدفعة الكبيرة)


def posts_today() -> int:
    """عدد البوستات المنشورة النهاردة (بتوقيت القاهرة)."""
    day = datetime.now(config.TZ).strftime("%Y-%m-%d")
    n = 0
    try:
        with store.connect() as con:
            rows = con.execute("SELECT published_at FROM published").fetchall()
    except Exception:
        return 0
    for row in rows:
        try:
            dt = datetime.fromisoformat(str(row["published_at"]))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt.astimezone(config.TZ).strftime("%Y-%m-%d") == day:
                n += 1
        except Exception:
            continue
    return n


def _has_enough_data(pred: Dict[str, Any]) -> bool:
    """هل فيه أرقام حقيقية تكفي لكارت؟ (ممنوع رقم وهمي)"""
    try:
        if (pred.get("pick_confidence") or 0) <= 0:
            return False
        if str(pred.get("sport") or "") == "tennis":
            return pred.get("p_home") is not None and pred.get("p_away") is not None
        return pred.get("p_home") is not None and pred.get("p_draw") is not None and pred.get("p_away") is not None
    except Exception:
        return False


def has_badges(pred: Dict[str, Any]) -> bool:
    """لازم شعار الفريقين موجود (مفيش كارت ناقص شعار)."""
    if str(pred.get("sport") or "") != "football":
        return True
    try:
        if logos.football_logo(pred.get("home_id")) and logos.football_logo(pred.get("away_id")):
            return True
    except Exception:
        pass
    try:
        fx = store.get_fixture(pred.get("fixture_id") or "") or {}
        raw = fx.get("raw") or "{}"
        import json as _json

        data = _json.loads(raw) if isinstance(raw, str) else (raw or {})
        return bool(data.get("strHomeTeamBadge")) and bool(data.get("strAwayTeamBadge"))
    except Exception:
        return False


def next_due() -> Optional[Dict[str, Any]]:
    """أقرب ماتش النهاردة مستحق النشر (قبل بدايته بساعتين) وشعاراته كاملة."""
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(hours=PUBLISH_LEAD_HOURS)
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")
    best = None
    best_kick = None
    for pred in store.predictions_by_status(None, limit=2000):
        if (pred.get("status") or "") in ("published", "skipped"):
            continue
        try:
            kickoff = datetime.fromisoformat(str(pred.get("kickoff")).replace("Z", "+00:00"))
        except Exception:
            continue
        if kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=timezone.utc)
        if not (now < kickoff <= horizon):
            continue
        if kickoff.astimezone(config.TZ).strftime("%Y-%m-%d") != today:
            continue
        if not _has_enough_data(pred):
            continue
        # فلتر المستخدم: الماتشات المهمة بس هي اللي تتنشر تلقائي
        if not leagues.is_important(pred.get("league_name"), pred.get("home_name"), pred.get("away_name")):
            continue
        if not has_badges(pred):
            continue
        try:
            if store.is_published(pred["fixture_id"]):
                continue
        except Exception:
            pass
        if best_kick is None or kickoff < best_kick:
            best, best_kick = pred, kickoff
    return best


def auto_publish_due(chat_id: Optional[str] = None) -> Dict[str, Any]:
    """دورة نشر تلقائي واحدة: كل ماتشات النهاردة بالترتيب، بدون تكرار."""
    if store.get_setting("auto_publish_enabled", "0") != "1":
        return {"ok": True, "skipped": "النشر التلقائي مقفول"}
    if store.get_setting("publish_enabled", "0") != "1":
        return {"ok": True, "skipped": "النشر مقفول"}
    now = datetime.now(config.TZ)
    if QUIET_START_HOUR <= now.hour < QUIET_END_HOUR:
        return {"ok": True, "skipped": "ساعات هدوء", "hour": now.hour}
    sent_today = posts_today()
    sent_now = 0
    last = None
    for _ in range(MAX_PER_CYCLE):
        pred = next_due()
        if not pred:
            break
        res = publish(pred["id"], chat_id=chat_id, auto=True)
        store.log("info", f"نشر تلقائي #{pred['id']} ({pred.get('home_name')} × {pred.get('away_name')}): {res}", "publisher")
        if not res.get("ok"):
            break
        sent_now += 1
        last = {"id": pred["id"], "match": f"{pred.get('home_name')} × {pred.get('away_name')}", "message_id": res.get("message_id")}
    if not sent_now:
        return {"ok": True, "skipped": "مفيش ماتش مستحق النشر", "sent_today": sent_today}
    return {"ok": True, "sent_now": sent_now, "last": last, "sent_today": sent_today + sent_now}


def today_summary() -> Dict[str, Any]:
    """ملخص ماتشات النهاردة المهمة من قاعدة التوقعات (للدياج والتقرير اليومي)."""
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")
    rows = []
    for pred in store.predictions_by_status(None, limit=5000):
        try:
            kickoff = datetime.fromisoformat(str(pred.get("kickoff")).replace("Z", "+00:00"))
        except Exception:
            continue
        if kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=timezone.utc)
        if kickoff.astimezone(config.TZ).strftime("%Y-%m-%d") != today:
            continue
        if str(pred.get("sport") or "") != "football":
            continue
        if not leagues.is_important(pred.get("league_name"), pred.get("home_name"), pred.get("away_name")):
            continue
        rows.append({
            "id": pred["id"],
            "league": pred.get("league_name"),
            "match": f"{pred.get('home_name')} × {pred.get('away_name')}",
            "kickoff": kickoff.astimezone(config.TZ).strftime("%H:%M"),
            "no_stats": _no_stats(pred),
            "badges": bool(has_badges(pred)),
            "status": pred.get("status"),
        })
    rows.sort(key=lambda r: r["kickoff"])
    return {
        "date": today,
        "important": len(rows),
        "with_numbers": sum(1 for r in rows if not r["no_stats"]),
        "no_stats": sum(1 for r in rows if r["no_stats"]),
        "with_badges": sum(1 for r in rows if r["badges"]),
        "published": sum(1 for r in rows if r["status"] == "published"),
        "first": rows[:8],
    }


def due_candidates(limit: int = 10) -> list:
    """قائمة الماتشات المستحقة دلوقتي (نفس فلاتر next_due) — للتشخيص بدون نشر."""
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(hours=PUBLISH_LEAD_HOURS)
    today = datetime.now(config.TZ).strftime("%Y-%m-%d")
    out = []
    for pred in store.predictions_by_status(None, limit=2000):
        if (pred.get("status") or "") in ("published", "skipped"):
            continue
        try:
            kickoff = datetime.fromisoformat(str(pred.get("kickoff")).replace("Z", "+00:00"))
        except Exception:
            continue
        if kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=timezone.utc)
        if not (now < kickoff <= horizon):
            continue
        if kickoff.astimezone(config.TZ).strftime("%Y-%m-%d") != today:
            continue
        if not _has_enough_data(pred):
            continue
        if not leagues.is_important(pred.get("league_name"), pred.get("home_name"), pred.get("away_name")):
            continue
        badges = has_badges(pred)
        try:
            already = store.is_published(pred["fixture_id"])
        except Exception:
            already = False
        out.append({
            "id": pred["id"],
            "match": f"{pred.get('home_name')} × {pred.get('away_name')}",
            "league": pred.get("league_name"),
            "kickoff": kickoff.astimezone(config.TZ).strftime("%H:%M"),
            "no_stats": _no_stats(pred),
            "badges": bool(badges),
            "already_published": bool(already),
        })
    out.sort(key=lambda x: x["kickoff"])
    return out[:limit]
