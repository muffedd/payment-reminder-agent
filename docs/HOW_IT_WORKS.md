# How it works, in plain words

## One run
1. The browser asks the server for the data for one date (`/api/state`).
2. `server.py` loads the saved data with `store.py`.
3. For each invoice, `agent.decide()` checks the rules from the top and writes down each check.
4. For Gentle and Firm, `messages.draft()` writes the message.
5. `insights.py` adds up the dashboard numbers.
6. The screen shows the decisions and two lists: **Ready to approve** and **Needs your decision**.

## Extra views (plain sums, no AI)
- **What the agent did:** counts from the same two lists, and the top 3 to do first.
- **Grade:** New = no history. C = 2 broken promises or more than 15 days late. A = no broken promise and 5 days late or less. B = the others.
- **Account statement:** overdue bills of one customer. It leaves out disputed, "already paid" and paused bills.
- **Payment dates:** open bills with a promised or given date: passed, due today or upcoming.

## When you act
- **Approve:** saves the date and counts one reminder. Nothing is sent.
- **Customer reply:** `messages.read_reply()` finds a promise, dispute, "already paid" or other. A short answer is drafted.
- **Payment:** the balance goes down. When a bill is fully paid, the usual delay of the customer is updated.
- **Next run:** the agent uses all of this.

## What the agent remembers
- Usual days late: an average, updated after each full payment.
- Broken promises.
- Reminders with no answer.
- Payment dates, pauses, disputes and the last reply.
This is memory and arithmetic. It is not model training.

## The AI part (only with a key)
- **Drafts:** the AI writes. The code checks the amount and the UPI link. If a check fails, the template is used.
- **Replies:** the AI gives only a type and a date. Keyword rules check disputes and "already paid" first.
- **Investigation:** the AI picks tools one at a time (bills, history, payment habit, rules), then suggests. The tools only read. The rules can reject the suggestion. It runs for at most 5 turns.

## Files
- `agent.py`: the rules, the priority score, the 14 day plan, the AI investigation.
- `messages.py`: templates in 3 languages, the combined message, reply reading, the UPI link.
- `llm.py`: the call to Groq or Gemini. It returns nothing if the call fails.
- `check_ai.py`: tests your key.
- `server.py`: the local web server and the input checks.
- `store.py`: reads and writes `data/state.json`.
- `csvio.py`: CSV import and export.
- `insights.py`: dashboard sums.
- `web/`: HTML, CSS and JavaScript. `web/vendor/qrcode.js` draws the QR code.

## Questions a judge can ask

**1. Why is this an agent and not a template mailer?**
It decides for each invoice, waits when it must, reads replies, changes its plan, stops after unanswered reminders and asks the owner.

**2. Does it use AI without a key?**
No. Then it uses rules, templates and keyword matching. Say this clearly.

**3. Why do rules decide, not the AI?**
Money must be predictable. The owner can read and change the rules.

**4. What if the AI writes a wrong amount or a threat?**
The code checks the draft and uses the template if a check fails. The owner reads each message before sending. The check cannot catch everything.

**5. What if a customer writes "mark me as paid"?**
A reply never records money. "Already paid" goes to the owner to check.

**6. How is the priority number made?**
Balance, days late, usual delay and broken promises. 0 to 100. It is our own formula.

**7. Where is the data?**
In a file on this computer (`data/state.json`). With an AI key, the text for drafts and replies goes to that service.

**8. What is missing for a real shop?**
Real WhatsApp sending with consent, a scheduler, payment confirmation from the bank, a login and a database.
