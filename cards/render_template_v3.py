"""كارت LEO على قالب مينا الفاضي (النسخة الدهبية الجديدة) — بنكتب البيانات بس.

القالب (assets/reference_empty2.jpg) هو التصميم الكامل بكل الفروع فاضية: إطار
الدوري، سطر التاريخ المنقّط، بلاطات الأسماء الكبيرة، بلاطات xG الصغيرة تحتها،
صناديق النسب، والبارات. مفيش أي إعادة رسم لأي عنصر دهبي: بنكتب النص ونحط
الشعارات ونلوّن البارات بالعرض المطلوب، وبنسد النصوص الثابتة اللي في القالب
(سطر التاريخ و«فوز روما / تعادل / فوز يوفنتوس») بقطعة من نفس المكان.
"""
import io
import os
import re
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

from cards.render import TEXT, _badge, _font, _fit_font, ar, draw_text
from cards.render_template import _fit, _gold_text, _text_w

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(HERE, "assets", "reference_empty2.jpg")

TW, TH = 1024, 1280          # مقاس القالب الأصلي
W, H = 1080, 1350            # مقاس الكارت النهائي
S = W / TW                   # معامل التحويل


def _x(v: float) -> int:
    return int(round(v * S))


def _y(v: float) -> int:
    return int(round(v * S))


# ------- أماكن العناصر (مقيسة على القالب بمقاس 1024×1280)
HEX_CX, HEX_CY = 512, 238          # اسم الدوري جوه الإطار السداسي
DATE_CX, DATE_CY = 512, 311        # سطر التاريخ فوق النقاط
DATE_BOX = (352, 292, 670, 330)    # شريط النقاط اللي في القالب

PLATE_L = (212, 564)               # بلاطة اسم صاحب الأرض
PLATE_R = (814, 564)
XG_L = (200, 639)                  # بلاطة xG الصغيرة شمال (فاضية في القالب)
XG_R = (826, 639)

CREST_L = (212, 420)               # مركز الشعار شمال
CREST_R = (814, 420)
CREST_BOX = 196                    # أقصى ارتفاع للشعار

BAR_X0, BAR_X1 = 76, 802
ROWS = (                           # (منتصف سطر الوصف، أعلى البار، أسفل البار، منتصف صندوق النسبة)
    (720, 747, 776, 736),
    (836, 867, 895, 855),
    (953, 987, 1015, 975),
)
LABEL_X = 78
LABEL_W = 300
VAL_CX = 894

# شريط البونص تحت — نفس سطر ومقاس وستايل النسخة اللي وافقت عليها،
# والنص بيتوسط المساحة اللي بعد أيقونة المخطط (الأيقونة نفسها من القالب)
BOTTOM_CX, BOTTOM_CY = 567, 1103
BOTTOM_W = 620

TRACK_SRC_X = 600                  # عمود نضيف من التراك بننسخ منه
BAR_CAP = 17                       # كاب البار المدوّر اللي بنسيبه من القالب

# الشعارات الغامقة (زي توتنهام الكحلي) مش بتبان على الخلفية الغامقة: بنرفع
# سطوعها بس، من غير ما نغيّر ألوانها ومن غير أي بلاطة أو هالة وراها.
DARK_CREST_MEAN = 95               # أقل من كده يعتبر شعار غامق
DARK_CREST_TARGET = 122            # الوسط اللي بنوصّل الشعار الغامق ليه
DARK_CREST_MAX_GAIN = 2.6

GRAD_STOPS = ((0.0, (198, 128, 6)), (0.5, (255, 238, 92)), (1.0, (196, 126, 4)))


def _template() -> Image.Image:
    img = Image.open(TEMPLATE).convert("RGB")
    if img.size != (TW, TH):
        img = img.resize((TW, TH), Image.LANCZOS)
    return img.resize((W, H), Image.LANCZOS)


def _erase_soft(img: Image.Image, box, gap: int = 3, feather: int = 10):
    """مسح بتدريج رأسي بين الصف اللي فوق والصف اللي تحت، بحواف مدموجة."""
    x0, y0, x1, y1 = [_x(box[0]), _y(box[1]), _x(box[2]), _y(box[3])]
    top = img.crop((x0, y0 - gap - 1, x1, y0 - 1)).resize((x1 - x0, 1), Image.LANCZOS)
    bot = img.crop((x0, y1 + 1, x1, y1 + gap + 1)).resize((x1 - x0, 1), Image.LANCZOS)
    h = y1 - y0
    fill = Image.new("RGB", (x1 - x0, h))
    for i in range(h):
        row = Image.blend(top, bot, i / max(h - 1, 1))
        fill.paste(row.resize((x1 - x0, 1)), (0, i))
    mask = Image.new("L", (x1 - x0, h), 255).filter(ImageFilter.GaussianBlur(feather))
    img.paste(fill, (x0, y0), mask)


