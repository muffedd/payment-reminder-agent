'use strict';
// Today: run the agent, watch it reason, then work the two queues.

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Customers in order of their most urgent invoice.
function byCustomer() {
  const groups = new Map();
  for (const inv of [...store.data.invoices].sort((a, b) => b.priority - a.priority)) {
    if (!groups.has(inv.customer_id)) groups.set(inv.customer_id, []);
    groups.get(inv.customer_id).push(inv);
  }
  return [...groups.values()];
}

function payHabit(inv) {
  const c = (store.data.customers || []).find((x) => x.id === inv.customer_id);
  if (c && !c.paid_count && !inv.avg_days_late) return 'no payment history yet';
  return `usually pays ${inv.avg_days_late ? plural(inv.avg_days_late, 'day') + ' late' : 'on time'}`;
}
function thoughtHead(invs) {
  const first = invs[0];
  return h('div', { class: 'thought-head' },
    link(customerHref(first.customer_id), 'thought-name', first.customer_name),
    h('span', { class: 'hint' }, payHabit(first)));
}
const traceLine = (t) => h('li', { class: 'trace-line' }, h('span', { class: 'trace-step' }, t.step), h('span', {}, t.detail));
const verdict = (inv) => h('div', { class: 'verdict' }, badge(inv.action), h('span', {}, inv.reason));
const thoughtInvoice = (inv) => h('div', { class: 'thought-inv' },
  link(invoiceHref(inv.id), 'thought-id', `${inv.id}, ${money(inv.balance)}`));

function finishedStream() {
  return byCustomer().map((invs) => h('article', { class: 'thought' }, thoughtHead(invs), invs.map((inv) => {
    const node = thoughtInvoice(inv);
    add(node, [h('details', {}, h('summary', {}, `${plural((inv.trace || []).length, 'check')}`),
      h('ul', { class: 'trace' }, (inv.trace || []).map(traceLine))), verdict(inv)]);
    return node;
  })));
}

/* Queues */

// What is in the "approve" list: one entry per message, so counts match the list.
function readyMessages(seen = () => true) {
  const { queue, groups } = store.data;
  const grouped = new Set(groups.flatMap((g) => g.invoice_ids));
  const readyGroups = groups.filter((g) => g.invoice_ids.every(seen));
  const single = queue.approve.filter((id) => seen(id) && !grouped.has(id)).map(invoice);
  return { groups: readyGroups, single, total: readyGroups.length + single.length };
}

function approveItem(inv) {
  return h('li', { class: 'q-item' },
    h('div', { class: 'q-top' },
      link(invoiceHref(inv.id), 'q-name', inv.customer_name), h('span', { class: 'q-amount' }, money(inv.balance))),
    h('div', { class: 'q-meta' }, badge(inv.action), h('span', {}, `${inv.id}, ${dueText(inv).toLowerCase()}`)),
    h('p', { class: 'q-why' }, inv.reason),
    h('div', { class: 'actions' },
      h('button', { type: 'button', class: 'btn btn-primary btn-small', onclick: () => approve([inv.id]) }, 'Approve'),
      link(invoiceHref(inv.id), 'btn btn-small', 'Review draft')));
}

// One message for a customer with two or more bills.
function groupItem(group) {
  return h('li', { class: 'q-item q-group' },
    h('div', { class: 'q-top' },
      link(customerHref(group.customer_id), 'q-name', group.customer_name), h('span', { class: 'q-amount' }, money(group.total))),
    h('p', { class: 'q-why' }, `${plural(group.invoice_ids.length, 'bill')} in one message, so the customer is not messaged twice: ${group.invoice_ids.join(', ')}.`),
    h('details', {}, h('summary', {}, 'See the combined message'),
      h('p', { class: 'message' }, group.message),
      h('div', { class: 'actions' }, draftActions(group))),
    h('div', { class: 'actions' },
      h('button', { type: 'button', class: 'btn btn-primary btn-small', onclick: () => approve(group.invoice_ids) }, `Approve all ${group.invoice_ids.length}`),
      store.data.customers.find((c) => c.id === group.customer_id)?.statement ? link(customerHref(group.customer_id), 'btn btn-small', 'Statement and QR') : null,
      group.invoice_ids.map((id) => link(invoiceHref(id), 'btn btn-small', id))));
}

