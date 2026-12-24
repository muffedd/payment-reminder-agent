'use strict';
// Invoices (search, add, import, export), customers and the activity log.

const FILTERS = { ALL: 'All invoices', GENTLE: 'Gentle', FIRM: 'Firm', ESCALATE: 'Escalate', SKIP: 'Skip', OVERDUE: 'Overdue', PAID: 'Paid' };
const SORTS = { priority: 'Most urgent', balance: 'Largest balance', days: 'Most days overdue', due: 'Due date', name: 'Customer name' };
const SORTERS = {
  priority: (a, b) => b.priority - a.priority,
  balance: (a, b) => b.balance - a.balance,
  days: (a, b) => b.days_overdue - a.days_overdue,
  due: (a, b) => a.due_date.localeCompare(b.due_date),
  name: (a, b) => a.customer_name.localeCompare(b.customer_name),
};

function invoiceRow(inv) {
  return h('li', {}, link(invoiceHref(inv.id), 'row',
    h('span', { class: 'row-main' }, h('span', { class: 'row-name' }, inv.customer_name), h('span', { class: 'hint' }, inv.id)),
    h('span', { class: 'row-due' }, h('span', {}, dueText(inv)), h('span', { class: 'hint' }, dateText(inv.due_date))),
    h('span', { class: 'row-amount' }, money(inv.balance)),
    h('span', { class: 'row-badge' }, badge(inv.action))));
}

function listedInvoices() {
  const { search, filter, sort } = store.listing;
  const q = search.trim().toLowerCase();
  return store.data.invoices
    .filter((i) => !q || `${i.customer_name} ${i.id}`.toLowerCase().includes(q))
    .filter((i) => filter === 'ALL' || (filter === 'OVERDUE' ? i.balance > 0 && i.days_overdue > 0 : filter === 'PAID' ? i.balance <= 0 : i.action === filter))
    .sort(SORTERS[sort]);
}

function fillInvoiceList() {
  const list = listedInvoices();
  $('rows').replaceChildren(...(list.length ? list.map(invoiceRow) : [h('li', { class: 'empty' }, 'No invoice matches.')]));
  $('row-count').textContent = `${plural(list.length, 'invoice')}, ${money(list.reduce((sum, i) => sum + i.balance, 0))} to collect`;
}

function addForm() {
  const name = h('input', { type: 'text', maxlength: '60', list: 'customer-names', autocomplete: 'off' });
  const amount = h('input', { type: 'number', min: '1', step: 'any' });
  const due = h('input', { type: 'date', value: todayValue() });
  const id = h('input', { type: 'text', maxlength: '30', placeholder: 'Leave empty to number it' });
  const language = select(LANG, 'en');
  const save = async (e) => {
    e.preventDefault();
    if (!name.value.trim() || !(Number(amount.value) > 0) || !due.value) return toast('Fill in the customer, an amount above 0 and the due date.', true);
    const data = await send('/api/invoice/add', { customer_name: name.value.trim(), amount: Number(amount.value), due_date: due.value, id: id.value.trim() || undefined, language: language.value }, 'Invoice added.');
    if (data) { store.panel = null; render(); }
  };
  return panel('Add an invoice', h('form', { class: 'form-grid', novalidate: true, onsubmit: save },
    field('Customer name', name), field('Amount (₹)', amount), field('Due date', due), field('Invoice number', id), field('Language', language, 'Used for a new customer'),
    h('datalist', { id: 'customer-names' }, store.data.customers.map((c) => h('option', { value: c.name }))),
    h('div', { class: 'actions' }, h('button', { type: 'submit', class: 'btn btn-primary' }, 'Save invoice'), button('Close', () => { store.panel = null; render(); }))));
}

function importForm() {
  const file = h('input', { type: 'file', accept: '.csv,text/csv' });
  const mode = select({ add: 'Add to the current invoices', replace: 'Replace all invoices' }, 'add');
  const run = async () => {
    const picked = file.files && file.files[0];
    if (!picked) return toast('Choose a CSV file first.', true);
    if (picked.size > 900000) return toast('The file is too large. Use up to 500 rows.', true);
    const csv = await picked.text();
    const data = await send('/api/import', { csv, mode: mode.value }, (d) => `${plural(d.imported, 'invoice')} imported.`);
    if (data) {
      store.importError = '';
      store.panel = null;
      store.notes = {};
      store.ran = false;
      location.hash = '#/today';
    } else {
      store.importError = $('error').textContent;
    }
    render();
  };
  return panel('Import your invoices',
    h('p', { class: 'muted' }, 'CSV with the columns customer, amount and due_date. Optional: invoice_id, paid_amount, language, promise_date, avg_days_late.'),
    h('div', { class: 'form-grid' }, field('CSV file', file), field('What to do', mode),
      h('div', { class: 'actions' },
        confirmButton('Import file', 'Import now?', run, 'btn-primary'),
        h('a', { class: 'btn', href: '/api/sample.csv', download: 'invoices_sample.csv' }, 'Download sample CSV'), button('Close', () => { store.panel = null; store.importError = ''; render(); }))),
    store.importError ? h('p', { class: 'note pre' }, store.importError) : null);
}

