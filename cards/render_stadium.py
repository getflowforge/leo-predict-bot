"""LEO PREDICT — ستايل الكارت الجديد (ستاد ليلي) حسب مرجع المستخدم.

كل العناصر المرسومة هنا من الكود: خلفية ستاد مموّهة، إطارات دهبية سداسية،
دايرة «ضد» بلمعة، بارات بتوهج، وشريط كود تحت. مفيش أي رقم مخترع.
"""
from __future__ import annotations

import io
import math
import os
import random
from typing import Optional, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from cards.render import (
    BG, GOLD, GOLD_DARK, GOLD_LIGHT, H, MUTED, TEXT, W, _HAS_RAQM, _draw_text,
    _badge, _fit_font, _font, _gold_gradient, _logo, _rounded_rect,
    ar, draw_gold_text, draw_text, draw_text_ltr,
)

try:  # _strip_emoji موجودة في النسخ الأحدث من cards.render بس
    from cards.render import _strip_emoji
except ImportError:
    def _strip_emoji(text):
        return text or ""


_BG_CACHE: dict = {"img": None}
BG_SEED = 20261219

_ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
BG_PHOTO = os.path.join(_ASSETS, "stadium_bg.jpg")

# تدرج الذهبي اللامع (فاتح ← متوسط ← غامق) — نفس القيم اللي في المرجع
_METAL_STOPS = [(0.00, (247, 231, 161)), (0.30, (219, 180, 76)), (0.55, (201, 162, 39)),
                (0.80, (140, 107, 20)), (1.00, (96, 72, 12))]
_METAL_RAMP = None


def _metal_ramp():
    global _METAL_RAMP
    if _METAL_RAMP is not None:
        return _METAL_RAMP
    ramp = []
    for i in range(256):
        t = i / 255.0
        for (a, ca), (b, cb) in zip(_METAL_STOPS, _METAL_STOPS[1:]):
            if a <= t <= b:
                f = (t - a) / max(b - a, 1e-6)
                ramp.append(tuple(int(ca[k] + (cb[k] - ca[k]) * f) for k in range(3)))
                break
        else:
            ramp.append(_METAL_STOPS[-1][1])
    _METAL_RAMP = ramp
    return ramp


def _metal_gradient(size: Tuple[int, int], horizontal: bool = False) -> Image.Image:
    """تدرج ذهبي معدني لامع."""
    w, h = max(size[0], 1), max(size[1], 1)
    ramp = _metal_ramp()
    if horizontal:
        strip = Image.new("RGB", (w, 1))
        for x in range(w):
            strip.putpixel((x, 0), ramp[int((x / max(w - 1, 1)) * 255)])
        return strip.resize((w, h), Image.NEAREST)
    strip = Image.new("RGB", (1, h))
    for y in range(h):
        strip.putpixel((0, y), ramp[int((y / max(h - 1, 1)) * 255)])
    return strip.resize((w, h), Image.NEAREST)


