"""الكود الترويجي: مصدر واحد للحقيقة (config + قاعدة البيانات) ونص جاهز للعرض."""
from __future__ import annotations

from typing import Optional

import config
from data import store


def code() -> str:
    return (config.PROMO_CODE or "").strip().upper()


def value() -> float:
    try:
        return float(config.PROMO_CODE_VALUE)
    except Exception:
        return 0.0


def active() -> bool:
    """مصدر واحد: إعداد promo_active في قاعدة البيانات (اللي /settings بيغيّره)."""
    try:
        return store.get_setting("promo_active", "1" if config.PROMO_CODE_ACTIVE else "0") == "1"
    except Exception:
        return bool(config.PROMO_CODE_ACTIVE)


def short_line() -> str:
    """سطر قصير يتحط في الكابشن والكارت."""
    if not active() or not code():
        return ""
    v = value()
    if v:
        return f"🎟️ كود الخصم: {code()} — خصم \u200e{v:.0f}%\u200e"
    return f"🎟️ كود الخصم: {code()}"


def settings_line() -> str:
    """/settings: بيوري الكود بالحرف وحالته."""
    c = code() or "—"
    state = "مفعّل" if active() else "موقوف"
    v = value()
    extra = f" — خصم {v:.0f}%" if v else ""
    return f"كود {c}: {c}{extra} ({state})"


def _ar_digits(text: str) -> str:
    return text.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))


def card_line() -> str:
    """نص الكارت: عربي بالكامل بدون إيموجي (الخط مش فيه إيموجي) وبدون مشاكل اتجاه."""
    if not active() or not code():
        return ""
    v = value()
    if v:
        return f"كود الخصم {code()}\nخصم {v:.0f}%"
    return f"كود الخصم {code()}"
