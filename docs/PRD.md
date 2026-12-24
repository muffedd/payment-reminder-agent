# PRD: AI Payment Reminder Agent (Growathon 2026, use case #9)

## Problem and user
- Small shops and traders sell on credit and forget to follow up.
- User: a small Indian business owner with no accounts team.

## Pitch
- "An agent that decides who to remind, how, and when to stop and ask you."

## Goals
- Decide per invoice, with a reason that the owner can read.
- Draft messages in English, Tamil and Tanglish with a UPI link.
- Read replies and change the plan.
- Never send, never record money from a reply.
- Work with no API key.

## Not in scope
- Real sending, payment gateway, automatic payment check, scheduler, login, invoice OCR.

## Terms
- balance = amount - paid amount
- days overdue = today - due date
- broken promises = saved count, plus 1 if the customer's own date for this invoice passed
- payment date = a date from the customer's reply, or time that the owner gave

## Rules (in this order, first match wins)
| Rule | Condition | Action |
|---|---|---|
| 1 | balance is 0 | Skip |
| 11 | paused until today or later | Skip |
| 2 | disputed, or "already paid" not checked | Escalate |
| 3 | days overdue is 0 or less | Skip |
| 4 | payment date is today or later | Skip |
| 5 | days overdue over 30, or broken promises 2 or more | Escalate |
| 12 | 3 or more reminders with no answer, and 3 days passed | Escalate |
| 6 | last reminder less than 3 days ago | Skip |
| 7 | payment date passed | Firm |
| 8 | up to 7 days late and usual delay up to 15 | Gentle |
| 9 | up to 14 days late and usual delay up to 5 | Gentle |
| 10 | all other cases | Firm |

- After rules 7 to 10: one reminder with no answer changes Gentle to Firm. Then the customer's fixed tone applies.
- Settings can change 30, 2, 3 reminders and 3 days.

## Replies
| Type | Effect |
|---|---|
| Promise | Payment date set. No clear date: today + 3, and the owner is told. |
| Dispute | Escalate. |
| Already paid | Escalate. The owner checks. |
| Other | The owner reads it. No reminder until then. |

- Promise, dispute and "already paid" get a short drafted answer.

## Sample data (invented)
- 8 customers, 12 invoices, business "Demo Traders", UPI ID demo@upi.

## Acceptance checks on 24 December 2026, sample data, no key
1. First run: 3 Gentle, 3 Firm, 2 Escalate, 4 Skip. ₹75,200 to collect.
2. INV-008 and INV-012 give one combined message of ₹9,000.
3. INV-002 draft is in Tamil. Its link has am=12000.
4. Approve INV-002: it becomes Skip. Nothing is sent.
5. "I will pay on Friday" on INV-003: Skip until 25 Dec, with a drafted answer.
6. "Amount is wrong" on INV-004: Escalate, no reminder.
7. A part payment changes the balance, the link and the combined total.
8. A CSV with one wrong row imports nothing.

More checks are in `tests/`.
