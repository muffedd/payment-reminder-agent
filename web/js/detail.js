'use strict';
// One invoice: why, what next, the draft, the reply box, payments and history.

const EXAMPLES = ['I will pay on Friday', 'naalaikku tharen', 'Amount is wrong', 'I already paid'];

const fact = (name, value) => h('div', { class: 'fact' }, h('dt', {}, name), h('dd', {}, value));

function draftPanel(inv) {
  if (inv.message) {
    return panel('Draft message',
      h('p', { class: 'hint' }, `${inv.message_source === 'llm' ? 'Written by AI, then checked.' : 'Written from a template.'} ${LANG[inv.language] || ''}.`),
      h('p', { class: 'message', lang: inv.language === 'ta' ? 'ta' : 'en' }, inv.message),
      h('div', { class: 'actions' }, button('Approve draft', () => approve([inv.id]), 'btn-primary'), draftActions(inv)),
      h('p', { class: 'hint' }, 'Approve saves the date. WhatsApp opens with the text; you pick the contact and send it yourself.'),
      h('div', { class: 'pay-box' }, qrNode(inv.upi_link),
        h('div', { class: 'pay-info' },
          h('p', { class: 'field-label' }, `Scan to pay ${money(inv.balance)}`),
          h('p', { class: 'code' }, inv.upi_link),
          button('Copy UPI link', () => copyText(inv.upi_link), 'btn-small'))));
  }
  const saved = approvedDraft(inv);
  if (saved) {
    return panel('Draft message', h('p', { class: 'note ok' }, 'Approved today. Nothing was sent.'),
      h('p', { class: 'message', lang: inv.language === 'ta' ? 'ta' : 'en' }, saved.message), h('div', { class: 'actions' }, draftActions(saved)),
      saved.upi_link ? h('div', { class: 'pay-box' }, qrNode(saved.upi_link), h('div', { class: 'pay-info' },
        h('p', { class: 'code' }, saved.upi_link), button('Copy UPI link', () => copyText(saved.upi_link), 'btn-small'))) : null);
  }
  return panel('Draft message', h('p', { class: 'muted' }, inv.action === 'ESCALATE'
    ? 'The agent writes no message here. You handle this one.'
    : 'The agent writes no message for this invoice today.'));
}

function replyPanel(inv) {
  const box = h('textarea', { rows: '2', id: 'reply', placeholder: 'Type or paste what the customer said', maxlength: '500', 'aria-label': 'Customer reply' });
  box.value = store.replyText[inv.id] || '';
  box.addEventListener('input', () => { store.replyText[inv.id] = box.value; });
  const read = async (e) => {
    e.preventDefault();
    const text = box.value.trim();
    if (!text) return toast('Type the reply first.', true);
    const data = await send('/api/reply', { id: inv.id, text }, 'Reply read.');
    if (!data) return;
    delete store.replyText[inv.id];
    const r = data.reply_result || {};
    const meaning = { PROMISE: `A promise to pay${r.promise_date ? ' by ' + dateText(r.promise_date) : ''}.`,
      DISPUTE: 'A dispute. The agent stops and asks you.', PAID_CLAIM: 'The customer says it is paid. Check your account.',
      OTHER: 'The agent is not sure. It asks you.' }[r.type] || 'Saved.';
    const answer = invoice(inv.id)?.ack ? ' An answer for the customer is ready.' : '';
    store.notes[inv.id] = `The agent read: ${meaning} (${r.source === 'llm' ? 'AI' : 'keyword rules'})${answer}`;
    render();
  };
  return panel('Customer reply', h('form', { class: 'stack', onsubmit: read },
    h('div', { class: 'chips' }, EXAMPLES.map((text) => button(text, () => { box.value = store.replyText[inv.id] = text; box.focus(); }, 'btn-small'))),
    box,
    h('div', { class: 'actions' }, h('button', { type: 'submit', class: 'btn' }, 'Read reply'))));
}

