"""كارت LEO على قالب مبني من مرجع المستخدم نفسه.

الفكرة: صورة المرجع هي القالب. بنمسح منها المحتوى المتغيّر بس (اسم الدوري،
التاريخ، الشعارات، الأسماء، xG، النسب والبارات) بتدرّج من لون الخلفية نفسه،
وبنرسم بيانات الماتش بتاعنا فوقها بنفس الأماكن والخطوط والألوان المقيّسة من
المرجع. العنوان واللوجو والزخارف وشريط الكود والتذييل بيفضلوا زي ما هم.
"""
import io
import os
import random
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

from cards.render import (GOLD, GOLD_DARK, GOLD_LIGHT, TEXT, _badge, _font,
                          _fit_font, _gold_gradient, _rounded_rect, ar,
                          draw_text)
from cards.render_stadium import (_badge_halo, _bar, _fit, _glow, _gold_ring,
                                  _gold_text, _hex_frame, _metal_gradient,
                                  _plate, _text_w)

W, H = 1080, 1350
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFERENCE = os.path.join(HERE, "assets", "reference_base.jpg")

# حدود المنطقة المتغيّرة اللي بتتمسح من المرجع
COVER = (52, 180, 1032, 1182)

# أماكن العناصر مقيّسة من المرجع (1080×1350)
LEAGUE_CY = 245
LEAGUE_H = 84
DATE_CY = 336
BADGE_CY = 474
COL_L, COL_R = 235, 845
BADGE_BOX = 258
RING_CY = 500
RING_R = 62
NAME_CY = 648
PLATE_CY = 716
XG_CY = 764
BAR_X0, BAR_X1 = 79, 1013
ROWS = ((826, 873), (944, 991), (1062, 1109))
LABEL_X = 84
NUM_X = 1005

_TPL = {"img": None}


def _cover_gradient(size):
    w, h = size
    grad = Image.new("RGB", (w, h))
    gp = grad.load()
    for y in range(h):
        t = y / h
        if t < 0.35:
            v = round(12 + (2 - 12) * (t / 0.35))
        else:
            v = round(2 + (6 - 2) * ((t - 0.35) / 0.65))
        for x in range(w):
            gp[x, y] = (v, v, max(0, v - 1))
    return grad


def base_template() -> Image.Image:
    """المرجع بمنطقة المحتوى ممسوحة (من غير أي حدود مستطيل باينة)."""
    if _TPL["img"] is not None:
        return _TPL["img"]
    ref = Image.open(REFERENCE).convert("RGB").resize((W, H), Image.LANCZOS)
    x0, y0, x1, y1 = COVER
    base = ref.copy()
    base.paste(_cover_gradient((x1 - x0, y1 - y0)), (x0, y0))
    random.seed(7)
    px = base.load()
    for y in range(y0, y1):
        for x in range(x0, x1):
            if random.random() < 0.10:
                r, g, b = px[x, y]
                n = random.randint(-3, 3)
                px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(7))
    _TPL["img"] = Image.composite(base, ref, mask)
    return _TPL["img"]


