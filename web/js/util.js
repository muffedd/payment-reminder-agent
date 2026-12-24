'use strict';
// Shared helpers. All data goes into the page with textContent, never innerHTML.

const $ = (id) => document.getElementById(id);
const still = window.matchMedia('(prefers-reduced-motion: reduce)');

const store = {
  data: null,      // last answer from /api/state
  ran: false,      // has the agent run on screen?
  running: false,
  runId: 0,
  busy: false,
  replyText: {},   // unsent text in a reply box
  notes: {},       // last result line per invoice
  opinions: {},    // AI second opinion per invoice
  listing: { search: '', filter: 'ALL', sort: 'priority' },
  logSearch: '',
  panel: null,     // open panel on the invoices view: 'add' | 'import'
  importError: '',
};

const LABEL = { GENTLE: 'Gentle', FIRM: 'Firm', ESCALATE: 'Escalate', SKIP: 'Skip' };
const LANG = { en: 'English', ta: 'Tamil', tl: 'Tanglish' };
const TONE = { auto: 'Agent decides', gentle: 'Always gentle', firm: 'Always firm' };

// h('div', {class:'x', onclick}, child, 'text')
function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  setProps(el, props);
  add(el, kids);
  return el;
}
function setProps(el, props) {
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') el.className = value;
    else if (key === 'value') el.value = value;
    else if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? '' : value);
  }
}
function add(el, kids) {
  for (const kid of [kids].flat(9)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const money = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 });
const plural = (n, word) => `${n} ${word}${Math.abs(n) === 1 ? '' : 's'}`;
function dateText(iso) {
  if (!iso) return 'None';
  const d = new Date(iso + 'T00:00:00');
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}
function dueText(inv) {
  if (inv.balance <= 0) return 'Paid';
  if (inv.days_overdue > 0) return `${plural(inv.days_overdue, 'day')} overdue`;
  return inv.days_overdue === 0 ? 'Due today' : `Due in ${plural(-inv.days_overdue, 'day')}`;
}
const badge = (action) => h('span', { class: `badge badge-${action}` }, LABEL[action] || action);
const invoice = (id) => store.data.invoices.find((i) => i.id === id);
const todayValue = () => $('today').value;

const invoiceHref = (id) => '#/invoice/' + encodeURIComponent(id);
const customerHref = (id) => '#/customer/' + encodeURIComponent(id);
const link = (href, cls, ...kids) => h('a', { href, class: cls }, ...kids);

/* Server */

async function api(path, body) {
  let res;
  try {
    res = await fetch(path, body ? {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...body, today: todayValue() }),
    } : undefined);
  } catch {
    throw new Error('Cannot reach the server. Check that server.py is running.');
  }
  let json;
  try { json = await res.json(); } catch { throw new Error(`The server sent an unreadable answer (${res.status}).`); }
  if (!res.ok || !json.ok) throw new Error(json.error || `The request failed (${res.status}).`);
  return json;
}

function showError(message) {
  $('error').textContent = message || '';
  $('error').hidden = !message;
  if (message) $('error').scrollIntoView({ block: 'nearest' });
}

let toastTimer;
function toast(message, isError = false) {
  const box = $('toast');
  box.textContent = message;
  box.className = 'toast' + (isError ? ' is-error' : '');
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, isError ? 6000 : 3000);
}

// Send a change to the server, then redraw. Returns the new state, or null on failure.
async function send(path, body, done) {
  if (store.busy) return null;
  store.busy = true;
  if (store.running) { store.runId++; store.running = false; }   // an action ends the animation
  showError('');
  try {
    const data = await api(path, body);
    store.data = data;
    store.opinions = {};   // an AI check is old once data changes
    if (done) toast(typeof done === 'function' ? done(data) : done);
    render();
    return data;
  } catch (e) {
    toast(e.message, true);
    showError(e.message);
    return null;
  } finally {
    store.busy = false;
  }
}

/* Small controls */

const button = (label, onclick, cls = '') => h('button', { type: 'button', class: 'btn ' + cls, onclick }, label);

