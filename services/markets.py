"""أسواق إضافية من نفس مصفوفة نتائج المباراة (Poisson + Dixon-Coles).

كل الأرقام هنا مش تقديرات جديدة: هي نفس مصفوفة الأهداف اللي بيطلع منها 1X2،
بس بنجمع خلايا مختلفة منها. يعني لو النموذج بيقول 2.1 هدف متوقع لصاحب الأرض،
فـ«أكثر من ١.٥ هدف» بيطلع من نفس التوزيع — مفيش نموذج تاني ولا أرقام مخترعة.

الشوط الأول: مفيش في النموذج تفصيل للشوطين، فبنستخدم نسبة حقيقية مقيسة من
٦١٧٦ مباراة في الريبو (data/fixtures): ٤٥٪ من الأهداف بتتسجل في الشوط الأول،
ونسبة أهداف صاحب الأرض في الشوط الأول ٥٥.٣٪ مقابل ٥٤.٦٪ في الماتش كامل.
النسب دي مقيسة لكل دوري على حدة في FIRST_HALF.
"""
from __future__ import annotations

import math
from typing import Dict, Optional

from engines.football import score_matrix

# نسبة أهداف الشوط الأول من إجمالي أهداف الماتش — مقيسة من مباريات حقيقية
# (data/fixtures/*.json: 6176 مباراة، 16959 هدف كامل / 7642 في الشوط الأول).
FIRST_HALF = {
    39: 0.4462,   # إنجلترا
    140: 0.4460,  # إسبانيا
    135: 0.4404,  # إيطاليا
    78: 0.4685,   # ألمانيا
    61: 0.4519,   # فرنسا
    233: 0.4523,  # مصر
}
FIRST_HALF_DEFAULT = 0.4506      # كل المباريات
HT_HOME_SHARE = 0.5534           # نسبة أهداف صاحب الأرض في الشوط الأول
FT_HOME_SHARE = 0.5462           # ونفسها في الماتش كامل (عشان نحافظ على أفضلية الأرض)

MAX_GOALS = 10

# معايرة الأسواق: النموذج الخام (بواسون مستقل) بيبالغ في الأهداف. الأرقام دي
# اتعلمت على توقعات موسم ٢٠٢٣ واتأكدت على موسم ٢٠٢٤ (١٧٥٦ مباراة خارج العينة):
# p_معايرة = sigmoid(a * logit(p) + b). بعدها كل سوق بقى أدق من معدله العام.
CALIBRATION = {
    "over_1_5": (0.84, -0.04),
    "over_2_5": (0.836, -0.21),
    "over_3_5": (0.802, -0.388),
    "over_4_5": (0.80, -0.60),
    "btts": (0.616, -0.065),
    "first_half_over_0_5": (1.058, -0.27),
    "first_half_over_1_5": (0.90, -0.35),
}


def _logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _sigmoid(z: float) -> float:
    if z > 30:
        return 1 - 1e-12
    if z < -30:
        return 1e-12
    return 1.0 / (1.0 + math.exp(-z))


def calibrate(key: str, p: float) -> float:
    """يحوّل احتمال خام (0-1) لاحتمال معاير لو السوق ليه معاملات."""
    ab = CALIBRATION.get(key)
    if not ab:
        return p
    return _sigmoid(ab[0] * _logit(p) + ab[1])


def _pct(x: float) -> float:
    return round(max(0.0, min(1.0, x)) * 100.0, 1)


def _first_half_lambdas(lam_h: float, lam_a: float, league_id: Optional[int]) -> tuple:
    """أهداف الشوط الأول المتوقعة: نفس المجموع × نسبة الشوط الأول، وبنفس أفضلية الأرض."""
    share = FIRST_HALF.get(league_id, FIRST_HALF_DEFAULT)
    total_ht = (lam_h + lam_a) * share
    if total_ht <= 0:
        return 0.0, 0.0
    ratio = HT_HOME_SHARE / (1.0 - HT_HOME_SHARE)      # أفضلية الأرض في الشوط الأول
    lh = total_ht * ratio / (1.0 + ratio)
    return lh, total_ht - lh


