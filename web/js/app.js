'use strict';
// Shell: sidebar, routes (#/today, #/invoice/INV-001 ...) and Back.

const NAV = [['today', 'Today'], ['invoices', 'Invoices'], ['customers', 'Customers'], ['dashboard', 'Dashboard'],
  ['plan', 'Plan'], ['activity', 'Activity'], ['settings', 'Settings']];
const VIEWS = { today: todayView, invoices: invoicesView, customers: customersView, dashboard: dashboardView,
  plan: planView, activity: activityView, settings: settingsView, invoice: detailView, customer: customerView };

let depth = 0;          // pages opened inside the app, for Back
let lastRoute = '';

function route() {
  const [name, ...rest] = location.hash.replace(/^#\/?/, '').split('/');
  let id = rest.join('/');
  try { id = decodeURIComponent(id); } catch { /* keep as typed */ }
  return VIEWS[name] ? { name, id } : { name: 'today', id: '' };
}

function backButton() {
  return button('Back', () => (depth > 0 ? history.back() : (location.hash = '#/today')), 'btn-small back');
}

function renderNav(name) {
  const active = name === 'invoice' ? 'invoices' : name === 'customer' ? 'customers' : name;
  const counts = { invoices: store.data.invoices.length, customers: store.data.customers.length };
  if (store.ran && !store.running) counts.today = readyMessages().total + store.data.queue.decide.length;
  $('nav').replaceChildren(...NAV.map(([key, label]) => h('a', { href: '#/' + key, class: 'nav-item', 'aria-current': active === key ? 'page' : null },
    h('span', {}, label), h('span', { class: 'count' }, counts[key] ?? ''))));
  $('business').textContent = store.data.business.name;
  $('writer').textContent = store.data.llm === 'off' ? 'Writer: templates (no AI key)' : `Writer: ${store.data.llm === 'groq' ? 'Groq' : 'Gemini'} AI, templates as backup`;
}

function render() {
  if (!store.data) return;
  const { name, id } = route();
  const key = name + '/' + id;
  const moved = key !== lastRoute;
  lastRoute = key;
  const view = $('view');
  const open = moved ? [] : [...view.querySelectorAll('details')].map((d) => d.open);
  const scroll = window.scrollY;

  renderNav(name);
  view.className = 'view' + (moved ? ' enter' : '');
  view.replaceChildren(...VIEWS[name](id).flat().filter(Boolean));
  view.querySelectorAll('details').forEach((d, i) => { if (open[i]) d.open = true; });
  if (name === 'invoices') fillInvoiceList();
  if (name === 'activity') fillLog();
  if (name === 'plan') fillPlan();
  window.scrollTo(0, moved ? 0 : scroll);
}

function setMenu(open) {
  $('menu').setAttribute('aria-expanded', String(open));
  $('side-body').classList.toggle('open', open);
}

async function reload() {
  try {
    store.data = await api('/api/state?today=' + encodeURIComponent(todayValue()));
    showError('');
    render();
  } catch (e) {
    showError(e.message);
  }
}

window.addEventListener('hashchange', () => {
  if (history.state && typeof history.state.depth === 'number') depth = history.state.depth;
  else history.replaceState({ depth: ++depth }, '');
  if (store.running) { store.runId++; store.running = false; }
  setMenu(false);
  showError('');
  render();
  $('view').querySelector('.page-title')?.focus({ preventScroll: true });
});
history.replaceState({ depth: 0 }, '');
$('menu').addEventListener('click', () => setMenu($('menu').getAttribute('aria-expanded') !== 'true'));
$('today').addEventListener('change', () => {
  if (!todayValue()) $('today').value = store.data ? store.data.today : '2026-12-24';
  store.runId++;
  Object.assign(store, { running: false, ran: false, notes: {}, opinions: {} });
  reload();
});

reload();