// Ask a second time, inside the page, before a change that is hard to undo.
function confirmButton(label, question, onYes, cls = '') {
  const wrap = h('span', { class: 'confirm' });
  const first = () => {
    wrap.replaceChildren(button(label, ask, cls));
  };
  const ask = () => {
    const yes = button('Yes', () => { first(); onYes(); }, 'btn-primary btn-small');
    wrap.replaceChildren(h('span', { class: 'confirm-q' }, question), yes, button('Cancel', first, 'btn-small'));
    yes.focus();
  };
  first();
  return wrap;
}

// A button that opens a small date form (give time, pause).
function dateAction(label, onPick, cls = '') {
  const wrap = h('span', { class: 'confirm' });
  const first = () => wrap.replaceChildren(button(label, ask, cls));
  const ask = () => {
    const next = new Date(todayValue() + 'T00:00:00Z');
    next.setUTCDate(next.getUTCDate() + 7);
    const input = h('input', { type: 'date', value: next.toISOString().slice(0, 10), min: todayValue(), 'aria-label': `${label} until` });
    wrap.replaceChildren(h('span', { class: 'confirm-q' }, `${label} until`), input,
      button('Save', () => { if (input.value) onPick(input.value); }, 'btn-primary btn-small'), button('Cancel', first, 'btn-small'));
    input.focus();
  };
  first();
  return wrap;
}

function field(label, control, hint) {
  return h('label', { class: 'field' }, h('span', { class: 'field-label' }, label), control,
    hint ? h('span', { class: 'hint' }, hint) : null);
}
function select(options, value, props = {}) {
  const el = h('select', props, Object.entries(options).map(([k, v]) => h('option', { value: k }, v)));
  el.value = value;
  return el;
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast('Copied. Paste it in your chat app.');
  } catch {
    toast('Copy failed. Select the text and copy it.', true);
  }
}

// Draft text with Copy and WhatsApp. WhatsApp only opens; the owner picks the contact and sends.
function draftActions(draft) {
  const wa = draft.wa_link && draft.wa_link.startsWith('https://wa.me/') ? draft.wa_link : null;
  return [
    button('Copy', () => copyText(draft.message)),
    wa ? h('a', { class: 'btn', href: wa, target: '_blank', rel: 'noopener noreferrer' }, 'Open in WhatsApp') : null,
  ];
}

// The text the owner approved today. The server keeps it, so it survives a reload.
const approvedDraft = (inv) => inv.approved_today && inv.approved_text
  ? { message: inv.approved_text, wa_link: inv.approved_wa_link, upi_link: inv.approved_link } : null;

// The agent's answer to a customer reply. The owner sends it, then presses Done.
function ackBlock(inv) {
  const done = () => send('/api/decide', { id: inv.id, decision: 'ack_done' }, 'Answer marked as done.');
  return [
    h('p', { class: 'message', lang: inv.language === 'ta' ? 'ta' : 'en' }, inv.ack),
    h('div', { class: 'actions' }, draftActions({ message: inv.ack, wa_link: inv.ack_wa_link }), button('Done', done, 'btn-small')),
  ];
}

// QR code drawn as SVG in the browser (web/vendor/qrcode.js).
function qrNode(text) {
  if (typeof qrcode !== 'function' || !text) return null;
  const qr = qrcode(0, 'M');
  qr.addData(text);
  qr.make();
  const n = qr.getModuleCount();
  let d = '';
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) d += `M${c + 4} ${r + 4}h1v1h-1z`;
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${n + 8} ${n + 8}`);
  svg.setAttribute('class', 'qr');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'UPI payment QR code');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', d);
  svg.append(path);
  return svg;
}

const panel = (title, ...kids) => h('section', { class: 'panel' }, title ? h('h2', { class: 'panel-title' }, title) : null, ...kids);
const pageHead = (title, sub, ...actions) => h('header', { class: 'page-head' },
  h('div', {}, h('h1', { class: 'page-title', tabindex: '-1' }, title), sub ? h('p', { class: 'muted' }, sub) : null),
  actions.length ? h('div', { class: 'actions' }, ...actions) : null);
const stat = (label, value, note) => h('div', { class: 'stat-card' }, h('p', { class: 'stat-label' }, label),
  h('p', { class: 'stat' }, value), note ? h('p', { class: 'hint' }, note) : null);