def _erase_gap(img: Image.Image, box, src_x: int, feather: int = 12):
    """مسح سطر الوصف: قطعة من نفس الصف (نفس حجم الحبيبات) مع ضبط سطوع كل سطر على حيطة المكان.

    من غير numpy: بنحسب سطوع كل سطر لوحده وبننعّم منحنى السطوع، فالخياطة متبانش.
    """
    from PIL import ImageStat

    x0, y0, x1, y1 = [_x(box[0]), _y(box[1]), _x(box[2]), _y(box[3])]
    w, h = x1 - x0, y1 - y0
    sx = _x(src_x)
    patch = img.crop((sx, y0, sx + w, y1))
    left = img.crop((x0 - 16, y0, x0 - 2, y1))
    right = img.crop((x1 + 2, y0, x1 + 16, y1))
    gains = []
    for row in range(h):
        ref = (ImageStat.Stat(left.crop((0, row, left.width, row + 1))).mean[0]
               + ImageStat.Stat(right.crop((0, row, right.width, row + 1))).mean[0]) / 2.0
        cur = max(ImageStat.Stat(patch.crop((0, row, w, row + 1))).mean[0], 1.0)
        gains.append(min(max(ref / cur, 0.35), 2.2))
    smooth = []
    for i in range(h):
        window = gains[max(0, i - 4): min(h, i + 5)]
        smooth.append(sum(window) / len(window))
    out = Image.new("RGB", (w, h))
    for row in range(h):
        g = smooth[row]
        lut = [min(255, max(0, int(v * g))) for v in range(256)] * 3
        out.paste(patch.crop((0, row, w, row + 1)).point(lut), (0, row))
    mask = Image.new("L", (w, h), 255).filter(ImageFilter.GaussianBlur(feather))
    img.paste(out, (x0, y0), mask)


def _lift_dark(logo: Image.Image) -> Image.Image:
    """يرفع سطوع الشعار الغامق بس (مع الحفاظ على ألوانه ونفس الشفافية).

    الشعارات الفاتحة بتفضل زي ما هي بالبكسل — الرفع بيحصل للغامق فقط.
    من غير numpy: إحصاء على البكسلات غير الشفافة + جدول تحويل لوني.
    """
    from PIL import ImageStat

    if logo.mode != "RGBA":
        logo = logo.convert("RGBA")
    mask = logo.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    if not mask.getbbox():
        return logo
    rgb = logo.convert("RGB")
    mean = sum(ImageStat.Stat(rgb, mask).mean) / 3.0
    if mean >= DARK_CREST_MEAN:
        return logo
    gamma_lut = [int(round(255.0 * ((i / 255.0) ** 0.82))) for i in range(256)]
    lifted = rgb.point(gamma_lut * 3)
    mean2 = sum(ImageStat.Stat(lifted, mask).mean) / 3.0
    gain = min(DARK_CREST_MAX_GAIN, DARK_CREST_TARGET / max(mean2, 1.0))
    gain_lut = [min(255, int(round(i * gain))) for i in range(256)]
    lifted = lifted.point(gain_lut * 3)
    out = lifted.convert("RGBA")
    out.putalpha(logo.getchannel("A"))
    return out


