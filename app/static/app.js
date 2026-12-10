"use strict";

const view = document.getElementById("view");
const state = { status: null };

// ---------- Helpers ----------
const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const pct = (p, digits = 1) => `${(p * 100).toFixed(digits)}%`;
const fmt = (n) => Number(n).toLocaleString("en-US");
const initials = (name) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "?";

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let body = null;
  try { body = await response.json(); } catch { /* empty body */ }
  if (!response.ok) {
    const detail = body && body.detail;
    const message = Array.isArray(detail) ? detail.map((d) => d.msg).join(", ") : detail;
    throw new Error(message || `Request failed (${response.status})`);
  }
  return body;
}

function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 3200);
}

// Segmented signal meter: 20 segments, coloured by the risk band each segment falls in.
function meter(probability, big = false) {
  const segments = 20;
  const lit = Math.round(probability * segments);
  let cells = "";
  for (let i = 0; i < segments; i += 1) {
    const band = i < 8 ? "l" : i < 14 ? "m" : "h";
    cells += `<i class="${i < lit ? band : ""}"></i>`;
  }
  return `<span class="meter${big ? " big" : ""}" role="meter" aria-valuemin="0" aria-valuemax="100"
    aria-valuenow="${Math.round(probability * 100)}" aria-label="Churn probability ${pct(probability)}">${cells}</span>`;
}

const actionChip = (label, tone) => `<span class="chip ${esc(tone)}">${esc(label)}</span>`;
const loading = (text = "Loading") => { view.innerHTML = `<p class="loading">${esc(text)}…</p>`; };

function errorState(error, hint = "") {
  view.innerHTML = `<div class="empty-state"><h2>Something went wrong</h2><p>${esc(error.message)}</p>${hint}</div>`;
}

function dataMissingState() {
  return `<div class="empty-state"><h2>No subscriber data yet</h2>
    <p>Run <code>dvc pull</code> and <code>dvc repro</code> so that <code>data/raw</code> and <code>data/processed</code> exist, then reload this page.</p></div>`;
}

// ---------- Status ----------
async function loadStatus() {
  const el = document.getElementById("status");
  try {
    state.status = await api("/api/status");
    const s = state.status;
    el.innerHTML = `
      <div><span class="dot ${s.model_loaded ? "on" : "off"}"></span>${s.model_loaded ? "Model loaded" : "Model missing"}</div>
      <div><span class="dot ${s.notifications_enabled ? "on" : "warn"}"></span>Phone notifications ${s.notifications_enabled ? "on" : "off"}</div>
      <div><span class="dot ${s.data_available ? "on" : "warn"}"></span>${fmt(s.subscribers)} subscribers</div>`;
  } catch {
    state.status = null;
    el.innerHTML = `<div><span class="dot off"></span>API offline</div>`;
  }
  return state.status;
}

// ---------- Search ----------
function setupSearch() {
  const input = document.getElementById("search");
  const list = document.getElementById("search-results");
  const box = input.closest(".search");
  let items = [];
  let active = -1;
  let timer;

  const close = () => { list.hidden = true; box.setAttribute("aria-expanded", "false"); active = -1; };
  const open = (id) => { close(); input.value = ""; location.hash = `#/subscriber/${id}`; };

  function render() {
    if (!items.length) {
      list.innerHTML = `<li class="empty">No subscribers match “${esc(input.value)}”</li>`;
    } else {
      list.innerHTML = items.map((u, i) => `
        <li role="option" id="opt-${u.user_id}" data-id="${u.user_id}" aria-selected="${i === active}">
          <span class="who"><span>${esc(u.name)}</span><span class="sub">#${u.user_id}${u.country ? `, ${esc(u.country)}` : ""}</span></span>
          ${u.is_new ? '<span class="tag">New</span>' : `<span class="sub">${esc(u.plan)}</span>`}
        </li>`).join("");
    }
    list.hidden = false;
    box.setAttribute("aria-expanded", "true");
  }

  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (!q) { close(); return; }
    timer = setTimeout(async () => {
      try { items = await api(`/api/subscribers?q=${encodeURIComponent(q)}&limit=8`); active = items.length ? 0 : -1; render(); }
      catch { close(); }
    }, 120);
  });
  input.addEventListener("keydown", (e) => {
    if (list.hidden) return;
    if (e.key === "ArrowDown") { active = Math.min(active + 1, items.length - 1); render(); e.preventDefault(); }
    if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); render(); e.preventDefault(); }
    if (e.key === "Enter" && items[active]) open(items[active].user_id);
    if (e.key === "Escape") close();
  });
  list.addEventListener("mousedown", (e) => {
    const li = e.target.closest("li[data-id]");
    if (li) open(li.dataset.id);
  });
  input.addEventListener("blur", () => setTimeout(close, 120));
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && document.activeElement.tagName !== "INPUT") { e.preventDefault(); input.focus(); }
  });
}

