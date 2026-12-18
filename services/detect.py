"""كشف الرياضة ومطابقة أسماء لاعبي التنس بشكل مرن."""
from __future__ import annotations

import unicodedata
from typing import Dict, List, Optional, Tuple

_CACHE: Dict[str, object] = {}


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", (name or "").strip().lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace(".", " ").replace("-", " ")
    return " ".join(s.split())


def _index() -> Dict[str, Dict[str, object]]:
    """فهرس: الاسم المطبَّع → {id, name, matches}. يُبنى مرة واحدة."""
    if _CACHE.get("index"):
        return _CACHE["index"]  # type: ignore[return-value]
    from data import tennis_api

    index: Dict[str, Dict[str, object]] = {}
    for m in tennis_api.history():
        for prefix in ("winner", "loser"):
            name = m.get(f"{prefix}_name") or ""
            pid = m.get(f"{prefix}_id")
            if not name or not pid:
                continue
            key = _norm(name)
            entry = index.setdefault(key, {"id": pid, "name": name, "matches": 0})
            entry["matches"] = int(entry["matches"]) + 1
    _CACHE["index"] = index
    return index


def search_players(query: str, limit: int = 5) -> List[Tuple[int, str, str, int]]:
    """يرجّع [(درجة، الاسم الرسمي، id، عدد المباريات)] مرتبة بالأفضل."""
    q = _norm(query)
    if len(q) < 2:
        return []
    index = _index()
    out: List[Tuple[int, str, str, int]] = []
    for key, entry in index.items():
        tokens = key.split()
        score = 0
        if key == q:
            score = 100
        elif q in tokens:
            # اللقب أو الاسم الأول بالحرف
            score = 90 if tokens.index(q) == len(tokens) - 1 else 85
        elif q in key:
            score = 70
        elif any(t.startswith(q) for t in tokens):
            score = 60
        if score:
            out.append((score, str(entry["name"]), str(entry["id"]), int(entry["matches"])))
    out.sort(key=lambda x: (-x[0], -x[3]))
    return out[:limit]


def find_tennis_player(query: str) -> Optional[Tuple[str, str]]:
    """أفضل مطابقة لاسم لاعب تنس. يرجّع (الاسم الرسمي، id)."""
    found = search_players(query, limit=1)
    if not found:
        return None
    return found[0][1], found[0][2]


def detect_sport(first: str, second: str) -> str:
    """football / tennis / unknown — من البيانات الحقيقية المخزنة."""
    a = find_tennis_player(first)
    b = find_tennis_player(second)
    if a and b:
        return "tennis"
    from services import predictor

    if predictor.analyze(first, second):
        return "football"
    return "tennis" if (a or b) else "unknown"