function moneyPanel(inv) {
  if (inv.balance <= 0) return panel('Payment', h('p', { class: 'note ok' }, 'Paid in full.'));
  const input = h('input', { type: 'number', min: '1', step: 'any', inputmode: 'decimal', placeholder: 'Amount in ₹', 'aria-label': 'Payment amount' });
  const record = async (e) => {
    e.preventDefault();
    if (!(Number(input.value) > 0)) return toast('Type an amount above 0.', true);
    await send('/api/payment', { id: inv.id, amount: Number(input.value) }, 'Payment recorded.');
  };
  return panel('Payment',
    h('form', { class: 'inline-form', novalidate: true, onsubmit: record }, input, h('button', { type: 'submit', class: 'btn' }, 'Record part payment')),
    h('div', { class: 'actions' },
      confirmButton('Mark fully paid', `Record ${money(inv.balance)} as received?`, () => send('/api/payment', { id: inv.id, amount: inv.balance }, 'Marked as paid. The agent updated the payment habit.'))));
}

function ownerPanel(inv) {
  const run = (decision, done, until) => send('/api/decide', { id: inv.id, decision, until }, done);
  const open = inv.balance > 0;
  const paused = open && inv.hold_until && inv.hold_until >= store.data.today;
  const controls = [
    inv.disputed || inv.needs_check || inv.needs_owner || inv.action === 'ESCALATE' ? decisionButtons(inv) : null,
    paused ? button('Resume reminders', () => run('resume', 'Reminders are on again.'), 'btn-small') : null,
    !paused && open && inv.action !== 'ESCALATE' ? dateAction('Pause', (until) => run('pause', `Paused until ${dateText(until)}.`, until), 'btn-small') : null,
    open && inv.action !== 'ESCALATE' ? dateAction('Give time', (until) => run('give_time', `Waiting until ${dateText(until)}.`, until), 'btn-small') : null,
  ].flat().filter(Boolean);
  const why = inv.needs_owner || inv.owner_note;
  if (!controls.length && !why) return null;
  return panel('Your controls',
    why ? h('p', { class: 'note' }, why) : null,
    h('div', { class: 'actions' }, controls),
    paused ? h('p', { class: 'hint' }, `Paused until ${dateText(inv.hold_until)}.`) : null);
}

function editPanel(inv) {
  const amount = h('input', { type: 'number', step: 'any', min: '1', value: inv.amount });
  const due = h('input', { type: 'date', value: inv.due_date });
  const save = async (e) => {
    e.preventDefault();
    await send('/api/invoice/edit', { id: inv.id, amount: Number(amount.value), due_date: due.value }, 'Invoice saved.');
  };
  return h('details', { class: 'panel' }, h('summary', {}, 'Edit or delete this invoice'),
    h('form', { class: 'form-grid', novalidate: true, onsubmit: save },
      field('Invoice amount (₹)', amount), field('Due date', due),
      h('div', { class: 'actions' }, h('button', { type: 'submit', class: 'btn' }, 'Save changes'),
        confirmButton('Delete invoice', `Delete ${inv.id}?`, async () => {
          if (await send('/api/invoice/delete', { id: inv.id }, `${inv.id} deleted.`)) location.hash = '#/invoices';
        }, 'btn-danger'))));
}

const TOOLS = { get_invoices: 'Looked at their bills', get_history: 'Read the history',
  get_payment_pattern: 'Checked how they pay', get_rules: 'Read your rules' };

// The AI agent picks its own tools; show each step, then what the rules allow.
function agentResult(found) {
  const steps = found.steps || [];
  const delay = (el, i) => { if (found.fresh) el.style.animationDelay = `${i * 450}ms`; else el.style.animation = 'none'; return el; };
  const out = [
    steps.length ? h('ol', { class: 'agent-steps' }, steps.map((s, i) => delay(h('li', { class: 'agent-step' },
      h('span', { class: 'agent-tool' }, TOOLS[s.tool] || s.tool), h('span', {}, s.summary)), i))) : null,
    delay(h('div', { class: 'stack agent-final' },
      found.available ? h('p', {}, `AI suggests ${LABEL[found.proposal] || found.proposal}. ${found.why || ''}`) : null,
      h('p', { class: found.available && found.accepted ? 'note ok' : 'note' },
        found.note || (found.available ? (found.accepted ? 'Allowed by the rules.' : 'The rules said no.') : 'No answer from the AI.'))), steps.length),
  ];
  found.fresh = false;
  return out;
}

