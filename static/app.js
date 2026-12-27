"use strict";
const page = document.getElementById("page");
const S = { who: null, order: null, thread: null, products: [], editing: null, adding: false, box: null, typed: {}, drafts: {} };

const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = p => (p < 0 ? "-" : "") + "₹" + (Math.abs(p) / 100).toLocaleString("en-IN", { minimumFractionDigits: p % 100 ? 2 : 0, maximumFractionDigits: 2 });
const clock = at => { const d = new Date(at.replace(" ", "T")), t = new Date();
  return d.toDateString() === t.toDateString() ? d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" }) : d.toLocaleDateString("en-IN", { day: "numeric", month: "short" }); };
const STATE = { asking: "Waiting for the shop", held: "Needs your decision", ready: "Ready to confirm", confirmed: "Confirmed", dispatched: "Dispatched", cancelled: "Cancelled" };
const UNIT = { case: "peti / bori", piece: "pieces", dozen: "dozen", kg: "kg" };

let toastTimer;
function toast(text) {
  const t = document.getElementById("toast");
  t.textContent = text; t.classList.add("on");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("on"), 4500);
}

async function api(path, method = "GET", body) {
  let r;
  try {
    r = await fetch("/api/" + path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
  } catch { toast("Cannot reach the Parchi server. Is it still running?"); throw new Error("offline"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { const d = data.detail; toast(typeof d === "string" ? d : "Please check what you entered."); throw new Error("refused"); }
  return data;
}

/* ---------------------------------------------------------------- inbox */

const TRIES = [
  "Bhaiya 2 peti maggi, 3 petti parle-g aur 10 pkt sarf excel, kal tak bhej do",
  "same order bhej do, bas maggi 3 peti kar dena",
  "मैगी 70 ग्राम 2 पेटी और लक्स साबुन एक पेटी",
  "maggi 40 peti",
  "2 peti rin horlicks 3 bottle",
];

async function inbox() {
  if (!page.querySelector(".inbox"))
    page.innerHTML = `<div class="inbox"><section class="threads" aria-label="Shops"></section><section class="chat" aria-label="Conversation"></section><section class="desk" aria-label="Order slip"></section></div>`;
  const box = S.box = await api("inbox");
  if (!S.products.length) S.products = await api("products");
  if (!S.who) S.who = (box.threads[0] || {}).id;
  drawThreads();
  if (S.who) { S.thread = await api("threads/" + S.who + (S.order ? "?order=" + S.order : "")); drawChat(); drawDesk(); }
}

function drawThreads() {
  const { threads, today } = S.box;
  page.querySelector(".threads").innerHTML = `<div class="day"><b>${today.auto} of ${today.orders}</b> orders today were confirmed automatically.
    <div class="soft">${money(today.value)} confirmed</div></div>` + threads.map(t => {
    const st = t.order_status || "";
    const state = [STATE[st] && st !== "dispatched" ? STATE[st] : "", t.todo ? "To check" : "", t.drafts ? "Reply not sent" : ""].filter(Boolean).join(" · ");
    return `<button class="thread ${st}" data-who="${t.id}" ${t.id === S.who ? 'aria-current="true"' : ""}>
      <span class="row"><strong>${esc(t.shop)}</strong><span class="soft">${t.at ? clock(t.at) : ""}</span></span>
      <div class="last">${esc(t.text || "No messages yet")}</div><div class="state">${state}</div></button>`; }).join("");
}

/* Underline the words each order line was read from, and dot-underline what was not read. */
function marked(m) {
  const cuts = [];
  for (const s of m.spans) for (const [a, b] of s.at) cuts.push({ a, b, cls: s.state, line: s.line });
  for (const [, a, b] of m.notes.unread || []) cuts.push({ a, b, cls: "missed" });
  cuts.sort((x, y) => x.a - y.a);
  const joined = [];
  for (const c of cuts) {                       // join neighbouring words of the same line
    const last = joined[joined.length - 1];
    if (last && last.line === c.line && last.cls === c.cls && /^[\s\-]*$/.test(m.text.slice(last.b, c.a))) last.b = c.b;
    else if (!last || c.a >= last.b) joined.push({ ...c });
  }
  let out = "", at = 0;
  for (const c of joined) {
    out += esc(m.text.slice(at, c.a));
    const words = esc(m.text.slice(c.a, c.b));
    out += c.cls === "missed" ? `<span class="missed" title="Not read as part of an order">${words}</span>` : `<mark class="${c.cls}" data-line="${c.line}">${words}</mark>`;
    at = c.b;
  }
  return out + esc(m.text.slice(at));
}

function drawChat() {
  const { customer: c, messages } = S.thread, el = page.querySelector(".chat");
  const oldFlow = el.querySelector(".flow"), typed = el.querySelector("#say")?.value;
  if (typed !== undefined && el.dataset.who) S.typed[el.dataset.who] = typed;
  const atEnd = !oldFlow || el.dataset.who != c.id || oldFlow.scrollHeight - oldFlow.scrollTop - oldFlow.clientHeight < 80;
  el.dataset.who = c.id;
  el.innerHTML = `<header><h2>${esc(c.shop)}</h2><div class="soft">${esc(c.person)}, ${esc(c.area)}. Owes ${money(c.outstanding)} of ${money(c.credit_limit)} limit${c.overdue ? `, ${money(c.overdue)} overdue` : ""}</div></header>
  <div class="flow">${messages.map(m => m.status === "draft" ? `<div class="draft"><textarea data-draft="${m.id}" aria-label="Reply, not sent yet">${esc(S.drafts[m.id] ?? m.text)}</textarea>
      <div class="acts"><button class="plain" data-copy="${m.id}">Copy</button><button class="main" data-send="${m.id}">Send reply</button></div></div>`
    : `<div class="msg ${m.direction}"><div class="text">${m.direction === "in" ? marked(m) : esc(m.text)}</div>
      <div class="meta">${m.status === "failed" ? `<span class="failed">Not delivered.</span> <button class="plain" data-retry="${m.id}">Try again</button>` : clock(m.at)}</div></div>`).join("") || `<p class="empty">No messages from this shop yet. Type one below as if you were ${esc(c.person)}.</p>`}</div>
  <div class="compose"><label for="say" class="soft">${S.box.whatsapp ? "Test a message as this shop" : "Demo: write a message as this shop would on WhatsApp"}</label>
    <form id="speak"><textarea id="say" maxlength="2000" placeholder="2 peti maggi aur 1 peti vim bhej do">${esc(S.typed[c.id] || "")}</textarea><button class="main">Receive</button></form>
    <div class="tries">${TRIES.map(t => `<button type="button" data-try="${esc(t)}">${esc(t.length > 34 ? t.slice(0, 33) + "…" : t)}</button>`).join("")}</div></div>`;
  const flow = el.querySelector(".flow"), waiting = el.querySelector(".draft textarea");
  if (waiting) waiting.style.height = waiting.scrollHeight + 4 + "px";
  flow.scrollTop = atEnd ? flow.scrollHeight : oldFlow.scrollTop;
}

/* ---------------------------------------------------------------- the slip */

const nameOf = sku => (S.products.find(p => p.sku === sku) || {}).name || sku;
const productList = chosen => S.products.slice().sort((a, b) => a.name.localeCompare(b.name)).map(p => `<option value="${p.sku}" ${p.sku === chosen ? "selected" : ""}>${esc(p.name)}</option>`).join("");
const unitList = chosen => Object.entries(UNIT).map(([u, n]) => `<option value="${u}" ${u === chosen ? "selected" : ""}>${n}</option>`).join("");

function editor(l) {
  return `<form class="edit" data-save="${l ? l.id : "new"}"><select name="sku" aria-label="Product"><option value="">Choose product</option>${productList(l && l.sku)}</select>
    <input name="qty" type="number" step="any" min="0" required aria-label="Quantity" value="${l && l.said_qty != null ? l.said_qty : ""}"><select name="unit" aria-label="Unit">${unitList((l && l.unit) || "case")}</select>
    <div class="acts"><button class="main">Save</button><button type="button" data-act="stop">Close</button>${l ? `<button type="button" class="plain" data-drop="${l.id}">Remove line</button>` : ""}</div></form>`;
}

function lineRow(l, o) {
  const open = ["asking", "held", "ready"].includes(o.status);
  const flags = o.flags.filter(f => f.line_id === l.id && f.kind !== "question");
  let more = "";
  if (open && l.state !== "ok") {
    if (["which", "size"].includes(l.problem)) more = l.options.map(s => `<button data-pick="${l.id}" data-sku="${s}">${esc(nameOf(s))}</button>`).join("");
    if (l.problem === "unit") more = ["case", "piece"].map(u => `<button data-unit="${l.id}" data-u="${u}">${l.said_qty} ${u === "case" ? "peti" : "pieces"}</button>`).join("");
    if (l.problem === "range") more = l.options.map(n => `<button data-n="${l.id}" data-q="${n}">${n}</button>`).join("");
    if (l.problem === "not_found" && S.box.ai) more = `<button data-ai="${l.id}">Suggest with AI</button>`;
  }
  for (const f of open ? flags : []) if (f.kind === "stock") {
    if (f.free > 0) more += `<button data-part="${l.id}" data-q="${f.free}">Send what is free</button>`;
    more += f.swaps.map(s => `<button data-swap="${l.id}" data-sku="${s}">Swap for ${esc(nameOf(s))}</button>`).join("");
  }
  const said = l.phrase ? `“${esc(l.phrase)}”` : "";
  return `<li class="line" data-line="${l.id}"><div class="row"><span class="name">${esc(l.name || (l.state === "unknown" ? "Not in the catalogue" : "Which item?"))}</span>
      <span class="qty num">${l.words ? esc(l.words) : l.said_qty != null ? `${l.said_qty} ${l.unit ? UNIT[l.unit].split(" ")[0] : "?"}` : "?"}</span><span class="amt num">${l.amount && l.state === "ok" ? money(l.amount) : ""}</span></div>
    <div class="why">${[said, ...l.reasons.map(esc)].filter(Boolean).join(". ")}${open && S.editing !== l.id ? ` <button class="plain small" data-edit="${l.id}">Change</button>` : ""}</div>
    ${more ? `<div class="choices">${more}</div>` : ""}<div class="choices ai" data-aifor="${l.id}"></div>${S.editing === l.id ? editor(l) : ""}</li>`;
}

function drawDesk() {
  const { order: o, claims, issues, customer: c } = S.thread, el = page.querySelector(".desk");
  const todo = claims.map(p => `<div class="todo"><strong>Says they paid ${money(p.amount)}</strong><div class="soft">Their dues change only after you see it in the bank.</div>
      <div class="acts"><button class="main" data-paid="${p.id}">Money received</button><button data-unpaid="${p.id}">Not received</button></div></div>`).join("")
    + issues.map(i => `<div class="todo"><strong>To look into</strong><div>“${esc(i.text)}”</div><div class="acts"><button data-close="${i.id}">Mark as handled</button></div></div>`).join("");
  if (!o) { el.innerHTML = todo + `<p class="empty">No order yet. When ${esc(c.person)} sends one, the slip appears here.</p>`; return; }
  const open = ["asking", "held", "ready"].includes(o.status), b = o.bill;
  const own = o.flags.filter(f => f.needs === "owner"), ask = o.flags.filter(f => f.kind === "unusual");
  const noteNeeded = own.length && own.every(f => !["stock", "empty"].includes(f.kind));
  el.innerHTML = todo + `<article class="slip ${o.status}"><div class="head"><h2>Order ${o.id}</h2><span class="state">${STATE[o.status]}${o.auto && o.status === "confirmed" ? " automatically" : ""}</span></div>
    <div class="soft">${esc(o.shop)}, ${clock(o.created_at)}${o.deliver_on ? `. Deliver on ${new Date(o.deliver_on).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })}` : ""}</div>
    ${own.length + ask.length ? `<ul class="flags">${[...ask, ...own].map(f => `<li>${esc(f.text)}</li>`).join("")}</ul>` : ""}
    <ul class="lines">${o.lines.map(l => lineRow(l, o)).join("")}</ul>
    ${open ? (S.adding ? editor(null) : `<button class="plain small" data-act="add">Add a line</button>`) : ""}
    <table class="sum"><tr><td>Taxable value</td><td class="n">${money(b.taxable)}</td></tr>${b.igst ? `<tr><td>IGST</td><td class="n">${money(b.igst)}</td></tr>` : `<tr><td>CGST + SGST</td><td class="n">${money(b.cgst + b.sgst)}</td></tr>`}
      <tr class="total"><td>Total${o.lines.some(l => l.state !== "ok") ? " so far" : ""}</td><td class="n">${money(b.total)}</td></tr></table>
    <div class="go">${goButtons(o, own, noteNeeded)}</div>
    <details class="trail"><summary>History of this order</summary>${o.events.map(e => `<p>${clock(e.at)} ${esc(e.who)}: ${esc(e.what)}</p>`).join("")}</details></article>`;
}

function goButtons(o, own, noteNeeded) {
  if (o.status === "asking") return `<span class="soft">Send the reply on the left, or settle it here yourself.</span><button class="plain" data-act="cancel">Cancel order</button>`;
  if (o.status === "held") return noteNeeded ? `<input id="note" maxlength="300" placeholder="Why is this fine? Saved with the order." aria-label="Reason"><button class="main" data-act="confirm">Confirm anyway</button><button class="plain" data-act="cancel">Cancel order</button>`
    : `<span class="soft">Change the line above, or add stock.</span><button class="plain" data-act="cancel">Cancel order</button>`;
  if (o.status === "ready") return `<button class="main" data-act="confirm">Confirm order</button><button class="plain" data-act="cancel">Cancel order</button>`;
  if (o.status === "confirmed") return `<button class="main" data-act="dispatch">Dispatch and make invoice</button><button class="plain" data-act="cancel">Cancel order</button>`;
  if (o.status === "dispatched") return `<a href="/invoice/${o.id}" target="_blank">Open invoice ${esc(o.invoice)}</a>`;
  return "";
}

/* ---------------------------------------------------------------- other pages */

async function orders() {
  const rows = await api("orders");
  page.innerHTML = `<div class="sheet"><header><div><h2>Orders</h2><p>The latest 100 orders. Open one to see its slip and conversation.</p></div><a href="/api/invoices.csv">Download invoices (CSV)</a></header>
  <div class="wide"><table class="list"><thead><tr><th>Order<th>Shop<th>Received<th>Status<th class="n">Total<th>Invoice</tr></thead><tbody>${rows.map(o => `<tr class="${o.status}">
    <td class="num"><a href="#inbox" data-open="${o.customer_id}" data-order="${o.id}">${o.id}</a></td><td>${esc(o.shop)}</td><td>${clock(o.created_at)}</td><td><span class="tag ${o.status}">${STATE[o.status]}</span></td>
    <td class="n">${money(o.total)}</td><td>${o.invoice ? `<a href="/invoice/${o.id}" target="_blank">${esc(o.invoice)}</a>${o.paid >= o.total ? " paid" : ""}` : ""}</td></tr>`).join("")}</tbody></table></div></div>`;
}

async function stock() {
  const rows = S.products = await api("products");
  page.innerHTML = `<div class="sheet"><header><div><h2>Stock</h2><p>Soonest to run out first. Days left come from what was dispatched in the last 30 days.</p></div></header>
  <div class="wide"><table class="list"><thead><tr><th>Item<th class="n">Free to sell<th class="n">Promised<th class="n">Days left<th>Buy<th>Stock arrived (peti)</tr></thead><tbody>${rows.map(p => `<tr>
    <td>${esc(p.name)}</td><td class="n">${esc(p.free_words)}</td><td class="n">${p.reserved || ""}</td><td class="n">${p.cover ?? "No sales"}</td>
    <td>${p.buy_cases ? `<span class="tag low">${p.buy_cases} peti</span>` : ""}</td><td><form data-stock="${p.sku}" style="display:flex;gap:6px"><input type="number" min="1" max="10000" required style="width:84px" aria-label="Peti of ${esc(p.name)}"><button>Add</button></form></td></tr>`).join("")}</tbody></table></div></div>`;
}

async function shops() {
  const rows = S.shops = await api("customers");
  rows.sort((a, b) => (b.overdue > 0) - (a.overdue > 0) || b.quiet - a.quiet || a.shop.localeCompare(b.shop));
  page.innerHTML = `<div class="sheet"><header><div><h2>Shops</h2><p>Who owes, who has gone quiet, and what each shop usually buys. Parchi uses the usual items to read short messages.</p></div></header>
  <div class="shops">${rows.map(c => `<article class="shop"><div><h3>${esc(c.shop)}</h3><div class="soft">${esc(c.person)}, ${esc(c.area)}</div></div>
    ${c.overdue ? `<div><span class="tag late">${money(c.overdue)} overdue by ${c.overdue_days} days</span></div>` : ""}${c.quiet ? `<div><span class="tag low">Quiet for ${c.since} days, usually orders every ${Math.round(c.every)}</span></div>` : ""}
    <div>Owes ${money(c.outstanding)} of ${money(c.credit_limit)}<div class="meter"><i class="${c.outstanding > c.credit_limit ? "over" : ""}" style="width:${c.credit_limit ? Math.min(100, Math.max(0, 100 * c.outstanding / c.credit_limit)) : 0}%"></i></div></div>
    <div class="soft">${c.usual.length ? "Usually buys " + c.usual.map(u => esc(u.name)).join(", ") : "No orders yet"}</div>
    ${c.learned.length ? `<div>${c.learned.map(l => `“${esc(l.phrase)}” means ${esc(l.name)}`).join("<br>")}</div>` : ""}
    <div class="acts">${c.nudge ? `<button data-write="nudge" data-c="${c.id}">Draft a check-in</button>` : ""}${c.remind ? `<button data-write="remind" data-c="${c.id}">Draft a reminder</button>` : ""}
      ${c.outstanding > 0 ? `<form data-pay="${c.id}"><input type="number" min="1" step="any" required placeholder="Rupees" aria-label="Payment from ${esc(c.shop)}"><button>Add payment</button></form>` : ""}</div></article>`).join("")}</div></div>`;
}

/* ---------------------------------------------------------------- routing and actions */

const PAGES = { inbox, orders, stock, shops };
const where = () => PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "inbox";
async function show() {
  for (const a of document.querySelectorAll(".top nav a")) a.hash.slice(1) === where() ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  try { await PAGES[where()](); } catch (e) { if (!["offline", "refused"].includes(e.message)) throw e; }
}
window.addEventListener("hashchange", show);

async function act(run) {
  try { await run(); S.editing = null; S.adding = false; } catch (e) { if (!["offline", "refused"].includes(e.message)) throw e; return; }
  S.products = []; await show();
}
const line = (id, body) => act(() => api(`orders/${S.thread.order.id}/lines/${id}`, "PATCH", body));

document.addEventListener("click", async ev => {
  const b = ev.target.closest("button, a[data-open]");
  if (!b) return;
  const d = b.dataset, o = S.thread && S.thread.order;
  if (d.open) { S.who = +d.open; S.order = +d.order; }
  else if (d.who) { S.who = +d.who; S.order = null; S.editing = null; S.adding = false; show(); }
  else if (d.try) { const t = document.getElementById("say"); t.value = d.try; t.focus(); }
  else if (d.send || d.retry) { const id = d.send || d.retry, box = page.querySelector(`[data-draft="${id}"]`);
    const text = box ? box.value : S.thread.messages.find(m => m.id == id).text;
    act(async () => { const r = await api(`replies/${id}/send`, "POST", { text }); delete S.drafts[id];
      toast(r.status === "failed" ? "WhatsApp did not accept the message." : S.box.whatsapp ? "Sent on WhatsApp." : "Saved as sent. WhatsApp is not connected in this demo."); }); }
  else if (d.copy) { try { await navigator.clipboard.writeText(page.querySelector(`[data-draft="${d.copy}"]`).value); toast("Copied."); } catch { toast("Could not copy. Select the text and copy it."); } }
  else if (d.edit) { S.editing = +d.edit; S.adding = false; drawDesk(); page.querySelector(".edit select").focus(); }
  else if (d.pick) line(d.pick, { sku: d.sku });
  else if (d.swap) line(d.swap, { sku: d.sku });
  else if (d.unit) line(d.unit, { unit: d.u });
  else if (d.n) line(d.n, { qty: +d.q });
  else if (d.part) line(d.part, { qty: +d.q, unit: "piece" });
  else if (d.drop) act(() => api(`orders/${o.id}/lines/${d.drop}`, "DELETE"));
  else if (d.ai) { b.disabled = true; b.textContent = "Thinking…";
    try { const r = await api(`orders/${o.id}/lines/${d.ai}/suggest`, "POST");
      page.querySelector(`[data-aifor="${d.ai}"]`).innerHTML = r.skus.map(s => `<button data-pick="${d.ai}" data-sku="${s}">${esc(nameOf(s))}</button>`).join("") || "The AI found no match either.";
      b.remove(); } catch { b.disabled = false; b.textContent = "Suggest with AI"; } }
  else if (d.paid) act(() => api(`payments/${d.paid}/received`, "POST"));
  else if (d.unpaid) act(() => api(`payments/${d.unpaid}/rejected`, "POST"));
  else if (d.close) act(() => api(`issues/${d.close}/close`, "POST"));
  else if (d.write) act(async () => { await api(`customers/${d.c}/write`, "POST", { text: S.shops.find(c => c.id == d.c)[d.write] }); S.who = +d.c; S.order = null; location.hash = "inbox"; });
  else if (d.act === "stop") { S.editing = null; S.adding = false; drawDesk(); }
  else if (d.act === "add") { S.adding = true; S.editing = null; drawDesk(); page.querySelector(".edit select").focus(); }
  else if (d.act === "confirm") act(() => api(`orders/${o.id}/confirm`, "POST", { note: document.getElementById("note")?.value || "" }));
  else if (d.act === "cancel") { if (confirm(`Cancel order ${o.id}?`)) act(() => api(`orders/${o.id}/cancel`, "POST", {})); }
  else if (d.act === "dispatch") act(() => api(`orders/${o.id}/dispatch`, "POST"));
  else if (d.act === "reset") { if (confirm("Put the demo data back to how it started? Everything you did here is erased.")) { S.who = null; S.order = null; S.drafts = {}; S.typed = {}; closeRules(); act(() => api("demo/reset", "POST")); } }
  else if (b.id === "rules") toggleRules();
});

document.addEventListener("submit", ev => {
  ev.preventDefault();
  const f = ev.target, d = f.dataset;
  if (f.id === "speak") {
    const text = f.querySelector("textarea").value.trim(); if (!text) return;
    S.order = null;
    act(async () => { await api("messages", "POST", { customer_id: S.who, text }); f.querySelector("textarea").value = ""; S.typed[S.who] = ""; });
  } else if (d.save) {
    const v = Object.fromEntries(new FormData(f));
    if (!v.sku) return toast("Choose a product first.");
    const body = { sku: v.sku, qty: +v.qty, unit: v.unit };
    act(() => d.save === "new" ? api(`orders/${S.thread.order.id}/lines`, "POST", body) : api(`orders/${S.thread.order.id}/lines/${d.save}`, "PATCH", body));
  } else if (d.stock) act(async () => { await api(`products/${d.stock}/receive`, "POST", { cases: +f.querySelector("input").value }); toast("Stock added."); });
  else if (d.pay) act(async () => { await api("payments", "POST", { customer_id: +d.pay, rupees: +f.querySelector("input").value }); toast("Payment added. Oldest invoices are cleared first."); });
});

document.addEventListener("input", ev => { const id = ev.target.dataset.draft; if (id) S.drafts[id] = ev.target.value; });
document.addEventListener("keydown", ev => {
  if (ev.target.id === "say" && ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); ev.target.form.requestSubmit(); }
  if (ev.key === "Escape") closeRules();
});
/* Hover a slip line to light up its words in the message, and the other way round. */
document.addEventListener("mouseover", ev => {
  const on = ev.target.closest("[data-line]");
  for (const el of page.querySelectorAll("[data-line]")) el.classList.toggle("lit", !!on && el.dataset.line === on.dataset.line);
});

