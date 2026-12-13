// Devana front end: no framework, hash routes.
const $app = document.getElementById("app");
let INFO = {};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const html = (s) => { $app.innerHTML = s; };
// navigator.clipboard only exists on https/localhost; friends on LAN use plain http, so fall back.
async function copyText(t) {
  if (navigator.clipboard) { try { await navigator.clipboard.writeText(t); return; } catch (_) { /* fall through */ } }
  const ta = document.createElement("textarea"); ta.value = t; document.body.appendChild(ta); ta.select();
  document.execCommand("copy"); ta.remove();
}
const me = (code) => localStorage.getItem("devana:me:" + code);

async function api(path, opts = {}) {
  if (opts.json) { opts.body = JSON.stringify(opts.json); opts.headers = { "Content-Type": "application/json" }; delete opts.json; }
  const r = await fetch(path, opts);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Something went wrong");
  return d;
}

// ---------- input form (solo + room) ----------
function inputForm(room) {
  return `
  <div class="card">
    <div class="row"><div><label>Your name</label><input id="name" maxlength="40" placeholder="e.g. Karim"></div>
    <div style="flex:0 0 200px"><label>Reading language</label><select id="lang">${(INFO.languages || ["English"]).map((l) => `<option ${l === localStorage.getItem("devana:lang") ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></div></div>
    <div class="tabs">
      <button data-t="paste" class="on">Paste songs</button><button data-t="image">Screenshot</button>
      <button data-t="spotify">Spotify link</button><button data-t="sample">Try a sample</button>
    </div>
    <div data-p="paste"><textarea id="text" placeholder="One song per line, any format:\nPhoebe Bridgers - Motion Sickness\nSkinny Love by Bon Iver\n..."></textarea></div>
    <div data-p="image" hidden><label>Screenshot of a playlist (Spotify, Apple Music, YouTube Music…)</label><input type="file" id="image" accept="image/*" multiple>
      <p class="sub">Up to 5 screenshots. Devana reads the songs, then you can fix any typos before the reading.</p></div>
    <div data-p="spotify" hidden><label>Public playlist link</label><input id="spotify" placeholder="https://open.spotify.com/playlist/...">
      <p class="sub">Spotify's 2026 developer rules block many playlists. If it fails, paste or screenshot instead.</p>
      <p><a class="btn ghost" href="/spotify/login" onclick="sessionStorage.setItem('devana:back', location.hash)">Or log in and pick one of your own playlists</a></p></div>
    <div data-p="sample" hidden><select id="sample">${(INFO.samples || []).map((s) => `<option>${esc(s)}</option>`).join("")}</select></div>
    <details><summary class="sub">Optional: answer 3 quick questions for a spicier reading</summary>
      ${(INFO.questions || []).map((q, i) => `<label>${esc(q)}</label><input id="q${i + 1}" maxlength="200">`).join("")}</details>
    <p><button id="go">${room ? "Join with my music" : "Read my vibe"}</button> <span id="msg"></span></p>
  </div>`;
}

function wireForm(room, onDone) {
  let tab = "paste";
  document.querySelectorAll(".tabs button").forEach((b) => b.onclick = () => {
    tab = b.dataset.t;
    document.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
    document.querySelectorAll("[data-p]").forEach((p) => p.hidden = p.dataset.p !== tab);
  });
  const pre = sessionStorage.getItem("devana:prefill");
  if (pre) { document.getElementById("text").value = pre; sessionStorage.removeItem("devana:prefill"); }
  const switchTab = (t) => document.querySelector(`.tabs button[data-t="${t}"]`).click();
  document.getElementById("image").onchange = async (e) => {
    const files = [...e.target.files].slice(0, 5);
    if (!files.length) return;
    const fd = new FormData(); files.forEach((f) => fd.append("images", f));
    const msg = document.getElementById("msg"); msg.className = ""; msg.textContent = "Reading your screenshot(s)…";
    try {
      const d = await api("/api/extract", { method: "POST", body: fd });
      document.getElementById("text").value = d.text;
      switchTab("paste");
      msg.className = "ok"; msg.textContent = `Found ${d.tracks.length} songs. Fix any typos, then go.`;
    } catch (err) { msg.className = "err"; msg.textContent = err.message; }
  };
  document.getElementById("go").onclick = async (e) => {
    const fd = new FormData();
    fd.append("name", document.getElementById("name").value.trim() || "Anonymous");
    if (room) fd.append("room", room);
    ["q1", "q2", "q3"].forEach((q) => { const el = document.getElementById(q); if (el) fd.append(q, el.value); });
    const lang = document.getElementById("lang").value; fd.append("language", lang); localStorage.setItem("devana:lang", lang);
    if (tab === "paste") fd.append("text", document.getElementById("text").value);
    if (tab === "image") { const f = document.getElementById("image").files[0]; if (f) fd.append("image", f); }
    if (tab === "spotify") fd.append("spotify_url", document.getElementById("spotify").value);
    if (tab === "sample") fd.append("sample", document.getElementById("sample").value);
    const msg = document.getElementById("msg");
    e.target.disabled = true; msg.className = ""; msg.textContent = "Listening to your playlist…";
    try { onDone(await api("/api/readings", { method: "POST", body: fd })); }
    catch (err) { msg.className = "err"; msg.textContent = err.message; e.target.disabled = false; }
  };
}

// ---------- views ----------
function home() {
  html(`<h1>What does your playlist say about you?</h1>
  <p class="sub">Drop in your songs and Devana predicts how you'd act when the aux gets stolen, at 2am after a breakup, or when the zombies arrive. It's a game, not a diagnosis.</p>
  ${inputForm()}
  <p class="sub">With friends? <a href="#/room" style="color:var(--acc)">Start a group room</a> for superlatives and the "whose reading is this?" game.</p>`);
  wireForm(null, (d) => location.hash = "#/r/" + d.id);
}

function traitBars(traits) {
  return Object.entries(traits).map(([k, v]) => `<div class="trait"><b>${esc(k)}</b> <small>${v.score}/100 · <span dir="auto">${esc(v.why)}</span></small>
    <div class="bar"><i style="width:${Number(v.score) || 0}%"></i></div></div>`).join("");
}

function readingBody(r, opts = {}) {
  return `<h1 dir="auto">${esc(r.headline)}</h1>
  <p dir="auto">${esc(r.identity)}</p>
  <div class="tags">${(r.vibe_tags || []).map((t) => `<span>${esc(t)}</span>`).join("")}</div>
  <h2>How you'd react</h2>
  ${(r.scenarios || []).map((s) => `<div class="card scn" dir="auto"><h3 dir="auto">${esc(s.situation)}</h3><div dir="auto">${esc(s.prediction)}</div>
     ${opts.evidence !== false ? (s.evidence || []).map((e) => `<span class="chip">♪ ${esc(e)}</span>`).join("") : ""}</div>`).join("")}
  ${r.green_flag ? `<div class="flags"><div class="card"><b class="ok">Green flag</b><br><span dir="auto">${esc(r.green_flag)}</span></div>
     <div class="card"><b class="err">Red flag</b><br><span dir="auto">${esc(r.red_flag)}</span></div></div>` : ""}
  ${opts.traits !== false && r.traits ? `<h2>Big Five guess</h2><div class="card">${traitBars(r.traits)}</div>` : ""}`;
}

async function reading(id) {
  const d = await api("/api/readings/" + id);
  const r = d.reading;
  html(`<p class="sub">${esc(d.name)}'s reading · ${d.tracks.length} songs · via ${esc(d.source)}</p>
  ${readingBody(r)}
  <p class="caveat">Confidence: <b>${esc(r.confidence)}</b>. ${esc(r.caveat)}
   ${r.grounding?.dropped ? ` Devana removed ${r.grounding.dropped} song citation(s) that weren't in your list.` : ""}</p>
  <details class="card"><summary>Songs Devana used (${d.tracks.length})</summary><ol>${d.tracks.map((t) => `<li>${esc(t.title)}${t.artist ? ` <span class="sub">${esc(t.artist)}</span>` : ""}</li>`).join("")}</ol></details>
  <h2>Was it right?</h2>
  <div class="card"><div class="row" id="stars">${[1, 2, 3, 4, 5].map((n) => `<button class="ghost" data-s="${n}">${"★".repeat(n)}</button>`).join("")}</div></div>
  <div class="card"><b>Prove it isn't a horoscope.</b> <span class="sub">Vague readings fit everyone. Can you pick your own reading out of two when the songs are hidden?</span>
   <p><a class="btn" href="#/blind/${id}">Take the blind test</a> <a class="btn ghost" href="#/tipi/${id}">Compare with a real personality quiz</a></p></div>
  <p class="row"><button class="ghost" id="copy">Copy link</button><button class="ghost" id="share">Share as text</button><button class="ghost" id="del">Delete my data</button></p>`);
  document.querySelectorAll("#stars button").forEach((b) => b.onclick = async () => {
    await api(`/api/readings/${id}/rating`, { method: "POST", json: { stars: +b.dataset.s } });
    document.getElementById("stars").innerHTML = `<span class="ok">Thanks! Ratings alone can't prove accuracy, which is why the blind test exists.</span>`;
  });
  document.getElementById("copy").onclick = (e) => { copyText(location.href); e.target.textContent = "Copied!"; };
  document.getElementById("del").onclick = async (e) => {
    if (e.target.dataset.sure !== "1") { e.target.dataset.sure = "1"; e.target.textContent = "Tap again to delete forever"; return; }
    await api("/api/readings/" + id, { method: "DELETE" });
    html(`<h1>Deleted.</h1><p class="sub">Your songs, reading and test answers are gone.</p><a class="btn" href="#/">Home</a>`);
  };
  document.getElementById("share").onclick = async (e) => {
    const text = `🎧 Devana says ${d.name} is "${r.headline}"\n\n` +
      (r.scenarios || []).slice(0, 3).map((s) => `• ${s.situation}: ${s.prediction}`).join("\n") +
      `\n\n✅ ${r.green_flag}\n🚩 ${r.red_flag}\n\n${location.href}`;
    if (navigator.share) { try { await navigator.share({ text }); return; } catch (_) { /* fall back to copy */ } }
    await copyText(text); e.target.textContent = "Copied!";
  };
}

