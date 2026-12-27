"""قاعدة بيانات LEO PREDICT (SQLite) — مصدر الحقيقة لكل التوقعات والنشر والأكواد."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

import config

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS leagues (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT,
    sport TEXT NOT NULL DEFAULT 'football',
    seasons TEXT
);

CREATE TABLE IF NOT EXISTS teams (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    logo TEXT,
    league_id INTEGER,
    sport TEXT NOT NULL DEFAULT 'football'
);

CREATE TABLE IF NOT EXISTS fixtures (
    id TEXT PRIMARY KEY,              -- football:<api id> أو tennis:<id>
    sport TEXT NOT NULL,
    league_id INTEGER,
    league_name TEXT,
    season INTEGER,
    kickoff TEXT NOT NULL,            -- ISO UTC
    home_id TEXT,
    home_name TEXT,
    away_id TEXT,
    away_name TEXT,
    status TEXT,
    home_goals INTEGER,
    away_goals INTEGER,
    source TEXT,
    raw TEXT
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fixture_id TEXT NOT NULL,
    sport TEXT NOT NULL,
    created_at TEXT NOT NULL,
    kickoff TEXT,
    league_name TEXT,
    home_name TEXT,
    away_name TEXT,
    home_id TEXT,
    away_id TEXT,
    p_home REAL, p_draw REAL, p_away REAL,
    lambda_home REAL, lambda_away REAL,
    pick TEXT,
    pick_confidence REAL,
    model_matches INTEGER,
    data_note TEXT,
    status TEXT NOT NULL DEFAULT 'draft',   -- draft | approved | published | skipped | locked
    published_at TEXT,
    channel_message_id INTEGER,
    card_path TEXT,
    actual TEXT,            -- home | draw | away (من النتيجة الفعلية)
    hit INTEGER,            -- 1 صح · 0 غلط · NULL لسه
    resolved_at TEXT,       -- وقت الحسم
    UNIQUE(fixture_id)
);

CREATE TABLE IF NOT EXISTS promo_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    kind TEXT NOT NULL DEFAULT 'percent',   -- percent | free_days | trial
    value REAL NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    hidden INTEGER NOT NULL DEFAULT 0,
    starts_at TEXT,
    ends_at TEXT,
    max_uses INTEGER,
    uses INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS published (
    fixture_id TEXT PRIMARY KEY,
    published_at TEXT NOT NULL,
    message_id INTEGER,
    channel TEXT
);

CREATE TABLE IF NOT EXISTS card_posts (
    fixture_id TEXT PRIMARY KEY,
    day TEXT,
    posted_at TEXT NOT NULL,
    message_id INTEGER,
    channel TEXT
);

CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    level TEXT NOT NULL,
    source TEXT,
    message TEXT
);

CREATE TABLE IF NOT EXISTS api_usage (
    day TEXT PRIMARY KEY,
    requests INTEGER NOT NULL DEFAULT 0
);
"""


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    os.makedirs(os.path.dirname(config.DATABASE_PATH), exist_ok=True)
    con = sqlite3.connect(config.DATABASE_PATH, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def _migrate() -> None:
    """إضافة أعمدة جديدة لقواعد موجودة (آمنة لو موجودة بالفعل)."""
    with connect() as con:
        cols = {r["name"] for r in con.execute("PRAGMA table_info(predictions)").fetchall()}
        for col, ddl in (
            ("home_id", "ALTER TABLE predictions ADD COLUMN home_id TEXT"),
            ("away_id", "ALTER TABLE predictions ADD COLUMN away_id TEXT"),
            ("actual", "ALTER TABLE predictions ADD COLUMN actual TEXT"),
            ("hit", "ALTER TABLE predictions ADD COLUMN hit INTEGER"),
            ("resolved_at", "ALTER TABLE predictions ADD COLUMN resolved_at TEXT"),
        ):
            if col not in cols:
                con.execute(ddl)


def init_db() -> None:
    with connect() as con:
        con.executescript(SCHEMA)
    _migrate()
    with connect() as con:
        for key, value in (
            ("publish_enabled", "0"),
            ("auto_publish_enabled", "0"),
            ("review_required", "1"),
            ("last_run", ""),
            ("last_error", ""),
        ):
            con.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value))


def get_setting(key: str, default: str = "") -> str:
    with connect() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )


def log(level: str, message: str, source: str = "app") -> None:
    with connect() as con:
        con.execute(
            "INSERT INTO logs(ts, level, source, message) VALUES(?,?,?,?)",
            (now_utc(), level, source, message[:2000]),
        )