function decisionButtons(inv) {
  const run = (decision, done, until) => send('/api/decide', { id: inv.id, decision, until }, done);
  if (inv.disputed) return [button('Dispute solved', () => run('resolve_dispute', 'Dispute cleared. The agent will decide again.'), 'btn-small')];
  if (inv.needs_check) {
    return [confirmButton('Money received', `Record ${money(inv.balance)} as paid?`, () => run('confirm_paid', 'Payment recorded.'), 'btn-small'),
      button('Not received', () => run('not_paid', 'Marked as not paid.'), 'btn-small')];
  }
  if (inv.action !== 'ESCALATE') return [button('I have read it', () => run('done', 'Marked as done.'), 'btn-small')];
  return [
    button('I called them', () => run('called', 'Call saved in the history.'), 'btn-small'),
    dateAction('Give time', (until) => run('give_time', `Waiting until ${dateText(until)}.`, until), 'btn-small'),
    dateAction('Pause', (until) => run('pause', `Paused until ${dateText(until)}.`, until), 'btn-small'),
  ];
}

function decideItem(inv) {
  return h('li', { class: 'q-item' },
    h('div', { class: 'q-top' },
      link(invoiceHref(inv.id), 'q-name', inv.customer_name), h('span', { class: 'q-amount' }, money(inv.balance))),
    h('div', { class: 'q-meta' }, badge(inv.action), h('span', {}, `${inv.id}, ${dueText(inv).toLowerCase()}`), inv.handled_today ? h('span', { class: 'tag' }, 'Handled today') : null),
    h('p', { class: 'q-why' }, inv.needs_owner || inv.owner_note || inv.reason),
    h('div', { class: 'actions' }, decisionButtons(inv), link(invoiceHref(inv.id), 'btn btn-small', 'Open')));
}

function ackItem(inv) {
  return h('li', { class: 'q-item' },
    h('div', { class: 'q-top' }, link(invoiceHref(inv.id), 'q-name', inv.customer_name), h('span', { class: 'q-amount' }, inv.id)),
    ackBlock(inv));
}

// One entry per approved message (a combined one covers two or more bills).
function approvedItems() {
  const byText = new Map();
  for (const inv of store.data.invoices) {
    if (!approvedDraft(inv)) continue;
    if (!byText.has(inv.approved_text)) byText.set(inv.approved_text, []);
    byText.get(inv.approved_text).push(inv);
  }
  return [...byText.values()].map((invs) => h('li', { class: 'q-item' },
    h('div', { class: 'q-top' }, link(invoiceHref(invs[0].id), 'q-name', invs[0].customer_name),
      h('span', { class: 'q-amount' }, invs.map((i) => i.id).join(', '))),
    h('div', { class: 'actions' }, draftActions(approvedDraft(invs[0])))));
}

// Fill the queues. `ids` limits them to invoices the agent has reached (during the run).
function queueNodes(ids) {
  const { queue } = store.data;
  const seen = (id) => !ids || ids.has(id);
  const ready = readyMessages(seen);
  const decide = queue.decide.filter(seen).map(invoice);
  const empty = (text) => h('li', { class: 'empty' }, ids ? 'The agent is still working.' : text);
  const answers = ids ? [] : store.data.invoices.filter((i) => i.ack);
  const approved = ids ? [] : approvedItems();
  const all = queue.approve;

  return [
    panel(null,
      h('div', { class: 'panel-head' },
        h('h2', { class: 'panel-title' }, `Ready to approve (${ready.total})`),
        !ids && all.length > 1 ? confirmButton('Approve all', `Approve ${plural(ready.total, 'message')} for ${plural(all.length, 'bill')}? Nothing is sent.`, () => approve(all), 'btn-small') : null),
      h('ol', { class: 'queue' }, ready.groups.map(groupItem), ready.single.map(approveItem),
        ready.total ? null : empty('Nothing to approve today.'))),
    panel(`Needs your decision (${decide.length})`,
      h('ol', { class: 'queue' }, decide.length ? decide.map(decideItem) : empty('Nothing needs you.'))),
    answers.length ? panel(`Answers to customers (${answers.length})`, h('ol', { class: 'queue' }, answers.map(ackItem))) : null,
    approved.length ? panel(`Approved today, not sent (${approved.length})`, h('ol', { class: 'queue' }, approved)) : null,
  ];
}

const whyNow = (inv) => inv.needs_owner || inv.owner_note || inv.reason;
function briefRow(inv, why) {
  return h('li', {}, link(invoiceHref(inv.id), 'brief-row',
    h('span', { class: 'brief-who' }, inv.customer_name, h('span', { class: 'hint' }, inv.id)),
    h('span', { class: 'brief-why' }, why),
    h('span', { class: 'brief-amount' }, money(inv.balance))));
}

