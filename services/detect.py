"""كشف الرياضة تلقائيًا في /analyze: تنس ولا كورة."""
from __future__ import annotations

import unicodedata
from typing import Optional, Tuple


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", (name or "").strip().lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.replace(".", " ").split())


def find_tennis_player(query: str) -> Optional[Tuple[str, str]]:
    """يدوّر على لاعب تنس بالاسم في سجل المباريات. يرجّع (الاسم الرسمي، id) أو None."""
    from data import tennis_api

    q = _norm(query)
    if len(q) < 3:
        return None
    best = None
    for m in tennis_api.history():
        for prefix in ("winner", "loser"):
            name = m.get(f"{prefix}_name") or ""
            pid = m.get(f"{prefix}_id")
            n = _norm(name)
            if not n or not pid:
                continue
            if n == q or q in n or n in q:
                score = abs(len(n) - len(q))
                if best is None or score < best[0]:
                    best = (score, name, pid)
    if not best:
        return None
    return best[1], best[2]


def detect_sport(first: str, second: str) -> str:
    """football / tennis / unknown — بالاعتماد على وجود الأسماء في البيانات الحقيقية."""
    a = find_tennis_player(first)
    b = find_tennis_player(second)
    if a and b:
        return "tennis"
    from services import predictor

    if predictor.analyze(first, second):
        return "football"
    return "tennis" if (a or b) else "unknown"
