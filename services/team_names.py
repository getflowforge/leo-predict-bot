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
    # مصر — أسماء إضافية (الدوري المصري بقى مصدر أولوية)
    "ghazl el mehalla": "غزل المحلة", "ghazl el mahalla": "غزل المحلة",
    "baladiyyat al mehalla": "بلدية المحلة", "baladiyat al mahalla": "بلدية المحلة",
    "el geish": "طلائع الجيش", "tala'ea el gaish": "طلائع الجيش", "tala ea el gaish": "طلائع الجيش",
    "el mokawloon": "المقاولون العرب", "al mokawloon al arab": "المقاولون العرب",
    "el mokawloon el arab": "المقاولون العرب", "mokawloon": "المقاولون العرب",
    "haras el hodood": "حرس الحدود", "haras el hodoud": "حرس الحدود",
    "el dakhleya": "الداخلية", "aswan sc": "أسوان", "aswan": "أسوان",
    "masr": "مصر", "petrojet": "بتروجت", "coca-cola": "كوكاكولا",
    "wadi degla": "وادي دجلة", "modern sport": "مودرن سبورت", "abou qir fertilizers": "أبو قير للأسمدة",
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
    t = (name or "").strip().lower()
    for src, dst in (("ö", "o"), ("ü", "u"), ("ä", "a"), ("é", "e"), ("è", "e"), ("ê", "e"),
                     ("à", "a"), ("â", "a"), ("ô", "o"), ("ç", "c"), ("í", "i"), ("ó", "o"),
                     ("á", "a"), ("ñ", "n"), ("'", "")):
        t = t.replace(src, dst)
    return " ".join(t.split())


_SUFFIXES = (" sc", " fc", " cf", " afc", " ac", " club", " calcio", " cd", " ca", " sk", " if", " ss")

# بادئات بتتكرر قبل اسم النادي ("SC Freiburg"، "VfB Stuttgart"، "1899 Hoffenheim")
_LEAD_TOKENS = {"sc", "fc", "vfb", "vfl", "tsg", "sv", "fsv", "spvgg", "ac", "as", "ss", "us",
                "ssc", "cf", "rcd", "rc", "ca", "ud", "sd", "afc", "cfc", "bc", "acf",
                "1899", "1900", "1904", "1907", "1909", "1913", "04", "05", "07", "09", "1", "2"}

_KEY_INDEX = None


def _key_index():
    """فهرس مفاتيح القواميس بعد التطبيع — عشان "borussia mönchengladbach" تتلقى وهي مكتوبة بحروف عادية."""
    global _KEY_INDEX
    if _KEY_INDEX is None:
        idx = {}
        for table in (AR_NAMES, EXTRA):
            for key, val in table.items():
                idx.setdefault(_norm(key), val)
        _KEY_INDEX = idx
    return _KEY_INDEX


def _lookup(n: str) -> str:
    """قاموس ← بعد شيل البادئة ← مطابقة بالكلمات (كل كلمات الاسم المعروف موجودة في الاسم اللي عندنا)."""
    idx = _key_index()
    if n in idx:
        return idx[n]
    tokens = n.split()
    while len(tokens) > 1 and tokens[0] in _LEAD_TOKENS:
        tokens = tokens[1:]
        cand = " ".join(tokens)
        if cand in idx:
            return idx[cand]
    return ""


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
    if parts and parts[-1] in _ROMAN_SUFFIX:
        return arabic_name(name)          # "Real Madrid III" → ريال مدريد ج
    hit = _lookup(n)
    if hit:
        return hit
    return arabic_name(name)