def markets(lam_home: float, lam_away: float, rho: float = 0.0,
            league_id: Optional[int] = None) -> Dict[str, Dict[str, float]]:
    """كل الأسواق المبنية على الأهداف، كنسب مئوية (0-100)."""
    lam_home = max(float(lam_home or 0), 0.0)
    lam_away = max(float(lam_away or 0), 0.0)
    if lam_home <= 0 or lam_away <= 0:
        return {}

    mat = score_matrix(lam_home, lam_away, rho, MAX_GOALS)
    total = sum(sum(row) for row in mat) or 1.0
    mat = [[p / total for p in row] for row in mat]

    home = draw = away = 0.0
    over = {0.5: 0.0, 1.5: 0.0, 2.5: 0.0, 3.5: 0.0, 4.5: 0.0}
    btts = 0.0
    home_scores = away_scores = 0.0
    home_over = {0.5: 0.0, 1.5: 0.0}
    away_over = {0.5: 0.0, 1.5: 0.0}
    for h, row in enumerate(mat):
        for a, p in enumerate(row):
            if p <= 0:
                continue
            if h > a:
                home += p
            elif h == a:
                draw += p
            else:
                away += p
            tot = h + a
            for line in over:
                if tot > line:
                    over[line] += p
            if h > 0 and a > 0:
                btts += p
            if h > 0:
                home_scores += p
            if a > 0:
                away_scores += p
            if h > 0.5:
                home_over[0.5] += p
            if h > 1.5:
                home_over[1.5] += p
            if a > 0.5:
                away_over[0.5] += p
            if a > 1.5:
                away_over[1.5] += p

    lh1, la1 = _first_half_lambdas(lam_home, lam_away, league_id)
    m1 = score_matrix(lh1, la1, 0.0, MAX_GOALS)
    t1 = sum(sum(row) for row in m1) or 1.0
    h1 = d1 = a1 = 0.0
    over1 = {0.5: 0.0, 1.5: 0.0}
    btts1 = 0.0
    for h, row in enumerate(m1):
        for a, p in enumerate(row):
            p /= t1
            if h > a:
                h1 += p
            elif h == a:
                d1 += p
            else:
                a1 += p
            if h + a > 0.5:
                over1[0.5] += p
            if h + a > 1.5:
                over1[1.5] += p
            if h > 0 and a > 0:
                btts1 += p

    dc1x = calibrate("double_chance", home + draw)
    dc12 = calibrate("double_chance", home + away)
    dcx2 = calibrate("double_chance", draw + away)
    btts_c = calibrate("btts", btts)

    def _over(key: str, p: float) -> float:
        return calibrate(key, p)

    return {
        "home": _pct(home), "draw": _pct(draw), "away": _pct(away),
        "double_chance": {
            "1X": _pct(dc1x),
            "12": _pct(dc12),
            "X2": _pct(dcx2),
        },
        "total": {
            "over_0_5": _pct(_over("over_0_5", over[0.5])),
            "over_1_5": _pct(_over("over_1_5", over[1.5])),
            "over_2_5": _pct(_over("over_2_5", over[2.5])),
            "over_3_5": _pct(_over("over_3_5", over[3.5])),
            "over_4_5": _pct(_over("over_4_5", over[4.5])),
        },
        "under_2_5": _pct(1.0 - _over("over_2_5", over[2.5])),
        "btts": {"yes": _pct(btts_c), "no": _pct(1.0 - btts_c)},
        "team": {
            "home_scores": _pct(home_scores),
            "away_scores": _pct(away_scores),
            "home_over_1_5": _pct(home_over[1.5]),
            "away_over_1_5": _pct(away_over[1.5]),
            "clean_sheet_home": _pct(1.0 - away_scores),
            "clean_sheet_away": _pct(1.0 - home_scores),
        },
        "first_half": {
            "home": _pct(h1), "draw": _pct(d1), "away": _pct(a1),
            "over_0_5": _pct(_over("first_half_over_0_5", over1[0.5])),
            "over_1_5": _pct(_over("first_half_over_1_5", over1[1.5])),
            "btts": _pct(btts1),
        },
        "lambda_home": round(lam_home, 2),
        "lambda_away": round(lam_away, 2),
    }


def pick_markets(mk: Dict, home_name: str = "", away_name: str = "") -> list:
    """ثلاثة أسواق تتحط على الكارت (قالب مينا فيه ٣ صفوف بالظبط).

    الترتيب: الأكثر أهمية للجمهور — فرصة مزدوجة لأقرب فريق، أكثر من ٢.٥ هدف،
    الفريقين يسجلوا. بترجع [(نص السطر، النسبة)].
    """
    if not mk:
        return []
    dc = mk.get("double_chance") or {}
    # "أي فريق يفوز" نادرًا ما تكون رسالة كارت؛ بنختار فرصة الفريق الأقرب مع التعادل
    fav_dc = max(
        [("1X", dc.get("1X", 0), f"فوز {home_name} أو تعادل"),
         ("X2", dc.get("X2", 0), f"فوز {away_name} أو تعادل")],
        key=lambda x: x[1],
    )
    return [
        (fav_dc[2], fav_dc[1]),
        ("أكثر من 2.5 هدف", (mk.get("total") or {}).get("over_2_5", 0)),
        ("الفريقين يسجلوا", (mk.get("btts") or {}).get("yes", 0)),
    ]
