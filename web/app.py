"""لوحة تحكم LEO PREDICT — Flask.

الصفحات:
  /            نظرة عامة + أرقام الباكتست الحقيقية
  /predictions مراجعة التوقعات قبل النشر (اعتماد/تخطي/نشر)
  /settings    تشغيل وإيقاف النشر (يدوي/تلقائي) والمراجعة
  /promo       إدارة الأكواد الترويجية (إنشاء، إخفاء، مواعيد، إيقاف)
  /logs        سجلات التشغيل والأخطاء
"""
from __future__ import annotations

import functools
import os
from datetime import datetime

from flask import Flask, flash, redirect, render_template_string, request, session, url_for

import config
from data import store, tennis_api
from services import predictor, publisher, repo_state

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "leo-predict-local-secret")

# تهيئة قاعدة البيانات عند الاستيراد (مهم على الاستضافات بدون عملية تشغيل دائمة)
try:
    store.init_db()
    store.sync_env_promo(config.PROMO_CODE, config.PROMO_CODE_ACTIVE, config.PROMO_CODE_VALUE)
except Exception:
    pass

BASE_CSS = """
:root { --bg:#09090b; --panel:#121216; --gold:#d4af37; --gold-l:#f5d880; --text:#f0f0f2; --muted:#9a9ca2; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text); font-family:"Tajawal","Segoe UI",Tahoma,sans-serif; direction:rtl; }
a { color:var(--gold-l); text-decoration:none; }
header { display:flex; align-items:center; justify-content:space-between; padding:18px 28px; border-bottom:1px solid #2a2415; background:linear-gradient(180deg,#141208,#09090b); }
header h1 { margin:0; font-size:22px; letter-spacing:2px; color:var(--gold); }
nav a { margin-inline-start:18px; color:var(--muted); font-size:15px; }
nav a:hover { color:var(--gold-l); }
main { padding:26px 28px 60px; max-width:1180px; margin:0 auto; }
.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:16px; }
.card { background:var(--panel); border:1px solid #241f12; border-radius:14px; padding:18px; }
.card h3 { margin:0 0 10px; font-size:15px; color:var(--muted); font-weight:500; }
.big { font-size:30px; color:var(--gold-l); font-weight:700; }
table { width:100%; border-collapse:collapse; margin-top:14px; font-size:14px; }
th, td { padding:10px 12px; text-align:right; border-bottom:1px solid #1e1c16; }
th { color:var(--muted); font-weight:500; }
.pill { display:inline-block; padding:3px 10px; border-radius:999px; font-size:12px; border:1px solid #3a3115; color:var(--gold-l); }
.pill.ok { border-color:#2f5d3a; color:#8fe0a8; }
.pill.off { border-color:#5d2f2f; color:#e08f8f; }
button, .btn { background:linear-gradient(180deg,#2a2410,#1a1609); color:var(--gold-l); border:1px solid #4a3d18; padding:9px 16px; border-radius:10px; cursor:pointer; font-size:14px; font-family:inherit; }
button:hover, .btn:hover { border-color:var(--gold); }
input, select { background:#0e0e12; border:1px solid #2a2415; color:var(--text); padding:9px 12px; border-radius:10px; font-family:inherit; }
form.inline { display:inline; }
.row { display:flex; gap:12px; flex-wrap:wrap; align-items:center; }
.small { color:var(--muted); font-size:13px; }
"""

LAYOUT = """<!doctype html><html lang="ar"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LEO PREDICT — لوحة التحكم</title><style>{{ css }}</style></head><body>
<header><h1>LEO PREDICT</h1>
<nav><a href="{{ url_for('index') }}">نظرة عامة</a><a href="{{ url_for('predictions') }}">التوقعات</a>
<a href="{{ url_for('accuracy_page') }}">الدقة</a><a href="{{ url_for('settings_page') }}">الإعدادات</a><a href="{{ url_for('promo_page') }}">الأكواد</a>
<a href="{{ url_for('logs_page') }}">السجلات</a></nav></header>
<main>{{ body|safe }}</main></body></html>"""


def render(body: str) -> str:
    return render_template_string(LAYOUT, css=BASE_CSS, body=body)


