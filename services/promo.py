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
    """مقفول نهائيًا: المستخدم رفض أي كود أو بونص مراهنات في أي حاجة باسم LEO.

    الفلاج القديم (promo_active) بيتجاهل عن قصد — لو رجع "1" بالغلط ما ينفعش
    يطلّع كود على أي كارت أو كابشن.
    """
    return False


def _active_legacy() -> bool:
    try:
        return store.get_setting("promo_active", "1" if config.PROMO_CODE_ACTIVE else "0") == "1"
    except Exception:
        return bool(config.PROMO_CODE_ACTIVE)


def _bonus_pct() -> str:
    """نسبة البونص المعروضة — من config.PROMO_BONUS_PCT (افتراضي 300%)."""
    raw = str(getattr(config, "PROMO_BONUS_PCT", "300") or "300").strip().rstrip("%")
    try:
        return f"{float(raw):.0f}%"
    except Exception:
        return "300%"


def short_line() -> str:
    """سطر قصير يتحط في الكابشن والكارت."""
    if not active() or not code():
        return ""
    return f"🎟️ استخدم كود {code()} واستفيد ببونص {_bonus_pct()}"


def settings_line() -> str:
    """/settings: بيوري الكود بالحرف وحالته."""
    c = code() or "—"
    state = "مفعّل" if active() else "موقوف"
    v = value()
    extra = f" — بونص {v:.0f}%" if v else ""
    return f"كود {c}: {c}{extra} ({state})"


def _ar_digits(text: str) -> str:
    return text.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))


def card_line() -> str:
    """نص الكارت: عربي بالكامل بدون إيموجي (الخط مش فيه إيموجي) وبدون مشاكل اتجاه."""
    if not active() or not code():
        return ""
    return f"استخدم كود {code()} واستفيد ببونص {_bonus_pct()}"