function agentPanel(inv) {
  if (store.data.llm === 'off') {
    return h('p', { class: 'hint agent-off' }, 'AI agent is off. Add a free Groq key (GROQ_API_KEY) and restart to turn it on.');
  }
  const found = store.opinions[inv.id];
  const ask = async () => {
    store.opinions[inv.id] = { waiting: true };
    render();
    try {
      store.opinions[inv.id] = { ...(await api('/api/second-opinion', { id: inv.id })).opinion, fresh: true };
    } catch (e) {
      store.opinions[inv.id] = { available: false, note: e.message };
    }
    render();
  };
  const waiting = found && found.waiting;
  const go = button('Let the AI agent investigate', ask);
  go.disabled = Boolean(waiting);
  return panel('AI agent',
    waiting ? h('p', { class: 'muted', role: 'status' }, 'The AI agent is working. This can take some seconds.') : null,
    found && !waiting ? agentResult(found) : null,
    h('div', { class: 'actions' }, go),
    h('p', { class: 'hint' }, 'It picks what to read, then suggests. Your rules can say no. It changes no data.'));
}

function historyList(events) {
  if (!events || !events.length) return h('p', { class: 'muted' }, 'No history yet.');
  return h('ol', { class: 'log' }, [...events].sort((a, b) => b.date.localeCompare(a.date)).map((e) =>
    h('li', {}, h('span', { class: 'log-date' }, dateText(e.date)), h('span', {}, e.text))));
}

function detailView(id) {
  const inv = invoice(id);
  if (!inv) return [backButton(), pageHead('Invoice not found', `There is no invoice ${id}.`)];
  return [
    backButton(),
    h('header', { class: 'detail-head' },
      h('div', {},
        h('h1', { class: 'page-title', tabindex: '-1' }, inv.customer_name),
        h('p', { class: 'muted' }, `${inv.id}, due ${dateText(inv.due_date)}, ${dueText(inv).toLowerCase()}`),
        link(customerHref(inv.customer_id), 'text-link', 'Customer profile')),
      h('div', { class: 'detail-money' }, h('p', { class: 'big-money' }, money(inv.balance)), badge(inv.action))),
    store.notes[inv.id] ? h('p', { class: 'note ok', role: 'status' }, store.notes[inv.id]) : null,
    h('div', { class: 'detail-grid' },
      h('div', { class: 'col' },
        panel('Why the agent decided this',
          h('p', { class: 'reason' }, inv.reason),
          h('ul', { class: 'trace' }, (inv.trace || []).map(traceLine)),
          h('div', { class: 'next' }, h('p', { class: 'field-label' }, 'Next step'),
            h('p', {}, inv.next_text || 'No follow-up planned.'),
            inv.next_date ? h('p', { class: 'hint' }, `Check again on ${dateText(inv.next_date)}`) : null),
          h('p', { class: 'hint' }, `Priority ${inv.priority} of 100. Rule ${inv.rule}.`)),
        agentPanel(inv),
        panel('Facts', h('dl', { class: 'facts' },
          fact('Invoice amount', money(inv.amount)), fact('Already paid', money(inv.paid_amount)),
          fact('Usually pays', inv.avg_days_late ? `${plural(inv.avg_days_late, 'day')} late` : 'On time'),
          fact('Broken promises', inv.broken_promises), fact('Payment date', dateText(inv.promise_date)),
          fact('Last reminder', dateText(inv.last_reminder)), fact('Unanswered reminders', inv.reminders_sent || 0),
          inv.last_reply ? fact('Last reply', inv.last_reply) : null)),
        panel('History', historyList(inv.events))),
      h('div', { class: 'col' }, inv.ack ? panel('Answer to the customer', ackBlock(inv), h('p', { class: 'hint' }, 'Nothing is sent by this app. Send it yourself, then press Done.')) : null,
        draftPanel(inv), ownerPanel(inv), replyPanel(inv), moneyPanel(inv), editPanel(inv))),
  ];
}
