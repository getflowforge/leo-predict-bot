"""
LEO PREDICT — محرك كرة القدم (Poisson + Dixon-Coles)

الطبقة الأصلية من ملف Starter محفوظة كما هي في آخر الملف (poisson_probability,
illustrative_match_probabilities) وتم بناء المحرك الحقيقي فوقها.

الفكرة:
  lam_home = mu * home_adv * attack[home] * defense[away]
  lam_away = mu            * attack[away] * defense[home]

  - mu: متوسط أهداف الفريق الواحد في مباراة (من بيانات التدريب)
  - home_adv: معامل أفضلية الأرض
  - attack/defense: قوة الهجوم والدفاع لكل فريق (متوسط = 1)
  - rho: تصحيح Dixon-Coles للنتائج الصغيرة (0-0، 1-0، 0-1، 1-1)

كل الأرقام تُقدَّر من نتائج مباريات حقيقية فقط. لا يوجد أي رقم افتراضي.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# أساسيات
# ---------------------------------------------------------------------------


def poisson_probability(lmbda: float, goals: int) -> float:
    """Poisson probability for a non-negative goal count."""
    if lmbda < 0 or goals < 0:
        raise ValueError("lambda and goals must be non-negative")
    return math.exp(-lmbda) * (lmbda ** goals) / math.factorial(goals)


def _poisson_pmf(lmbda: float, max_goals: int) -> List[float]:
    out = [math.exp(-lmbda)]
    for k in range(1, max_goals + 1):
        out.append(out[-1] * lmbda / k)
    return out


# ---------------------------------------------------------------------------
# مباراة تدريب
# ---------------------------------------------------------------------------


@dataclass
class Match:
    date: datetime
    home_id: int
    away_id: int
    home_goals: int
    away_goals: int
    home_name: str = ""
    away_name: str = ""

    @property
    def outcome(self) -> str:
        if self.home_goals > self.away_goals:
            return "home"
        if self.home_goals < self.away_goals:
            return "away"
        return "draw"


@dataclass
class ModelParams:
    mu: float
    home_adv: float
    attack: Dict[int, float]
    defense: Dict[int, float]
    rho: float
    n_matches: int = 0
    fitted_at: Optional[datetime] = None
    pooled: bool = False  # نموذج مجمّع (fallback) — يقبل فرق مش موجودة في تاريخه
    notes: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# تقدير المعاملات (Poisson multiplicative / IPF مع أوزان زمنية)
# ---------------------------------------------------------------------------


def _weights(matches: Sequence[Match], ref_date: datetime, half_life_days: float) -> List[float]:
    w = []
    for m in matches:
        age = (ref_date - m.date).total_seconds() / 86400.0
        if age < 0:
            age = 0.0
        w.append(0.5 ** (age / half_life_days))
    return w


def fit_model(
    matches: Sequence[Match],
    ref_date: Optional[datetime] = None,
    half_life_days: float = 180.0,
    iterations: int = 40,
    prior_matches: float = 4.0,
    estimate_rho: bool = True,
) -> Optional[ModelParams]:
    """تقدير معاملات النموذج من مباريات حقيقية سابقة فقط.

    prior_matches: قوة الانسحاب نحو المتوسط (بعدد مباريات مكافئة) لتقليل
    المبالغة في فرق صغير في بداية الموسم.
    """
    if not matches:
        return None
    ref_date = ref_date or max(m.date for m in matches)
    w = _weights(matches, ref_date, half_life_days)
    total_w = sum(w)
    if total_w <= 0:
        return None

    teams = sorted({m.home_id for m in matches} | {m.away_id for m in matches})
    att = {t: 1.0 for t in teams}
    dfn = {t: 1.0 for t in teams}

    # متوسط الأهداف: نقدّر mu و home_adv من المتوسطات المرجحة
    goals = sum(w[i] * (m.home_goals + m.away_goals) for i, m in enumerate(matches))
    mu = goals / (2.0 * total_w)
    home_goals = sum(w[i] * m.home_goals for i, m in enumerate(matches))
    away_goals = sum(w[i] * m.away_goals for i, m in enumerate(matches))
    home_adv = (home_goals / total_w) / max(away_goals / total_w, 1e-9)
    if not (0.5 < home_adv < 2.5):
        home_adv = min(max(home_adv, 0.5), 2.5)

    for _ in range(iterations):
        num_a = {t: 0.0 for t in teams}
        den_a = {t: 0.0 for t in teams}
        num_d = {t: 0.0 for t in teams}
        den_d = {t: 0.0 for t in teams}
        for i, m in enumerate(matches):
            wi = w[i]
            h, a = m.home_id, m.away_id
            exp_h = mu * home_adv * dfn[a]
            exp_a = mu * dfn[h]
            num_a[h] += wi * m.home_goals
            num_a[a] += wi * m.away_goals
            den_a[h] += wi * exp_h
            den_a[a] += wi * exp_a
            num_d[a] += wi * m.home_goals
            num_d[h] += wi * m.away_goals
            den_d[a] += wi * exp_h
            den_d[h] += wi * exp_a
        for t in teams:
            # انسحاب نحو 1.0 بمقدار prior_matches مباريات
            a_hat = (num_a[t] + prior_matches * 1.0) / (den_a[t] + prior_matches * 1.0)
            d_hat = (num_d[t] + prior_matches * 1.0) / (den_d[t] + prior_matches * 1.0)
            att[t] = max(a_hat, 0.05)
            dfn[t] = max(d_hat, 0.05)
        # إعادة تطبيع: متوسط الهجوم = 1 ومتوسط الدفاع = 1
        ma = sum(att.values()) / len(att)
        md = sum(dfn.values()) / len(dfn)
        att = {t: v / ma for t, v in att.items()}
        dfn = {t: v / md for t, v in dfn.items()}

    params = ModelParams(
        mu=mu,
        home_adv=home_adv,
        attack=att,
        defense=dfn,
        rho=0.0,
        n_matches=len(matches),
        fitted_at=ref_date,
    )
    if estimate_rho:
        params.rho = _estimate_rho(matches, w, params)
    return params


def _lambdas(params: ModelParams, home_id: int, away_id: int) -> Tuple[float, float]:
    # فريق مش موجود في النموذج = مفيش توقع (مفيش تخمين) — إلا في النموذج المجمّع
    # (fallback للدوريات اللي مالهاش تاريخ)، هناك بنستخدم متوسط الدوري (1.0).
    if not params.pooled and (home_id not in params.attack or away_id not in params.attack):
        return 0.0, 0.0
    a_h = params.attack.get(home_id, 1.0)
    d_h = params.defense.get(home_id, 1.0)
    a_a = params.attack.get(away_id, 1.0)
    d_a = params.defense.get(away_id, 1.0)
    lam_h = params.mu * params.home_adv * a_h * d_a
    lam_a = params.mu * a_a * d_h
    return max(lam_h, 0.02), max(lam_a, 0.02)


def _tau(h: int, a: int, lam_h: float, lam_a: float, rho: float) -> float:
    if h == 0 and a == 0:
        return 1.0 - lam_h * lam_a * rho
    if h == 0 and a == 1:
        return 1.0 + lam_h * rho
    if h == 1 and a == 0:
        return 1.0 + lam_a * rho
    if h == 1 and a == 1:
        return 1.0 - rho
    return 1.0


def _estimate_rho(matches: Sequence[Match], w: Sequence[float], params: ModelParams) -> float:
    best_rho, best_ll = 0.0, -1e18
    for rho in (-0.15, -0.12, -0.09, -0.06, -0.03, 0.0, 0.03):
        ll = 0.0
        for i, m in enumerate(matches):
            lam_h, lam_a = _lambdas(params, m.home_id, m.away_id)
            if lam_h <= 0 or lam_a <= 0:
                continue
            tau = _tau(min(m.home_goals, 1), min(m.away_goals, 1), lam_h, lam_a, rho)
            if tau <= 0:
                ll = -1e17
                break
            ll += w[i] * (
                math.log(tau)
                + (-lam_h + m.home_goals * math.log(lam_h) - math.lgamma(m.home_goals + 1))
                + (-lam_a + m.away_goals * math.log(lam_a) - math.lgamma(m.away_goals + 1))
            )
        if ll > best_ll:
            best_ll, best_rho = ll, rho
    return best_rho


# ---------------------------------------------------------------------------
# التوقع
# ---------------------------------------------------------------------------


def score_matrix(lam_h: float, lam_a: float, rho: float = 0.0, max_goals: int = 10) -> List[List[float]]:
    ph = _poisson_pmf(lam_h, max_goals)
    pa = _poisson_pmf(lam_a, max_goals)
    mat = [[ph[h] * pa[a] for a in range(max_goals + 1)] for h in range(max_goals + 1)]
    if rho:
        for h in range(2):
            for a in range(2):
                mat[h][a] *= _tau(h, a, lam_h, lam_a, rho)
    return mat


def predict(params: ModelParams, home_id: int, away_id: int) -> Optional[dict]:
    """يرجع احتمالات 1X2 + الأهداف المتوقعة، أو None لو فريق غير موجود في النموذج."""
    lam_h, lam_a = _lambdas(params, home_id, away_id)
    if lam_h <= 0 or lam_a <= 0:
        return None
    mat = score_matrix(lam_h, lam_a, params.rho)
    home = draw = away = 0.0
    for h, row in enumerate(mat):
        for a, p in enumerate(row):
            if h > a:
                home += p
            elif h == a:
                draw += p
            else:
                away += p
    total = home + draw + away
    if total <= 0:
        return None
    probs = {"home": home / total, "draw": draw / total, "away": away / total}
    # أكثر النتائج احتمالًا
    flat = [(mat[h][a], h, a) for h in range(len(mat)) for a in range(len(mat))]
    flat.sort(reverse=True)
    top = [{"score": f"{h}-{a}", "prob": p / total} for p, h, a in flat[:3]]
    return {
        "probs": probs,
        "lambda_home": lam_h,
        "lambda_away": lam_a,
        "top_scores": top,
        "rho": params.rho,
        "n_matches": params.n_matches,
    }


# ---------------------------------------------------------------------------
# النسخة الأصلية من Starter (محفوظة بدون تعديل)
# ---------------------------------------------------------------------------


def illustrative_match_probabilities(home_xg: float, away_xg: float, max_goals: int = 8):
    """
    Illustrative calculation only. Inputs must come from a validated data pipeline.
    Returns home/draw/away probabilities; not a real fixture forecast.
    """
    if home_xg < 0 or away_xg < 0:
        raise ValueError("xG values must be non-negative")
    home_win = draw = away_win = 0.0
    for h in range(max_goals + 1):
        ph = poisson_probability(home_xg, h)
        for a in range(max_goals + 1):
            p = ph * poisson_probability(away_xg, a)
            if h > a:
                home_win += p
            elif h == a:
                draw += p
            else:
                away_win += p
    total = home_win + draw + away_win
    return {"home": home_win/total, "draw": draw/total, "away": away_win/total}