// ---------- Overview ----------
async function renderOverview() {
  loading("Scoring subscribers");
  const status = state.status || (await loadStatus());
  if (status && !status.data_available) { view.innerHTML = dataMissingState(); return; }
  let o;
  try { o = await api("/api/overview"); } catch (e) { errorState(e); return; }

  const total = o.total_subscribers || 1;
  const high = o.risk_counts.High;
  const maxBin = Math.max(...o.probability_histogram, 1);
  const histo = o.probability_histogram.map((count, i) => {
    const color = i < 4 ? "var(--low)" : i < 7 ? "var(--medium)" : "var(--high)";
    return `<div class="bar" style="height:${(count / maxBin) * 100}%;background:${color}" title="${i * 10}–${i * 10 + 10}%: ${fmt(count)} subscribers"><span>${fmt(count)}</span></div>`;
  }).join("");
  const maxAction = Math.max(...o.action_counts.map((a) => a.count), 1);
  const actions = o.action_counts.map((a) => `
    <div class="row"><span>${esc(a.label)}</span><span class="num">${fmt(a.count)}</span>
      <div class="track"><div class="fill ${esc(a.tone)}" style="width:${(a.count / maxAction) * 100}%"></div></div></div>`).join("");
  const rows = o.top_at_risk.map((u) => `
    <tr data-id="${u.user_id}">
      <td><span class="person"><span>${esc(u.name)} ${u.is_new ? '<span class="tag">New</span>' : ""}</span><small>#${u.user_id}${u.country ? `, ${esc(u.country)}` : ""}</small></span></td>
      <td>${esc(u.plan)}</td>
      <td class="num">${u.days_since_last_login} days ago</td>
      <td>${meter(u.probability)} <span class="num risk ${u.risk}">${pct(u.probability)}</span></td>
      <td>${actionChip(u.action_label, u.tone)}</td>
      <td class="right">${u.sends ? `<button class="btn small ghost" data-send="${u.user_id}">Send</button>` : ""}</td>
    </tr>`).join("");

  view.innerHTML = `
    <div class="page-head"><div><h1>Retention overview</h1>
      <p class="lede">Churn risk for the ${fmt(o.total_subscribers)} subscribers the model has not seen during training${o.new_users ? `, plus ${o.new_users} added here` : ""}.</p></div></div>
    <section class="strip" aria-label="Key figures">
      <div><div class="label">Subscribers</div><div class="value">${fmt(o.total_subscribers)}</div><div class="hint">${o.new_users ? `${o.new_users} added manually` : "Held-out test users"}</div></div>
      <div><div class="label">High risk</div><div class="value" style="color:var(--high)">${fmt(high)}</div><div class="hint">${pct(high / total)} of subscribers, 70% or more</div></div>
      <div><div class="label">Average churn probability</div><div class="value">${pct(o.average_probability)}</div><div class="hint">Model output across all subscribers</div></div>
      <div><div class="label">Notifications sent today</div><div class="value">${fmt(o.notifications.today)}</div><div class="hint">${fmt(o.notifications.total)} in total</div></div>
    </section>
    <div class="grid cols-2">
      <section class="panel"><div class="panel-head"><h2>Churn probability distribution</h2><span class="panel-note">Subscribers per 10% band</span></div>
        <div class="histo" role="img" aria-label="Histogram of churn probabilities">${histo}</div>
        <div class="histo-axis"><span>0%</span><span></span><span></span><span></span><span>40%</span><span></span><span></span><span>70%</span><span></span><span>100%</span></div>
        <div class="legend"><span>Low <b>${fmt(o.risk_counts.Low)}</b></span><span>Medium <b>${fmt(o.risk_counts.Medium)}</b></span><span>High <b>${fmt(high)}</b></span></div>
      </section>
      <section class="panel"><div class="panel-head"><h2>Planned notifications</h2><span class="panel-note">From the 10–20–30 day rules</span></div>
        <div class="bars">${actions}</div>
      </section>
    </div>
    <section class="panel" style="margin-top:var(--s4)">
      <div class="panel-head"><h2>Needs attention</h2><span class="panel-note">Highest churn probability first</span></div>
      <div class="scroll"><table class="table">
        <thead><tr><th>Subscriber</th><th>Plan</th><th>Last login</th><th>Churn probability</th><th>Planned notification</th><th></th></tr></thead>
        <tbody>${rows}</tbody></table></div>
    </section>`;

  view.querySelectorAll("tbody tr").forEach((tr) => tr.addEventListener("click", (e) => {
    if (!e.target.closest("button")) location.hash = `#/subscriber/${tr.dataset.id}`;
  }));
  view.querySelectorAll("[data-send]").forEach((btn) => btn.addEventListener("click", () => sendNotification(btn.dataset.send, btn)));
}

