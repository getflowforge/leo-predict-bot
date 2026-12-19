"""خدمة النتايج: تحديث المباريات المنتهية، حسم التوقعات، وحساب الدقة.

كل الأرقام هنا من نتائج فعلية وصلت من المزوّد — مفيش أي تقدير.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Optional

from data import api_football, store


def _api_counter() -> int:
    return store.api_requests_today()


def fixtures_complete(day: str) -> bool:
    """هل كل مباريات اليوم ده محسومة ومخزنة؟ (يمنع طلب متكرر لنفس اليوم)."""
    # اليوم يعتبر مكتمل لما يبقى فيه ماتشات ومفيش ولا ماتش لسه مبداش أو شغال
    pending_states = ('NS', 'TBD', '1H', 'HT', '2H', 'ET', 'BT', 'P', 'LIVE', 'SUSP', 'INT')
    marks = ",".join("?" for _ in pending_states)
    with store.connect() as con:
        row = con.execute(
            f"SELECT count(*) total, sum(CASE WHEN status IN ({marks}) THEN 1 ELSE 0 END) pending"
            " FROM fixtures WHERE substr(kickoff,1,10)=?",
            (*pending_states, day),
        ).fetchone()
    if not row or not row["total"]:
        return False
    return (row["pending"] or 0) == 0


def refresh_finished(day: Optional[str] = None, force: bool = False) -> Dict[str, Any]:
    """يجلب مباريات اليوم (افتراضيًا أمس) ويحدّث النتايج، ويحسم التوقعات، ويحسب الدقة.

    - لو اليوم مخزّن بالكامل ومنتهي، مش بيستهلك أي طلب API (كاش).
    - بعد التحديث: كل توقع منشور ونتيجته معروفة بيبقى resolved + صح/غلط + وقت الحسم.
    """
    day = day or (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    before = store.accuracy_report()
    calls_before = _api_counter()

    fetched = 0
    used_cache = False
    if not force and fixtures_complete(day):
        used_cache = True
    else:
        items = api_football.fixtures_for_date(day)
        fetched = len(items)
        api_football.store_fixtures(items)

    resolved = store.resolve_predictions()
    after = store.accuracy_report()
    log = store.write_predictions_log()
    return {
        "day": day,
        "fetched": fetched,
        "used_cache": used_cache,
        "resolved": resolved,
        "accuracy_before": before["accuracy"],
        "graded_before": before["graded"],
        "accuracy_after": after["accuracy"],
        "graded_after": after["graded"],
        "hits_after": after["hits"],
        "api_calls": _api_counter() - calls_before,
        "log_items": len(log.get("items", [])) if isinstance(log, dict) else 0,
    }
