"""تصنيف الدوريات: المهم (اللي البوت بينشر تلقائي) والتاني (ميتنشرش تلقائي).

القرار من المستخدم: المهم = الدوريات الكبرى + البطولات المهمة + أهم ماتشات التنس.
أي دوري تاني ميتنشرش تلقائي خالص.

مهم: أسماء زي "Premier League" بتتكرر لدول كتير (سوريا/بنجلاديش/ماليزيا)،
فالاعتماد على الاسم لوحده خطر. لو معرّف الدوري (league_id) موجود بنحكم بالـid،
ولو مش موجود بنطلب تطابق كامل مع قايمة أسماء محددة (ومش بنقبل "Premier League" مجردة).
"""
from __future__ import annotations

import re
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


# فرق كبيرة/معروفة: أي ماتش فيها فريق منها يعتبر مهم حتى لو الدوري صغير
BIG_TEAMS = {
    # مصر
    "al ahly", "ahly", "الأهلي", "الاهلي", "zamalek", "الزمالك", "pyramids", "بيراميدز",
    "al ittihad alexandria", "الاتحاد السكندري", "ismaily", "الإسماعيلي", "الاسماعيلي",
    "masry", "المصري", "ceramica cleopatra", "سيراميكا كليوباترا", "future fc", "modern future",
    # إنجلترا
    "manchester united", "manchester city", "liverpool", "arsenal", "chelsea", "tottenham",
    "newcastle", "aston villa", "everton", "west ham",
    # إسبانيا
    "real madrid", "barcelona", "atletico madrid", "atlético madrid", "sevilla", "valencia",
    "real betis", "athletic bilbao", "villarreal", "real sociedad",
    # إيطاليا
    "fiorentina", "bologna", "torino",
    # ألمانيا
    "bayern münchen", "bayern munich", "bayern", "borussia dortmund", "dortmund",
    "rb leipzig", "bayer leverkusen", "leverkusen", "eintracht frankfurt", "stuttgart",
    # فرنسا
    # أسماء كاملة غير ملتبسة (تجنّب "Al Ittihad"/"Inter"/"Milan" لأنها بتتكرر بين دول)
    "inter milan", "internazionale", "ac milan", "paris saint-germain", "psg",
    "sporting cp", "al ittihad jeddah", "al ahli jeddah", "al hilal riyadh", "al nassr riyadh",
    "inter miami", "boca juniors",
    # أوروبا/عالم
    "galatasaray", "fenerbahce", "beşiktaş", "besiktas", "zenit", "shakhtar",
    "river plate", "flamengo", "palmeiras", "santos", "club america", "monterrey",
}

# مطابقة مرنة لأسماء الفرق (بعد trim و lower) — بندوّر على تطابق كامل أو احتواء الاسم الكبير
def _norm(text: str) -> str:
    return " ".join((text or "").strip().lower().replace("’", "'").split())


def is_big_team(name: Optional[str]) -> bool:
    n = _norm(name)
    if not n:
        return False
    if n in BIG_TEAMS:
        return True
    for team in BIG_TEAMS:
        if len(team) >= 5 and team in n:
            return True
    return False




# --- استثناءات: بطولات ناشئين/نساء/احتياطي مش محتوى جمهور LEO ---
_AGE_WOMEN_TOKENS = {
    "u16", "u17", "u18", "u19", "u20", "u21", "u22", "u23",
    "women", "womens", "woman", "frauen", "femenil", "feminine", "feminino",
    "primavera", "reserve", "reserves", "youth", "academy", "junior", "juniors",
}


def _tokens(text):
    return [t for t in re.split(r"[^0-9a-z\u0600-\u06FF]+", (text or "").lower()) if t]


def is_age_or_women(text) -> bool:
    """ناشئين/نساء/احتياطي: دوري أو فريق من الفئات دي."""
    toks = _tokens(text)
    for t in toks:
        if t in _AGE_WOMEN_TOKENS:
            return True
        if len(t) == 3 and t[0] == "u" and t[1:].isdigit():
            return True
    if toks and toks[-1] == "w":
        return True
    return False


def is_important(league_name: Optional[str], home_name: Optional[str], away_name: Optional[str],
                 league_id: Optional[int] = None) -> bool:
    """الماتش مهم لو: الدوري/البطولة مهمة، أو فيه فريق كبير. غير كده ميتنشرش تلقائي.

    بطولات الناشئين/النساء/الاحتياطي مستثناة: فريق ناشئين لفريق كبير مش "فريق كبير".
    """
    big = (is_big_team(home_name) and not is_age_or_women(home_name)) or \
          (is_big_team(away_name) and not is_age_or_women(away_name))
    if is_age_or_women(league_name):
        return big
    if is_major(league_name, league_id):
        return True
    return big
