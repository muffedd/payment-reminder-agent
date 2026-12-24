'use strict';
// Payment grade, account statement, run report and payment dates.

function gradeBadge(c) {
  if (!c || !c.grade) return null;
  return h('span', { class: 'badge grade grade-' + c.grade, title: c.grade_why }, c.grade === 'New' ? 'New customer' : 'Grade ' + c.grade);
}

// Print only the statement: copy it into a sheet that the print stylesheet shows alone.
function printStatement(c) {
  document.getElementById('print-sheet')?.remove();
  const s = c.statement;
  const sheet = h('div', { id: 'print-sheet' },
    h('h1', {}, store.data.business.name), h('p', {}, `Account statement for ${c.name}, ${dateText(store.data.today)}`),
    h('p', { class: 'message', lang: c.language === 'ta' ? 'ta' : 'en' }, s.text),
    qrNode(s.upi_link));
  document.body.append(sheet);
  // Take the sheet away afterwards, so that Ctrl+P prints the page as normal.
  window.addEventListener('afterprint', () => sheet.remove(), { once: true });
  window.print();
}

function statementPanel(c) {
  const s = c.statement;
  if (!s || !s.text) return null;
  const qr = qrNode(s.upi_link);
  return panel('Account statement',
    h('p', { class: 'hint' }, `Overdue bills in one list, without disputed or paused ones. Total ${money(s.total)}. The app sends nothing.`),
    h('p', { class: 'message', lang: c.language === 'ta' ? 'ta' : 'en' }, s.text),
    h('div', { class: 'actions' }, draftActions({ message: s.text, wa_link: s.wa_link }), button('Print', () => printStatement(c))),
    qr ? h('div', { class: 'pay-box' }, qr, h('div', { class: 'pay-info' },
      h('p', { class: 'field-label' }, `Scan to pay ${money(s.total)}`),
      h('p', { class: 'code' }, s.upi_link),
      button('Copy UPI link', () => copyText(s.upi_link), 'btn-small'))) : null);
}

// What the last run did, in a few numbers.
function runReport() {
  const s = store.data.summary;
  if (!s) return null;
  const figures = [['Messages ready', s.drafted], ['Need your decision', s.waiting], ['Not messaged', s.held],
    ['To collect', s.to_collect === undefined ? undefined : money(s.to_collect)],
    ['Money that needs you', s.needs_owner_amount === undefined ? undefined : money(s.needs_owner_amount)]];
  return h('section', { class: 'panel', id: 'report' },
    h('div', { class: 'panel-head' }, h('h2', { class: 'panel-title' }, 'What the agent did'),
      s.text ? button('Copy report', () => copyText(s.text), 'btn-small') : null),
    h('dl', { class: 'facts' }, figures.filter(([, v]) => v !== undefined && v !== null).map(([name, v]) => fact(name, v))),
    s.text ? h('details', {}, h('summary', {}, 'Read the report'), h('p', { class: 'message' }, s.text)) : null);
}

// Dates that a customer promised or that you gave.
function promisePanel() {
  const list = store.data.promises;
  if (!Array.isArray(list)) return null;
  return panel('Payment dates', list.length
    ? h('ul', { class: 'brief-list' }, list.map((p) => h('li', {}, link(invoiceHref(p.invoice_id), 'brief-row',
      h('span', { class: 'brief-who' }, p.customer_name, h('span', { class: 'hint' }, p.invoice_id)),
      h('span', { class: 'brief-why' }, `${dateText(p.date)}, ${p.by === 'owner' ? 'time you gave' : 'customer promise'}`,
        p.status ? h('span', { class: 'tag' }, String(p.status)) : null),
      h('span', { class: 'brief-amount' }, money(p.amount))))))
    : h('p', { class: 'empty' }, 'No payment date is set.'));
}