// ---------- Subscribers list ----------
async function renderSubscribers() {
  const status = state.status || (await loadStatus());
  if (status && !status.data_available) { view.innerHTML = dataMissingState(); return; }
  view.innerHTML = `
    <div class="page-head"><div><h1>Subscribers</h1>
      <p class="lede">The model's held-out test users and the users you added. Select one to see their churn risk and planned notification.</p></div>
      <a class="btn" href="#/new">Add user</a></div>
    <section class="panel">
      <div class="search" style="max-width:none;margin-bottom:var(--s4)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15.5 14h-.8l-.3-.3A6.5 6.5 0 1 0 14 15.5l.3.3v.8l5 5 1.5-1.5zm-6 0a4.5 4.5 0 1 1 0-9 4.5 4.5 0 0 1 0 9"/></svg>
        <input id="list-filter" type="search" placeholder="Filter by name, ID or country" aria-label="Filter subscribers">
      </div>
      <div class="scroll"><table class="table"><thead><tr><th>Subscriber</th><th>Country</th><th>Plan</th><th></th></tr></thead><tbody id="list-body"></tbody></table></div>
      <p class="panel-note" id="list-note"></p>
    </section>`;
  const body = document.getElementById("list-body");
  const note = document.getElementById("list-note");
  const filter = document.getElementById("list-filter");
  let timer;
  async function load() {
    try {
      const users = await api(`/api/subscribers?q=${encodeURIComponent(filter.value.trim())}&limit=50`);
      body.innerHTML = users.map((u) => `<tr data-id="${u.user_id}">
          <td><span class="person"><span>${esc(u.name)}</span><small>#${u.user_id}</small></span></td>
          <td>${esc(u.country || "—")}</td><td>${esc(u.plan)}</td>
          <td class="right">${u.is_new ? '<span class="tag">New</span>' : ""}</td></tr>`).join("")
        || `<tr><td colspan="4" class="panel-note">No subscribers match this filter.</td></tr>`;
      note.textContent = users.length === 50 ? "Showing the first 50 matches. Type to narrow the list." : "";
      body.querySelectorAll("tr[data-id]").forEach((tr) => tr.addEventListener("click", () => { location.hash = `#/subscriber/${tr.dataset.id}`; }));
    } catch (e) { body.innerHTML = `<tr><td colspan="4">${esc(e.message)}</td></tr>`; }
  }
  filter.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 150); });
  load();
}