function closeRules() { document.getElementById("rulebox").hidden = true; document.getElementById("rules").setAttribute("aria-expanded", "false"); }
function toggleRules() {
  const el = document.getElementById("rulebox");
  if (!el.hidden) return closeRules();
  const s = (S.box || { settings: {} }).settings;
  el.innerHTML = `<label><input type="checkbox" data-set="auto_confirm" ${s.auto_confirm ? "checked" : ""}><span>Confirm clean orders automatically<small>Only when every line is certain and stock, credit and quantities are fine.</small></span></label>
    <label><input type="checkbox" data-set="auto_reply" ${s.auto_reply ? "checked" : ""}><span>Send replies automatically<small>When off, each reply waits for you to send it.</small></span></label>
    <button data-act="reset">Reset demo data</button>`;
  el.hidden = false; document.getElementById("rules").setAttribute("aria-expanded", "true");
}
document.addEventListener("change", async ev => {
  const n = ev.target.dataset.set; if (!n) return;
  try { await api("settings/" + n, "POST", { on: ev.target.checked }); if (S.box) S.box.settings[n] = ev.target.checked; } catch { ev.target.checked = !ev.target.checked; }
});

/* Pick up messages that arrive from WhatsApp, but never while someone is typing. */
setInterval(async () => {
  if (where() !== "inbox" || document.hidden || S.editing || S.adding || /TEXTAREA|INPUT|SELECT/.test(document.activeElement.tagName)) return;
  const box = await fetch("/api/inbox").then(r => r.ok ? r.json() : null).catch(() => null);
  if (box && JSON.stringify(box) !== JSON.stringify(S.box)) show();
}, 5000);
show();
