"""يرصد نتائج التوقعات المنشورة من نفس مصدر الماتشات ويحدّث السجل.

- البريميرليج: football-data.org بالـfixture id (football:fd:<id>).
- الدوري المصري: TheSportsDB بالـidEvent (football:tsdb:<id>).
مفيش أي نتيجة متخمنة: لو المصدر مش بيرجّع نتيجة نهائية، الصف بيفضل زي ما هو.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from data import store  # noqa: E402
from services import state_db  # noqa: E402

import requests  # noqa: E402

PL_URL = "https://api.football-data.org/v4/competitions/PL/matches"
CORRECTIONS_PATH = "data/grading_corrections.json"
TSDB_ROUND = "https://www.thesportsdb.com/api/v1/json/{key}/eventsround.php?id=4829&r={rnd}&s={season}"


def _pl_results(day_from: str, day_to: str) -> dict:
    key = str(getattr(config, "FOOTBALL_DATA_KEY", "") or "")
    if not key:
        return {}
    resp = requests.get(PL_URL, params={"dateFrom": day_from, "dateTo": day_to},
                        headers={"X-Auth-Token": key}, timeout=30)
    if resp.status_code != 200:
        print("PL_FETCH_FAILED", resp.status_code)
        return {}
    out = {}
    for m in (resp.json() or {}).get("matches") or []:
        if (m.get("status") or "") != "FINISHED":
            continue
        ft = ((m.get("score") or {}).get("fullTime") or {})
        if ft.get("home") is None or ft.get("away") is None:
            continue
        out[f"football:fd:{m.get('id')}"] = (int(ft["home"]), int(ft["away"]))
    return out


def _tsdb_results() -> dict:
    key = str(getattr(config, "THESPORTSDB_KEY", "") or "123")
    now = datetime.now(config.TZ)
    season = f"{now.year}-{now.year + 1}" if now.month >= 8 else f"{now.year - 1}-{now.year}"
    out = {}
    for rnd in range(max(1, now.month), 40):  # الدورات القريبة فقط
        try:
            resp = requests.get(TSDB_ROUND.format(key=key, rnd=rnd, season=season), timeout=25)
            events = (resp.json() or {}).get("events") or []
        except Exception:
            continue
        for ev in events:
            hs, as_ = ev.get("intHomeScore"), ev.get("intAwayScore")
            if hs is None or as_ is None:
                continue
            if str(ev.get("strStatus") or "").upper() not in ("FT", "AET", "PEN", "FINISHED"):
                continue
            out[f"football:tsdb:{ev.get('idEvent')}"] = (int(hs), int(as_))
        if out and rnd > now.month + 2:
            break
    return out


def _append_corrections(entries: list) -> None:
    """سجل تصحيحات دائم في الريبو (data/grading_corrections.json)."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), CORRECTIONS_PATH)
    existing = []
    try:
        with open(path, encoding="utf-8") as fh:
            existing = json.load(fh)
    except Exception:
        existing = []
    if not isinstance(existing, list):
        existing = []
    existing.extend(entries)
    payload = json.dumps(existing, ensure_ascii=False, indent=1)
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(payload)
    except Exception as exc:
        print("CORRECTIONS_WRITE_FAILED", exc)
    try:
        from services import repo_state

        print("CORRECTIONS_COMMIT", repo_state.put_binary(
            CORRECTIONS_PATH, payload.encode("utf-8"), "grading corrections"))
    except Exception as exc:
        print("CORRECTIONS_COMMIT_FAILED", exc)


def main() -> int:
    store.init_db()
    print("STATE_IMPORT", state_db.import_state())
    now = datetime.now(timezone.utc)
    # بنراجع كل التوقعات اللي وقتها فات (مش المنشورة بس): لو نتيجة اتسجلت غلط
    # قبل كده من مصدر تاني، بنصححها من نتيجة المزوّد الرسمية.
    all_preds = store.predictions_by_status(None, limit=5000)
    cutoff = (now - timedelta(hours=3)).strftime("%Y-%m-%d")
    pending = [p for p in all_preds if str(p.get("kickoff") or "")[:10] <= cutoff
               and str(p.get("sport") or "football") == "football"]
    print("PENDING", len(pending))
    if not pending:
        return 0

    days = sorted({str(p.get("kickoff"))[:10] for p in pending})
    results = {}
    pl_days = [d for d in days if d >= "2026-12-20"]
    if pl_days:
        results.update(_pl_results(min(pl_days), max(pl_days)))
    if any(str(p.get("fixture_id", "")).startswith("football:tsdb:") for p in pending):
        results.update(_tsdb_results())
    print("RESULTS", len(results))

    graded = 0
    corrections = []
    # اتصال مستقل بـbusy_timeout: الجوب اليومي كان بيقع بـ"database is locked"
    import sqlite3

    con = sqlite3.connect(config.DATABASE_PATH, timeout=60, isolation_level=None)
    try:
        con.execute("PRAGMA busy_timeout = 60000")
        for p in pending:
            fid = str(p.get("fixture_id") or "")
            score = results.get(fid)
            if not score:
                continue
            home, away = score
            actual = "home" if home > away else ("away" if away > home else "draw")
            hit = 1 if str(p.get("pick")) == actual else 0
            # تصحيح لصف اتقيّم قبل كده بغير نتيجة المزوّد الرسمية → يتسجل في اللوج
            old_actual, old_hit = p.get("actual"), p.get("hit")
            if old_actual is not None and (str(old_actual) != actual or old_hit != hit):
                msg = (f"تصحيح تقييم {fid}: {p.get('home_name')} x {p.get('away_name')} "
                       f"كان {old_actual}/{old_hit} بقى {actual}/{hit} (النتيجة {home}-{away})")
                store.log("warn", msg, "grading")
                entry = {"at": now.isoformat(), "fixture": fid,
                         "match": f"{p.get('home_name')} x {p.get('away_name')}",
                         "kickoff": p.get("kickoff"), "pick": p.get("pick"),
                         "score": f"{home}-{away}", "old": [old_actual, old_hit],
                         "new": [actual, hit]}
                corrections.append(entry)
                print("CORRECTED " + json.dumps(entry, ensure_ascii=False))
            for attempt in range(3):
                try:
                    con.execute(
                        "UPDATE predictions SET actual=?, hit=?, resolved_at=?, status='resolved' WHERE id=?",
                        (actual, hit, now.isoformat(), p["id"]),
                    )
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" not in str(exc).lower() or attempt == 2:
                        raise
                    time.sleep(2)
            graded += 1
            print("GRADED " + json.dumps({"fixture": fid, "pick": p.get("pick"), "actual": actual,
                                          "score": f"{home}-{away}", "hit": hit}, ensure_ascii=False))
    finally:
        con.close()
    print("GRADED_TOTAL", graded)
    if corrections:
        _append_corrections(corrections)
    if graded:
        print("COMMIT", state_db.commit_state("grade predictions"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