// The morning brief: the three most urgent, and who the agent left alone.
function brief() {
  const { queue, invoices } = store.data;
  const first = [...queue.approve, ...queue.decide].map(invoice).sort((a, b) => b.priority - a.priority).slice(0, 3);
  const quiet = invoices.filter((i) => i.action === 'SKIP' && !i.approved_today);
  return h('div', { class: 'brief', id: 'brief' },
    panel('Do these first', first.length
      ? h('ol', { class: 'brief-list ranked' }, first.map((inv) => briefRow(inv, whyNow(inv))))
      : h('p', { class: 'empty' }, 'Nothing is urgent today.')),
    panel(`Not messaged, and why (${quiet.length})`, quiet.length
      ? h('ul', { class: 'brief-list' }, quiet.map((inv) => briefRow(inv, inv.reason)))
      : h('p', { class: 'empty' }, 'Every bill needs a step today.')));
}

async function approve(ids) {
  if (store.busy) return;   // a double click must not approve twice
  await send('/api/approve', { ids }, `${plural(ids.length, 'bill')} approved. Nothing was sent.`);
}

/* View */

function todayView() {
  const data = store.data;
  const d = data.dashboard || {};
  const needs = data.queue.decide.length;
  const stats = h('div', { class: 'stats' },
    stat('To collect', money(data.totals.outstanding)),
    stat('Overdue', money(data.totals.overdue), d.overdue_count !== undefined ? plural(d.overdue_count, 'bill') : null),
    stat('Messages to approve', store.ran && !store.running ? readyMessages().total : '–'),
    stat('Need your decision', store.ran && !store.running ? needs : '–'));

  const run = h('button', { type: 'button', class: 'btn btn-primary btn-big', id: 'run', onclick: runAgent },
    store.ran ? 'Run again' : 'Run agent');

  if (!store.ran) {
    return [pageHead('Today', dateText(data.today)), stats,
      h('div', { class: 'hero' },
        h('h2', { class: 'hero-title' }, `${plural(data.invoices.length, 'invoice')} from ${plural(byCustomer().length, 'customer')} are waiting.`),
        h('p', { class: 'muted' }, 'The agent reads each payment history, decides what to do, and writes the drafts. It never sends anything.'),
        run)];
  }
  return [pageHead('Today', dateText(data.today), run), stats, store.running ? null : runReport(), store.running ? null : brief(),
    h('div', { class: 'today-grid' },
      h('section', { class: 'panel stream-panel' },
        h('div', { class: 'panel-head' },
          h('h2', { class: 'panel-title' }, 'Agent reasoning'),
          h('button', { type: 'button', class: 'btn btn-small', id: 'skip', hidden: true, onclick: skipRun }, 'Skip animation')),
        h('p', { class: 'hint', id: 'progress' }, 'Most urgent customer first. Open a line to see every check.'),
        h('div', { class: 'stream', id: 'stream' }, finishedStream())),
      h('div', { class: 'queues', id: 'queues' }, queueNodes()))];
}

function skipRun() {
  store.runId++;
  store.running = false;
  render();
}

async function runAgent() {
  const run = ++store.runId;
  showError('');
  try {
    store.data = await api('/api/state?today=' + encodeURIComponent(todayValue()));
  } catch (e) {
    showError(e.message);
    return;
  }
  if (run !== store.runId) return;
  store.ran = true;
  store.running = !still.matches;
  render();
  if (!store.running) return toast('The agent finished. Check the two queues.');

  const stream = $('stream');
  const queues = $('queues');
  stream.replaceChildren();
  const reached = new Set();
  queues.replaceChildren(...queueNodes(reached).filter(Boolean));
  $('brief')?.remove();
  $('skip').hidden = false;
  $('run').disabled = true;
  const alive = () => run === store.runId && store.running;

  let count = 0;
  for (const invs of byCustomer()) {
    const card = h('article', { class: 'thought enter' }, thoughtHead(invs));
    stream.append(card);
    for (const inv of invs) {
      const node = thoughtInvoice(inv);
      const list = h('ul', { class: 'trace' });
      node.append(list);
      card.append(node);
      $('progress').textContent = `Checking ${inv.customer_name}, ${++count} of ${store.data.invoices.length}.`;
      for (const step of inv.trace || []) {
        list.append(traceLine(step));
        stream.scrollTop = stream.scrollHeight;
        await wait(65);
        if (!alive()) return;
      }
      node.append(verdict(inv));
      stream.scrollTop = stream.scrollHeight;
      reached.add(inv.id);
      queues.replaceChildren(...queueNodes(reached).filter(Boolean));
      await wait(150);
      if (!alive()) return;
    }
  }
  store.running = false;
  render();
  toast('The agent finished. Check the two queues.');
}