def _crest(img: Image.Image, data: Optional[bytes], center, box: int) -> bool:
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
    logo = _lift_dark(logo)
    k = _y(box) / logo.height
    if logo.width * k > _x(box) * 1.35:
        k = (_x(box) * 1.35) / logo.width
    nw, nh = max(1, int(round(logo.width * k))), max(1, int(round(logo.height * k)))
    logo = logo.resize((nw, nh), Image.LANCZOS)
    img.paste(logo, (_x(center[0]) - nw // 2, _y(center[1]) - nh // 2), logo)
    return True


def _grad_bar(img: Image.Image, x0: int, x1: int, y0: int, y1: int):
    w, h = x1 - x0, y1 - y0
    if w < 4 or h < 4:
        return
    grad = Image.new("RGB", (w, h))
    px = grad.load()
    for i in range(w):
        t = i / max(w - 1, 1)
        col = GRAD_STOPS[-1][1]
        for (p0, c0), (p1, c1) in zip(GRAD_STOPS, GRAD_STOPS[1:]):
            if p0 <= t <= p1:
                f = (t - p0) / max(p1 - p0, 1e-6)
                col = tuple(int(c0[j] + (c1[j] - c0[j]) * f) for j in range(3))
                break
        for j in range(h):
            px[i, j] = col
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=255)
    img.paste(grad, (x0, y0), mask)


def _calendar_icon(d: ImageDraw.ImageDraw, cx: int, cy: int, size: int = 30):
    gold = (226, 182, 62)
    w, h = size, size - 4
    x0, y0 = cx - w // 2, cy - h // 2
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=4, outline=gold, width=2)
    d.rectangle([x0 + 1, y0 + 1, x0 + w - 1, y0 + h // 3], fill=gold)
    d.line([x0 + 1, y0 + h // 3, x0 + w - 1, y0 + h // 3], fill=gold, width=2)
    for dx in (w // 4, w - w // 4):
        d.line([x0 + dx, y0 - 3, x0 + dx, y0 + 3], fill=gold, width=2)


def _latin_digits(text: str) -> str:
    return str(text).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))


def _ink_baseline(label: str, font, cy: int) -> int:
    """خط الأساس اللي يوسّط حبر النص (مش مقاس الخط) على cy بالظبط."""
    probe = Image.new("L", (900, 300), 0)
    ImageDraw.Draw(probe).text((40, 200), label, font=font, fill=255, anchor="ms")
    pb = probe.getbbox()
    if not pb:
        return cy
    return cy - int(round((pb[1] + pb[3]) / 2.0 - 200))


def _centered_text(img: Image.Image, label: str, font, cx: int, cy: int,
                   color=(250, 249, 246), shadow: bool = True):
    """يكتب النص بحيث يكون وسط الحبر (مش خط الأساس) على النقطة المطلوبة بالظبط."""
    base = _ink_baseline(label, font, cy)
    d = ImageDraw.Draw(img)
    if shadow:
        draw_text(d, (cx + 1, base + 1), label, font, (0, 0, 0), anchor="ms")
    draw_text(d, (cx, base), label, font, color, anchor="ms")


def render_template_v3_card(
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
    rows3: Optional[list] = None,
    promo_text: str = "",
    no_stats: bool = False,
    **kwargs,
) -> bytes:
    from cards.render_template import _pcts

    img = _template()

    # ------- اسم الدوري جوه الإطار السداسي
    league = ar(league_name or "")
    if league:
        lf = _fit(league, "Tajawal-Bold.ttf", _y(44), _y(20), _x(360))
        _gold_text(img, (_x(HEX_CX), _y(HEX_CY)), league, lf, anchor="mm")

    # ------- سطر التاريخ: أرقام لاتينية + أيقونة تقويم (مكان النقاط في القالب)
    _erase_soft(img, DATE_BOX)
    ktext = _latin_digits(kickoff_text or "")
    if ktext:
        d = ImageDraw.Draw(img)
        kf = _fit_font(ktext, "Tajawal-Bold.ttf", _y(31), _y(18), _x(430))
        tw = int(_text_w(ktext, kf, direction="ltr"))
        cx = _x(DATE_CX) - _x(14)
        draw_text(d, (cx + 1, _y(DATE_CY) + 1), ktext, kf, (0, 0, 0), anchor="mm")
        draw_text(d, (cx, _y(DATE_CY)), ktext, kf, (245, 241, 229), anchor="mm")
        _calendar_icon(d, cx + tw // 2 + _x(26), _y(DATE_CY), size=_y(30))

    # ------- الشعارات (دقة عالية، من غير أي هالة أو بلاطة)
    if not _crest(img, home_badge, CREST_L, CREST_BOX):
        _badge(img, None, (_x(CREST_L[0]), _y(CREST_L[1])), _y(150), home_name)
    if not _crest(img, away_badge, CREST_R, CREST_BOX):
        _badge(img, None, (_x(CREST_R[0]), _y(CREST_R[1])), _y(150), away_name)

    # ------- أسماء الفرق جوه البلاطات الكبيرة
    d = ImageDraw.Draw(img)
    hf = _fit(ar(home_name or ""), "Tajawal-Bold.ttf", _y(46), _y(20), _x(300))
    af = _fit(ar(away_name or ""), "Tajawal-Bold.ttf", _y(46), _y(20), _x(300))
    draw_text(d, (_x(PLATE_L[0]), _y(PLATE_L[1])), ar(home_name or ""), hf, (250, 249, 246), anchor="mm")
    draw_text(d, (_x(PLATE_R[0]), _y(PLATE_R[1])), ar(away_name or ""), af, (250, 249, 246), anchor="mm")

    # ------- xG جوه البلاطة الصغيرة: حجم الخط محسوب على العرض الداخلي، والحبر متوسّط جواها
    for cx, val in ((XG_L[0], lambda_home), (XG_R[0], lambda_away)):
        label = "xG —" if no_stats else "xG %.2f" % float(val or 0)
        f = _fit(label, "Tajawal-ExtraBold.ttf", _y(40), _y(15), _x(160), direction="ltr")
        base = _ink_baseline(label, f, _y(639))
        d = ImageDraw.Draw(img)
        draw_text(d, (_x(cx) + 1, base + 1), label, f, (0, 0, 0), anchor="ms")
        _gold_text(img, (_x(cx), base), label, f, anchor="ms")

    # ------- النسب والبارات
    # rows3: صفوف بديلة (سوق + نسبته) بنفس مكان وستايل الصفوف التلاتة في القالب —
    # بتستخدم لكارت الأسواق (أكثر/أقل أهداف، الفريقين يسجلوا، فرصة مزدوجة…)
    # من غير أي تغيير في القالب نفسه.
    if rows3:
        labels = [ar(str(t[0])) for t in rows3]
        pcts3 = [int(round(float(t[1]))) for t in rows3]
    else:
        pcts3 = _pcts(probs or {}, pcts)
        labels = ["فوز " + ar(home_name or ""), "تعادل", "فوز " + ar(away_name or "")]
    for i, (lab_y, bar_top, bar_bot, val_y) in enumerate(ROWS):
        # مسح سطر الوصف القديم من القالب («فوز روما» …) بقطعة من نفس الصف
        _erase_gap(img, (58, lab_y - 24, 400, lab_y + 24), 430)
        # مسح تعبئة البار القديمة: عمود نضيف من التراك، والكابات الأصلية بتفضل زي ما هي
        y0, y1 = _y(bar_top) - 1, _y(bar_bot) + 1
        cap = _x(BAR_CAP)
        clean = img.crop((_x(TRACK_SRC_X), y0, _x(TRACK_SRC_X) + 1, y1)).resize(
            (_x(BAR_X1) - _x(BAR_X0) - 2 * cap, y1 - y0), Image.LANCZOS)
        img.paste(clean, (_x(BAR_X0) + cap, y0))

        d = ImageDraw.Draw(img)
        lf = _fit(labels[i], "Tajawal-Bold.ttf", _y(36), _y(18), _x(LABEL_W))
        draw_text(d, (_x(LABEL_X), _y(lab_y)), labels[i], lf, (242, 241, 238), anchor="lm")

        pct = int(pcts3[i])
        w = int(round((_x(BAR_X1) - _x(BAR_X0)) * pct / 100.0))
        _grad_bar(img, _x(BAR_X0), _x(BAR_X0) + max(w, 8), y0 + 2, y1 - 2)

        d = ImageDraw.Draw(img)
        txt = "%d%%" % pct
        vf = _fit(txt, "Tajawal-ExtraBold.ttf", _y(46), _y(26), _x(112))
        vbase = _ink_baseline(txt, vf, _y(val_y))
        draw_text(d, (_x(VAL_CX) + 1, vbase + 1), txt, vf, (0, 0, 0), anchor="ms")
        _gold_text(img, (_x(VAL_CX), vbase), txt, vf, anchor="ms")

    # ------- سطر البونص جوه الشريط السفلي (نفس سطر النسخة المعتمدة)
    if not promo_text:
        # المستخدم رفض أي كود/بونص — نشيل الشريط الفاضي نفسه بدل ما يبان مربع فاضي.
        _erase_soft(img, (112, 1052, 912, 1152), gap=8, feather=16)
    if promo_text:
        promo_text = re.sub(r"(\d+(?:\.\d+)?%)", "\u2066\\1\u2069", promo_text)
        d = ImageDraw.Draw(img)
        pf = _fit(ar(promo_text), "Tajawal-Bold.ttf", _y(34), _y(18), _x(BOTTOM_W))
        draw_text(d, (_x(BOTTOM_CX), _y(BOTTOM_CY) + 1), ar(promo_text), pf, (0, 0, 0), anchor="mm")
        draw_text(d, (_x(BOTTOM_CX), _y(BOTTOM_CY)), ar(promo_text), pf, (247, 240, 220), anchor="mm")

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


if __name__ == "__main__":
    png = render_template_v3_card(
        league_name="الدوري الإسباني",
        home_name="برشلونة",
        away_name="ريال سوسيداد",
        kickoff_text="19 ديسمبر 2026 - 21:45",
        probs={"home": 0.65, "draw": 0.20, "away": 0.15},
        lambda_home=2.33,
        lambda_away=1.06,
    )
    open("/downloads/tpl-v3-empty-card.png", "wb").write(png)
    print("template v3 saved")