// ---------- Subscriber detail ----------
function phone(decision) {
  const now = new Date();
  const time = now.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  const date = now.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
  const body = decision.sends
    ? `<div class="notif"><div class="notif-head"><span class="notif-app"><svg viewBox="0 0 32 32"><rect x="5" y="17" width="5" height="10" rx="1.5"/><rect x="13.5" y="10" width="5" height="17" rx="1.5"/><rect x="22" y="4" width="5" height="23" rx="1.5"/></svg>SUBFLIX</span><span>now</span></div>${esc(decision.message)}</div>`
    : `<div class="notif-none">No notification is planned for this subscriber.</div>`;
  return `<div class="phone" aria-label="Lock screen preview"><div class="phone-time">${time}</div><div class="phone-date">${date}</div>${body}</div>`;
}

function factorsPanel(factors) {
  if (!factors.length) return `<p class="panel-note">Explanations are available for XGBoost models.</p>`;
  const maxImpact = Math.max(...factors.map((f) => Math.abs(f.impact)), 0.0001);
  return factors.map((f) => {
    const width = (Math.abs(f.impact) / maxImpact) * 50;
    const typical = f.average ? `<div class="typical">Typical subscriber: ${esc(f.average)}</div>` : "";
    return `<div class="factor"><div><div>${esc(f.feature)}</div><div class="val">${esc(f.value)}</div>${typical}</div>
      <span class="effect ${f.effect}">${f.effect === "raises" ? "Raises risk" : "Lowers risk"}</span>
      <div class="diverge"><span class="${f.effect}" style="width:${width}%"></span></div></div>`;
  }).join("") + `<p class="panel-note" style="margin:var(--s3) 0 0">Each bar shows how much this subscriber's value moves the prediction up or down compared with a typical subscriber (the model's SHAP values). A value can raise the risk and still meet a notification rule; the rules use fixed limits.</p>`;
}

function historyPanel(history) {
  if (!history.length) return `<p class="panel-note">No notifications sent to this subscriber yet.</p>`;
  return `<table class="table"><thead><tr><th>Sent</th><th>Notification</th><th>Message</th></tr></thead><tbody>${
    history.map((h) => `<tr style="cursor:default"><td class="num">${esc(h.time.replace("T", " "))}</td><td>${esc(actionLabel(h.action))}</td><td>${esc(h.message)}</td></tr>`).join("")
  }</tbody></table>`;
}

const ACTION_LABELS = {
  CANCEL_OR_PAUSE_REMINDER: "Pause or cancel reminder",
  DOWNGRADE_PLAN_SUGGESTION: "Downgrade suggestion",
  CONTENT_RECOMMENDATION: "Content recommendation",
  UPGRADE_PLAN_SUGGESTION: "Upgrade suggestion",
  NO_NOTIFICATION: "No notification",
};
const actionLabel = (action) => ACTION_LABELS[action] || action;