def _gold_text(img: Image.Image, xy, text, font, anchor="la", target_w: Optional[int] = None,
               gloss: bool = True):
    """نص بتدرج دهبي لامع + لمعة بيضاء خفيفة على أعلى الحروف."""
    mask = Image.new("L", img.size, 0)
    _draw_text(ImageDraw.Draw(mask), xy, text, font, 255, anchor)
    bbox = mask.getbbox()
    if not bbox:
        return
    x0, y0, x1, y1 = bbox
    w, h = x1 - x0, y1 - y0
    if target_w and w > 0 and abs(target_w - w) > 2:
        crop = mask.crop(bbox).resize((int(target_w), h), Image.LANCZOS)
        mask = Image.new("L", img.size, 0)
        mask.paste(crop, (x0, y0))
        w = int(target_w)
    grad = _metal_gradient((w, h))
    layer = Image.new("RGB", img.size, (0, 0, 0))
    layer.paste(grad, (x0, y0))
    img.paste(layer, (0, 0), mask)
    if gloss and h > 20:
        gl = Image.new("L", (w, h), 0)
        ImageDraw.Draw(gl).rectangle([0, int(h * 0.06), w, int(h * 0.36)], fill=165)
        gl = gl.filter(ImageFilter.GaussianBlur(max(2, h // 28)))
        gl = ImageChops.multiply(gl, mask.crop((x0, y0, x0 + w, y0 + h)))
        img.paste(Image.new("RGB", (w, h), (255, 252, 234)), (x0, y0), gl)


# ---------------------------------------------------------------- helpers

_MEASURE = ImageDraw.Draw(Image.new("L", (8, 8)))


def _text_w(text, font, direction="rtl"):
    """عرض النص الفعلي بنفس اتجاه الرسم (مش getbbox اللي بيتجاهل التشكيل والاتجاه)."""
    kw = {"font": font}
    if _HAS_RAQM:
        kw["direction"] = direction
        kw["language"] = "ar"
    try:
        return _MEASURE.textlength(text, **kw)
    except TypeError:
        return _MEASURE.textlength(text, font=font)


def _fit(text, name, max_size, min_size, max_width, direction="rtl"):
    """يختار أكبر حجم خط يخلي عرض النص الفعلي داخل العرض المتاح."""
    size = max_size
    while size > min_size:
        f = _font(name, size)
        if _text_w(text, f, direction) <= max_width:
            return f
        size -= 2
    return _font(name, min_size)


def _vignette(img: Image.Image, strength: float = 0.55) -> Image.Image:
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([-W * 0.35, -H * 0.25, W * 1.35, H * 1.25], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(220))
    dark = Image.new("RGB", (W, H), (0, 0, 0))
    return Image.composite(img, Image.blend(img, dark, strength), mask)


def _synthetic_stadium() -> Image.Image:
    """بديل احتياطي لو صورة الستاد مش موجودة."""
    base = Image.new("RGB", (W, H), (8, 8, 10))
    d = ImageDraw.Draw(base)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(9 + 16 * t), int(8 + 13 * t), int(10 + 11 * t)))
    rnd = random.Random(BG_SEED)
    lights = Image.new("RGB", (W, H), (0, 0, 0))
    ld = ImageDraw.Draw(lights)
    for _ in range(60):
        x = rnd.randint(-60, W + 60)
        y = rnd.randint(-40, int(H * 0.5))
        r = rnd.randint(6, 26)
        b = rnd.randint(110, 255)
        ld.ellipse([x - r, y - r, x + r, y + r], fill=(b, int(b * 0.9), int(b * 0.68)))
    lights = lights.filter(ImageFilter.GaussianBlur(18))
    return ImageChops.add(base, lights)


def stadium_background() -> Image.Image:
    """خلفية الكارت: صورة ستاد حقيقية (Pexels) + تعتيم ٤٠٪ بس — من غير أي blur."""
    if _BG_CACHE["img"] is not None:
        return _BG_CACHE["img"].copy()

    src = os.environ.get("LEO_STADIUM_BG") or BG_PHOTO
    img = None
    if src and os.path.exists(src):
        try:
            photo = Image.open(src).convert("RGB")
            scale = max(W / photo.width, H / photo.height)
            nw, nh = int(photo.width * scale + 0.5), int(photo.height * scale + 0.5)
            photo = photo.resize((nw, nh), Image.LANCZOS)
            fx = float(os.environ.get("LEO_BG_FX", "0.35"))
            fy = float(os.environ.get("LEO_BG_FY", "0.5"))
            left = int((nw - W) * max(0.0, min(1.0, fx)))
            top = int((nh - H) * max(0.0, min(1.0, fy)))
            img = photo.crop((left, top, left + W, top + H))
        except Exception:
            img = None
    if img is None:
        img = _synthetic_stadium()

    # تعتيم أسود ٤٠٪ عشان النص يبان
    img = Image.blend(img, Image.new("RGB", (W, H), (0, 0, 0)), 0.62)
    # تعتيم متدرج فوق وتحت عشان النص يبان (من غير أي blur)
    scrim = Image.new("L", (1, H), 0)
    for y in range(H):
        if y < 460:
            a = int(196 * (1 - y / 460.0))
        elif y > 1130:
            a = int(198 * min(1.0, (y - 1130) / 200.0))
        else:
            a = 0
        scrim.putpixel((0, y), a)
    img.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), scrim.resize((W, H)))
    # تغميق ناعم في نص الكارت (ورا الشعارات والنسب) — الصورة تفضل حادة
    rad = Image.new("L", (W, H), 0)
    ImageDraw.Draw(rad).ellipse([-140, 210, W + 140, H - 110], fill=128)
    rad = rad.filter(ImageFilter.GaussianBlur(190))
    img.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), rad)
    # تغميق خفيف على الحواف (فينييت) زي المرجع
    img = _vignette(img, 0.30)

    # توهج دهبي خفيف على الحواف
    edge = Image.new("RGB", (W, H), (0, 0, 0))
    ed = ImageDraw.Draw(edge)
    ed.rectangle([0, 0, W, H], outline=(110, 84, 28), width=30)
    edge = edge.filter(ImageFilter.GaussianBlur(52))
    img = ImageChops.add(img, edge)

    _BG_CACHE["img"] = img
    return img.copy()


