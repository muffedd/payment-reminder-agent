# AI Payment Reminder Agent

Growathon 2026, use case #9. An agent that decides who to remind, how, and when to stop and ask you.

## Problem
- Small shops sell on credit and miss follow-ups.
- Or they send the same hard message to all. Good customers get upset.

## Solution
- The agent checks each invoice, the payment history and the customer's replies.
- It chooses one action: **Gentle**, **Firm**, **Escalate** (you handle it) or **Skip** (wait).
- It shows each check that it made, and the reason.
- It writes a reminder in English, Tamil or Tanglish, with a UPI link and QR code.
- **The app never sends anything.** You approve, then you send it yourself.

## How the agent works

```
observe  ->  decide       ->  act           ->  listen          ->  remember
invoice +    one action +     draft message     customer reply      promise, dispute,
history      reason           (you approve)     or payment          reminders, habit
   ^                                                                      |
   +-------------------------------- next run ----------------------------+
```

- Plain rules decide the action and the money (`agent.py`).
- AI is optional. With a free key it writes drafts, reads replies and investigates one invoice with tools.
- The code checks the AI. A bad draft is replaced by a template. The rules can reject the AI's advice.

## What you can do
- **Today:** run the agent, read "What the agent did" (with **Copy report**), see "Do these first" and "Not messaged, and why", approve messages, answer questions.
- **Invoices:** search, filter, sort, add, edit, delete, import CSV, export CSV.
- **Invoice page:** reason, checks, draft, QR, WhatsApp link, reply box, answer to the customer, payments, pause, give time.
- **Customers:** language, tone, notes, payment habit and a grade (A, B, C or New) with the reason.
- **Account statement:** all overdue bills of one customer, one total, UPI QR, copy, WhatsApp link, print.
- **Payment dates:** on the Dashboard, the dates that customers promised or that you gave.
- **One message for one customer:** two or more unpaid bills go in one message with one total.
- **Dashboard:** overdue money, age of money, expected money (an estimate), highest risk.
- **Plan:** the next 14 days if nobody pays or replies.
- **Activity:** a log of each step.
- **Settings:** business name, UPI ID, rule limits, message templates, reset.

## Decision rules
Checked in this order. The first match wins.

| Rule | If | Action |
|---|---|---|
| 1 | Nothing left to pay | Skip |
| 11 | You paused the invoice | Skip |
| 2 | Disputed, or the customer says "already paid" | Escalate |
| 3 | Not late yet | Skip |
| 4 | The payment date is today or later | Skip |
| 5 | More than 30 days late, or 2 broken promises | Escalate |
| 12 | 3 reminders with no answer | Escalate |
| 6 | Reminded less than 3 days ago | Skip |
| 7 | The payment date passed | Firm |
| 8 | Up to 7 days late, usual delay 15 days or less | Gentle |
| 9 | Up to 14 days late, usual delay 5 days or less | Gentle |
| 10 | All other cases | Firm |

- One reminder with no answer changes Gentle to Firm.
- You can set a customer to always Gentle or always Firm. It does not change Skip or Escalate.
- You can change the limits 30, 2, 3 reminders and 3 days in **Settings**.

## Payment grade
- **New:** no payment history.
- **C:** 2 or more broken promises, or usually more than 15 days late.
- **A:** no broken promise and usually 5 days late or less.
- **B:** all other customers.

The grade is information for you. It does not change the decision rules.

## Run it on Windows
1. Install Python 3.9 or newer. Select "Add Python to PATH".
2. Unzip the folder. Open a terminal in it.
3. Run `python server.py`
4. Open http://127.0.0.1:8000
5. Press **Run agent**.

No `pip install` is necessary. No API key is necessary. If port 8000 is busy, set `PORT` to 8001.

### Optional: use AI
Get a free key from Groq (console.groq.com) or Google AI Studio (aistudio.google.com).
Set it, test it, then start the app in the same window.

PowerShell:
```
$env:GROQ_API_KEY="your-key"
python check_ai.py
python server.py
```

Command Prompt:
```
set GROQ_API_KEY=your-key
python check_ai.py
python server.py
```

- For Gemini, use `GEMINI_API_KEY`. If both are set, Groq is used.
- The app does not read a `.env` file.
- With a key, customer names, amounts, the UPI link and replies go to that AI service.

## Your own invoices (CSV)
- Necessary columns: `customer`, `amount`, `due_date`.
- Optional: `invoice_id`, `paid_amount`, `language` (en, ta, tl), `promise_date`, `avg_days_late`.
- Dates: `2026-12-20`, `20-12-2026` or `20/12/26`.
- If one row is wrong, nothing is imported. The app tells you which row.
- Example: `samples/invoices_sample.csv`.

## Tests
```
python -m unittest discover -s tests
```
The tests use no API key and a temporary copy of the data. AI paths use a fake AI.

## Files
| File | What it does |
|---|---|
| `agent.py` | Decisions, priority, 14 day plan, AI investigation |
| `messages.py` | Templates, combined message, reply reading, UPI link |
| `llm.py` | Calls to Groq or Gemini |
| `server.py` | Local web server and API |
| `store.py`, `data/seed.json` | Saved data and sample data |
| `csvio.py` | CSV import and export |
| `insights.py` | Dashboard numbers |
| `web/` | The screen |

More: `docs/HOW_IT_WORKS.md`.

## Limits (honest list)
- The sample customers, past payments and UPI ID `demo@upi` are invented. They are not real.
- The app does not send WhatsApp, SMS or email. It does not take payments.
- **Open in WhatsApp** opens WhatsApp with the text. Then the text goes to WhatsApp. You pick the contact and send.
- The agent runs when you open the page or press the button. There is no scheduler.
- The rule limits are our own choice, not research.
- The screen is not yet seen in a real browser. It had only an approximate picture render.
- No live AI call is tested with a real key.
- Not run on Windows. Tested with Python 3.13 on Linux.
- The statement print view is not yet tried in a real browser.
- The QR code is not yet scanned with a phone. The WhatsApp link is not tried.
- UPI links can fail to open on a laptop or in some chat apps.
- Tamil and Tanglish need a check by a native reader.
- Reply reading can misread a sentence. Read the reply yourself too.
- The check of AI messages cannot catch every wrong sentence. Read each draft.
- "Expected money" is an estimate, not a promise.
- It is for one user on one computer. There is no login.

## Open source and help used
- No Python packages. Python standard library, plain HTML, CSS and JavaScript.
- QR code: `qrcode-generator` by Kazuhiko Arase (MIT licence), in `web/vendor/qrcode.js`. "QR Code" is a registered trademark of DENSO WAVE.
- Fonts: Geist and Noto Sans Tamil from Google Fonts (system fonts if offline).
- Written with AI coding help (Claude).