async function renderSubscriber(id) {
  loading("Loading subscriber");
  let d;
  try { d = await api(`/api/subscribers/${encodeURIComponent(id)}`); }
  catch (e) { errorState(e, `<p><a href="#/subscribers">Back to subscribers</a></p>`); return; }
  const p = d.profile;
  const pred = d.prediction;
  const dec = d.decision;
  const notificationsOn = state.status ? state.status.notifications_enabled : true;

  const riskText = {
    High: "The model expects this subscriber to leave unless something changes.",
    Medium: "This subscriber shows some signs of leaving.",
    Low: "This subscriber is likely to stay.",
  }[pred.risk];

  let sendArea;
  if (!dec.sends) sendArea = `<button class="btn" disabled>Send to phone</button><p class="send-note">The rules do not plan a notification for this subscriber.</p>`;
  else if (!notificationsOn) sendArea = `<button class="btn" disabled>Send to phone</button><p class="send-note">Phone notifications are off. Start the API with <code>NTFY_TOPIC</code> set to turn them on.</p>`;
  else sendArea = `<button class="btn" id="send-btn"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 21l21-9L2 3v7l15 2-15 2z"/></svg>Send to phone</button><div id="send-msg"></div>`;

  view.innerHTML = `
    <a class="back" href="#/subscribers">‹ Subscribers</a>
    <div class="page-head">
      <div class="who-head"><div class="avatar" aria-hidden="true">${esc(initials(p.name))}</div>
        <div><h1>${esc(p.name)} ${p.is_new ? '<span class="tag">New</span>' : ""}</h1>
          <div class="who-meta"><span class="num">#${p.user_id}</span>${p.country ? `<span>${esc(p.country)}</span>` : ""}<span>${esc(p.plan)} plan</span></div></div></div>
      ${p.is_new ? `<div class="remove-area" id="remove-area"><button class="btn ghost danger" id="remove-btn">Remove user</button></div>` : ""}
    </div>
    <section class="panel signal">
      <div class="signal-top"><span class="signal-value risk ${pred.risk}">${pct(pred.probability)}</span>
        <div><div class="risk ${pred.risk}">${pred.risk} churn risk</div><div class="signal-text">${riskText}</div></div></div>
      ${meter(pred.probability, true)}
      <div class="meter-scale"><span>0%</span><span class="t40" style="left:40%">40%</span><span class="t70" style="left:70%">70%</span><span class="t100">100%</span></div>
    </section>
    <div class="grid cols-3">
      <section class="panel"><h2>Profile</h2><dl class="facts">
        <dt>Age</dt><dd>${p.age}</dd>
        <dt>Plan</dt><dd>${esc(p.plan)}</dd>
        <dt>Watch time</dt><dd>${p.monthly_watch_time_hours} h / month</dd>
        <dt>Last login</dt><dd>${p.days_since_last_login} days ago</dd>
        ${p.last_login ? `<dt>Last login date</dt><dd>${esc(p.last_login)}</dd>` : ""}
        ${p.favorite_genre ? `<dt>Favorite genre</dt><dd>${esc(p.favorite_genre)}</dd>` : ""}
        ${p.country ? `<dt>Country</dt><dd>${esc(p.country)}</dd>` : ""}
      </dl></section>
      <section class="panel"><h2>Why this score</h2>${factorsPanel(d.factors)}</section>
      <section class="panel decision"><h2>Planned notification</h2>
        ${actionChip(dec.label, dec.tone)}
        <p class="rule" style="margin-top:var(--s3)">${esc(dec.rule)}</p>
        ${phone(dec)}${sendArea}</section>
    </div>
    <section class="panel" style="margin-top:var(--s4)"><h2>Notification history</h2><div class="scroll" id="history">${historyPanel(d.history)}</div></section>`;

  const removeArea = document.getElementById("remove-area");
  if (removeArea) setupRemove(removeArea, p);

  const btn = document.getElementById("send-btn");
  if (btn) btn.addEventListener("click", async () => {
    const entry = await sendNotification(p.user_id, btn, document.getElementById("send-msg"));
    if (entry) {
      d.history.unshift(entry);
      document.getElementById("history").innerHTML = historyPanel(d.history);
    }
  });
}

function setupRemove(area, profile) {
  const ask = () => {
    area.innerHTML = `<div class="confirm" role="alertdialog" aria-label="Confirm removal">
      <span>Remove ${esc(profile.name)} (#${profile.user_id})? This cannot be undone.</span>
      <button class="btn small danger-solid" id="remove-yes">Remove</button>
      <button class="btn small ghost" id="remove-no">Cancel</button></div>`;
    document.getElementById("remove-no").addEventListener("click", reset);
    document.getElementById("remove-yes").addEventListener("click", remove);
    document.getElementById("remove-no").focus();
  };
  const reset = () => {
    area.innerHTML = `<button class="btn ghost danger" id="remove-btn">Remove user</button>`;
    document.getElementById("remove-btn").addEventListener("click", ask);
  };
  const remove = async () => {
    const yes = document.getElementById("remove-yes");
    yes.disabled = true;
    yes.textContent = "Removing…";
    try {
      await api(`/api/subscribers/${profile.user_id}`, { method: "DELETE" });
      await loadStatus();
      toast(`${profile.name} (#${profile.user_id}) removed`);
      location.hash = "#/subscribers";
    } catch (e) {
      area.innerHTML = `<p class="send-error">${esc(e.message)}</p>`;
    }
  };
  document.getElementById("remove-btn").addEventListener("click", ask);
}