def _gold_beam(img: Image.Image, points, alpha: int = 235):
    """شعاع دهبي معدني على شكل مضلع."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, y0 = int(min(xs)), int(min(ys))
    x1, y1 = int(max(xs)), int(max(ys))
    w, h = max(x1 - x0, 1), max(y1 - y0, 1)
    grad = _gold_gradient((w, h), angle=35.0).convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon([(p[0] - x0, p[1] - y0) for p in points], fill=alpha)
    img.paste(grad, (x0, y0), mask)


def _corner_ornaments(img: Image.Image):
    """زخارف دهبية في الأركان (زي المرجع)."""
    # شعاعين فوق يمين
    _gold_beam(img, [(W - 240, -10), (W + 10, -10), (W + 10, 96), (W - 300, 42)], 235)
    _gold_beam(img, [(W - 150, -10), (W + 10, -10), (W + 10, 54), (W - 190, 20)], 170)
    # شعاع تحت شمال (صغير، في الركن)
    _gold_beam(img, [(-10, H - 190), (-10, H + 10), (196, H + 10), (-10, H - 268)], 215)
    # شعاع تحت يمين رفيع
    _gold_beam(img, [(W + 10, H - 180), (W + 10, H + 10), (W - 150, H + 10)], 150)
    # خط دهبي رفيع على الحدود
    d = ImageDraw.Draw(img)
    d.rectangle([14, 14, W - 14, H - 14], outline=(152, 120, 46), width=4)
    d.rectangle([25, 25, W - 25, H - 25], outline=(96, 74, 26), width=1)


def _hex_frame(d: ImageDraw.ImageDraw, cx: int, cy: int, w: int, h: int,
               fill=(14, 13, 10), outline=GOLD, width: int = 4):
    """إطار سداسي دهبي."""
    hw, hh = w // 2, h // 2
    notch = int(h * 0.42)
    pts = [(cx - hw + notch, cy - hh), (cx + hw - notch, cy - hh), (cx + hw, cy),
           (cx + hw - notch, cy + hh), (cx - hw + notch, cy + hh), (cx - hw, cy)]
    d.polygon(pts, fill=fill, outline=outline, width=width)
    # خط داخلي رفيع
    inner = [(x + (cx - x) * 0.06, y + (cy - y) * 0.10) for x, y in pts]
    d.polygon(inner, outline=(190, 150, 60), width=1)


def _glow(img: Image.Image, cx: int, cy: int, r: int, color=(255, 210, 120), strength: int = 90):
    """هالة ضوء حوالين عنصر."""
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(layer).ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)
    layer = layer.filter(ImageFilter.GaussianBlur(max(r // 2, 8)))
    layer = layer.point(lambda v: int(v * strength / 255))
    return ImageChops.add(img, layer)


def _gold_ring(img: Image.Image, cx: int, cy: int, r: int, width: int = 6):
    """دايرة «ضد»: قرص غامق صلب + حد دهبي حاد + حد داخلي رفيع."""
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(11, 10, 8))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=GOLD, width=width)
    d.ellipse([cx - r + width + 4, cy - r + width + 4, cx + r - width - 4, cy + r - width - 4],
              outline=(186, 150, 62), width=2)


def _badge_halo(img: Image.Image, cx: int, cy: int, r: int, strength: int = 78) -> Image.Image:
    """هالة دهبية خفيفة ورا شعار الفريق."""
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(layer).ellipse([cx - r, cy - r, cx + r, cy + r], fill=(150, 112, 42))
    layer = layer.filter(ImageFilter.GaussianBlur(max(r // 2, 20)))
    layer = layer.point(lambda v: int(v * strength / 255))
    return ImageChops.add(img, layer)


def _plate(d: ImageDraw.ImageDraw, cx: int, cy: int, w: int, h: int, text: str, font, color=GOLD_LIGHT):
    _rounded_rect(d, [cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2], h // 2,
                  fill=(16, 15, 11), outline=GOLD_DARK, width=2)
    draw_text(d, (cx, cy), text, font, color, anchor="mm")


def _bar(img: Image.Image, d: ImageDraw.ImageDraw, x0: int, x1: int, y: int, p: float):
    """بار دهبي بتوهج."""
    h = 20
    _rounded_rect(d, [x0, y, x1, y + h], h // 2, fill=(28, 26, 22), outline=(88, 86, 82), width=1)
    fw = int((x1 - x0) * max(min(p, 1.0), 0.0))
    if fw > 26:
        grad = _metal_gradient((fw, h)).convert("RGBA")
        mask = Image.new("L", (fw, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, fw, h], radius=h // 2, fill=255)
        # توهج تحت البار
        glow = Image.new("RGB", (W, H), (0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle([x0, y - 6, x0 + fw, y + h + 6], radius=h,
                                               fill=(120, 92, 30))
        glow = glow.filter(ImageFilter.GaussianBlur(14))
        base = ImageChops.add(img, glow)
        img.paste(base)
        img.paste(grad, (x0, y), mask)
        # خط لمعة أبيض رفيع فوق البار
        gl = Image.new("L", (fw, h), 0)
        ImageDraw.Draw(gl).rounded_rectangle([3, 2, fw - 3, int(h * 0.44)], radius=h // 3, fill=180)
        gl = gl.filter(ImageFilter.GaussianBlur(1))
        img.paste(Image.new("RGB", (fw, h), (255, 251, 232)), (x0, y), gl)


# ---------------------------------------------------------------- card

def render_stadium_card(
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
    follow_text: str = "تابع تحليلات LEO PREDICT اليومية",
    no_stats: bool = False,
) -> bytes:
    img = stadium_background()
    _corner_ornaments(img)
    d = ImageDraw.Draw(img)

    # ------- الهيدر: لوجو كبير شمال + العنوان الدهبي
    logo = _logo(200)
    if logo:
        img.paste(logo, (56, 50), logo)
        d = ImageDraw.Draw(img)
    title = "LEO PREDICT"
    tf = _fit(title, "Tajawal-ExtraBold.ttf", 116, 60, 608)
    _gold_text(img, (300, 40), title, tf, anchor="la", target_w=608)
    d = ImageDraw.Draw(img)
    sub = ar("تحليل بالأرقام والإحصائيات")
    draw_text(d, (604, 176), sub, _fit(sub, "Tajawal-Regular.ttf", 33, 22, 560), (234, 228, 212), anchor="ma")
    # خط دهبي رفيع طويل تحت العنوان بشرطتين على الجناب (زي المرجع)
    d.line([(300, 228), (1006, 228)], fill=(216, 178, 76), width=3)
    d.line([(300, 224), (300, 236)], fill=(216, 178, 76), width=4)
    d.line([(1006, 224), (1006, 236)], fill=(216, 178, 76), width=4)

    # ------- إطار الدوري السداسي
    lf = _fit(ar(league_name), "Tajawal-Bold.ttf", 40, 22, 640)
    tw = int(_text_w(ar(league_name), lf))
    hex_w = min(max(tw + 210, 400), 840)
    img = _glow(img, W // 2, 300, 210, (120, 90, 30), 70)
    d = ImageDraw.Draw(img)
    _hex_frame(d, W // 2, 300, hex_w, 92)
    draw_text(d, (W // 2, 300), ar(league_name), lf, GOLD_LIGHT, anchor="mm")

    # ------- التاريخ والوقت
    d.line([(W // 2 - 250, 372), (W // 2 + 250, 372)], fill=GOLD_DARK, width=2)
    draw_text(d, (W // 2, 384), kickoff_text, _font("Tajawal-Medium.ttf", 32), (232, 226, 210), anchor="ma")

    # ------- شيب درجة الثقة (بنفس الستايل الدهبي)
    if confidence_label:
        text = ar(confidence_label)
        cf = _fit_font(text, "Tajawal-Bold.ttf", 26, 17, 520)
        cb = cf.getbbox(text)
        cw = cb[2] - cb[0]
        edge = GOLD if confidence_tier in ("high", "mid") else (120, 110, 80)
        box = [W // 2 - cw // 2 - 30, 428, W // 2 + cw // 2 + 30, 476]
        _rounded_rect(d, box, 24, fill=(18, 16, 11), outline=edge, width=2)
        _rounded_rect(d, [box[0] + 5, box[1] + 5, box[2] - 5, box[3] - 5], 19,
                      outline=(196, 160, 74) if confidence_tier in ("high", "mid") else (104, 98, 78), width=1)
        draw_text(d, (W // 2, 452), text, cf, GOLD_LIGHT if confidence_tier in ("high", "mid") else (188, 184, 172), anchor="mm")

    # ------- الشعارات + دايرة «ضد»
    badge_size = 258
    col_l, col_r = 252, W - 252
    badge_cy = 566
    # شعاع ضوء دهبي عريض ورا الشعارات ودايرة «ضد» (زي المرجع)
    beam = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(beam).line([(36, badge_cy), (W - 36, badge_cy)], fill=(206, 166, 92), width=3)
    beam = beam.filter(ImageFilter.GaussianBlur(3))
    fade = Image.new("L", (W, 1), 0)
    for x in range(W):
        t = max(0.0, 1.0 - abs(x - W / 2) / (W / 2))
        fade.putpixel((x, 0), int(255 * (t ** 1.15)))
    beam = Image.composite(beam, Image.new("RGB", (W, H), (0, 0, 0)), fade.resize((W, H)))
    img = ImageChops.add(img, beam)
    img = _badge_halo(img, col_l, badge_cy, 176, 118)
    img = _badge_halo(img, col_r, badge_cy, 176, 118)
    _badge(img, home_badge, (col_l, badge_cy), badge_size, home_name)
    _badge(img, away_badge, (col_r, badge_cy), badge_size, away_name)
    img = _glow(img, W // 2, badge_cy, 108, (255, 205, 110), 62)
    _gold_ring(img, W // 2, badge_cy, 84, 6)
    d = ImageDraw.Draw(img)
    draw_text(d, (W // 2, badge_cy), ar("ضد"), _font("Tajawal-ExtraBold.ttf", 46), (255, 246, 214), anchor="mm")

    # ------- أسماء الفرق (خط بيتصغّر أوتوماتيك على عرض العمود) + لوحات الدور و xG
    name_max_w = 380
    hf = _fit(ar(home_name), "Tajawal-Bold.ttf", 52, 24, name_max_w)
    af = _fit(ar(away_name), "Tajawal-Bold.ttf", 52, 24, name_max_w)
    name_cy = 744
    draw_text(d, (col_l, name_cy), ar(home_name), hf, TEXT, anchor="mm")
    draw_text(d, (col_r, name_cy), ar(away_name), af, TEXT, anchor="mm")

    role_f = _font("Tajawal-Medium.ttf", 24)
    _plate(d, col_l, 812, 210, 46, ar("صاحب الأرض"), role_f)
    _plate(d, col_r, 812, 210, 46, ar("الضيف"), role_f)
    xg_f = _font("Tajawal-ExtraBold.ttf", 30)
    _plate(d, col_l, 868, 210, 46, f"xG {lambda_home:.2f}", xg_f)
    _plate(d, col_r, 868, 210, 46, f"xG {lambda_away:.2f}", xg_f)

    if no_stats:
        note = ar("بيانات غير كافية — مفيش نسب لهذا الماتش")
        nf = _fit_font(note, "Tajawal-Bold.ttf", 32, 20, 820)
        nw = nf.getbbox(note)[2] - nf.getbbox(note)[0]
        _rounded_rect(d, [W // 2 - nw // 2 - 34, 960, W // 2 + nw // 2 + 34, 1032], 30,
                      fill=(38, 26, 6), outline=(190, 140, 40), width=3)
        draw_text(d, (W // 2, 996), note, nf, (255, 210, 120), anchor="mm")
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()

    # ------- شرائط الاحتمالات
    x0, x1 = 90, W - 90
    rows = [
        (ar(f"فوز {home_name}"), probs["home"]),
        (ar("تعادل"), probs["draw"]),
        (ar(f"فوز {away_name}"), probs["away"]),
    ]
    y = 916
    for label, p in rows:
        lf2 = _fit(label, "Tajawal-Bold.ttf", 34, 21, 520)
        draw_text_ltr(d, (x0, y), label, lf2, TEXT, anchor="la")
        _gold_text(img, (x1, y - 12), f"{p * 100:.0f}%", _font("Tajawal-ExtraBold.ttf", 55), anchor="ra")
        d = ImageDraw.Draw(img)
        _bar(img, d, x0, x1, y + 54, p)
        d = ImageDraw.Draw(img)
        y += 96

    # ------- شريط الكود + سطر المتابعة
    promo = _strip_emoji((promo_text or "").split("\n")[0])
    if promo:
        bar_y0, bar_y1 = 1214, 1278
        _rounded_rect(d, [120, bar_y0, W - 120, bar_y1], 34, fill=(16, 14, 9), outline=GOLD, width=3)
        pf = _fit(ar(promo), "Tajawal-Bold.ttf", 30, 17, 740)
        _gold_text(img, (W // 2, (bar_y0 + bar_y1) // 2), ar(promo), pf, anchor="mm")
        d = ImageDraw.Draw(img)
    if follow_text:
        ftxt = ar(follow_text)
        ff = _fit(ftxt, "Tajawal-Medium.ttf", 24, 15, 800)
        fy = 1290 if promo else 1250
        draw_text(d, (W // 2, fy), ftxt, ff, GOLD_LIGHT, anchor="ma")

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