# --- أسماء إضافية + نطق عربي لكل فريق لاتيني (مفيش اسم لاتيني على الكارت) ---
EXTRA = {
    "barcelona": "برشلونة", "real madrid": "ريال مدريد", "real betis": "ريال بيتيس",
    "real sociedad": "ريال سوسيداد", "valencia": "فالنسيا", "villarreal": "فياريال",
    "sevilla": "إشبيلية", "espanyol": "إسبانيول", "osasuna": "أوساسونا", "cordoba": "كوردوبا",
    "racing santander": "راسينج سانتاندير", "belgrano cordoba": "بيلجرانو كوردوبا",
    "river plate": "ريفر بليت", "ac milan": "ميلان", "as roma": "روما", "juventus": "يوفنتوس",
    "como": "كومو", "parma": "بارما", "sassuolo": "ساسولو", "bayer leverkusen": "باير ليفركوزن",
    "eintracht frankfurt": "آينتراخت فرانكفورت", "borussia dortmund": "بوروسيا دورتموند",
    "rb leipzig": "لايبزيج", "1. fc koln": "كولن", "fc augsburg": "أوجسبورج", "fsv mainz 05": "ماينز",
    "hamburger sv": "هامبورج", "sc paderborn 07": "بادربورن", "sv elversberg": "إلفرسبيرج",
    "manchester city": "مانشستر سيتي", "liverpool": "ليفربول", "tottenham": "توتنهام",
    "newcastle": "نيوكاسل", "fulham": "فولهام", "leeds": "ليدز", "brentford": "برينتفورد",
    "bournemouth": "بورنموث", "coventry": "كوفنتري", "hull city": "هال سيتي", "west ham": "وست هام",
    "birmingham": "بيرمنجهام", "galatasaray": "غلطة سراي", "alanyaspor": "ألانيا سبور",
    "paris saint germain": "باريس سان جيرمان", "montpellier": "مونبلييه", "auxerre": "أوكسير",
    "annecy": "أنسي", "le havre": "لوهافر", "le mans": "لومان", "orleans": "أورليان",
    "estac troyes": "تروا", "stade brestois 29": "بريست", "quevilly": "كوفيني",
    "chambly thelle fc": "شامبلي", "chateaubriant": "شاتوبريان", "epinal": "إبينال",
    "lannion": "لانيون", "limonest": "ليمونيست", "les ulis": "ليه أوليس",
    "racing colombes 92": "راسينج كولومب", "saint-pierre milizac": "سان بيير ميليزاك",
    "saint paul en jarez": "سان بول إن جاري", "st ouen l'aumone": "سان أوين",
    "st-pryve st-hilaire": "سان بريفيه", "thaon": "تاوون", "union cosnoise": "يونيون كوزنوا",
    "la tamponnaise": "لا تامبونيز", "beasain": "بياسين", "calvo sotelo": "كافو سوتيلو",
    "vall de uxo": "فال دي أوكسو", "sevilla atletico": "إشبيلية أتلتيكو",
    "schalke": "شالكه", "schalke 04": "شالكه", "elche": "إلشي",
    "athletic club": "أتلتيك بلباو",
    "bor monchengladbach": "بوروسيا مونشنغلادباخ", "monchengladbach": "بوروسيا مونشنغلادباخ",
    "hoffenheim": "هوفنهايم", "freiburg": "فرايبورج", "stuttgart": "شتوتجارت",
}

_ROMAN_SUFFIX = {"ii": "ب", "iii": "ج", "iv": "د"}

_TRANSLIT = [
    ("ch", "تش"), ("sh", "ش"), ("th", "ت"), ("kh", "خ"), ("gh", "غ"), ("ph", "ف"),
    ("ou", "و"), ("oo", "و"), ("ea", "ي"), ("ai", "ي"), ("ei", "ي"),
    ("a", "ا"), ("b", "ب"), ("c", "ك"), ("d", "د"), ("e", "ي"), ("f", "ف"), ("g", "ج"),
    ("h", "ه"), ("i", "ي"), ("j", "ج"), ("k", "ك"), ("l", "ل"), ("m", "م"), ("n", "ن"),
    ("o", "و"), ("p", "ب"), ("q", "ك"), ("r", "ر"), ("s", "س"), ("t", "ت"), ("u", "و"),
    ("v", "ف"), ("w", "و"), ("x", "كس"), ("y", "ي"), ("z", "ز"),
]


def _translit(text: str) -> str:
    t = (text or "").lower()
    for src, dst in (("é", "e"), ("è", "e"), ("ê", "e"), ("à", "a"), ("â", "a"), ("ô", "o"),
                     ("û", "u"), ("ù", "u"), ("ç", "s"), ("ï", "i"), ("î", "i"), ("'", ""), ("-", " ")):
        t = t.replace(src, dst)
    out = []
    i = 0
    while i < len(t):
        for src, dst in _TRANSLIT:
            if t.startswith(src, i):
                out.append(dst)
                i += len(src)
                break
        else:
            ch = t[i]
            out.append(" " if not ch.isalnum() else "")
            i += 1
    return " ".join("".join(out).split()) or (text or "")


def arabic_name(name):
    """اسم عربي دايمًا: قاموس ← بادئة ← ترجمة صوتية."""
    if not name:
        return ""
    n = _norm(name)
    if n in EXTRA:
        return EXTRA[n]
    base = n
    roman = ""
    for suffix, letter in _ROMAN_SUFFIX.items():
        if base.endswith(" " + suffix):
            base = base[: -len(suffix) - 1].strip()
            roman = " " + letter
            break
    if base in EXTRA:
        return EXTRA[base] + roman
    if base in AR_NAMES:
        return AR_NAMES[base] + roman
    for suf in _SUFFIXES:
        if base.endswith(suf):
            trimmed = base[: -len(suf)].strip()
            if trimmed in EXTRA:
                return EXTRA[trimmed] + roman
            if trimmed in AR_NAMES:
                return AR_NAMES[trimmed] + roman
    hit = _lookup(base)
    if hit:
        return hit + roman
    return _translit(base) + roman