function invoicesView() {
  const search = h('input', { type: 'search', placeholder: 'Search customer or invoice number', 'aria-label': 'Search invoices', value: store.listing.search });
  search.addEventListener('input', () => { store.listing.search = search.value; fillInvoiceList(); });
  const filter = select(FILTERS, store.listing.filter, { 'aria-label': 'Filter' });
  filter.addEventListener('change', () => { store.listing.filter = filter.value; fillInvoiceList(); });
  const sort = select(SORTS, store.listing.sort, { 'aria-label': 'Sort' });
  sort.addEventListener('change', () => { store.listing.sort = sort.value; fillInvoiceList(); });
  const open = (name) => () => { store.panel = store.panel === name ? null : name; render(); };
  return [
    pageHead('Invoices', null,
      button('Add invoice', open('add'), 'btn-primary'), button('Import CSV', open('import')),
      h('a', { class: 'btn', href: '/api/export?kind=invoices&today=' + encodeURIComponent(todayValue()), download: 'invoices.csv' }, 'Export CSV')),
    store.panel === 'add' ? addForm() : null,
    store.panel === 'import' ? importForm() : null,
    h('div', { class: 'toolbar' }, search, filter, sort),
    h('p', { class: 'hint', id: 'row-count' }),
    h('ul', { class: 'rows', id: 'rows' }),
  ];
}

function customersView() {
  const list = [...store.data.customers].sort((a, b) => b.outstanding - a.outstanding);
  return [
    pageHead('Customers', 'What the agent knows about each customer.'),
    h('ul', { class: 'cards' }, list.map((c) => h('li', {}, link(customerHref(c.id), 'card',
      h('span', { class: 'card-top' }, h('span', { class: 'row-name' }, c.name), gradeBadge(c)),
      h('span', { class: 'big-num' }, money(c.outstanding)),
      h('span', { class: 'hint' }, `${plural(c.open_count, 'open bill')}, ${money(c.overdue)} overdue`),
      h('span', { class: 'hint' }, `Pays ${c.avg_days_late ? plural(c.avg_days_late, 'day') + ' late' : 'on time'}, writes in ${LANG[c.language] || c.language}`),
      c.grade_why ? h('span', { class: 'hint' }, c.grade_why) : null)))),
  ];
}

function customerView(id) {
  const c = store.data.customers.find((x) => x.id === id);
  if (!c) return [backButton(), pageHead('Customer not found')];
  const name = h('input', { type: 'text', value: c.name, maxlength: '60' });
  const language = select(LANG, c.language);
  const tone = select(TONE, c.tone || 'auto');
  const notes = h('textarea', { rows: '3', maxlength: '500' });
  notes.value = c.notes || '';
  const save = async (e) => {
    e.preventDefault();
    await send('/api/customer/edit', { id: c.id, name: name.value.trim(), language: language.value, tone: tone.value, notes: notes.value }, 'Customer saved.');
  };
  const invoices = store.data.invoices.filter((i) => i.customer_id === id);
  const group = store.data.groups.find((g) => g.customer_id === id);
  const events = invoices.flatMap((i) => i.events || []);
  return [
    backButton(),
    pageHead(c.name, `${money(c.outstanding)} to collect, ${money(c.overdue)} overdue`),
    c.grade ? h('p', { class: 'grade-line' }, gradeBadge(c), h('span', { class: 'muted' }, c.grade_why || '')) : null,
    h('div', { class: 'stats' },
      stat('Usually pays', c.avg_days_late ? `${plural(c.avg_days_late, 'day')} late` : 'On time', 'The agent updates this after each payment'),
      stat('Bills paid before', c.paid_count), stat('Broken promises', c.broken_promises), stat('Open bills', c.open_count)),
    h('div', { class: 'detail-grid' },
      h('div', { class: 'col' },
        panel('Profile', h('form', { class: 'stack', onsubmit: save },
          field('Name', name), field('Message language', language),
          field('Tone', tone, 'Tone changes the words only. The agent still skips or escalates when it should.'),
          field('Your notes', notes), h('div', { class: 'actions' }, h('button', { type: 'submit', class: 'btn btn-primary' }, 'Save customer')))),
        group ? panel('One message for all open bills', h('p', { class: 'message' }, group.message),
          h('div', { class: 'actions' }, button('Approve all', () => approve(group.invoice_ids), 'btn-primary'), draftActions(group))) : null,
        statementPanel(c)),
      h('div', { class: 'col' },
        panel('Invoices', h('ul', { class: 'rows' }, invoices.map(invoiceRow))),
        panel('History', historyList(events)))),
  ];
}

function fillLog() {
  const q = store.logSearch.trim().toLowerCase();
  const names = Object.fromEntries(store.data.customers.map((c) => [c.id, c.name]));
  const list = store.data.activity.filter((e) => !q || `${e.text} ${e.invoice_id} ${names[e.customer_id]} ${e.type}`.toLowerCase().includes(q));
  $('log').replaceChildren(...(list.length ? list.map((e) => h('li', {},
    h('span', { class: 'log-date' }, dateText(e.date)),
    h('span', {}, e.text, e.invoice_id && invoice(e.invoice_id) ? [' ', link(invoiceHref(e.invoice_id), 'text-link', e.invoice_id)] : null)))
    : [h('li', { class: 'empty' }, 'No entry matches.')]));
}

function activityView() {
  const search = h('input', { type: 'search', placeholder: 'Search the log', 'aria-label': 'Search activity', value: store.logSearch });
  search.addEventListener('input', () => { store.logSearch = search.value; fillLog(); });
  return [
    pageHead('Activity', 'Every step, newest first. The latest 100 entries.',
      h('a', { class: 'btn', href: '/api/export?kind=activity&today=' + encodeURIComponent(todayValue()), download: 'activity.csv' }, 'Export CSV')),
    h('div', { class: 'toolbar' }, search),
    panel(null, h('ol', { class: 'log', id: 'log' })),
  ];
}