def login_required(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if config.DASHBOARD_PASSWORD and not session.get("auth"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)

    return wrapper


@app.route("/healthz")
def healthz():
    return {"ok": True, "ts": datetime.utcnow().isoformat()}


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("password") == config.DASHBOARD_PASSWORD:
            session["auth"] = True
            return redirect(url_for("index"))
        flash("كلمة المرور غلط")
    return render(
        """<div class="card" style="max-width:420px;margin:60px auto">
        <h3>دخول لوحة التحكم</h3>
        <form method="post"><input type="password" name="password" placeholder="كلمة المرور" style="width:100%;margin-bottom:12px">
        <button type="submit">دخول</button></form></div>"""
    )


@app.route("/")
@login_required
def index():
    counts = store.count_fixtures()
    pred_counts = store.prediction_counts()
    backtest = predictor.backtest_summary()
    publish_state = store.get_setting("publish_enabled", "0") == "1"
    auto_state = store.get_setting("auto_publish_enabled", "0") == "1"

    bt_rows = ""
    if backtest:
        for lg in backtest["leagues"]:
            bands = lg.get("bands") or {}
            high = bands.get("0.60+") or {}
            bt_rows += (
                f"<tr><td>{lg['league']}</td><td>{lg['n']}</td>"
                f"<td>{lg['accuracy']*100:.1f}%</td>"
                f"<td>{(lg.get('home_baseline') or 0)*100:.1f}%</td>"
                f"<td>{lg['logloss']:.3f}</td>"
                f"<td>{(high.get('accuracy') or 0)*100:.1f}% ({high.get('n',0)})</td></tr>"
            )

    body = f"""
    <div class="grid">
      <div class="card"><h3>مباريات مخزنة</h3><div class="big">{counts.get('football',0)}</div><div class="small">كورة (API-Football)</div></div>
      <div class="card"><h3>توقعات</h3><div class="big">{sum(pred_counts.values()) if pred_counts else 0}</div><div class="small">{pred_counts}</div></div>
      <div class="card"><h3>النشر</h3><div class="big">{'مفتوح' if publish_state else 'متوقف'}</div>
        <div class="small">تلقائي: {'مفتوح' if auto_state else 'متوقف'} · التنس: {'متاح' if tennis_api.configured() else 'مش متظبط'}</div></div>
      <div class="card"><h3>طلبات API-Football النهاردة</h3><div class="big">{store.api_requests_today()}/100</div>
        <div class="small">الباقة المجانية</div></div>
    </div>
    <div class="card" style="margin-top:18px">
      <h3>باكتست حقيقي (walk-forward على مواسم كاملة)</h3>
      <table><tr><th>الدوري</th><th>عدد المباريات</th><th>دقة التوقع</th><th>خط الأساس (الأرض دايماً)</th><th>LogLoss</th><th>دقة عند ثقة 60%+</th></tr>
      {bt_rows or '<tr><td colspan="6">مفيش نتائج باكتست</td></tr>'}</table>
      <p class="small">الإجمالي: {(backtest['accuracy']*100 if backtest and backtest.get('accuracy') else 0):.1f}% على {backtest['total_matches'] if backtest else 0} مباراة.</p>
    </div>
    <div class="card" style="margin-top:18px"><h3>آخر الأخطاء</h3>
      <p class="small">{store.get_setting('last_error') or 'مفيش أخطاء مسجلة'}</p></div>
    """
    return render(body)


@app.route("/predictions")
@login_required
def predictions():
    rows = store.predictions_by_status(None, limit=100)
    trs = ""
    for r in rows:
        actions = ""
        if r["status"] == "draft":
            actions += f"""<form class="inline" method="post" action="{url_for('approve', pred_id=r['id'])}"><button>اعتماد</button></form>
            <form class="inline" method="post" action="{url_for('skip', pred_id=r['id'])}"><button>تخطي</button></form>"""
        if r["status"] == "approved":
            actions += f"""<form class="inline" method="post" action="{url_for('publish_one', pred_id=r['id'])}"><button>نشر</button></form>"""
        trs += (
            f"<tr><td>#{r['id']}</td><td>{r['league_name'] or ''}</td>"
            f"<td>{r['home_name']} × {r['away_name']}</td>"
            f"<td>{(r['p_home'] or 0)*100:.0f}/{(r['p_draw'] or 0)*100:.0f}/{(r['p_away'] or 0)*100:.0f}</td>"
            f"<td>{r['status']}</td><td>{actions}</td></tr>"
        )
    body = f"""<div class="card"><h3>التوقعات ({len(rows)})</h3>
    <table><tr><th>#</th><th>الدوري</th><th>المباراة</th><th>الاحتمالات %</th><th>الحالة</th><th></th></tr>
    {trs or '<tr><td colspan="6">مفيش توقعات لسه</td></tr>'}</table>
    <p class="small">النشر بيتطلب: النشر مفتوح من الإعدادات + التوقع معتمد.</p></div>"""
    return render(body)


@app.route("/predictions/<int:pred_id>/approve", methods=["POST"])
@login_required
def approve(pred_id: int):
    store.set_prediction_status(pred_id, "approved")
    return redirect(url_for("predictions"))


@app.route("/predictions/<int:pred_id>/skip", methods=["POST"])
@login_required
def skip(pred_id: int):
    store.set_prediction_status(pred_id, "skipped")
    return redirect(url_for("predictions"))


@app.route("/predictions/<int:pred_id>/publish", methods=["POST"])
@login_required
def publish_one(pred_id: int):
    res = publisher.publish(pred_id)
    flash("تم النشر" if res.get("ok") else f"فشل: {res.get('error')}")
    return redirect(url_for("predictions"))


@app.route("/accuracy")
@login_required
def accuracy_page():
    sport = request.args.get("sport") or None
    report = store.accuracy_report(sport=sport)
    remote = repo_state.read_predictions_log()
    if remote.get("items") and not report["items"]:
        items = remote["items"]
        if sport:
            items = [i for i in items if i.get("sport") == sport]
        graded = [i for i in items if i.get("hit") is not None]
        report = {
            "items": items,
            "graded": len(graded),
            "hits": sum(1 for i in graded if i.get("hit")),
            "accuracy": (sum(1 for i in graded if i.get("hit")) / len(graded)) if graded else None,
            "pending": len(items) - len(graded),
        }
    rows = ""
    for r in report["items"][:100]:
        actual_map = {"home": "فوز الأرض", "draw": "تعادل", "away": "فوز الضيف", None: "لم تُلعب"}
        pick_map = {"home": "فوز الأرض", "draw": "تعادل", "away": "فوز الضيف"}
        hit = "✅" if r["hit"] else ("⏳" if r["hit"] is None else "❌")
        score = f"{r['home_goals']}-{r['away_goals']}" if r["home_goals"] is not None else "—"
        rows += (
            f"<tr><td>{r['sport']}</td><td>{r['home_name']} × {r['away_name']}</td>"
            f"<td>{pick_map.get(r['pick'], r['pick'])} ({(r['pick_confidence'] or 0)*100:.0f}%)</td>"
            f"<td>{score}</td><td>{actual_map.get(r['actual'], '—')}</td><td>{hit}</td></tr>"
        )
    acc = report["accuracy"]
    body = f"""<div class="grid">
      <div class="card"><h3>دقة التوقعات المنشورة</h3><div class="big">{f"{acc*100:.1f}%" if acc is not None else "—"}</div>
        <div class="small">{report['hits']} صح من {report['graded']} مباراة انتهت · {report['pending']} لسه</div></div>
      <div class="card"><h3>فلتر</h3>
        <div class="row"><a class="btn" href="{url_for('accuracy_page')}">الكل</a>
        <a class="btn" href="{url_for('accuracy_page', sport='football')}">كورة</a>
        <a class="btn" href="{url_for('accuracy_page', sport='tennis')}">تنس</a></div></div>
    </div>
    <div class="card" style="margin-top:16px"><h3>التفاصيل</h3>
    <table><tr><th>الرياضة</th><th>المباراة</th><th>التوقع</th><th>النتيجة</th><th>الفعلي</th><th></th></tr>
    {rows or '<tr><td colspan="6">مفيش توقعات منشورة لسه</td></tr>'}</table></div>"""
    return render(body)


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings_page():
    if request.method == "POST":
        store.set_setting("publish_enabled", "1" if request.form.get("publish_enabled") else "0")
        store.set_setting("auto_publish_enabled", "1" if request.form.get("auto_publish_enabled") else "0")
        store.set_setting("review_required", "1" if request.form.get("review_required") else "0")
        store.set_setting("sport_filter", request.form.get("sport_filter", "both"))
        settings = {
            "publish_enabled": store.get_setting("publish_enabled", "0"),
            "auto_publish_enabled": store.get_setting("auto_publish_enabled", "0"),
            "review_required": store.get_setting("review_required", "1"),
            "sport_filter": store.get_setting("sport_filter", "both"),
            "promo_active": store.get_setting("promo_active", "1") == "1",
            "updated_at": datetime.utcnow().isoformat(),
        }
        ok = repo_state.write_settings(settings)
        flash("تم الحفظ" + (" — اتزامن مع البوت" if ok else " — محليًا فقط (توكن الريبو مش متظبط)"))
        return redirect(url_for("settings_page"))
    remote_settings = repo_state.read_settings()
    if remote_settings:
        for key in ("publish_enabled", "auto_publish_enabled", "review_required", "sport_filter"):
            if key in remote_settings:
                store.set_setting(key, str(remote_settings[key]))
    p = store.get_setting("publish_enabled", "0") == "1"
    a = store.get_setting("auto_publish_enabled", "0") == "1"
    r = store.get_setting("review_required", "1") == "1"
    sf = store.get_setting("sport_filter", "both")
    body = f"""<div class="card"><h3>إعدادات النشر</h3>
    <form method="post">
      <p><label>الرياضة:
        <select name="sport_filter">
          <option value="both" {'selected' if sf == 'both' else ''}>كورة + تنس</option>
          <option value="football" {'selected' if sf == 'football' else ''}>كورة قدم</option>
          <option value="tennis" {'selected' if sf == 'tennis' else ''}>تنس</option>
        </select></label></p>
      <p><label><input type="checkbox" name="publish_enabled" {'checked' if p else ''}> النشر مفتوح</label></p>
      <p><label><input type="checkbox" name="auto_publish_enabled" {'checked' if a else ''}> النشر التلقائي اليومي ({config.AUTO_PUBLISH_HOUR:02d}:{config.AUTO_PUBLISH_MINUTE:02d} بتوقيت {config.TZ_NAME})</label></p>
      <p><label><input type="checkbox" name="review_required" {'checked' if r else ''}> مراجعة قبل النشر</label></p>
      <button type="submit">حفظ</button>
    </form>
    <p class="small">القناة: {config.CHANNEL_ID or 'مش متظبطة (TELEGRAM_CHANNEL_ID)'}</p></div>"""
    return render(body)


@app.route("/promo", methods=["GET", "POST"])
@login_required
def promo_page():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "create":
            store.create_promo(
                request.form["code"],
                request.form.get("kind", "percent"),
                float(request.form.get("value") or 0),
                starts_at=request.form.get("starts_at") or "",
                ends_at=request.form.get("ends_at") or "",
                max_uses=int(request.form["max_uses"]) if request.form.get("max_uses") else None,
                hidden=bool(request.form.get("hidden")),
                note=request.form.get("note", ""),
            )
        elif action == "toggle":
            promo_id = int(request.form["id"])
            rows = {r["id"]: r for r in store.list_promos()}
            row = rows.get(promo_id)
            if row:
                store.update_promo(promo_id, active=0 if row["active"] else 1)
        elif action == "hide":
            promo_id = int(request.form["id"])
            rows = {r["id"]: r for r in store.list_promos()}
            row = rows.get(promo_id)
            if row:
                store.update_promo(promo_id, hidden=0 if row["hidden"] else 1)
        elif action == "delete":
            store.delete_promo(int(request.form["id"]))
        elif action == "toggle_env":
            code = request.form.get("code", config.PROMO_CODE)
            rows_map = {r["code"]: r for r in store.list_promos()}
            row = rows_map.get(code)
            new_state = not (row and row["active"])
            store.sync_env_promo(code, new_state, config.PROMO_CODE_VALUE)
            store.set_setting("promo_active", "1" if new_state else "0")
            repo_state.write_settings(
                {
                    "publish_enabled": store.get_setting("publish_enabled", "0"),
                    "auto_publish_enabled": store.get_setting("auto_publish_enabled", "0"),
                    "review_required": store.get_setting("review_required", "1"),
                    "sport_filter": store.get_setting("sport_filter", "both"),
                    "promo_active": new_state,
                    "updated_at": datetime.utcnow().isoformat(),
                }
            )
            flash(f"{code}: {'مفعّل' if new_state else 'موقوف'}")
        return redirect(url_for("promo_page"))

    remote_settings = repo_state.read_settings()
    if "promo_active" in remote_settings:
        store.sync_env_promo(config.PROMO_CODE, bool(remote_settings["promo_active"]), config.PROMO_CODE_VALUE)
    rows = store.list_promos()
    trs = ""
    for r in rows:
        state = "مفعّل" if r["active"] else "موقوف"
        hidden = "مخفي" if r["hidden"] else "ظاهر"
        trs += (
            f"<tr><td><code>{r['code']}</code></td><td>{r['kind']} {r['value']:g}</td><td>{state}</td><td>{hidden}</td>"
            f"<td>{r['uses']}{('/' + str(r['max_uses'])) if r['max_uses'] else ''}</td>"
            f"<td>{r['starts_at'] or '—'} → {r['ends_at'] or '—'}</td>"
            f"<td><form class='inline' method='post'><input type='hidden' name='id' value='{r['id']}'>"
            f"<button name='action' value='toggle'>تبديل</button> "
            f"<button name='action' value='hide'>إظهار/إخفاء</button> "
            f"<button name='action' value='delete'>حذف</button></form></td></tr>"
        )
    env_row = next((r for r in rows if r["code"] == config.PROMO_CODE), None)
    env_state = "مفعّل" if (env_row and env_row["active"]) else "موقوف"
    body = f"""<div class="card" style="margin-bottom:16px">
      <h3>كود البيئة {config.PROMO_CODE}</h3>
      <div class="row"><span class="pill {'ok' if env_state == 'مفعّل' else 'off'}">{env_state}</span>
      <form class="inline" method="post"><input type="hidden" name="action" value="toggle_env">
      <input type="hidden" name="code" value="{config.PROMO_CODE}">
      <button type="submit">{'إيقاف' if env_state == 'مفعّل' else 'تفعيل'}</button></form></div>
      <p class="small">التحكم بيتزامن مع البوت عبر الريبو.</p></div>
    <div class="card"><h3>إنشاء كود</h3>
    <form method="post" class="row">
      <input type="hidden" name="action" value="create">
      <input name="code" placeholder="CODE" required>
      <select name="kind"><option value="percent">نسبة خصم %</option><option value="free_days">أيام مجانية</option><option value="trial">تجربة</option></select>
      <input name="value" type="number" step="0.1" placeholder="القيمة" required>
      <input name="max_uses" type="number" placeholder="أقصى استخدام">
      <input name="starts_at" placeholder="يبدأ (ISO)">
      <input name="ends_at" placeholder="ينتهي (ISO)">
      <label class="small"><input type="checkbox" name="hidden"> مخفي</label>
      <button type="submit">إنشاء</button>
    </form></div>
    <div class="card" style="margin-top:16px"><h3>الأكواد ({len(rows)})</h3>
    <table><tr><th>الكود</th><th>النوع</th><th>الحالة</th><th>الظهور</th><th>الاستخدام</th><th>المدة</th><th></th></tr>
    {trs or '<tr><td colspan="7">مفيش أكواد</td></tr>'}</table></div>"""
    return render(body)


@app.route("/logs")
@login_required
def logs_page():
    rows = store.recent_logs(200)
    trs = "".join(
        f"<tr><td>{r['ts'][:19]}</td><td>{r['level']}</td><td>{r['source']}</td><td>{r['message']}</td></tr>" for r in rows
    )
    return render(f"""<div class="card"><h3>السجلات</h3>
    <table><tr><th>الوقت</th><th>المستوى</th><th>المصدر</th><th>الرسالة</th></tr>{trs}</table></div>""")


def run(port: Optional[int] = None) -> None:
    store.init_db()
    app.run(host="0.0.0.0", port=port or config.DASHBOARD_PORT, threaded=True)
