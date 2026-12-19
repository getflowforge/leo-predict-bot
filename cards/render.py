"""LEO PREDICT — مولّد الكروت (أسود + ذهبي معدني).

الكارت بيتولّد من بيانات حقيقية فقط: أسماء الفرق، شعاراتها، احتمالات النموذج.
لو مفيش شعار، بيرسم دايرة بحرف الفريق — مفيش أي رقم مخترع.
"""
from __future__ import annotations

import io
import math
import os
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:  # تشكيل عربي صحيح
    import arabic_reshaper
    from bidi.algorithm import get_display

    _HAS_RESHAPER = True
except Exception:  # pragma: no cover
    _HAS_RESHAPER = False

try:
    from PIL import features as _pil_features

    _HAS_RAQM = _pil_features.check("raqm")
except Exception:  # pragma: no cover
    _HAS_RAQM = False

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(BASE_DIR, "assets", "fonts")

W, H = 1080, 1350
BG = (9, 9, 11)
GOLD = (212, 175, 55)
GOLD_LIGHT = (245, 216, 128)
GOLD_DARK = (140, 110, 30)
TEXT = (240, 240, 242)
MUTED = (150, 152, 158)


def ar(text: str) -> str:
    """تشكيل الحروف العربية واتجاه RTL.

    لو محرك HarfBuzz/Raqm متاح بنسيب النص زي ما هو والمحرك بيتولى التشكيل والاتجاه.
    غير كده نستخدم arabic_reshaper.
    """
    if not text:
        return ""
    if _HAS_RAQM:
        return text
    if not _HAS_RESHAPER:
        return text
    try:
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def _font_for(text: str, name: str, size: int) -> ImageFont.FreeTypeFont:
    """لو raqm مش متاح، الخط لازم يحتوي أشكال العرض العربية وإلا الحروف هتطلع مقطّعة."""
    if not _HAS_RAQM and _is_arabic(text) and "Amiri" not in name:
        name = "Amiri-Bold.ttf"
    return _font(name, size)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = os.path.join(FONT_DIR, name)
    kwargs = {}
    if _HAS_RAQM:
        kwargs["layout_engine"] = ImageFont.Layout.RAQM
    return ImageFont.truetype(path, size, **kwargs)


def _gold_gradient(size: Tuple[int, int], angle: float = 25.0) -> Image.Image:
    """تدرّج ذهبي معدني (فاتح/غامق) لعمل إحساس المعدن."""
    w, h = size
    grad = Image.new("RGB", (w, h))
    px = grad.load()
    rad = math.radians(angle)
    dx, dy = math.cos(rad), math.sin(rad)
    proj = [x * dx + y * dy for y in range(h) for x in range(w)]
    lo, hi = min(proj), max(proj)
    span = max(hi - lo, 1e-6)
    stops = [(0.0, GOLD_DARK), (0.35, GOLD), (0.55, GOLD_LIGHT), (0.75, GOLD), (1.0, GOLD_DARK)]
    i = 0
    for y in range(h):
        for x in range(w):
            t = (proj[i] - lo) / span
            i += 1
            for k in range(len(stops) - 1):
                t0, c0 = stops[k]
                t1, c1 = stops[k + 1]
                if t0 <= t <= t1:
                    f = (t - t0) / max(t1 - t0, 1e-6)
                    px[x, y] = tuple(int(c0[j] + (c1[j] - c0[j]) * f) for j in range(3))
                    break
    return grad


def _text_mask(draw_size, text, font, anchor="la"):
    mask = Image.new("L", draw_size, 0)
    d = ImageDraw.Draw(mask)
    d.text(anchor, text, font=font, fill=255)
    return mask


def _is_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06FF" for ch in text or "")


def _draw_text(draw, xy, text, font, fill=TEXT, anchor="la"):
    """رسم نص مع فرض اتجاه RTL واللغة العربية لما raqm متاح."""
    kwargs = {"font": font, "fill": fill, "anchor": anchor}
    if _HAS_RAQM and _is_arabic(text):
        kwargs["direction"] = "rtl"
        kwargs["language"] = "ar"
    try:
        draw.text(xy, text, **kwargs)
    except TypeError:  # نسخة Pillow بدون دعم direction
        draw.text(xy, text, font=font, fill=fill, anchor=anchor)


def draw_text(draw, xy, text, font, fill=TEXT, anchor="la"):
    _draw_text(draw, xy, text, font, fill, anchor)


