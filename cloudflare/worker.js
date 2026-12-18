// LEO PREDICT — لوحة تحكم على Cloudflare Worker
// الحالة كلها في ريبو GitHub: settings.json (كتابة) + heartbeat.json و predictions_log.json (قراءة)
const REPO = "getflowforge/leo-predict-bot";
const RAW = `https://raw.githubusercontent.com/${REPO}/main`;
const API = `https://api.github.com/repos/${REPO}/contents`;

const CSS = `
:root{--bg:#09090b;--panel:#121216;--gold:#d4af37;--gold2:#f5d880;--text:#f0f0f2;--muted:#9a9ca2}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:Tajawal,-apple-system,Segoe UI,Tahoma,sans-serif;direction:rtl}
header{padding:16px 18px;border-bottom:1px solid #2a2415;background:linear-gradient(180deg,#141208,#09090b);display:flex;justify-content:space-between;align-items:center}
h1{margin:0;font-size:18px;letter-spacing:2px;color:var(--gold)}
main{padding:16px;max-width:760px;margin:0 auto}
.card{background:var(--panel);border:1px solid #241f12;border-radius:14px;padding:16px;margin-bottom:14px}
.card h3{margin:0 0 10px;font-size:14px;color:var(--muted);font-weight:500}
.big{font-size:26px;color:var(--gold2);font-weight:700}
button{background:linear-gradient(180deg,#2a2410,#1a1609);color:var(--gold2);border:1px solid #4a3d18;padding:10px 16px;border-radius:10px;font-size:15px;font-family:inherit;width:100%;margin-top:8px}
button.on{border-color:#2f5d3a;color:#8fe0a8}
button.off{border-color:#5d2f2f;color:#e08f8f}
.row{display:flex;gap:8px;flex-wrap:wrap}
.row button{width:auto;flex:1}
.small{color:var(--muted);font-size:12px;margin-top:6px}
table{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}
th,td{padding:8px 6px;border-bottom:1px solid #1e1c16;text-align:right}
th{color:var(--muted);font-weight:500}
.pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:12px;border:1px solid #3a3115;color:var(--gold2)}
input{background:#0e0e12;border:1px solid #2a2415;color:var(--text);padding:10px;border-radius:10px;width:100%;font-family:inherit}
`;

async function gh(path, opts = {}, token) {
  return fetch(`${API}/${path}`, {
    ...opts,
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "leo-predict-dashboard",
      ...(opts.headers || {}),
    },
  });
}

async function readJson(path) {
  const r = await fetch(`${RAW}/${path}?t=${Date.now()}`);
  if (!r.ok) return null;
  try { return await r.json(); } catch { return null; }
}

async function writeJson(path, data, token) {
  let sha = null;
  const cur = await gh(path, {}, token);
  if (cur.ok) sha = (await cur.json()).sha;
  const body = {
    message: "dashboard update",
    content: btoa(unescape(encodeURIComponent(JSON.stringify(data, null, 1)))),
    branch: "main",
  };
  if (sha) body.sha = sha;
  const res = await gh(path, { method: "PUT", body: JSON.stringify(body) }, token);
  return res.ok;
}