def _badge_fit(img, data: Optional[bytes], cx: int, cy: int, box: int):
    """شعار بنسبه الأصلية، مقصوص على حدوده الفعلية، بنفس الارتفاع للاتنين، وحاد.

    - بنقص على bbox الشفافية عشان الشعار يبان بنفس الحجم مهما كانت الهوامش في الملف.
    - بنوحّد الارتفاع (مش العرض) عشان درع طويل وشعار عريض يبانوا متساويين.
    - UnsharpMask بعد التكبير عشان الحواف تطلع نضيفة مش مبلولة.
    """
    if not data:
        return False
    try:
        logo = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        return False
    bbox = logo.getchannel("A").getbbox()
    if bbox:
        logo = logo.crop(bbox)
    if logo.width < 2 or logo.height < 2:
        return False
    k = box / logo.height
    if logo.width * k > box * 1.28:
        k = (box * 1.28) / logo.width
    nw, nh = max(1, int(round(logo.width * k))), max(1, int(round(logo.height * k)))
    logo = logo.resize((nw, nh), Image.LANCZOS)
    rgb = logo.convert("RGB").filter(ImageFilter.UnsharpMask(radius=2, percent=115, threshold=2))
    logo = Image.merge("RGBA", (*rgb.split(), logo.getchannel("A")))
    img.paste(logo, (cx - nw // 2, cy - nh // 2), logo)
    return True


def _pcts(probs: dict, pcts: Optional[Tuple[int, int, int]] = None):
    if pcts:
        return pcts
    vals = [probs.get("home", 0), probs.get("draw", 0), probs.get("away", 0)]
    raw = [v * 100 for v in vals]
    floor = [int(v) for v in raw]
    rest = 100 - sum(floor)
    order = sorted(range(3), key=lambda i: raw[i] - floor[i], reverse=True)
    for i in order[:max(rest, 0)]:
        floor[i] += 1
    return tuple(floor)


def render_template_card(
    *,
    league_name: str,
    home_name: str,
    away_name: str,
    kickoff_text: str,
    probs: dict,
    lambda_home: float = 0.0,
    lambda_away: float = 0.0,
    home_badge: Optional[bytes] = None,
    away_badge: Optional[bytes] = None,
    pcts: Optional[Tuple[int, int, int]] = None,
    no_stats: bool = False,
    **kwargs,
) -> bytes:
    img = base_template().copy()
    d = ImageDraw.Draw(img)

    # ------- إطار الدوري (نفس مكان وحجم المرجع)
    league = ar(league_name)
    lf = _fit(league, "Tajawal-Bold.ttf", 40, 20, 520)
    tw = int(_text_w(league, lf))
    hex_w = min(max(tw + 210, 380), 700)
    _hex_frame(d, W // 2, LEAGUE_CY, hex_w, LEAGUE_H)
    _gold_text(img, (W // 2, LEAGUE_CY), league, lf, anchor="mm")
    d = ImageDraw.Draw(img)

    # ------- التاريخ والوقت
    kf = _fit_font(kickoff_text, "Tajawal-Bold.ttf", 33, 20, 660)
    draw_text(d, (W // 2 + 1, DATE_CY + 1), kickoff_text, kf, (0, 0, 0), anchor="mm")
    draw_text(d, (W // 2, DATE_CY), kickoff_text, kf, (245, 241, 229), anchor="mm")

    # ------- شعاع دهبي رفيع ورا الشعارات (زي المرجع)
    beam = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(beam).line([(40, BADGE_CY), (W - 40, BADGE_CY)], fill=(198, 158, 88), width=2)
    beam = beam.filter(ImageFilter.GaussianBlur(3))
    fade = Image.new("L", (W, 1), 0)
    for x in range(W):
        t = max(0.0, 1.0 - abs(x - W / 2) / (W / 2))
        fade.putpixel((x, 0), int(255 * (t ** 1.2)))
    beam = Image.composite(beam, Image.new("RGB", (W, H), (0, 0, 0)), fade.resize((W, H)))
    from PIL import ImageChops
    img = ImageChops.add(img, beam)

    # ------- الشعارات
    img = _badge_halo(img, COL_L, BADGE_CY, 172, 62)
    img = _badge_halo(img, COL_R, BADGE_CY, 172, 62)
    ok_l = _badge_fit(img, home_badge, COL_L, BADGE_CY, BADGE_BOX)
    ok_r = _badge_fit(img, away_badge, COL_R, BADGE_CY, BADGE_BOX)
    if not ok_l:
        _badge(img, None, (COL_L, BADGE_CY), 190, home_name)
    if not ok_r:
        _badge(img, None, (COL_R, BADGE_CY), 190, away_name)

    # ------- دايرة «ضد»
    img = _glow(img, W // 2, RING_CY, 96, (255, 205, 110), 55)
    _gold_ring(img, W // 2, RING_CY, RING_R, 5)
    d = ImageDraw.Draw(img)
    draw_text(d, (W // 2, RING_CY), ar("ضد"), _font("Tajawal-ExtraBold.ttf", 40), (255, 246, 214), anchor="mm")

    # ------- أسماء الفرق
    hf = _fit(ar(home_name), "Tajawal-Bold.ttf", 46, 20, 380)
    af = _fit(ar(away_name), "Tajawal-Bold.ttf", 46, 20, 380)
    draw_text(d, (COL_L, NAME_CY), ar(home_name), hf, TEXT, anchor="mm")
    draw_text(d, (COL_R, NAME_CY), ar(away_name), af, TEXT, anchor="mm")

    # ------- لوحات صاحب الأرض / الضيف
    _plate(d, COL_L, PLATE_CY, 208, 38, ar("صاحب الأرض"), _font("Tajawal-Medium.ttf", 22))
    _plate(d, COL_R, PLATE_CY, 168, 38, ar("الضيف"), _font("Tajawal-Medium.ttf", 22))

    # ------- لوحات xG
    if no_stats:
        xg_h = xg_a = "xG —"
    else:
        xg_h = "xG %.2f" % float(lambda_home or 0)
        xg_a = "xG %.2f" % float(lambda_away or 0)
    _plate(d, COL_L, XG_CY, 232, 50, xg_h, _font("Tajawal-ExtraBold.ttf", 28))
    _plate(d, COL_R, XG_CY, 232, 50, xg_a, _font("Tajawal-ExtraBold.ttf", 28))

    # ------- مفيش موديل: كارت «بيانات غير كافية» بدل نسب مخترعة
    if no_stats:
        note = ar("بيانات غير كافية")
        nf = _fit(note, "Tajawal-Bold.ttf", 58, 30, 720)
        box = [150, 900, W - 150, 1020]
        _rounded_rect(d, box, 26, fill=(15, 14, 10), outline=GOLD_DARK, width=3)
        draw_text(d, (W // 2, 960), note, nf, GOLD_LIGHT, anchor="mm")
        sub = ar("الماتش ده لسه من غير تحليل احتمالي")
        draw_text(d, (W // 2, 1062), sub, _fit(sub, "Tajawal-Medium.ttf", 30, 18, 720),
                  (206, 200, 186), anchor="mm")
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "PNG", optimize=True)
        return buf.getvalue()

    # ------- الصفوف: التسمية + البار + النسبة
    p = _pcts(probs, pcts)
    labels = (ar("فوز %s" % home_name), ar("تعادل"), ar("فوز %s" % away_name))
    for i, (label, pct) in enumerate(zip(labels, p)):
        lab_y, bar_y = ROWS[i]
        lfont = _fit(label, "Tajawal-Bold.ttf", 34, 18, 470)
        draw_text(d, (LABEL_X, lab_y), label, lfont, TEXT, anchor="lm")
        _gold_text(img, (NUM_X, lab_y), "%d%%" % pct, _font("Tajawal-ExtraBold.ttf", 46), anchor="rm")
        d = ImageDraw.Draw(img)
        _bar(img, d, BAR_X0, BAR_X1, bar_y, pct / 100.0)
        d = ImageDraw.Draw(img)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


if __name__ == "__main__":
    png = render_template_card(
        league_name="الدوري الإسباني",
        home_name="برشلونة",
        away_name="ريال سوسييداد",
        kickoff_text="19 ديسمبر 2026 - 21:45",
        probs={"home": 0.65, "draw": 0.20, "away": 0.15},
        lambda_home=2.33,
        lambda_away=1.06,
    )
    open("/downloads/tpl-empty-card.png", "wb").write(png)
    print("template saved")