def draw_text_ltr(draw, xy, text, font, fill=TEXT, anchor="la"):
    """نص مختلط (عربي + اسم لاتيني) بترتيب LTR — عشان الكلمة العربية تيجي الأول.

    من غير كده محرك الاتجاه بيعكس الترتيب ويطلع "Lecce فوز" بدل "فوز Lecce".
    """
    kwargs = {"font": font, "fill": fill, "anchor": anchor}
    if _HAS_RAQM:
        kwargs["direction"] = "ltr"
        kwargs["language"] = "ar"
    try:
        draw.text(xy, text, **kwargs)
    except TypeError:
        draw.text(xy, text, font=font, fill=fill, anchor=anchor)


def draw_gold_text(base: Image.Image, xy, text, font, anchor="la"):
    """نص بتدرّج ذهبي معدني (مع اتجاه RTL للعربي)."""
    mask = Image.new("L", base.size, 0)
    d = ImageDraw.Draw(mask)
    _draw_text(d, xy, text, font, 255, anchor)
    bbox = mask.getbbox()
    if not bbox:
        return
    grad = _gold_gradient((bbox[2] - bbox[0], bbox[3] - bbox[1]))
    gold_layer = Image.new("RGB", base.size, (0, 0, 0))
    gold_layer.paste(grad, (bbox[0], bbox[1]))
    base.paste(gold_layer, (0, 0), mask)


def draw_gold_text_ltr(base: Image.Image, xy, text, font, anchor="la"):
    """نص ذهبي باتجاه LTR — للسطور المختلطة (عربي + كود لاتيني + نسبة)."""
    mask = Image.new("L", base.size, 0)
    d = ImageDraw.Draw(mask)
    kwargs = {"font": font, "fill": 255, "anchor": anchor}
    if _HAS_RAQM:
        kwargs["direction"] = "ltr"
        kwargs["language"] = "ar"
    try:
        d.text(xy, text, **kwargs)
    except TypeError:
        d.text(xy, text, font=font, fill=255, anchor=anchor)
    bbox = mask.getbbox()
    if not bbox:
        return
    grad = _gold_gradient((bbox[2] - bbox[0], bbox[3] - bbox[1]))
    gold_layer = Image.new("RGB", base.size, (0, 0, 0))
    gold_layer.paste(grad, (bbox[0], bbox[1]))
    base.paste(gold_layer, (0, 0), mask)


