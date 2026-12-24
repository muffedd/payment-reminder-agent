'use strict';
// Dashboard, 14 day plan and settings.

function bars(list) {
  const top = Math.max(1, ...list.map((x) => x.amount));
  return h('ul', { class: 'bars' }, list.map((x) => {
    const fill = h('span', { class: 'bar-fill' });
    fill.style.width = `${(x.amount / top) * 100}%`;
    return h('li', { class: 'bar' },
      h('span', { class: 'bar-label' }, x.label, x.count !== undefined ? h('span', { class: 'hint' }, plural(x.count, 'bill')) : null),
      h('span', { class: 'bar-track' }, fill),
      h('span', { class: 'bar-value' }, money(x.amount)));
  }));
}

function dashboardView() {
  const d = store.data.dashboard;
  return [
    pageHead('Dashboard', `As of ${dateText(store.data.today)}. Sample data includes example past payments.`),
    h('div', { class: 'stats' },
      stat('To collect', money(d.outstanding)), stat('Overdue', money(d.overdue), plural(d.overdue_count, 'bill')),
      stat('Recovered in 30 days', money(d.recovered_30d), d.recovered_sample ? `Includes sample history: ${money(d.recovered_sample)}` : 'Payments recorded here'),
      stat('Needs your decision', store.data.queue.decide.length)),
    h('div', { class: 'detail-grid' },
      h('div', { class: 'col' },
        panel('How old the money is', bars(d.ageing)),
        panel('When money may arrive', bars(d.expected),
          h('p', { class: 'hint' }, 'An estimate from promised dates and past delay. It is not a guarantee.'))),
      h('div', { class: 'col' },
        panel('Highest risk first', h('ul', { class: 'rows' }, d.top_risk.map(invoice).filter(Boolean).map(invoiceRow))),
        promisePanel())),
  ];
}

async function fillPlan() {
  const box = $('plan');
  try {
    const { plan } = await api('/api/plan?days=14&today=' + encodeURIComponent(todayValue()));
    box.replaceChildren(...plan.map((day) => h('li', { class: 'day' + (day.items.length ? '' : ' is-quiet') },
      h('p', { class: 'day-date' }, dateText(day.date)),
      day.items.length
        ? h('ul', { class: 'day-items' }, day.items.map((item) => h('li', {},
          badge(item.action), link(invoiceHref(item.id), 'text-link', `${item.customer_name}, ${item.id}`), h('span', { class: 'hint' }, item.reason))))
        : h('p', { class: 'hint' }, 'Nothing to do.'))));
  } catch (e) {
    box.replaceChildren(h('li', { class: 'note' }, e.message));
  }
}

const planView = () => [
  pageHead('Next 14 days', 'What the agent will do if nobody pays or replies, and you approve each draft on its day.'),
  h('ol', { class: 'plan', id: 'plan' }, h('li', { class: 'muted' }, 'Working out the plan.')),
];

const PLACEHOLDERS = ['customer', 'invoice', 'balance', 'due_date', 'business', 'link'];
function templateProblem(text) {
  if (!text.trim()) return '';
  if (!text.includes('{balance}') || !text.includes('{link}')) return 'The message must contain {balance} and {link}.';
  const unknown = (text.match(/\{[^{}]*\}/g) || []).find((m) => !PLACEHOLDERS.includes(m.slice(1, -1)));
  return unknown ? `${unknown} is not a known placeholder.` : '';
}

function templateEditor(key) {
  const [lang, tone] = key.split('.');
  const { defaults, custom } = store.data.templates;
  const box = h('textarea', { rows: '8', lang: lang === 'ta' ? 'ta' : 'en', 'aria-label': `${LANG[lang]} ${tone} message`, maxlength: '1000' });
  box.value = custom[key] || defaults[key] || '';
  const problem = h('p', { class: 'note', hidden: true });
  const save = button('Save message', () => send('/api/template', { key, text: box.value }, 'Message saved.'));
  box.addEventListener('input', () => {
    const text = templateProblem(box.value);
    problem.textContent = text;
    problem.hidden = !text;
    save.disabled = Boolean(text);
  });
  return h('details', { class: 'template' },
    h('summary', {}, `${LANG[lang]}, ${tone}`, custom[key] ? h('span', { class: 'tag' }, 'Your version') : null),
    box, problem,
    h('div', { class: 'actions' }, save,
      custom[key] ? button('Use the default', () => send('/api/template', { key, text: '' }, 'Default message restored.')) : null));
}

function settingsView() {
  const { business, settings, templates } = store.data;
  const name = h('input', { type: 'text', value: business.name, maxlength: '60' });
  const upi = h('input', { type: 'text', value: business.upi_id, maxlength: '60', autocomplete: 'off', spellcheck: 'false' });
  const gap = h('input', { type: 'number', min: '1', max: '365', value: settings.min_gap_days });
  const late = h('input', { type: 'number', min: '1', max: '365', value: settings.escalate_after_days });
  const broken = h('input', { type: 'number', min: '1', max: '10', value: settings.broken_limit });
  const tries = h('input', { type: 'number', min: '1', max: '10', value: settings.max_reminders ?? 3 });
  const save = async (e) => {
    e.preventDefault();
    await send('/api/settings', { business_name: name.value.trim(), upi_id: upi.value.trim(), min_gap_days: Number(gap.value), escalate_after_days: Number(late.value), broken_limit: Number(broken.value), max_reminders: Number(tries.value) }, 'Settings saved.');
  };
  return [
    pageHead('Settings', 'Your business, your rules and your words.'),
    h('div', { class: 'detail-grid' },
      h('div', { class: 'col' },
        panel('Business and rules', h('form', { class: 'stack', novalidate: true, onsubmit: save },
          field('Business name', name),
          field('UPI ID for payments', upi, 'Put your own ID to test the QR with your phone. demo@upi is not real.'),
          field('Days between reminders', gap), field('Ask you after this many days overdue', late), field('Broken promises before asking you', broken),
          field('Reminders with no answer before asking you', tries),
          h('div', { class: 'actions' }, h('button', { type: 'submit', class: 'btn btn-primary' }, 'Save settings')))),
        panel('Demo data', h('p', { class: 'muted' }, 'Put back the sample invoices and remove all your changes.'),
          h('div', { class: 'actions' }, confirmButton('Reset demo data', 'Remove all changes?', async () => {
            if (!await send('/api/reset', {}, 'Demo data is back.')) return;
            Object.assign(store, { ran: false, notes: {}, replyText: {}, opinions: {} });
            location.hash = '#/today';
            render();
          }, 'btn-danger')))),
      h('div', { class: 'col' },
        panel('Message templates',
          h('p', { class: 'muted' }, 'Placeholders: {customer} {invoice} {balance} {due_date} {business} {link}'),
          Object.keys(templates.defaults).map(templateEditor)))),
  ];
}
