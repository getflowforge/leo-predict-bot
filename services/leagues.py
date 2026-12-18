"""تصنيف الدوريات: المهم (اللي البوت بينشر تلقائي) والتاني (ميتنشرش تلقائي).

القرار من المستخدم: المهم = الدوريات الكبرى + البطولات المهمة + أهم ماتشات التنس.
أي دوري تاني ميتنشرش تلقائي خالص.

مهم: أسماء زي "Premier League" بتتكرر لدول كتير (سوريا/بنجلاديش/ماليزيا)،
فالاعتماد على الاسم لوحده خطر. لو معرّف الدوري (league_id) موجود بنحكم بالـid،
ولو مش موجود بنطلب تطابق كامل مع قايمة أسماء محددة (ومش بنقبل "Premier League" مجردة).
"""
from __future__ import annotations

from typing import Optional

# معرّفات API-Football للدوريات/البطولات المهمة
MAJOR_LEAGUE_IDS = {
    39,    # Premier League (England)
    140,   # La Liga
    135,   # Serie A
    78,    # Bundesliga
    61,    # Ligue 1
    233,   # Egyptian Premier League
    2,     # UEFA Champions League
    3,     # UEFA Europa League
    848,   # UEFA Conference League
    45,    # FA Cup
    143,   # Copa del Rey
    137,   # Coppa Italia
    81,    # DFB Pokal
    66,    # Coupe de France
    15,    # FIFA Club World Cup
}

# أسماء بتتطابق بالكامل (بعد trim و lower)
MAJOR_NAMES = {
    "serie a", "الدوري الإيطالي",
    "bundesliga", "الدوري الألماني",
    "la liga", "laliga", "primera division", "الدوري الإسباني",
    "ligue 1", "الدوري الفرنسي",
    "premier league (england)", "الدوري الإنجليزي", "english premier league",
    "egyptian premier league", "الدوري المصري", "الدوري المصري الممتاز",
    "egypt cup", "كأس مصر",
    "fa cup", "copa del rey", "coppa italia", "dfb pokal", "coupe de france",
    "uefa champions league", "champions league", "دوري أبطال أوروبا",
    "uefa europa league", "europa league", "الدوري الأوروبي",
    "uefa conference league",
    "atp", "wta", "grand slam", "australian open", "roland garros", "wimbledon", "us open",
}

MAJOR_SUBSTRINGS = ("champions league", "europa league", "conference league",
                    "grand slam", "atp", "wta")


def is_major(league_name: Optional[str], league_id: Optional[int] = None) -> bool:
    """هل الدوري/البطولة دي مهمة (ينفع تنشر تلقائي)؟"""
    if league_id is not None:
        try:
            if int(league_id) in MAJOR_LEAGUE_IDS:
                return True
            # معرّف موجود ومش في القايمة = مش مهم (حتى لو الاسم متشابه)
            return False
        except (TypeError, ValueError):
            pass
    name = (league_name or "").strip().lower()
    if not name:
        return False
    if name in MAJOR_NAMES:
        return True
    return any(k in name for k in MAJOR_SUBSTRINGS)