async function blind(id) {
  const d = await api("/api/blind/" + id);
  html(`<h1>Which one is you?</h1><p class="sub">One reading came from your playlist, the other from someone else's. Song names are hidden. Tap yours.</p>
  ${d.options.map((o, i) => `<div class="card pick" data-i="${i}"><p class="sub">Option ${"AB"[i]}</p>${readingBody(o.reading, { evidence: false, traits: false })}</div>`).join("")}`);
  document.querySelectorAll(".pick").forEach((el) => el.onclick = async () => {
    const i = +el.dataset.i;
    const res = await api("/api/blind/" + id, { method: "POST", json: { trial: d.trial, picked: d.options[i].option } });
    html(`<h1>${res.chose_own ? "You found yourself ✓" : "Plot twist ✗"}</h1>
      <p class="sub">${res.chose_own ? "Your music said something specific about you." : "That was someone else's reading. Either the reading was vague, or you contain multitudes."}</p>
      <p>Every answer feeds the <a href="#/stats" style="color:var(--acc)">validation page</a>, which checks whether Devana beats a coin flip.</p>
      <a class="btn" href="#/r/${id}">Back to my reading</a>`);
  });
}

async function tipiView(id) {
  const answers = Array(10).fill(0);
  html(`<h1>Quick personality check</h1><p class="sub">The Ten-Item Personality Inventory (Gosling et al., 2003). "I see myself as…" 1 = disagree strongly, 7 = agree strongly.</p>
  ${INFO.tipi_items.map((q, i) => `<div class="card"><b>${i + 1}. ${esc(q)}</b><div class="scale" data-q="${i}">${[1, 2, 3, 4, 5, 6, 7].map((n) => `<button data-v="${n}">${n}</button>`).join("")}</div></div>`).join("")}
  <button id="send">Compare with my reading</button> <span id="msg"></span><div id="out"></div>`);
  document.querySelectorAll(".scale").forEach((s) => s.querySelectorAll("button").forEach((b) => b.onclick = () => {
    answers[+s.dataset.q] = +b.dataset.v;
    s.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
  }));
  document.getElementById("send").onclick = async () => {
    const msg = document.getElementById("msg");
    if (answers.includes(0)) { msg.className = "err"; msg.textContent = "Answer all 10 first."; return; }
    try {
      const r = await api(`/api/readings/${id}/tipi`, { method: "POST", json: { answers } });
      document.getElementById("out").innerHTML = `<div class="card"><table><tr><th>Trait</th><th>Devana guessed</th><th>You said</th></tr>
        ${Object.keys(r.self_report).map((k) => `<tr><td style="text-transform:capitalize">${k}</td><td>${r.predicted[k]}</td><td>${r.self_report[k]}</td></tr>`).join("")}</table>
        <p>Average gap: <b>${r.mean_abs_diff}</b> points out of 100.</p></div>`;
      msg.textContent = "";
    } catch (e) { msg.className = "err"; msg.textContent = e.message; }
  };
}