def recent_logs(limit: int = 100) -> List[Dict[str, Any]]:
    with connect() as con:
        rows = con.execute("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def count_api_request(day: str) -> int:
    with connect() as con:
        con.execute("INSERT OR IGNORE INTO api_usage(day, requests) VALUES(?, 0)", (day,))
        con.execute("UPDATE api_usage SET requests = requests + 1 WHERE day=?", (day,))
        row = con.execute("SELECT requests FROM api_usage WHERE day=?", (day,)).fetchone()
    return row["requests"] if row else 0


def api_requests_today() -> int:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with connect() as con:
        row = con.execute("SELECT requests FROM api_usage WHERE day=?", (day,)).fetchone()
    return row["requests"] if row else 0


# --- fixtures ---


def upsert_fixture(fx: Dict[str, Any]) -> None:
    with connect() as con:
        con.execute(
            """INSERT INTO fixtures(id, sport, league_id, league_name, season, kickoff, home_id, home_name,
                                    away_id, away_name, status, home_goals, away_goals, source, raw)
               VALUES(:id,:sport,:league_id,:league_name,:season,:kickoff,:home_id,:home_name,
                      :away_id,:away_name,:status,:home_goals,:away_goals,:source,:raw)
               ON CONFLICT(id) DO UPDATE SET
                 status=excluded.status, home_goals=excluded.home_goals, away_goals=excluded.away_goals,
                 kickoff=excluded.kickoff, league_name=excluded.league_name""",
            {
                "id": fx["id"],
                "sport": fx.get("sport", "football"),
                "league_id": fx.get("league_id"),
                "league_name": fx.get("league_name"),
                "season": fx.get("season"),
                "kickoff": fx["kickoff"],
                "home_id": str(fx.get("home_id", "")),
                "home_name": fx.get("home_name"),
                "away_id": str(fx.get("away_id", "")),
                "away_name": fx.get("away_name"),
                "status": fx.get("status"),
                "home_goals": fx.get("home_goals"),
                "away_goals": fx.get("away_goals"),
                "source": fx.get("source", "api-football"),
                "raw": json.dumps(fx.get("raw", {}), ensure_ascii=False)[:20000],
            },
        )


def get_fixture(fixture_id: str) -> Optional[Dict[str, Any]]:
    with connect() as con:
        row = con.execute("SELECT * FROM fixtures WHERE id=?", (fixture_id,)).fetchone()
    return dict(row) if row else None


def fixtures_on(date_str: str, sport: Optional[str] = None) -> List[Dict[str, Any]]:
    q = "SELECT * FROM fixtures WHERE substr(kickoff,1,10)=?"
    args: List[Any] = [date_str]
    if sport:
        q += " AND sport=?"
        args.append(sport)
    q += " ORDER BY kickoff"
    with connect() as con:
        rows = con.execute(q, args).fetchall()
    return [dict(r) for r in rows]


def fixtures_for_league(league_id: int, season: Optional[int] = None) -> List[Dict[str, Any]]:
    q = "SELECT * FROM fixtures WHERE league_id=? AND status='FT'"
    args: List[Any] = [league_id]
    if season:
        q += " AND season=?"
        args.append(season)
    q += " ORDER BY kickoff"
    with connect() as con:
        rows = con.execute(q, args).fetchall()
    return [dict(r) for r in rows]


def count_fixtures() -> Dict[str, int]:
    with connect() as con:
        rows = con.execute("SELECT sport, count(*) c FROM fixtures GROUP BY sport").fetchall()
    return {r["sport"]: r["c"] for r in rows}


# --- predictions ---


def save_prediction(p: Dict[str, Any]) -> None:
    with connect() as con:
        con.execute(
            """INSERT INTO predictions(fixture_id, sport, created_at, kickoff, league_name, home_name, away_name,
                    home_id, away_id,
                    p_home, p_draw, p_away, lambda_home, lambda_away, pick, pick_confidence, model_matches,
                    data_note, status)
               VALUES(:fixture_id,:sport,:created_at,:kickoff,:league_name,:home_name,:away_name,
                      :home_id,:away_id,
                      :p_home,:p_draw,:p_away,:lambda_home,:lambda_away,:pick,:pick_confidence,:model_matches,
                      :data_note,:status)
               ON CONFLICT(fixture_id) DO UPDATE SET
                 home_id=COALESCE(excluded.home_id, predictions.home_id),
                 away_id=COALESCE(excluded.away_id, predictions.away_id),
                 p_home=excluded.p_home, p_draw=excluded.p_draw, p_away=excluded.p_away,
                 lambda_home=excluded.lambda_home, lambda_away=excluded.lambda_away,
                 pick=excluded.pick, pick_confidence=excluded.pick_confidence,
                 model_matches=excluded.model_matches, data_note=excluded.data_note,
                 created_at=excluded.created_at""",
            {
                "fixture_id": p["fixture_id"],
                "sport": p.get("sport", "football"),
                "created_at": now_utc(),
                "kickoff": p.get("kickoff"),
                "league_name": p.get("league_name"),
                "home_name": p.get("home_name"),
                "away_name": p.get("away_name"),
                "home_id": (str(p["home_id"]) if p.get("home_id") not in (None, "") else None),
                "away_id": (str(p["away_id"]) if p.get("away_id") not in (None, "") else None),
                "p_home": p.get("p_home"),
                "p_draw": p.get("p_draw"),
                "p_away": p.get("p_away"),
                "lambda_home": p.get("lambda_home"),
                "lambda_away": p.get("lambda_away"),
                "pick": p.get("pick"),
                "pick_confidence": p.get("pick_confidence"),
                "model_matches": p.get("model_matches"),
                "data_note": p.get("data_note", ""),
                "status": p.get("status", "draft"),
            },
        )


def predictions_by_status(status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
    q = "SELECT * FROM predictions"
    args: List[Any] = []
    if status:
        q += " WHERE status=?"
        args.append(status)
    q += " ORDER BY kickoff DESC LIMIT ?"
    args.append(limit)
    with connect() as con:
        rows = con.execute(q, args).fetchall()
    return [dict(r) for r in rows]


def get_prediction(pred_id: int) -> Optional[Dict[str, Any]]:
    with connect() as con:
        row = con.execute("SELECT * FROM predictions WHERE id=?", (pred_id,)).fetchone()
    return dict(row) if row else None


def set_prediction_status(pred_id: int, status: str, **extra: Any) -> None:
    sets = ["status=?"]
    args: List[Any] = [status]
    for k, v in extra.items():
        sets.append(f"{k}=?")
        args.append(v)
    args.append(pred_id)
    with connect() as con:
        con.execute(f"UPDATE predictions SET {', '.join(sets)} WHERE id=?", args)


def prediction_counts() -> Dict[str, int]:
    with connect() as con:
        rows = con.execute("SELECT status, count(*) c FROM predictions GROUP BY status").fetchall()
    return {r["status"]: r["c"] for r in rows}


# --- promo codes ---


def create_promo(code: str, kind: str, value: float, starts_at: str = "", ends_at: str = "",
                 max_uses: Optional[int] = None, hidden: bool = False, note: str = "") -> None:
    with connect() as con:
        con.execute(
            """INSERT INTO promo_codes(code, kind, value, active, hidden, starts_at, ends_at, max_uses, note, created_at)
               VALUES(?,?,?,1,?,?,?,?,?,?)""",
            (code.strip().upper(), kind, value, 1 if hidden else 0, starts_at, ends_at, max_uses, note, now_utc()),
        )


def list_promos(include_hidden: bool = True) -> List[Dict[str, Any]]:
    q = "SELECT * FROM promo_codes"
    if not include_hidden:
        q += " WHERE hidden=0"
    q += " ORDER BY id DESC"
    with connect() as con:
        rows = con.execute(q).fetchall()
    return [dict(r) for r in rows]


def update_promo(promo_id: int, **fields: Any) -> None:
    allowed = {"active", "hidden", "starts_at", "ends_at", "max_uses", "value", "note", "code", "kind"}
    sets, args = [], []
    for k, v in fields.items():
        if k in allowed:
            sets.append(f"{k}=?")
            args.append(v)
    if not sets:
        return
    args.append(promo_id)
    with connect() as con:
        con.execute(f"UPDATE promo_codes SET {', '.join(sets)} WHERE id=?", args)


def delete_promo(promo_id: int) -> None:
    with connect() as con:
        con.execute("DELETE FROM promo_codes WHERE id=?", (promo_id,))


def redeem_promo(code: str) -> Optional[Dict[str, Any]]:
    """يتحقق من كود صالح ويسجل استخدامه."""
    with _lock, connect() as con:
        row = con.execute("SELECT * FROM promo_codes WHERE code=?", (code.strip().upper(),)).fetchone()
        if not row:
            return None
        promo = dict(row)
        if not promo["active"]:
            return None
        now = datetime.now(timezone.utc).isoformat()
        if promo["starts_at"] and promo["starts_at"] > now:
            return None
        if promo["ends_at"] and promo["ends_at"] < now:
            return None
        if promo["max_uses"] and promo["uses"] >= promo["max_uses"]:
            return None
        con.execute("UPDATE promo_codes SET uses = uses + 1 WHERE id=?", (promo["id"],))
        promo["uses"] += 1
        return promo


def sync_env_promo(code: str, active: bool, value: float) -> None:
    """يضمن وجود الكود الترويجي من متغيرات البيئة، ويضبط تفعيله/إيقافه."""
    code = (code or "").strip().upper()
    if not code:
        return
    with connect() as con:
        row = con.execute("SELECT id FROM promo_codes WHERE code=?", (code,)).fetchone()
        if row:
            con.execute("UPDATE promo_codes SET active=?, value=? WHERE id=?", (1 if active else 0, value, row["id"]))
        else:
            con.execute(
                """INSERT INTO promo_codes(code, kind, value, active, hidden, starts_at, ends_at, max_uses, uses, note, created_at)
                   VALUES(?,?,?,?,0,'','',NULL,0,?,?)""",
                (code, "percent", value, 1 if active else 0, "من متغيرات البيئة", now_utc()),
            )


def accuracy_report(sport: Optional[str] = None, limit: int = 200) -> Dict[str, Any]:
    """مقارنة التوقعات المنشورة بالنتائج الفعلية المخزنة (بدون أي تقدير)."""
    q = """
    SELECT p.id, p.fixture_id, p.sport, p.league_name, p.home_name, p.away_name, p.kickoff,
           p.p_home, p.p_draw, p.p_away, p.pick, p.pick_confidence, p.published_at,
           f.home_goals, f.away_goals, f.status
    FROM predictions p
    JOIN fixtures f ON f.id = p.fixture_id
    WHERE p.status IN ('published','resolved')
    """
    args: List[Any] = []
    if sport:
        q += " AND p.sport = ?"
        args.append(sport)
    q += " ORDER BY p.kickoff DESC LIMIT ?"
    args.append(limit)
    with connect() as con:
        rows = [dict(r) for r in con.execute(q, args).fetchall()]

    items = []
    hits = 0
    graded = 0
    for r in rows:
        actual = None
        if r["home_goals"] is not None and r["away_goals"] is not None:
            if r["home_goals"] > r["away_goals"]:
                actual = "home"
            elif r["home_goals"] < r["away_goals"]:
                actual = "away"
            else:
                actual = "draw"
        hit = None
        if actual:
            graded += 1
            hit = r["pick"] == actual
            hits += 1 if hit else 0
        items.append({**r, "actual": actual, "hit": hit})
    return {
        "items": items,
        "graded": graded,
        "hits": hits,
        "accuracy": (hits / graded) if graded else None,
        "pending": len(items) - graded,
    }


def is_published(fixture_id: str) -> bool:
    if not fixture_id:
        return False
    with connect() as con:
        row = con.execute("SELECT 1 FROM published WHERE fixture_id=?", (fixture_id,)).fetchone()
    return bool(row)


def mark_published_db(fixture_id: str, message_id: Optional[int] = None, channel: str = "") -> None:
    if not fixture_id:
        return
    with connect() as con:
        con.execute(
            "INSERT OR IGNORE INTO published(fixture_id, published_at, message_id, channel) VALUES(?,?,?,?)",
            (fixture_id, now_utc(), message_id, channel),
        )


def is_card_posted(fixture_id: str) -> bool:
    """هل اتنشر كارت فردي للماتش ده خلاص؟ (منع التكرار بين الدورات)"""
    if not fixture_id:
        return False
    with connect() as con:
        row = con.execute("SELECT 1 FROM card_posts WHERE fixture_id=?", (fixture_id,)).fetchone()
    return bool(row)


def mark_card_posted(fixture_id: str, day: str = "", message_id: Optional[int] = None,
                     channel: str = "") -> None:
    if not fixture_id:
        return
    with connect() as con:
        con.execute(
            "INSERT OR REPLACE INTO card_posts(fixture_id, day, posted_at, message_id, channel)"
            " VALUES(?,?,?,?,?)",
            (fixture_id, day, now_utc(), message_id, channel),
        )


def card_posts_on(day: str) -> List[Dict[str, Any]]:
    with connect() as con:
        rows = con.execute("SELECT * FROM card_posts WHERE day=? ORDER BY posted_at", (day,)).fetchall()
    return [dict(r) for r in rows]


def resolve_predictions() -> int:
    """يحسم كل توقع منشور نتيجته الفعلية معروفة: status=resolved + hit + resolved_at.

    يستخدم نتائج حقيقية موجودة على صف المباراة (home_goals/away_goals) — مفيش تقدير.
    """
    q = """
    SELECT p.id, p.pick, f.home_goals, f.away_goals, f.status
    FROM predictions p JOIN fixtures f ON f.id = p.fixture_id
    WHERE p.status IN ('published','approved') AND p.hit IS NULL
      AND f.home_goals IS NOT NULL AND f.away_goals IS NOT NULL
    """
    n = 0
    with connect() as con:
        rows = con.execute(q).fetchall()
        for r in rows:
            hg, ag = r["home_goals"], r["away_goals"]
            actual = "home" if hg > ag else ("away" if hg < ag else "draw")
            hit = 1 if r["pick"] == actual else 0
            con.execute(
                "UPDATE predictions SET status='resolved', actual=?, hit=?, resolved_at=? WHERE id=?",
                (actual, hit, now_utc(), r["id"]),
            )
            n += 1
    return n


def write_predictions_log(limit: int = 100) -> Dict[str, Any]:
    """يكتب سجل التوقعات (منشورة + محسومة) مع الدقة في الريبو عشان اللوحة تعرضه."""
    report = accuracy_report(limit=limit)
    payload = {
        "updated_at": now_utc(),
        "graded": report["graded"],
        "hits": report["hits"],
        "accuracy": report["accuracy"],
        "pending": report["pending"],
        "items": [
            {
                "fixture_id": i.get("fixture_id") if isinstance(i, dict) else None,
                "league": i["league_name"],
                "home_name": i["home_name"],
                "away_name": i["away_name"],
                "kickoff": i["kickoff"],
                "pick": i["pick"],
                "actual": i["actual"],
                "hit": i["hit"],
                "home_goals": i["home_goals"],
                "away_goals": i["away_goals"],
                "status": i["status"],
            }
            for i in report["items"]
        ],
    }
    try:
        from services import repo_state

        repo_state.write_json("data/predictions_log.json", payload, "predictions log")
    except Exception:
        pass
    return payload



def prune_unmatched_fixtures(day: str, allowed_ids) -> int:
    """يمسح توقعات/نشر لماتشات اليوم اللي مش في قائمة الماتشات المطابقة.

    الحماية: لو القائمة فاضية بنرجع 0 من غير أي مسح (انقطاع مصدر ما يمسحش حاجة).
    بيشتغل على اليوم اللي بيتبني بس، فسجل الدقة للأيام القديمة ما بيتلمسش.
    """
    ids = [str(i) for i in (allowed_ids or []) if i]
    if not ids:
        return 0
    marks = ", ".join("?" for _ in ids)
    with connect() as con:
        stale = [r[0] for r in con.execute(
            f"SELECT DISTINCT fixture_id FROM predictions WHERE kickoff LIKE ? AND fixture_id NOT IN ({marks})",
            [day + "%"] + ids,
        ).fetchall()]
        if not stale:
            return 0
        smarks = ", ".join("?" for _ in stale)
        removed = 0
        for table in ("predictions", "published", "card_posts"):
            try:
                removed += con.execute(
                    f"DELETE FROM {table} WHERE fixture_id IN ({smarks})", stale
                ).rowcount or 0
            except Exception as exc:
                print("prune failed", table, exc)
        # صفوف نشر/كروت لماتشات مش موجودة في توقعات اليوم خالص
        try:
            removed += con.execute(
                "DELETE FROM published WHERE published_at LIKE ? AND fixture_id NOT IN "
                "(SELECT fixture_id FROM predictions WHERE kickoff LIKE ?)",
                [day + "%", day + "%"],
            ).rowcount or 0
            removed += con.execute(
                "DELETE FROM card_posts WHERE day = ? AND fixture_id NOT IN "
                "(SELECT fixture_id FROM predictions WHERE kickoff LIKE ?)",
                [day, day + "%"],
            ).rowcount or 0
        except Exception as exc:
            print("prune failed orphans", exc)
    return removed