async function sendNotification(userId, button, messageEl) {
  const original = button.innerHTML;
  button.disabled = true;
  button.textContent = "Sending…";
  if (messageEl) messageEl.innerHTML = "";
  try {
    const result = await api(`/api/subscribers/${userId}/notify`, { method: "POST" });
    button.classList.add("sent");
    button.textContent = "Sent";
    toast(`Notification sent to ${result.entry.name}`);
    if (messageEl) messageEl.innerHTML = `<p class="send-note">Sent at ${esc(result.entry.time.slice(11, 16))}. Check the phone subscribed to your ntfy topic.</p>`;
    setTimeout(() => { button.classList.remove("sent"); button.innerHTML = original; button.disabled = false; }, 4000);
    return result.entry;
  } catch (e) {
    button.innerHTML = original;
    button.disabled = false;
    if (messageEl) messageEl.innerHTML = `<p class="send-error">${esc(e.message)}</p>`;
    else toast(e.message);
    return null;
  }
}

// ---------- Add user ----------
const FIELDS = {
  age: { min: 13, max: 120, integer: true, message: "Enter a whole number between 13 and 120." },
  monthly_watch_time_hours: { min: 0, max: 744, integer: false, message: "Enter hours between 0 and 744 (a month has at most 744 hours)." },
  days_since_last_login: { min: 0, max: 3650, integer: true, message: "Enter a whole number of days, 0 or more." },
};

async function renderNewUser() {
  const status = await loadStatus();
  const nextId = status ? status.next_user_id : "—";
  const tip = (text) => `<span class="tip" tabindex="0" role="img" aria-label="${esc(text)}" data-tip="${esc(text)}">i</span>`;
  view.innerHTML = `
    <div class="page-head"><div><h1>Add user</h1>
      <p class="lede">Enter a subscriber who is not in the dataset to see their churn risk and the notification the rules would send.</p></div></div>
    <form class="panel form" id="new-user" novalidate>
      <div class="form-grid">
        <div class="field"><label for="f-id">User ID ${tip("Assigned automatically. New users continue the dataset numbering.")}</label>
          <input id="f-id" value="${esc(nextId)}" readonly></div>
        <div class="field"><label for="f-name">Name <span class="optional">(optional)</span> ${tip("Used in the notification greeting, for example Ayşe Yılmaz becomes “Hi Ayşe, …”.")}</label>
          <input id="f-name" name="name" maxlength="100" autocomplete="off"></div>
        <div class="field" data-field="age"><label for="f-age">Age ${tip("Whole number between 13 and 120, for example 28.")}</label>
          <input id="f-age" name="age" inputmode="numeric"><span class="error" id="e-age"></span></div>
        <div class="field" data-field="subscription_tier"><label for="f-plan">Plan ${tip("Basic, Standard or Premium.")}</label>
          <select id="f-plan" name="subscription_tier"><option value="" selected disabled>Choose a plan</option>
            <option value="1">Basic</option><option value="2">Standard</option><option value="3">Premium</option></select>
          <span class="error" id="e-subscription_tier"></span></div>
        <div class="field" data-field="monthly_watch_time_hours"><label for="f-watch">Watch time per month (hours) ${tip("Hours watched in the last month, 0 or more, for example 12.5.")}</label>
          <input id="f-watch" name="monthly_watch_time_hours" inputmode="decimal"><span class="error" id="e-monthly_watch_time_hours"></span></div>
        <div class="field" data-field="days_since_last_login"><label for="f-days">Days since last login ${tip("Whole days since the subscriber last logged in, for example 35.")}</label>
          <input id="f-days" name="days_since_last_login" inputmode="numeric"><span class="error" id="e-days_since_last_login"></span></div>
      </div>
      <div class="form-actions"><button class="btn" type="submit">Add user and predict</button><span class="send-error" id="form-error"></span></div>
    </form>`;

  const form = document.getElementById("new-user");
  const setError = (name, message) => {
    form.querySelector(`[data-field="${name}"]`).classList.toggle("invalid", Boolean(message));
    document.getElementById(`e-${name}`).textContent = message || "";
  };
  const check = (name) => {
    const raw = form.elements[name].value.trim().replace(",", ".");
    if (name === "subscription_tier") { setError(name, raw ? "" : "Choose a plan."); return raw ? Number(raw) : null; }
    const rule = FIELDS[name];
    const value = Number(raw);
    const ok = raw !== "" && Number.isFinite(value) && value >= rule.min && value <= rule.max && (!rule.integer || Number.isInteger(value));
    setError(name, ok ? "" : rule.message);
    return ok ? value : null;
  };
  ["age", "monthly_watch_time_hours", "days_since_last_login", "subscription_tier"].forEach((name) => {
    const el = form.elements[name];
    // Errors appear on submit; after that they update live while the user corrects the value.
    const recheck = () => { if (el.closest(".field").classList.contains("invalid")) check(name); };
    el.addEventListener("input", recheck);
    el.addEventListener("change", recheck);
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = { name: form.elements.name.value.trim() || null };
    let valid = true;
    for (const name of ["age", "subscription_tier", "monthly_watch_time_hours", "days_since_last_login"]) {
      const value = check(name);
      if (value === null) valid = false;
      payload[name] = value;
    }
    if (!valid) return;
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    button.textContent = "Adding…";
    try {
      const created = await api("/api/subscribers", { method: "POST", body: JSON.stringify(payload) });
      await loadStatus();
      toast(`User #${created.profile.user_id} added`);
      location.hash = `#/subscriber/${created.profile.user_id}`;
    } catch (err) {
      document.getElementById("form-error").textContent = err.message;
      button.disabled = false;
      button.textContent = "Add user and predict";
    }
  });
}