function roomStart() {
  html(`<h1>Group room</h1><p class="sub">Everyone joins on their own phone with the same code. Then hand out superlatives and play "whose reading is this?"</p>
  <div class="card"><button id="new">Create a room</button></div>
  <div class="card"><label>Have a code?</label><div class="row"><input id="code" maxlength="4" placeholder="ABCD" style="text-transform:uppercase"><button id="join" style="flex:0">Join</button></div></div>`);
  document.getElementById("new").onclick = async () => location.hash = "#/room/" + (await api("/api/rooms", { method: "POST" })).code;
  document.getElementById("join").onclick = () => location.hash = "#/room/" + document.getElementById("code").value.trim().toUpperCase();
}

async function room(code) {
  const mine = me(code);
  const d = await api(`/api/rooms/${code}?me=${encodeURIComponent(mine || "")}`);
  const sup = d.superlatives;
  html(`<p class="sub">Room code</p><div class="code">${esc(d.code)}</div>
  <p class="sub">Share the code or this page's link. <button class="ghost" id="refresh">Refresh</button></p>
  <h2>In the room (${d.members.length})</h2>
  <div class="card" id="members">${membersHtml(d.members, mine)}</div>
  ${mine ? "" : `<h2>Add yourself</h2>${inputForm(code)}`}
  <h2>Party mode</h2>
  <div class="card row">
    <button id="sup" ${d.members.length < 2 ? "disabled" : ""}>${sup ? "Re-roll" : "Hand out"} superlatives</button>
    <a class="btn ${d.members.length < 3 || !mine ? "ghost" : ""}" href="${d.members.length >= 3 && mine ? `#/game/${code}` : "javascript:void 0"}">Whose reading is this?${d.members.length < 3 ? " (3+ people)" : !mine ? " (join first)" : ""}</a>
  </div>
  <div id="supout">${sup ? supHtml(sup) : ""}</div>
  <div id="lb"></div>
  ${d.members.length >= 2 ? `<h2>Duo chemistry</h2><div class="card"><div class="row">
    <select id="ca">${d.members.map((m) => `<option value="${m.id}">${esc(m.name)}</option>`).join("")}</select>
    <select id="cb">${d.members.map((m, i) => `<option value="${m.id}" ${i === 1 ? "selected" : ""}>${esc(m.name)}</option>`).join("")}</select>
    <button id="cgo" style="flex:0">Test</button></div><div id="cout"></div></div>` : ""}`);
  const cgo = document.getElementById("cgo");
  if (cgo) cgo.onclick = async () => {
    const out = document.getElementById("cout");
    cgo.disabled = true; out.innerHTML = "<p class='sub'>Checking the vibes…</p>";
    try {
      const c = await api(`/api/rooms/${code}/compat?a=${document.getElementById("ca").value}&b=${document.getElementById("cb").value}`);
      out.innerHTML = `<p class="big">${c.score}%</p><h3>${esc(c.a)} × ${esc(c.b)}: ${esc(c.title)}</h3>
        <p>🚗 ${esc(c.road_trip)}</p><p>✨ ${esc(c.best_at)}</p><p>⚔️ ${esc(c.clash)}</p><p>🎵 Peace treaty song: ${esc(c.shared_song)}</p>`;
    } catch (e) { out.innerHTML = `<p class="err">${esc(e.message)}</p>`; }
    cgo.disabled = false;
  };
  document.getElementById("refresh").onclick = () => room(code);
  api(`/api/rooms/${code}/leaderboard`).then((lb) => {
    if (!lb.players_who_guessed) return;
    const list = (rows) => rows.map((r) => `<div>${esc(r.name)}: <b>${r.correct}/${r.total}</b></div>`).join("");
    document.getElementById("lb").innerHTML = `<h2>Leaderboard (${lb.players_who_guessed} played)</h2>
      <div class="flags"><div class="card"><b>🕵️ Best guessers</b>${list(lb.best_guessers)}</div>
      <div class="card"><b>🔍 Most recognisable readings</b>${list(lb.most_recognisable)}</div></div>`;
  }).catch(() => {});
  // Live member list while people join; only that card is redrawn, so a half-filled form isn't lost.
  clearInterval(poller);
  let known = d.members.length;
  poller = setInterval(async () => {
    if (!location.hash.toUpperCase().startsWith("#/ROOM/" + code)) return clearInterval(poller);
    const n = await api(`/api/rooms/${code}?me=${encodeURIComponent(me(code) || "")}`).catch(() => null);
    if (!n || n.members.length === known) return;
    known = n.members.length;
    if (me(code)) return room(code); // already joined: no form to lose, redraw everything (game button, counts)
    const el = document.getElementById("members");
    if (el) el.innerHTML = membersHtml(n.members, me(code));
    if (known >= 2 && document.getElementById("sup")) document.getElementById("sup").disabled = false;
  }, 5000);
  if (!mine) wireForm(code, (r) => { localStorage.setItem("devana:me:" + code, r.id); room(code); });
  document.getElementById("sup").onclick = async (e) => {
    e.target.disabled = true; e.target.textContent = "Deliberating…"; revealed = 1;
    try { document.getElementById("supout").innerHTML = supHtml(await api(`/api/rooms/${code}/superlatives`, { method: "POST" })); }
    catch (err) { document.getElementById("supout").innerHTML = `<p class="err">${esc(err.message)}</p>`; }
    e.target.disabled = false; e.target.textContent = "Re-roll superlatives";
  };
}

const membersHtml = (ms, mine) => ms.map((m) => `<div>${m.you ? "⭐ " : ""}<b>${esc(m.name)}</b>${m.you ? ` · <a href="#/r/${mine}" style="color:var(--acc)">${esc(m.headline)}</a>` : ""}</div>`).join("") || "<span class='sub'>Nobody yet.</span>";
let poller = null;
const supHtml = (s) => `<div class="card"><p dir="auto"><i>${esc(s.group_vibe)}</i></p>${(s.awards || []).map((a, i) => `<div class="card award" ${i >= revealed ? "hidden" : ""} dir="auto"><b>${esc(a.name)}</b>: ${esc(a.award)}<br><span class="sub">${esc(a.reason)}</span></div>`).join("")}
  ${(s.awards || []).length > revealed ? `<button class="ghost" onclick="revealNext(this)">🥁 Reveal next award</button>` : ""}</div>`;
// Party pacing: awards appear one at a time.
let revealed = 1; // survives live redraws of the room page
window.revealNext = (btn) => {
  const next = btn.parentElement.querySelector(".award[hidden]");
  if (next) { next.hidden = false; revealed++; }
  if (!btn.parentElement.querySelector(".award[hidden]")) btn.remove();
};

async function gameView(code) {
  const mine = me(code);
  const d = await api(`/api/rooms/${code}/game?me=${encodeURIComponent(mine)}`);
  const cards = d.cards;
  const others = d.players;
  html(`<h1>Whose reading is this?</h1><p class="sub">Match each anonymous reading to a friend. Song names are hidden.</p>
  ${cards.map((c) => `<div class="card"><select data-card="${c.card}"><option value="">Who is this?</option>${others.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select>
     ${readingBody(c.reading, { evidence: false, traits: false })}</div>`).join("")}
  <button id="send">Lock in guesses</button> <span id="msg"></span>`);
  document.getElementById("send").onclick = async () => {
    const guesses = {};
    document.querySelectorAll("select[data-card]").forEach((s) => { if (s.value) guesses[s.dataset.card] = s.value; });
    try {
      const r = await api(`/api/rooms/${code}/guesses`, { method: "POST", json: { guesser_id: mine, guesses } });
      html(`<h1>${r.correct}/${r.total} correct</h1><p class="sub">A random guess gets each one right ${Math.round(r.chance_per_guess * 100)}% of the time.</p>
        <div class="card">${cards.map((c) => `<div>${r.results[c.card] ? "✓" : "✗"} <b>${esc(c.reading.headline)}</b> was ${esc(r.answers[c.card] ?? "?")}</div>`).join("")}</div>
        <a class="btn" href="#/room/${code}">Back to the room</a>`);
    } catch (e) { const m = document.getElementById("msg"); m.className = "err"; m.textContent = e.message; }
  };
}

async function statsView() {
  const v = await api("/api/validation");
  const pct = (x) => x == null ? "–" : Math.round(x * 100) + "%";
  const verdict = (b) => b.p_value == null ? "No data yet." : b.p_value < 0.05 ? `<span class="ok">Better than chance (p = ${b.p_value}).</span>` : `<span class="sub">Not distinguishable from chance yet (p = ${b.p_value}).</span>`;
  html(`<h1>Does it actually work?</h1>
  <p class="sub">Horoscopes feel accurate to everyone (the Barnum effect), so star ratings prove nothing. These tests check whether readings carry real information about the specific person.</p>
  <div class="card"><h2>Blind self-identification</h2><div class="big">${pct(v.blind_test.accuracy)}</div>
    <p>${v.blind_test.chose_own}/${v.blind_test.trials} people picked their own reading over a stranger's. Chance: 50%. ${verdict(v.blind_test)}</p></div>
  <div class="card"><h2>Friends guessing game</h2><div class="big">${pct(v.guess_game.accuracy)}</div>
    <p>${v.guess_game.correct}/${v.guess_game.guesses} guesses correct. Chance: ${pct(v.guess_game.chance)}. ${verdict(v.guess_game)}</p></div>
  <div class="card"><h2>Big Five vs. self-report (TIPI)</h2><p>${v.tipi.participants} participants. Pearson r per trait (needs 3+):</p>
    <table>${Object.entries(v.tipi.pearson_r).map(([k, r]) => `<tr><td style="text-transform:capitalize">${k}</td><td>${r ?? "–"}</td></tr>`).join("")}</table>
    <p class="sub">Published research finds music–personality correlations of roughly 0.1–0.3, so small values are normal.</p></div>
  <div class="card"><h2>Hallucination guard</h2><p>${v.grounding.citations_dropped} of ${v.grounding.citations_kept + v.grounding.citations_dropped} song citations were invented by the model and removed (${pct(v.grounding.hallucination_rate)}).</p></div>
  <p><a class="btn ghost" href="/api/validation/export.csv">Download anonymous data (CSV)</a></p>
  <div class="card"><h2>Star ratings (the Barnum trap)</h2><p>${v.ratings.count} ratings, average ${v.ratings.average_stars ?? "–"} ★. Compare with the blind test above.</p></div>`);
}

async function spotifyView(query) {
  if (query.includes("error")) { html(`<h1>Spotify login didn't work</h1><p class="sub">In Development Mode only up to 5 Spotify accounts that the app owner added can log in. Paste or screenshot instead.</p><a class="btn" href="#/">Back</a>`); return; }
  const d = await api("/api/spotify/playlists");
  const back = sessionStorage.getItem("devana:back") || "#/";
  html(`<h1>Pick a playlist</h1><div id="msg"></div>${d.playlists.map((p) => `<div class="card pick" data-id="${esc(p.id)}">${esc(p.name)}</div>`).join("")}`);
  document.querySelectorAll(".pick").forEach((el) => el.onclick = async () => {
    try {
      const t = await api("/api/spotify/playlists/" + el.dataset.id);
      sessionStorage.setItem("devana:prefill", t.text);
      location.hash = back;
    } catch (e) { document.getElementById("msg").innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  });
}

// ---------- router ----------
async function route() {
  const [path, query = ""] = location.hash.split("?");
  const [, view, arg] = path.split("/");
  try {
    if (view === "r") await reading(arg);
    else if (view === "blind") await blind(arg);
    else if (view === "tipi") await tipiView(arg);
    else if (view === "room" && arg) await room(arg.toUpperCase());
    else if (view === "room") roomStart();
    else if (view === "game") await gameView(arg.toUpperCase());
    else if (view === "stats") await statsView();
    else if (view === "spotify") await spotifyView(query);
    else home();
  } catch (e) { html(`<h1>Hmm.</h1><p class="err">${esc(e.message)}</p><a class="btn" href="#/">Home</a>`); }
  window.scrollTo(0, 0);
}

(async () => {
  INFO = await api("/api/info").catch(() => ({}));
  document.getElementById("mode").textContent = INFO.mock ? "Mock mode: no AI calls, readings are fake." : `Powered by ${INFO.model} · for fun, not psychology`;
  window.addEventListener("hashchange", route);
  route();
})();