function html(state, msg = "") {
  const s = state.settings || {};
  const hb = state.heartbeat || {};
  const log = state.log || {};
  const acc = log.accuracy != null ? `${(log.accuracy * 100).toFixed(1)}%` : "—";
  const rows = (log.items || []).slice(0, 40).map((i) => {
    const pick = { home: "فوز الأرض", draw: "تعادل", away: "فوز الضيف" }[i.pick] || i.pick || "";
    const actual = { home: "فوز الأرض", draw: "تعادل", away: "فوز الضيف" }[i.actual] || "—";
    const mark = i.hit === true ? "✅" : i.hit === false ? "❌" : "⏳";
    const score = i.home_goals != null ? `${i.home_goals}-${i.away_goals}` : "—";
    return `<tr><td>${i.home_name || ""} × ${i.away_name || ""}</td><td>${pick}</td><td>${score}</td><td>${actual}</td><td>${mark}</td></tr>`;
  }).join("");

  return `<!doctype html><html lang="ar"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LEO PREDICT</title><style>${CSS}</style></head><body>
<header><h1>LEO PREDICT</h1><span class="pill">${hb.uptime_minutes != null ? "شغال" : "—"}</span></header>
<main>
${msg ? `<div class="card"><h3>${msg}</h3></div>` : ""}
<div class="card"><h3>حالة البوت</h3>
<div class="big">${hb.updates_received != null ? hb.updates_received : "—"} رسالة</div>
<div class="small">آخر نبض: ${hb.ts ? new Date(hb.ts).toLocaleString("ar-EG") : "—"} · مدة التشغيل: ${hb.uptime_minutes || 0} دقيقة</div>
<div class="small">آخر خطأ: ${hb.last_error || "مفيش"}</div></div>

<div class="card"><h3>النشر التلقائي</h3>
<form method="post" action="/toggle/auto"><button class="${s.auto_publish_enabled === "1" ? "on" : "off"}">
${s.auto_publish_enabled === "1" ? "مفتوح — اضغط للإيقاف" : "متوقف — اضغط للتشغيل"}</button></form>
<form method="post" action="/toggle/publish"><button class="${s.publish_enabled === "1" ? "on" : "off"}">
النشر الأساسي: ${s.publish_enabled === "1" ? "مفتوح" : "متوقف"}</button></form></div>

<div class="card"><h3>كود LEO70</h3>
<form method="post" action="/toggle/promo"><button class="${s.promo_active ? "on" : "off"}">
${s.promo_active ? "مفعّل — اضغط للإيقاف" : "موقوف — اضغط للتفعيل"}</button></form></div>

<div class="card"><h3>الرياضة</h3>
<form method="post" action="/sport" class="row">
<button name="sport" value="both" class="${(s.sport_filter || "both") === "both" ? "on" : ""}">كورة + تنس</button>
<button name="sport" value="football" class="${s.sport_filter === "football" ? "on" : ""}">كورة</button>
<button name="sport" value="tennis" class="${s.sport_filter === "tennis" ? "on" : ""}">تنس</button>
</form></div>

<div class="card"><h3>دقة التوقعات السابقة</h3>
<div class="big">${acc}</div>
<div class="small">${log.hits || 0} صح من ${log.graded || 0} مباراة انتهت · ${log.pending || 0} لسه</div>
<table><tr><th>المباراة</th><th>التوقع</th><th>النتيجة</th><th>الفعلي</th><th></th></tr>${rows || '<tr><td colspan="5">مفيش توقعات منشورة لسه</td></tr>'}</table></div>
</main></body></html>`;
}

async function loadState() {
  const [settings, heartbeat, log] = await Promise.all([
    readJson("data/settings.json"),
    readJson("data/heartbeat.json"),
    readJson("data/predictions_log.json"),
  ]);
  return { settings: settings || {}, heartbeat: heartbeat || {}, log: log || {} };
}

function authed(request, env) {
  const cookie = request.headers.get("Cookie") || "";
  return cookie.includes(`leo_auth=${env.DASH_PASSWORD || "leo"}`);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/healthz") return new Response("ok");

    if (url.pathname === "/login" && request.method === "POST") {
      const form = await request.formData();
      if ((form.get("password") || "") === (env.DASH_PASSWORD || "leo")) {
        return new Response(null, { status: 302, headers: { Location: "/", "Set-Cookie": `leo_auth=${env.DASH_PASSWORD || "leo"}; Path=/; HttpOnly; SameSite=Lax` } });
      }
      return new Response(html(await loadState(), "كلمة المرور غلط"), { headers: { "content-type": "text/html; charset=utf-8" } });
    }
    if (!authed(request, env)) {
      return new Response(`<!doctype html><html lang="ar"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>${CSS}</style></head><body><main><div class="card"><h3>دخول لوحة LEO PREDICT</h3><form method="post" action="/login"><input type="password" name="password" placeholder="كلمة المرور"><button type="submit">دخول</button></form></div></main></body></html>`, { headers: { "content-type": "text/html; charset=utf-8" } });
    }

    if (request.method === "POST" && env.GITHUB_TOKEN) {
      const state = await loadState();
      const s = { ...(state.settings || {}) };
      let msg = "";
      if (url.pathname.startsWith("/toggle/")) {
        const which = url.pathname.split("/")[2];
        if (which === "auto") { s.auto_publish_enabled = s.auto_publish_enabled === "1" ? "0" : "1"; msg = "النشر التلقائي: " + (s.auto_publish_enabled === "1" ? "مفتوح" : "متوقف"); }
        if (which === "publish") { s.publish_enabled = s.publish_enabled === "1" ? "0" : "1"; msg = "النشر: " + (s.publish_enabled === "1" ? "مفتوح" : "متوقف"); }
        if (which === "promo") { s.promo_active = !s.promo_active; msg = "LEO70: " + (s.promo_active ? "مفعّل" : "موقوف"); }
      }
      if (url.pathname === "/sport") {
        const form = await request.formData();
        s.sport_filter = form.get("sport") || "both";
        msg = "الرياضة: " + s.sport_filter;
      }
      s.updated_at = new Date().toISOString();
      const ok = await writeJson("data/settings.json", s, env.GITHUB_TOKEN);
      if (!ok) msg = "فشل الحفظ في الريبو";
      return new Response(html(await loadState(), msg), { headers: { "content-type": "text/html; charset=utf-8" } });
    }

    return new Response(html(await loadState()), { headers: { "content-type": "text/html; charset=utf-8" } });
  },
};