// ---------- Notifications ----------
async function renderNotifications() {
  loading("Loading notifications");
  let entries;
  try { entries = await api("/api/notifications"); } catch (e) { errorState(e); return; }
  const body = entries.length
    ? `<div class="scroll"><table class="table"><thead><tr><th>Sent</th><th>Subscriber</th><th>Notification</th><th>Message</th></tr></thead><tbody>${
      entries.map((n) => `<tr ${n.removed ? 'class="removed"' : `data-id="${n.user_id}"`}><td class="num">${esc(n.time.replace("T", " "))}</td>
        <td><span class="person"><span>${esc(n.name)} ${n.removed ? '<span class="tag muted">Removed</span>' : ""}</span><small>#${n.user_id}</small></span></td>
        <td>${esc(actionLabel(n.action))}</td><td>${esc(n.message)}</td></tr>`).join("")}</tbody></table></div>`
    : `<div class="empty-state"><h2>No notifications sent yet</h2><p>Open a subscriber and use Send to phone. Sent notifications appear here.</p>
       <p><a class="btn" href="#/overview">Go to overview</a></p></div>`;
  view.innerHTML = `<div class="page-head"><div><h1>Notifications</h1>
    <p class="lede">Every notification sent from this console, newest first.</p></div></div><section class="panel">${body}</section>`;
  view.querySelectorAll("tbody tr[data-id]").forEach((tr) => tr.addEventListener("click", () => { location.hash = `#/subscriber/${tr.dataset.id}`; }));
}

