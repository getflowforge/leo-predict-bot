"""LEO PREDICT — محرك التنس (Elo + تعديل الأرضية).

- Elo عام لكل لاعب + Elo لكل أرضية (صلبة/ترابي/نجيل/سجاد).
- التوقع بيخلط الاتنين، والتحديث بعد كل مباراة.
- مفيش أي رقم افتراضي: اللاعب الجديد يبدأ من 1500 (نقطة بداية إيلو القياسية).

دالة elo_expected_score الأصلية من ملف Starter محفوظة زي ما هي في آخر الملف.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

START_RATING = 1500.0
K_OVERALL = 24.0
K_SURFACE = 32.0
SURFACE_WEIGHT = 0.35     # وزن إيلو الأرضية في التوقع
HOME_ADV = 0.0            # التنس مفيش فيه أرض للاعب


@dataclass
class PlayerRating:
    overall: float = START_RATING
    surface: Dict[str, float] = field(default_factory=dict)
    matches: int = 0

    def for_surface(self, surface: Optional[str]) -> float:
        if not surface:
            return self.overall
        return self.surface.get(surface.lower(), self.overall)

    def blended(self, surface: Optional[str]) -> float:
        s = self.for_surface(surface)
        return (1 - SURFACE_WEIGHT) * self.overall + SURFACE_WEIGHT * s


class EloTable:
    def __init__(self) -> None:
        self.players: Dict[str, PlayerRating] = {}

    def get(self, player_id: str) -> PlayerRating:
        if player_id not in self.players:
            self.players[player_id] = PlayerRating()
        return self.players[player_id]

    def expected(self, a_id: str, b_id: str, surface: Optional[str]) -> float:
        ra = self.get(a_id).blended(surface)
        rb = self.get(b_id).blended(surface)
        return 1.0 / (1.0 + 10 ** ((rb - ra) / 400.0))

    def update(self, winner_id: str, loser_id: str, surface: Optional[str]) -> None:
        w = self.get(winner_id)
        l = self.get(loser_id)
        exp_w = 1.0 / (1.0 + 10 ** ((l.overall - w.overall) / 400.0))
        w.overall += K_OVERALL * (1 - exp_w)
        l.overall += K_OVERALL * (0 - (1 - exp_w))
        if surface:
            key = surface.lower()
            ws = w.surface.get(key, w.overall)
            ls = l.surface.get(key, l.overall)
            exp_ws = 1.0 / (1.0 + 10 ** ((ls - ws) / 400.0))
            w.surface[key] = ws + K_SURFACE * (1 - exp_ws)
            l.surface[key] = ls + K_SURFACE * (0 - (1 - exp_ws))
        w.matches += 1
        l.matches += 1


MIN_MATCHES_FOR_PREDICTION = 3


def build_ratings(matches: List[Dict]) -> EloTable:
    """يبني تصنيفات إيلو من مباريات حقيقية مرتبة زمنيًا."""
    table = EloTable()
    for m in sorted(matches, key=lambda x: (x.get("date") or "", x.get("id") or "")):
        wid, lid = m.get("winner_id"), m.get("loser_id")
        if wid and lid and wid != lid:
            table.update(wid, lid, m.get("surface"))
    return table


def predict_upcoming(table: EloTable, a_id: Optional[str], b_id: Optional[str], surface: Optional[str]):
    """يرجع احتمالات لو اللاعبين عندهم بيانات كافية، وإلا None (مفيش تخمين)."""
    if not a_id or not b_id:
        return None
    ra, rb = table.players.get(a_id), table.players.get(b_id)
    if not ra or not rb:
        return None
    if ra.matches < MIN_MATCHES_FOR_PREDICTION or rb.matches < MIN_MATCHES_FOR_PREDICTION:
        return None
    return predict_match(table, a_id, b_id, surface)


def predict_match(table: EloTable, a_id: str, b_id: str, surface: Optional[str]) -> Dict[str, float]:
    p_a = table.expected(a_id, b_id, surface)
    return {"a": p_a, "b": 1.0 - p_a}


def backtest_elo(matches: List[Dict], min_matches: int = 5) -> Dict[str, object]:
    """اختبار walk-forward: كل مباراة بتتوقع بتصنيفات ما قبلها فقط.

    matches: [{'date','winner_id','loser_id','surface','winner_name','loser_name'}] مرتبة زمنيًا.
    """
    import math

    table = EloTable()
    rows = []
    for m in sorted(matches, key=lambda x: (x.get("date") or "", x.get("id") or "")):
        wid, lid = m.get("winner_id"), m.get("loser_id")
        if not wid or not lid or wid == lid:
            continue
        w, l = table.get(wid), table.get(lid)
        if w.matches >= min_matches and l.matches >= min_matches:
            p = table.expected(wid, lid, m.get("surface"))
            # احتمالية إن الفائز الحقيقي يكسب
            rows.append(
                {
                    "date": m.get("date"),
                    "surface": m.get("surface"),
                    "tour": m.get("tour"),
                    "p_winner": p,
                    "pick_correct": p >= 0.5,
                    "logloss": -math.log(max(p, 1e-12)),
                    "brier": (1 - p) ** 2 + (0 - (1 - p)) ** 2 if False else (1 - p) ** 2,
                }
            )
        table.update(wid, lid, m.get("surface"))

    if not rows:
        return {"n": 0}
    n = len(rows)
    acc = sum(1 for r in rows if r["pick_correct"]) / n
    ll = sum(r["logloss"] for r in rows) / n
    brier = sum((r["p_winner"] - 1.0) ** 2 for r in rows) / n
    high = [r for r in rows if max(r["p_winner"], 1 - r["p_winner"]) >= 0.70]
    return {
        "n": n,
        "accuracy": acc,
        "logloss": ll,
        "brier": brier,
        "high_confidence": {"n": len(high), "accuracy": (sum(1 for r in high if r["pick_correct"]) / len(high)) if high else None},
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# النسخة الأصلية من Starter (محفوظة بدون تعديل)
# ---------------------------------------------------------------------------


def elo_expected_score(player_rating: float, opponent_rating: float) -> float:
    """Basic Elo expected-score estimate; requires validated current ratings."""
    return 1.0 / (1.0 + 10 ** ((opponent_rating - player_rating) / 400.0))