def _rounded_rect(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _fit_font(text: str, name: str, max_size: int, min_size: int, max_width: int) -> ImageFont.FreeTypeFont:
    size = max_size
    while size > min_size:
        f = _font(name, size)
        if f.getbbox(text)[2] - f.getbbox(text)[0] <= max_width:
            return f
        size -= 2
    return _font(name, min_size)


def _badge(img: Image.Image, badge_bytes: Optional[bytes], center: Tuple[int, int], size: int, label: str,
           circle: bool = False):
    """يرسم شعار الفريق أو صورة اللاعب (أو بديل بحرف) في المكان المحدد.

    circle=True: قص مربّع من النص + قناع دائري — لصور اللاعبين (مش للشعارات،
    عشان الشعارات زي درع Lecce مبتتقصّش).
    """
    cx, cy = center
    if badge_bytes:
        try:
            logo = Image.open(io.BytesIO(badge_bytes)).convert("RGBA")
            if circle:
                side = min(logo.width, logo.height)
                left = (logo.width - side) // 2
                top = int((logo.height - side) * 0.35)
                logo = logo.crop((left, top, left + side, top + side))
            logo = logo.resize((size, size), Image.LANCZOS)
            if circle:
                mask = Image.new("L", (size, size), 0)
                ImageDraw.Draw(mask).ellipse([0, 0, size, size], fill=255)
                img.paste(logo, (cx - size // 2, cy - size // 2), mask)
                return
            img.paste(logo, (cx - size // 2, cy - size // 2), logo)
            return
        except Exception:
            pass
    d = ImageDraw.Draw(img)
    r = size // 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(24, 24, 28), outline=GOLD_DARK, width=3)
    latin = [ch for ch in (label or "") if ch.isascii() and ch.isalpha()]
    if latin:
        f = _font("Tajawal-Bold.ttf", int(size * 0.5))
        d.text((cx, cy), latin[0].upper(), font=f, fill=GOLD, anchor="mm")
    else:
        r2 = size * 0.26
        d.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], outline=GOLD, width=4)
        d.arc([cx - r2 * 0.55, cy - r2, cx + r2 * 0.55, cy + r2], 90, 270, fill=GOLD, width=4)
        d.arc([cx - r2, cy - r2 * 0.55, cx + r2, cy + r2 * 0.55], 180, 360, fill=GOLD, width=3)


LOGO_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "logo.png")
_LOGO_CACHE = {"img": None}


def _logo(width: int = 120):
    """لوجو LEO PREDICT لو موجود (يتحمّل مرة واحدة)."""
    if _LOGO_CACHE["img"] is not None:
        return _LOGO_CACHE["img"]
    try:
        if os.path.exists(LOGO_PATH):
            img = Image.open(LOGO_PATH).convert("RGBA")
            ratio = width / img.width
            img = img.resize((width, max(1, int(img.height * ratio))), Image.LANCZOS)
            _LOGO_CACHE["img"] = img
            return img
    except Exception:
        pass
    _LOGO_CACHE["img"] = False
    return None


def _draw_header(img, y: int = 40, width: int = 120) -> bool:
    """يرسم اللوجو في الهيدر. يرجّع True لو اترسم (وبالتالي مش هنكتب الاسم النصي)."""
    logo = _logo(width)
    if not logo:
        return False
    img.paste(logo, ((img.width - logo.width) // 2, y), logo)
    return True



CORNER_LOGO_SIZE = 76


def _corner_logo(img) -> bool:
    """لوجو صغير في الركن الشمال فوق (نفس الحجم على الكارتين) — العنوان النصي بيفضل مكانه."""
    logo = _logo(CORNER_LOGO_SIZE)
    if not logo:
        return False
    img.paste(logo, (56, 46), logo)
    return True


_CONF_STYLES = {
    "high": ((38, 30, 8), (212, 175, 55), (255, 224, 140)),
    "mid": ((26, 26, 30), (120, 108, 70), (214, 206, 182)),
    "low": ((22, 22, 25), (84, 84, 92), (166, 168, 176)),
}


def _confidence_chip(draw, cx: int, cy: int, label: str, tier: str = "mid") -> None:
    """شيب درجة الثقة — لونه بيقول الثقة: دهبي = عالية، رمادي = منخفضة."""
    fill, outline, txt = _CONF_STYLES.get(tier or "mid", _CONF_STYLES["mid"])
    text = ar(label)
    f = _fit_font(text, "Tajawal-Bold.ttf", 26, 17, 540)
    bb = f.getbbox(text)
    tw = bb[2] - bb[0]
    h = 40
    _rounded_rect(draw, [cx - tw // 2 - 28, cy - h // 2, cx + tw // 2 + 28, cy + h // 2],
                  20, fill=fill, outline=outline, width=2)
    draw_text(draw, (cx, cy), text, f, txt, anchor="mm")


def render_football_card(
    *,
    league_name: str,
    home_name: str,
    away_name: str,
    kickoff_text: str,
    probs: dict,
    lambda_home: float,
    lambda_away: float,
    home_badge: Optional[bytes] = None,
    away_badge: Optional[bytes] = None,
    data_note: str = "",
    confidence_label: str = "",
    confidence_tier: str = "",
    promo_text: str = "",
    no_stats: bool = False,
) -> bytes:
    """كارت مباراة كورة: أسود + ذهبي، صاحب الأرض على الشمال."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # خلفية: توهج ذهبي خفيف + خطوط
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W // 2 - 520, -320, W // 2 + 520, 420], fill=(40, 32, 10))
    glow = glow.filter(ImageFilter.GaussianBlur(140))
    img = Image.blend(img, Image.blend(img, glow, 0.55), 0.9)
    d = ImageDraw.Draw(img)
    for y in range(0, H, 6):
        d.line([(0, y), (W, y)], fill=(12, 12, 14))

    # إطار ذهبي
    d.rectangle([26, 26, W - 26, H - 26], outline=GOLD_DARK, width=2)
    d.rectangle([36, 36, W - 36, H - 36], outline=(60, 50, 20), width=1)
    _corner_logo(img)
    d = ImageDraw.Draw(img)

    # الهيدر
    draw_gold_text(img, (W // 2, 96), "LEO PREDICT", _font("Tajawal-ExtraBold.ttf", 64), anchor="ma")
    d = ImageDraw.Draw(img)
    draw_text(d, (W // 2, 172), ar("تحليل بالأرقام والإحصائيات"), _fit_font(ar("تحليل بالأرقام والإحصائيات"), "Tajawal-Regular.ttf", 30, 22, 700), MUTED, anchor="ma")
    d.line([(W // 2 - 90, 214), (W // 2 + 90, 214)], fill=GOLD_DARK, width=2)

    # بيل الدوري
    lf = _fit_font(ar(league_name), "Tajawal-Medium.ttf", 34, 22, 620)
    tw = lf.getbbox(ar(league_name))[2]
    box_w = min(tw + 80, 760)
    _rounded_rect(d, [W // 2 - box_w // 2, 246, W // 2 + box_w // 2, 310], 32, fill=(20, 18, 10), outline=GOLD_DARK, width=2)
    draw_text(d, (W // 2, 278), ar(league_name), lf, GOLD_LIGHT, anchor="mm")

    # وقت المباراة
    draw_text(d, (W // 2, 344), kickoff_text, _font("Tajawal-Medium.ttf", 30), MUTED, anchor="ma")

    # درجة الثقة — ظاهرة على الكارت عشان محدش ياخد توقع ضعيف كأنه مؤكد
    if confidence_label:
        _confidence_chip(d, W // 2, 410, confidence_label, confidence_tier)

    # الفريقان (الأرض شمال)
    badge_size = 168
    _badge(img, home_badge, (215, 520), badge_size, home_name)
    _badge(img, away_badge, (W - 215, 520), badge_size, away_name)
    d = ImageDraw.Draw(img)

    hf = _fit_font(ar(home_name), "Tajawal-Bold.ttf", 42, 26, 360)
    af = _fit_font(ar(away_name), "Tajawal-Bold.ttf", 42, 26, 360)
    draw_text(d, (215, 620), ar(home_name), hf, TEXT, anchor="ma")
    draw_text(d, (W - 215, 620), ar(away_name), af, TEXT, anchor="ma")
    draw_text(d, (215, 676), ar("صاحب الأرض"), _font("Tajawal-Regular.ttf", 24), MUTED, anchor="ma")
    draw_text(d, (W - 215, 676), ar("الضيف"), _font("Tajawal-Regular.ttf", 24), MUTED, anchor="ma")
    if no_stats:
        note = ar("بيانات غير كافية — مفيش نسب لهذا الماتش")
        nf = _fit_font(note, "Tajawal-Bold.ttf", 32, 20, 820)
        nw = nf.getbbox(note)[2]
        _rounded_rect(d, [W // 2 - nw // 2 - 34, 800, W // 2 + nw // 2 + 34, 872], 30,
                      fill=(38, 26, 6), outline=(190, 140, 40), width=3)
        draw_text(d, (W // 2, 836), note, nf, (255, 210, 120), anchor="mm")
        if promo_text:
            for _i, _line in enumerate(promo_text.split("\n")):
                draw_gold_text(img, (W // 2, 1060 + _i * 48), ar(_line),
                               _fit_font(_line, "Tajawal-Bold.ttf", 32, 18, 900), anchor="ma")
        draw_text(d, (W // 2, 1300), "LEO PREDICT", _font("Tajawal-Bold.ttf", 20), (90, 78, 40), anchor="ma")
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    for cx, val in ((215, lambda_home), (W - 215, lambda_away)):
        _rounded_rect(d, [cx - 84, 706, cx + 84, 756], 18, fill=(18, 16, 10), outline=(70, 58, 24), width=1)
        draw_text(d, (cx, 731), f"xG {val:.2f}", _font("Tajawal-Bold.ttf", 26), GOLD_LIGHT, anchor="mm")

    # VS
    _rounded_rect(d, [W // 2 - 46, 500, W // 2 + 46, 576], 38, fill=(18, 16, 8), outline=GOLD_DARK, width=2)
    draw_gold_text(img, (W // 2, 538), ar("ضد"), _font("Tajawal-ExtraBold.ttf", 34), anchor="mm")
    d = ImageDraw.Draw(img)

    # شرائط الاحتمالات
    y0 = 810
    bar_x0, bar_x1 = 120, W - 120
    rows = [
        (ar(f"فوز {home_name}"), probs["home"]),
        (ar("تعادل"), probs["draw"]),
        (ar(f"فوز {away_name}"), probs["away"]),
    ]
    for i, (label, p) in enumerate(rows):
        y = y0 + i * 130
        lf2 = _fit_font(label, "Tajawal-Medium.ttf", 32, 20, 520)
        draw_text_ltr(d, (bar_x0, y), label, lf2, TEXT, anchor="la")
        pct = f"{p * 100:.0f}%"
        draw_gold_text(img, (bar_x1, y - 6), pct, _font("Tajawal-ExtraBold.ttf", 44), anchor="ra")
        d = ImageDraw.Draw(img)
        track = [bar_x0, y + 52, bar_x1, y + 72]
        _rounded_rect(d, track, 10, fill=(26, 26, 30))
        fill_w = int((bar_x1 - bar_x0) * max(min(p, 1.0), 0.0))
        if fill_w > 20:
            grad = _gold_gradient((fill_w, 20))
            mask = Image.new("L", (fill_w, 20), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, fill_w, 20], radius=10, fill=255)
            img.paste(grad, (bar_x0, y + 52), mask)
            d = ImageDraw.Draw(img)

    # ملاحظة البيانات + التاريخ
    if promo_text:
        for _i, _line in enumerate(promo_text.split("\n")):
            draw_gold_text(img, (W // 2, 1196 + _i * 44), ar(_line), _fit_font(_line, "Tajawal-Bold.ttf", 30, 18, 900), anchor="ma")
    draw_text(d, (W // 2, 1300), "LEO PREDICT", _font("Tajawal-Bold.ttf", 20), (90, 78, 40), anchor="ma")

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_tennis_card(
    *,
    tournament: str,
    surface: str,
    player_a: str,
    player_b: str,
    match_time_text: str,
    probs: dict,
    elo_a: float,
    elo_b: float,
    a_badge: Optional[bytes] = None,
    b_badge: Optional[bytes] = None,
    data_note: str = "",
    promo_text: str = "",
    small_sample: str = "",
) -> bytes:
    """كارت تنس: نفس الهوية (أسود + ذهبي)، اللاعب الأول على الشمال."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse([W // 2 - 520, -320, W // 2 + 520, 420], fill=(40, 32, 10))
    glow = glow.filter(ImageFilter.GaussianBlur(140))
    img = Image.blend(img, Image.blend(img, glow, 0.55), 0.9)
    d = ImageDraw.Draw(img)
    for y in range(0, H, 6):
        d.line([(0, y), (W, y)], fill=(12, 12, 14))
    d.rectangle([26, 26, W - 26, H - 26], outline=GOLD_DARK, width=2)
    _corner_logo(img)
    d = ImageDraw.Draw(img)

    draw_gold_text(img, (W // 2, 96), "LEO PREDICT", _font("Tajawal-ExtraBold.ttf", 64), anchor="ma")
    d = ImageDraw.Draw(img)
    draw_text(d, (W // 2, 172), ar("تحليل بالأرقام والإحصائيات"), _fit_font(ar("تحليل بالأرقام والإحصائيات"), "Tajawal-Regular.ttf", 30, 22, 700), MUTED, anchor="ma")

    pill = ar(f"{tournament} · {surface}")
    pf = _fit_font(pill, "Tajawal-Medium.ttf", 32, 20, 760)
    tw = pf.getbbox(pill)[2]
    _rounded_rect(d, [W // 2 - (tw // 2 + 40), 232, W // 2 + (tw // 2 + 40), 292], 30, fill=(20, 18, 10), outline=GOLD_DARK, width=2)
    draw_text(d, (W // 2, 262), pill, pf, GOLD_LIGHT, anchor="mm")
    draw_text(d, (W // 2, 336), match_time_text, _font("Tajawal-Medium.ttf", 30), MUTED, anchor="ma")

    # warning badge: عينة صغيرة
    if small_sample:
        wtxt = ar(small_sample)
        wf = _fit_font(wtxt, "Tajawal-Bold.ttf", 30, 20, 700)
        wtw = wf.getbbox(wtxt)[2]
        _rounded_rect(
            d,
            [W // 2 - (wtw // 2 + 34), 384, W // 2 + (wtw // 2 + 34), 440],
            26,
            fill=(38, 26, 6),
            outline=(190, 140, 40),
            width=3,
        )
        draw_text(d, (W // 2, 412), wtxt, wf, (255, 210, 120), anchor="mm")

    _badge(img, a_badge, (230, 520), 160, player_a, circle=True)
    _badge(img, b_badge, (W - 230, 520), 160, player_b, circle=True)
    d = ImageDraw.Draw(img)
    af = _fit_font(ar(player_a), "Tajawal-Bold.ttf", 40, 24, 380)
    bf = _fit_font(ar(player_b), "Tajawal-Bold.ttf", 40, 24, 380)
    draw_text(d, (230, 626), ar(player_a), af, TEXT, anchor="ma")
    draw_text(d, (W - 230, 626), ar(player_b), bf, TEXT, anchor="ma")
    _rounded_rect(d, [W // 2 - 46, 500, W // 2 + 46, 576], 38, fill=(18, 16, 8), outline=GOLD_DARK, width=2)
    draw_gold_text(img, (W // 2, 538), ar("ضد"), _font("Tajawal-ExtraBold.ttf", 34), anchor="mm")
    d = ImageDraw.Draw(img)

    y0 = 780
    bar_x0, bar_x1 = 120, W - 120
    for i, (label, p) in enumerate([(ar(f"WIN {player_a}"), probs["a"]), (ar(f"WIN {player_b}"), probs["b"])]):
        y = y0 + i * 150
        lf2 = _fit_font(label, "Tajawal-Medium.ttf", 32, 20, 560)
        draw_text_ltr(d, (bar_x0, y), label, lf2, TEXT, anchor="la")
        draw_gold_text(img, (bar_x1, y - 6), f"{p*100:.0f}%", _font("Tajawal-ExtraBold.ttf", 44), anchor="ra")
        d = ImageDraw.Draw(img)
        _rounded_rect(d, [bar_x0, y + 52, bar_x1, y + 72], 10, fill=(26, 26, 30))
        fill_w = int((bar_x1 - bar_x0) * max(min(p, 1.0), 0.0))
        if fill_w > 20:
            grad = _gold_gradient((fill_w, 20))
            mask = Image.new("L", (fill_w, 20), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, fill_w, 20], radius=10, fill=255)
            img.paste(grad, (bar_x0, y + 52), mask)
            d = ImageDraw.Draw(img)

    _rounded_rect(d, [120, 1120, W - 120, 1204], 20, fill=(16, 15, 12), outline=(60, 50, 20), width=1)
    draw_text(d, (W // 2, 1162), ar(f"تصنيف إيلو {elo_a:.0f} — {elo_b:.0f}"),
              _font("Tajawal-Medium.ttf", 28), GOLD_LIGHT, anchor="mm")
    if promo_text:
        for _i, _line in enumerate(promo_text.split("\n")):
            draw_gold_text(img, (W // 2, 1246 + _i * 44), ar(_line), _fit_font(_line, "Tajawal-Bold.ttf", 30, 18, 900), anchor="ma")

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


DAILY_W, DAILY_H = 1080, 1920


def render_daily_card(
    *,
    date_text: str,
    rows: list,
    promo_text: str = "",
    skipped_count: int = 0,
    subtitle: str = "تحليل بالأرقام والإحصائيات",
    match_count: Optional[int] = None,
) -> bytes:
    """كارت جامع طولي: صف لكل ماتش — الشعارين، الوقت، ونسبة الفريق الأرجح."""
    n_headers = len([r for r in rows if r.get("type") == "header"])
    n_matches = len(rows) - n_headers
    need = 348 + n_headers * 92 + n_matches * 108 + 400
    card_h = max(1350, need)
    img = Image.new("RGB", (DAILY_W, card_h), BG)
    glow = Image.new("RGB", (DAILY_W, card_h), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse([DAILY_W // 2 - 560, -340, DAILY_W // 2 + 560, 460], fill=(40, 32, 10))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    img = Image.blend(img, Image.blend(img, glow, 0.55), 0.9)
    d = ImageDraw.Draw(img)
    for y in range(0, card_h, 6):
        d.line([(0, y), (DAILY_W, y)], fill=(12, 12, 14))
    d.rectangle([26, 26, DAILY_W - 26, card_h - 26], outline=GOLD_DARK, width=2)
    d.rectangle([36, 36, DAILY_W - 36, card_h - 36], outline=(60, 50, 20), width=1)
    _corner_logo(img)
    d = ImageDraw.Draw(img)

    draw_gold_text(img, (DAILY_W // 2, 74), "LEO PREDICT", _font("Tajawal-ExtraBold.ttf", 68), anchor="ma")
    d = ImageDraw.Draw(img)
    draw_text(d, (DAILY_W // 2, 158), ar(subtitle), _fit_font(ar(subtitle), "Tajawal-Regular.ttf", 30, 22, 700), MUTED, anchor="ma")
    d.line([(DAILY_W // 2 - 110, 200), (DAILY_W // 2 + 110, 200)], fill=GOLD_DARK, width=2)
    draw_text(d, (DAILY_W // 2, 224), date_text, _font("Tajawal-Medium.ttf", 30), GOLD_LIGHT, anchor="ma")
    total_matches = match_count if match_count is not None else len([r for r in rows if r.get("type") != "header"])
    head = ar(f"مباريات اليوم — {total_matches} ماتش")
    draw_text(d, (DAILY_W // 2, 282), head, _fit_font(head, "Tajawal-Bold.ttf", 34, 24, 760), TEXT, anchor="ma")

    top = 348
    bottom_limit = card_h - 300
    avail = bottom_limit - top
    n = max(len(rows), 1)
    row_h = max(76, min(150, avail // n))
    start_y = top + (30 if n <= 8 else max(0, (avail - row_h * n) // 2))
    for i, r in enumerate(rows):
        y = start_y + i * row_h
        if r.get("type") == "header":
            hdr = ar(r.get("text") or "")
            draw_text(d, (DAILY_W // 2, y + row_h // 2), hdr,
                      _fit_font(hdr, "Tajawal-Bold.ttf", 32, 20, 760), GOLD_LIGHT, anchor="mm")
            d.line([(160, y + row_h - 14), (DAILY_W - 160, y + row_h - 14)], fill=(70, 58, 24), width=1)
            continue
        if i % 2 == 0:
            _rounded_rect(d, [56, y + 4, DAILY_W - 56, y + row_h - 6], 16, fill=(15, 15, 18))
        cy = y + row_h // 2
        badge_size = min(58, row_h - 26)
        if r.get("home_badge"):
            _badge(img, r.get("home_badge"), (96, cy), badge_size, r.get("home_name") or "")
        if r.get("away_badge"):
            _badge(img, r.get("away_badge"), (DAILY_W - 96, cy), badge_size, r.get("away_name") or "")
        d = ImageDraw.Draw(img)
        hf = _fit_font(ar(r.get("home_name") or ""), "Tajawal-Bold.ttf", 32, 18, 300)
        af2 = _fit_font(ar(r.get("away_name") or ""), "Tajawal-Bold.ttf", 32, 18, 300)
        hx = 138 if r.get("home_badge") else 84
        ax = DAILY_W - (138 if r.get("away_badge") else 84)
        draw_text(d, (hx, cy), ar(r.get("home_name") or ""), hf, TEXT, anchor="lm")
        draw_text(d, (ax, cy), ar(r.get("away_name") or ""), af2, TEXT, anchor="rm")
        tf = _font("Tajawal-Medium.ttf", 26)
        draw_text(d, (DAILY_W // 2, cy - 22), r.get("time_text") or "", tf, MUTED, anchor="mm")
        fav = r.get("favorite_name") or ""
        prob = r.get("favorite_prob")
        if fav and prob is not None:
            ptxt = f"{prob * 100:.0f}% {fav}"
            pf = _fit_font(ar(ptxt), "Tajawal-Bold.ttf", 26, 16, 300)
            draw_gold_text(img, (DAILY_W // 2, cy + 20), ar(ptxt), pf, anchor="mm")
            d = ImageDraw.Draw(img)

    fy = card_h - 214
    if skipped_count:
        note = ar(f"{skipped_count} ماتش بدون شعارات — الشعارات هتترجع بعد تحديث بيانات الفرق")
        draw_text(d, (DAILY_W // 2, fy), note, _fit_font(note, "Tajawal-Regular.ttf", 26, 18, 760), MUTED, anchor="ma")
        fy += 44
    if promo_text:
        pf2 = _fit_font(ar(promo_text), "Tajawal-ExtraBold.ttf", 34, 22, 900)
        draw_gold_text(img, (DAILY_W // 2, fy), ar(promo_text), pf2, anchor="ma")
        d = ImageDraw.Draw(img)
    draw_text(d, (DAILY_W // 2, card_h - 96), "LEO PREDICT", _font("Tajawal-Bold.ttf", 26), GOLD_DARK, anchor="ma")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