// ---------- Model ----------
async function renderModel() {
  loading("Loading model report");
  let m;
  try { m = await api("/api/model"); } catch (e) { errorState(e); return; }
  const t = m.test || {};
  const metricNames = [["accuracy", "Accuracy"], ["precision", "Precision"], ["recall", "Recall"], ["f1", "F1 score"], ["roc_auc", "ROC-AUC"]];
  const strip = metricNames.slice(0, 4).map(([k, label]) =>
    `<div><div class="label">${label}</div><div class="value">${t[k] != null ? pct(t[k]) : "—"}</div><div class="hint">Test set</div></div>`).join("");
  const table = `<table class="table"><thead><tr><th>Split</th>${metricNames.map(([, l]) => `<th class="right">${l}</th>`).join("")}</tr></thead><tbody>${
    ["validation", "test"].map((split) => `<tr style="cursor:default"><td>${split === "test" ? "Test" : "Validation"}</td>${
      metricNames.map(([k]) => `<td class="right num">${m[split] && m[split][k] != null ? pct(m[split][k], 2) : "—"}</td>`).join("")}</tr>`).join("")
  }</tbody></table>`;
  const maxImp = Math.max(...m.feature_importance.map((f) => f.importance), 0.0001);
  const importance = m.feature_importance.map((f) => `
    <div class="row"><span>${esc(f.feature)}</span><span class="num">${pct(f.importance)}</span>
    <div class="track"><div class="fill" style="width:${(f.importance / maxImp) * 100}%"></div></div></div>`).join("")
    || `<p class="panel-note">Not available for this model.</p>`;
  const cm = m.confusion_matrix;
  const confusion = cm ? `
    <div class="confusion">
      <span></span><span class="ax top">Predicted: stays</span><span class="ax top">Predicted: leaves</span>
      <span class="ax">Actually stays</span><div class="cell ok"><b>${fmt(cm.true_negative)}</b><small>Correctly kept</small></div><div class="cell bad"><b>${fmt(cm.false_positive)}</b><small>False alarm</small></div>
      <span class="ax">Actually leaves</span><div class="cell bad"><b>${fmt(cm.false_negative)}</b><small>Missed churn</small></div><div class="cell ok"><b>${fmt(cm.true_positive)}</b><small>Caught churn</small></div>
    </div><p class="panel-note" style="margin-bottom:0">On the ${fmt(cm.true_negative + cm.false_positive + cm.false_negative + cm.true_positive)} held-out test subscribers.</p>`
    : `<p class="panel-note">Needs the subscriber data (<code>dvc pull</code>).</p>`;
  const rules = [
    ["30 days or more without login", "Pause or cancel reminder", "high"],
    ["20 to 29 days without login", "Downgrade suggestion", "medium"],
    ["10 to 19 days without login", "Content recommendation", "low"],
    ["Active, 4 hours or less this month", "Downgrade suggestion", "medium"],
    ["Active, 20 hours or more this month, not Premium", "Upgrade suggestion", "positive"],
    ["Any other active subscriber", "No notification", "none"],
  ].map(([cond, label, tone]) => `<tr style="cursor:default"><td>${cond}</td><td>${actionChip(label, tone)}</td></tr>`).join("");

  view.innerHTML = `
    <div class="page-head"><div><h1>Model</h1>
      <p class="lede">${esc(m.model)} chosen by validation accuracy over RandomForest${m.trained_at ? `, trained on ${esc(m.trained_at)}` : ""}. The churn probability is shown next to each decision; the notification itself follows the rules below.</p></div></div>
    <section class="strip">${strip}</section>
    <div class="grid cols-2">
      <section class="panel"><h2>Validation and test results</h2><div class="scroll">${table}</div></section>
      <section class="panel"><h2>Test set outcomes</h2>${confusion}</section>
      <section class="panel"><h2>What the model relies on</h2><div class="bars">${importance}</div></section>
      <section class="panel"><h2>Notification rules</h2><table class="table"><thead><tr><th>When</th><th>Notification</th></tr></thead><tbody>${rules}</tbody></table></section>
    </div>`;
}

// ---------- Router ----------
const routes = [
  [/^#\/overview$/, renderOverview, "overview"],
  [/^#\/subscribers$/, renderSubscribers, "subscribers"],
  [/^#\/subscriber\/(\d+)$/, renderSubscriber, "subscribers"],
  [/^#\/new$/, renderNewUser, "new"],
  [/^#\/notifications$/, renderNotifications, "notifications"],
  [/^#\/model$/, renderModel, "model"],
];

async function route() {
  const hash = location.hash || "#/overview";
  for (const [pattern, render, nav] of routes) {
    const match = hash.match(pattern);
    if (match) {
      document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("active", a.dataset.nav === nav));
      if (!state.status) await loadStatus();
      if (!state.status) {
        view.innerHTML = `<div class="empty-state"><h2>The API is not reachable</h2><p>Start it with <code>uvicorn app.main:app</code>, then reload this page.</p></div>`;
        return;
      }
      await render(match[1]);
      view.focus({ preventScroll: true });
      window.scrollTo(0, 0);
      return;
    }
  }
  location.hash = "#/overview";
}

window.addEventListener("hashchange", route);
setupSearch();
route();
