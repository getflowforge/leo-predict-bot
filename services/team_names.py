"""أسماء الفرق بالعربي — لو الاسم مش موجود بنسيب الاسم الإنجليزي زي ما هو."""
from __future__ import annotations

from typing import Optional

AR_NAMES = {
    # إيطاليا
    "lecce": "ليتشي", "inter": "إنتر", "internazionale": "إنتر", "ac milan": "ميلان", "milan": "ميلان",
    "juventus": "يوفنتوس", "napoli": "نابولي", "roma": "روما", "lazio": "لاتسيو", "atalanta": "أتالانتا",
    "fiorentina": "فيورنتينا", "bologna": "بولونيا", "torino": "تورينو", "frosinone": "فروزينوني",
    "genoa": "جنوى", "udinese": "أودينيزي", "cagliari": "كالياري", "empoli": "إمبولي",
    "verona": "هيلاس فيرونا", "monza": "مونزا", "sassuolo": "ساسولو", "salernitana": "ساليرنيتانا",
    "como": "كومو", "parma": "بارما", "venezia": "فينيسيا", "pisa": "بيزا", "cremonese": "كريمونيزي",
    # ألمانيا
    "bayern münchen": "بايرن ميونخ", "bayern munich": "بايرن ميونخ", "bayern": "بايرن ميونخ",
    "werder bremen": "فيردر بريمن", "borussia dortmund": "بوروسيا دورتموند", "dortmund": "دورتموند",
    "rb leipzig": "لايبزيج", "bayer leverkusen": "باير ليفركوزن", "leverkusen": "ليفركوزن",
    "eintracht frankfurt": "آينتراخت فرانكفورت", "stuttgart": "شتوتجارت", "wolfsburg": "فولفسبورج",
    "borussia mönchengladbach": "بوروسيا مونشنغلادباخ", "union berlin": "يونيون برلين",
    "freiburg": "فرايبورج", "mainz 05": "ماينز", "augsburg": "أوجسبورج", "hoffenheim": "هوفنهايم",
    "werder": "فيردر بريمن",
    # إسبانيا
    "real madrid": "ريال مدريد", "barcelona": "برشلونة", "atletico madrid": "أتلتيكو مدريد",
    "atlético madrid": "أتلتيكو مدريد", "sevilla": "إشبيلية", "valencia": "فالنسيا",
    "real betis": "ريال بيتيس", "athletic bilbao": "أتلتيك بلباو", "villarreal": "فياريال",
    "real sociedad": "ريال سوسيداد", "girona": "جيرونا", "celta vigo": "سيلتا فيجو",
    "osasuna": "أوساسونا", "mallorca": "مايوركا", "getafe": "خيتافي", "rayo vallecano": "رايو فاييكانو",
    "alaves": "ألافيس", "las palmas": "لاس بالماس", "espanyol": "إسبانيول", "leganes": "ليجانيس",
    # إنجلترا
    "manchester united": "مانشستر يونايتد", "manchester city": "مانشستر سيتي", "liverpool": "ليفربول",
    "arsenal": "أرسنال", "chelsea": "تشيلسي", "tottenham": "توتنهام", "tottenham hotspur": "توتنهام",
    "newcastle": "نيوكاسل", "newcastle united": "نيوكاسل", "aston villa": "أستون فيلا",
    "everton": "إيفرتون", "west ham": "وست هام", "west ham united": "وست هام", "brighton": "برايتون",
    "crystal palace": "كريستال بالاس", "fulham": "فولهام", "brentford": "برينتفورد",
    "wolves": "وولفرهامبتون", "wolverhampton": "وولفرهامبتون", "nottingham forest": "نوتنجهام فورست",
    "bournemouth": "بورنموث", "leicester": "ليستر سيتي", "leeds": "ليدز", "southampton": "ساوثهامبتون",
    "ipswich": "إبسويتش", "burnley": "بيرنلي", "sunderland": "سندرلاند",
    # فرنسا
    "paris saint-germain": "باريس سان جيرمان", "psg": "باريس سان جيرمان", "marseille": "مارسيليا",
    "lyon": "ليون", "monaco": "موناكو", "lille": "ليل", "nice": "نيس", "lens": "لانس",
    "rennes": "رين", "nantes": "نانت", "toulouse": "تولوز", "strasbourg": "ستراسبورج",
    "montpellier": "مونبلييه", "reims": "ريمس", "brest": "بريست", "auxerre": "أوكسير",
    # مصر
    "al ahly": "الأهلي", "ahly": "الأهلي", "zamalek": "الزمالك", "pyramids": "بيراميدز",
    "young africans": "يانج أفريكانز", "mc alger": "مولودية الجزائر", "club africain": "النادي الإفريقي",
    "pyramids fc": "بيراميدز", "al ittihad alexandria": "الاتحاد السكندري", "ismaily": "الإسماعيلي",
    "al masry": "المصري", "masry": "المصري", "ceramica cleopatra": "سيراميكا كليوباترا",
    "future fc": "فيوتشر", "modern future": "مودرن فيوتشر", "enppi": "إنبي", "smouha": "سموحة",
    "el gouna": "الجونة", "national bank of egypt": "البنك الأهلي", "talaea el gaish": "طلائع الجيش",
    "pharco": "فاركو", "baladiyat el mahalla": "بلدية المحلة", "zfc": "زد",
    # أوروبا/عالم
    "benfica": "بنفيكا", "porto": "بورتو", "sporting cp": "سبورتنج لشبونة", "ajax": "أياكس",
    "psv": "آيندهوفن", "feyenoord": "فينورد", "celtic": "سلتيك", "rangers": "رينجرز",
    "galatasaray": "غلطة سراي", "fenerbahce": "فنربخشة", "beşiktaş": "بشكتاش",
    "zenit": "زينيت", "shakhtar": "شاختار", "al hilal": "الهلال", "al nassr": "النصر",
    "inter miami": "إنتر ميامي", "boca juniors": "بوكا جونيورز", "river plate": "ريفر بليت",
    "flamengo": "فلامنجو", "palmeiras": "بالميراس", "santos": "سانتوس",
    # دوريات تانية (المستخدم شافها في الكروت)
    "persik kediri": "بيرسيك كيديري", "java united": "جافا يونايتد",
    "persita": "برسيتا", "persebaya surabaya": "برسيبايا سورابايا",
    "brothers union": "براذرز يونيون", "bashundhara kings": "باشوندارا كينجز",
    "sydney": "سيدني", "perth glory": "بيرث جلوري",
    "johor darul takzim fc": "جوهور دارول تعظيم", "sabah fa": "صباح",
    "dong thap": "دونج ثاب", "pho hien": "فو هيين",
    "llapi": "لابي", "feronikeli": "فيرونيكيلي",
    "kheybar khorramabad": "خيبر خرم آباد", "malavan": "ملوان",
    "esteghlal khuzestan": "استقلال خوزستان", "foolad fc": "فولاد",
    "al karama": "الكرامة", "shorta": "الشرطة", "jaish": "الجيش",
    "al taliya": "الطليعة", "al ittihad": "الاتحاد", "foutoua": "الفتوة",
    "hottin": "حطين", "homs al fidaa": "حمص الفداء", "al wahda": "الوحدة",
    "fc jerusalem": "جيروزاليم", "holon yermiyahu": "حولون يرمياهو",
    "dimona": "ديمونا", "shimshon tel aviv": "شمشون تل أبيب",
    "ironi baka el garbiya": "عيروني باقة الغربية", "hapoel ironi arraba": "هبوعيل عرابة",
    "maccabi kiryat malachi": "مكابي كريات ملاخي", "maccabi yavne": "مكابي يافني",
}


def _norm(name: str) -> str:
    return " ".join((name or "").strip().lower().split())


_SUFFIXES = (" sc", " fc", " cf", " afc", " ac", " club", " calcio", " cd", " ca", " sk", " if", " ss")


def arabic(name: Optional[str]) -> str:
    """الاسم العربي لو موجود، وإلا الاسم الأصلي.

    بيتعامل مع اللواحق الشائعة: "Zamalek SC" → "الزمالك"، "Al Ahly SC" → "الأهلي".
    """
    if not name:
        return ""
    n = _norm(name)
    if n in AR_NAMES:
        return AR_NAMES[n]
    trimmed = n
    for suf in _SUFFIXES:
        if trimmed.endswith(suf):
            trimmed = trimmed[: -len(suf)].strip()
            if trimmed in AR_NAMES:
                return AR_NAMES[trimmed]
    parts = n.split()
    if parts and parts[0] in AR_NAMES:
        return AR_NAMES[parts[0]]
    return name
