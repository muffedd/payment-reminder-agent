"""Local web server for the Payment Reminder Agent. Run: python server.py

It only listens on this computer (127.0.0.1) and never sends a message to anyone.
"""
import json
import math
import os
import re
import sys
import threading
import traceback
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

import agent
import csvio
import insights
import llm
import messages
import store

HOST = "127.0.0.1"
DEFAULT_TODAY = "2026-12-24"
ROOT = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ROOT, "web")
SAMPLE_CSV = os.path.join(ROOT, "samples", "invoices_sample.csv")
# Only these kinds of files inside web/ can be served.
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
MAX_BODY = 50_000            # bytes
MAX_IMPORT_BODY = 1_048_576  # bytes, for a CSV import
MAX_INVOICES = 1_000
MAX_REPLY = 1_000            # characters
LOCK = threading.Lock()      # one change to the data at a time


class BadInput(Exception):
    """The message is shown to the user."""


# ---------- input checks ----------

def parse_day(value, fallback=DEFAULT_TODAY):
    if value is None or value == "":
        value = fallback
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            day = date.fromisoformat(value)
            if 2000 <= day.year <= 2100:
                return day
        except ValueError:
            pass
    raise BadInput("Enter a real date as YYYY-MM-DD.")


def parse_amount(value):
    wrong = BadInput("Enter the amount as a number above 0.")
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise wrong
    try:
        amount = float(value)
    except (ValueError, OverflowError):
        raise wrong
    if not math.isfinite(amount) or round(amount, 2) <= 0 or amount > csvio.MAX_AMOUNT:
        raise wrong
    return tidy(amount)


def parse_int(value, name, low, high):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,4}", value):
        value = int(value)
    if type(value) is not int or not low <= value <= high:
        raise BadInput("%s must be a whole number from %d to %d." % (name, low, high))
    return value


def parse_text(value, name, limit, empty_ok=False, lines=False):
    """Clean text from the page. lines=True keeps line breaks."""
    if not isinstance(value, str):
        raise BadInput("%s must be text." % name)
    value = value.encode("utf-8", "replace").decode("utf-8")  # drop broken characters
    value = value.replace("\r\n", "\n").strip()
    if not lines:
        value = " ".join(value.split())
    value = "".join(c for c in value if c == "\n" or c >= " ")
    if not value and not empty_ok:
        raise BadInput("%s is empty." % name)
    if len(value) > limit:
        raise BadInput("%s is too long. Keep it under %d characters." % (name, limit))
    return value


def parse_language(value):
    if value not in ("en", "ta", "tl"):
        raise BadInput("Language must be en, ta or tl.")
    return value


def tidy(number):
    """6000.0 becomes 6000. Money is kept to 2 decimals."""
    number = round(number, 2)
    return int(number) if number == int(number) else number


def balance_of(invoice):
    return tidy(invoice["amount"] - invoice["paid_amount"])


def get_invoice(state, invoice_id):
    invoice = store.find_invoice(state, invoice_id)
    if invoice is None:
        raise BadInput("That invoice does not exist.")
    return invoice


def customer_of(state, invoice):
    return state["customers"][invoice["customer_id"]]


def decide(state, invoice, today):
    return agent.decide(invoice, customer_of(state, invoice), today, state["settings"])


# ---------- the page data ----------

def wa_link(text):
    """Opens WhatsApp with the text filled in. The owner picks the contact and sends."""
    return "https://wa.me/?text=" + quote(text, safe="") if text else None


def view(state, today):
    """Run the agent on every invoice and build the reply for the page."""
    business, overrides = state["business"], state["templates"]
    events = {}
    for entry in reversed(state["activity"]):
        events.setdefault(entry["invoice_id"], []).append(entry)

    rows, can_message = [], {}
    totals = {"GENTLE": 0, "FIRM": 0, "ESCALATE": 0, "SKIP": 0, "outstanding": 0, "overdue": 0}
    for invoice in state["invoices"]:
        customer = customer_of(state, invoice)
        decision = decide(state, invoice, today)
        text, source = messages.draft(business, customer, invoice, decision, overrides)
        balance = tidy(decision["balance"])
        action = decision["action"]

        totals[action] += 1
        totals["outstanding"] = tidy(totals["outstanding"] + balance)
        if decision["days_overdue"] > 0:
            totals["overdue"] = tidy(totals["overdue"] + balance)
        # An unread question blocks the reminder until you decide.
        if action in ("GENTLE", "FIRM") and not invoice["needs_owner"]:
            can_message.setdefault(invoice["customer_id"], []).append((invoice, decision))

        row = dict(invoice)  # ids, amounts, dates, flags, last_reply, needs_owner, ack
        approved_today = invoice["last_reminder"] == today.isoformat()
        row.update({key: decision[key] for key in (
            "action", "rule", "reason", "owner_note", "days_overdue",
            "trace", "priority", "next_date", "next_text")})
        row.update({
            "customer_name": customer["name"],
            "language": customer["language"],
            "avg_days_late": customer["avg_days_late"],
            "broken_promises": customer["broken_promises"],
            "balance": balance,
            "message": text,
            "message_source": source,
            "upi_link": messages.upi_link(business, invoice["id"], balance) if text else None,
            "wa_link": wa_link(text),
            "approved_today": approved_today,
            "approved_text": invoice["approved_text"] if approved_today else None,
            "approved_link": invoice["approved_link"] if approved_today else None,
            "approved_wa_link": wa_link(invoice["approved_text"]) if approved_today else None,
            "ack_wa_link": wa_link(invoice["ack"]),
            "handled_today": invoice["handled_on"] == today.isoformat(),
            "events": events.get(invoice["id"], [])[:50],
        })
        rows.append(row)

    ranked = sorted(rows, key=lambda r: (-r["priority"], r["id"]))
    queue = {
        "approve": [r["id"] for r in ranked
                    if r["action"] in ("GENTLE", "FIRM") and not r["needs_owner"]],
        "decide": [r["id"] for r in ranked if r["balance"] > 0 and (
            r["needs_owner"] or (r["action"] == "ESCALATE" and not r["handled_today"]))],
    }

    customers = []
    for customer_id, customer in state["customers"].items():
        own = [r for r in rows if r["customer_id"] == customer_id and r["balance"] > 0]
        info = {key: customer[key] for key in ("name", "language", "tone", "notes",
                                               "avg_days_late", "broken_promises", "paid_count")}
        late = [r for r in own if r["days_overdue"] > 0 and not r["disputed"] and not r["needs_check"]
                and not (r["hold_until"] and r["hold_until"] >= today.isoformat())]
        statement = messages.statement(business, customer, late, today)
        if statement:
            statement["wa_link"] = wa_link(statement["text"])
        passed = sum(1 for r in own if r["promise_date"] and r["promise_date"] < today.isoformat()
                     and r["promise_by"] != "owner")
        info["grade"], info["grade_why"] = insights.grade(customer, passed)
        info["statement"] = statement
        info.update({"id": customer_id, "open_count": len(own),
                     "outstanding": tidy(sum(r["balance"] for r in own)),
                     "overdue": tidy(sum(r["balance"] for r in own if r["days_overdue"] > 0))})
        customers.append(info)

    groups = []  # one message for a customer with 2 or more invoices to remind
    for customer_id, items in can_message.items():
        if len(items) < 2:
            continue
        customer = state["customers"][customer_id]
        both = messages.combined(business, customer, items, overrides)
        groups.append({"customer_id": customer_id, "customer_name": customer["name"],
                       "invoice_ids": [invoice["id"] for invoice, _ in items],
                       "message": both["text"], "upi_link": both["upi_link"],
                       "wa_link": wa_link(both["text"]), "total": tidy(both["total"])})

    return {"ok": True, "today": today.isoformat(), "business": business,
            "settings": state["settings"], "llm": llm.provider(), "totals": totals,
            "dashboard": insights.dashboard(rows, state["activity"], today),
            "templates": {"defaults": messages.DEFAULT_TEMPLATES, "custom": overrides},
            "invoices": rows, "customers": customers, "groups": groups, "queue": queue,
            "promises": insights.promises(rows, today),
            "summary": insights.summary(rows, queue, groups, totals["outstanding"], today),
            "activity": state["activity"][::-1][:100]}


def change(today, work):
    """Load, change, save under one lock. If work() raises, nothing is saved."""
    with LOCK:
        state = store.load()
        extra = work(state) or {}
        store.save(state)
    response = view(state, today)
    response.update(extra)
    return response


# ---------- actions ----------

def approve(body, today):
    ids = body["ids"] if "ids" in body else [body.get("id")]
    if (not isinstance(ids, list) or not 0 < len(ids) <= MAX_INVOICES
            or not all(isinstance(i, str) for i in ids)):
        raise BadInput("Choose at least one invoice to approve.")

    def work(state):
        picked = {}  # customer id -> [(invoice, decision)]
        for invoice_id in dict.fromkeys(ids):  # each id once
            invoice = get_invoice(state, invoice_id)
            decision = decide(state, invoice, today)
            if decision["action"] not in ("GENTLE", "FIRM"):
                raise BadInput("%s has no message to approve." % invoice_id)
            picked.setdefault(invoice["customer_id"], []).append((invoice, decision))

        business, overrides = state["business"], state["templates"]
        for customer_id, items in picked.items():
            customer = state["customers"][customer_id]
            # Keep the exact words you approved, so they are still there after a reload.
            if len(items) > 1:
                both = messages.combined(business, customer, items, overrides)
                drafts = [(both["text"], both["upi_link"])] * len(items)
            else:
                invoice, decision = items[0]
                text = messages.draft(business, customer, invoice, decision, overrides)[0]
                drafts = [(text, messages.upi_link(business, invoice["id"], decision["balance"]))]
            for (invoice, decision), (text, link) in zip(items, drafts):
                invoice.update(last_reminder=today.isoformat(),  # only a note; nothing is sent
                               reminders_sent=invoice["reminders_sent"] + 1,
                               approved_text=text, approved_link=link, needs_owner="")
                store.log(state, today, "approve", "You approved a %s reminder. The app sent nothing."
                          % decision["action"].lower(), invoice["id"], customer_id)
    return change(today, work)


def drop_approved(state, invoice):
    """Something changed, so the approved words are old. A shared message goes for all."""
    text = invoice["approved_text"]
    for other in state["invoices"]:
        if other is invoice or (text and other["approved_text"] == text):
            other.update(approved_text=None, approved_link=None)


OWNER_NOTES = {
    "DISPUTE": "The customer disputes this invoice. Talk to them.",
    "PAID_CLAIM": "The customer says they paid. Check your account.",
    "OTHER": "Read this reply and decide.",
}


def new_promise(customer, invoice, today, promised, by_owner=False):
    """Set a new payment date. A passed date counts as broken only if the customer gave it."""
    old = invoice["promise_date"]
    if old and old < today.isoformat() and invoice["promise_by"] != "owner":
        customer["broken_promises"] += 1
    invoice["promise_date"] = promised
    invoice["promise_by"] = "owner" if by_owner else None


def reply(body, today):
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise BadInput("Type the customer's reply first.")
    text = parse_text(text, "The reply", MAX_REPLY, lines=True)
    invoice_id = body.get("id")
    get_invoice(store.load(), invoice_id)       # fail early for a wrong id
    result = messages.read_reply(text, today)   # may call the AI, so do it outside the lock

    def work(state):
        invoice = get_invoice(state, invoice_id)
        kind, note = result["type"], "Customer replied: " + text[:200]
        drop_approved(state, invoice)
        invoice.update(last_reply=text, reminders_sent=0, ack=None)  # an answer restarts the count
        customer = customer_of(state, invoice)
        unclear = False
        if kind == "PROMISE":
            promised = result["promise_date"]
            # No clear date, or a date in the past: give it 3 days and tell the owner.
            unclear = result.get("unclear") or not promised or promised < today.isoformat()
            if not promised or promised < today.isoformat():
                promised = (today + timedelta(days=3)).isoformat()
            new_promise(customer, invoice, today, promised)
            result["promise_date"] = promised
            if not (invoice["disputed"] or invoice["needs_check"]):
                invoice["needs_owner"] = ("No clear date. I will check on %s."
                                          % messages.nice_date(promised)) if unclear else ""
        else:
            if kind == "DISPUTE":
                invoice["disputed"] = True
            elif kind == "PAID_CLAIM":
                invoice["needs_check"] = True  # a claim is never counted as money
            if balance_of(invoice) > 0:
                invoice["needs_owner"] = OWNER_NOTES[kind]
        if kind != "OTHER" and balance_of(invoice) > 0:  # a short answer for you to send
            date_to_confirm = None if unclear else result.get("promise_date")
            invoice["ack"] = messages.acknowledge(state["business"], customer, invoice, kind,
                                                  date_to_confirm)
        store.log(state, today, {"PROMISE": "promise", "DISPUTE": "dispute"}.get(kind, "reply"),
                  note, invoice_id, invoice["customer_id"])
        return {"reply_result": result}
    return change(today, work)


def record_payment(state, invoice, amount, today):
    """Add money to one invoice. When it is fully paid, learn how late the customer was."""
    balance = balance_of(invoice)
    if balance <= 0:
        raise BadInput("This invoice is already paid.")
    if amount > balance:
        raise BadInput("The payment is more than the balance of %s." % balance)
    customer_id = invoice["customer_id"]
    customer = state["customers"][customer_id]
    invoice["paid_amount"] = tidy(invoice["paid_amount"] + amount)
    drop_approved(state, invoice)
    invoice.update(reminders_sent=0, ack=None)
    if invoice["needs_check"]:
        invoice["needs_check"] = False
        invoice["needs_owner"] = OWNER_NOTES["DISPUTE"] if invoice["disputed"] else ""
    store.log(state, today, "payment", "Payment of ₹%s recorded." % amount,
              invoice["id"], customer_id, amount)

    if balance_of(invoice) <= 0:
        invoice.update(promise_date=None, promise_by=None, hold_until=None, disputed=False, needs_owner="")
        late = max(0, (today - date.fromisoformat(invoice["due_date"])).days)
        count = customer["paid_count"]
        customer["avg_days_late"] = round((customer["avg_days_late"] * count + late) / (count + 1))
        customer["paid_count"] = count + 1
        store.log(state, today, "learned", "Learned: %s now pays about %d days late."
                  % (customer["name"], customer["avg_days_late"]), invoice["id"], customer_id)


def payment(body, today):
    amount = parse_amount(body.get("amount"))
    return change(today, lambda state: record_payment(
        state, get_invoice(state, body.get("id")), amount, today))


def owner_decision(body, today):
    """The owner answers a question, or pauses an invoice."""
    choice = body.get("decision")
    until = None
    if choice in ("give_time", "pause"):
        until = parse_day(body.get("until"), fallback="")
        if until < today:
            raise BadInput("Pick today or a later date.")

    def work(state):
        invoice = get_invoice(state, body.get("id"))
        if choice == "confirm_paid":
            record_payment(state, invoice, balance_of(invoice), today)
            return
        if choice in ("resolve_dispute", "not_paid"):
            invoice["disputed" if choice == "resolve_dispute" else "needs_check"] = False
            if invoice["disputed"]:
                invoice["needs_owner"] = OWNER_NOTES["DISPUTE"]
            elif invoice["needs_check"]:
                invoice["needs_owner"] = OWNER_NOTES["PAID_CLAIM"]
            else:
                invoice["needs_owner"] = ""
            invoice["reminders_sent"] = 0
            text = ("You marked the dispute as solved." if choice == "resolve_dispute"
                    else "You checked: the money did not come.")
        elif choice == "give_time":
            new_promise(customer_of(state, invoice), invoice, today, until.isoformat(),
                        by_owner=True)
            invoice.update(needs_owner="", reminders_sent=0)
            drop_approved(state, invoice)
            text = "You gave time until %s." % until.isoformat()
        elif choice == "pause":
            invoice["hold_until"] = until.isoformat()
            invoice["needs_owner"] = ""
            text = "You paused reminders until %s." % until.isoformat()
        elif choice == "resume":
            invoice["hold_until"] = None
            text = "You started reminders again."
        elif choice == "ack_done":
            invoice["ack"] = None
            text = "You used the short answer to the customer."
        elif choice in ("called", "done"):
            invoice["handled_on"] = today.isoformat()  # leaves the decide list for today
            invoice["needs_owner"] = ""
            if choice == "called":
                invoice["last_reminder"] = today.isoformat()
            text = "You called the customer." if choice == "called" else "You marked this as handled."
        else:
            raise BadInput("Unknown decision.")
        store.log(state, today, "decide", text, invoice["id"], invoice["customer_id"])
    return change(today, work)


def next_number(ids, prefix):
    numbers = [int(i[len(prefix):]) for i in ids
               if i.startswith(prefix) and re.fullmatch(r"[0-9]{1,18}", i[len(prefix):])]
    return max(numbers, default=0) + 1


def free_number(number, used):
    """Skip numbers that are already taken. `used` holds lower-case invoice numbers."""
    while "inv-%03d" % number in used:
        number += 1
    return number


def find_customer(customers, name):
    for customer_id, customer in customers.items():
        if customer["name"].casefold() == name.casefold():
            return customer_id
    return None


def new_customer(customers, name, language):
    customer_id = "C%d" % next_number(customers, "C")
    customers[customer_id] = dict(store.CUSTOMER_DEFAULTS, name=name, language=language)
    return customer_id


def new_invoice(invoice_id, customer_id, amount, due_date, paid=0, promise=None):
    return dict(store.INVOICE_DEFAULTS, id=invoice_id, customer_id=customer_id, amount=amount,
                paid_amount=paid, due_date=due_date, promise_date=promise)


def add_invoice(body, today):
    name = parse_text(body.get("customer_name"), "Customer name", 60)
    language = parse_language(body.get("language") or "en")
    amount = parse_amount(body.get("amount"))
    due = parse_day(body.get("due_date"), fallback="").isoformat()
    wanted = parse_text(body.get("id") or "", "Invoice number", 30, empty_ok=True)
    if wanted and not csvio.ID_PATTERN.fullmatch(wanted):
        raise BadInput("Invoice number can use letters, numbers and - _ . /")

    def work(state):
        ids = [i["id"] for i in state["invoices"]]
        if len(ids) >= MAX_INVOICES:
            raise BadInput("The app is full (%d invoices)." % MAX_INVOICES)
        if wanted.lower() in [i.lower() for i in ids]:
            raise BadInput("Invoice %s already exists." % wanted)
        invoice_id = wanted or "INV-%03d" % free_number(next_number(ids, "INV-"),
                                                       {i.lower() for i in ids})
        customer_id = (find_customer(state["customers"], name)
                       or new_customer(state["customers"], name, language))
        state["invoices"].append(new_invoice(invoice_id, customer_id, amount, due))
        store.log(state, today, "invoice", "Invoice added: ₹%s, due %s." % (amount, due),
                  invoice_id, customer_id)
        return {"invoice_id": invoice_id}
    return change(today, work)


def edit_invoice(body, today):
    amount = parse_amount(body.get("amount"))
    due = parse_day(body.get("due_date"), fallback="").isoformat()

    def work(state):
        invoice = get_invoice(state, body.get("id"))
        if amount < invoice["paid_amount"]:
            raise BadInput("The amount cannot be less than the paid amount of %s." % invoice["paid_amount"])
        invoice.update(amount=amount, due_date=due)
        drop_approved(state, invoice)
        if balance_of(invoice) <= 0:
            invoice.update(promise_date=None, promise_by=None, hold_until=None, disputed=False,
                           needs_check=False, needs_owner="")
        store.log(state, today, "invoice", "Invoice changed: ₹%s, due %s." % (amount, due),
                  invoice["id"], invoice["customer_id"])
    return change(today, work)


def delete_invoice(body, today):
    def work(state):
        invoice = get_invoice(state, body.get("id"))
        drop_approved(state, invoice)
        state["invoices"].remove(invoice)
        for entry in state["activity"]:  # a new invoice with this number starts clean
            if entry["invoice_id"] == invoice["id"]:
                entry["invoice_id"] = None
        store.log(state, today, "invoice", "Invoice %s deleted." % invoice["id"],
                  None, invoice["customer_id"])
    return change(today, work)


def edit_customer(body, today):
    def work(state):
        customer_id = body.get("id")
        customer = state["customers"].get(customer_id) if isinstance(customer_id, str) else None
        if customer is None:
            raise BadInput("That customer does not exist.")
        new = dict(customer)
        if "name" in body:
            new["name"] = parse_text(body["name"], "Customer name", 60)
            if find_customer(state["customers"], new["name"]) not in (None, customer_id):
                raise BadInput("Another customer already has this name.")
        if "language" in body:
            new["language"] = parse_language(body["language"])
        if "tone" in body:
            if body["tone"] not in ("auto", "gentle", "firm"):
                raise BadInput("Tone must be auto, gentle or firm.")
            new["tone"] = body["tone"]
        if "notes" in body:
            new["notes"] = parse_text(body["notes"], "Notes", 500, empty_ok=True, lines=True)
        customer.update(new)
        store.log(state, today, "customer", "Profile changed: %s." % customer["name"],
                  None, customer_id)
    return change(today, work)


def save_settings(body, today):
    def work(state):
        business, settings = state["business"], state["settings"]
        if "business_name" in body:
            business["name"] = parse_text(body["business_name"], "Business name", 60)
        if "upi_id" in body:
            upi = parse_text(body["upi_id"], "UPI ID", 100)
            if not re.fullmatch(r"[A-Za-z0-9._-]{2,64}@[A-Za-z][A-Za-z0-9.-]{1,32}", upi):
                raise BadInput("Enter the UPI ID like name@bank.")
            business["upi_id"] = upi
        for key, label, high in (("min_gap_days", "Days between reminders", 365),
                                 ("escalate_after_days", "Escalate after days", 365),
                                 ("broken_limit", "Broken promise limit", 10),
                                 ("max_reminders", "Reminders with no answer", 10)):
            if key in body:
                settings[key] = parse_int(body[key], label, 1, high)
        store.log(state, today, "settings", "Settings changed.")
    return change(today, work)


def save_template(body, today):
    key = body.get("key")
    if not isinstance(key, str) or key not in messages.DEFAULT_TEMPLATES:
        raise BadInput("That message template does not exist.")
    text = parse_text(body.get("text"), "The template", 1000, empty_ok=True, lines=True)
    if text:
        problem = messages.check_template(text)
        if problem:
            raise BadInput(problem)

    def work(state):
        if text:
            state["templates"][key] = text
        else:
            state["templates"].pop(key, None)
        store.log(state, today, "template", "Template %s %s." % (key, "changed" if text else "reset"))
    return change(today, work)


def import_csv(body, today):
    mode, text = body.get("mode"), body.get("csv")
    if mode not in ("add", "replace"):
        raise BadInput("Choose add or replace.")
    if not isinstance(text, str) or not text.strip():
        raise BadInput("Choose a CSV file first.")
    rows, errors = csvio.parse_csv(text.encode("utf-8", "replace").decode("utf-8"))
    if errors:
        more = " (and %d more)" % (len(errors) - 5) if len(errors) > 5 else ""
        raise BadInput(" ".join(errors[:5]) + more + " Nothing was imported.")

    def work(state):
        replace = mode == "replace"
        old_customers = state["customers"]
        customers = {} if replace else old_customers
        invoices = [] if replace else state["invoices"]
        used = {i["id"].lower() for i in invoices}
        for row in rows:
            if row["invoice_id"].lower() in used:
                raise BadInput("Row %d: invoice %s already exists. Nothing was imported."
                               % (row["row"], row["invoice_id"]))
        if len(invoices) + len(rows) > MAX_INVOICES:
            raise BadInput("Too many invoices. The limit is %d." % MAX_INVOICES)
        used |= {row["invoice_id"].lower() for row in rows}
        number = next_number([i["id"] for i in invoices] + [r["invoice_id"] for r in rows], "INV-")

        for row in rows:
            customer_id = find_customer(customers, row["customer"])
            if customer_id is None:
                known = find_customer(old_customers, row["customer"])
                if known:  # replace mode: keep what the agent knows about this customer
                    customer_id = "C%d" % next_number(customers, "C")
                    customers[customer_id] = dict(old_customers[known])
                else:
                    customer_id = new_customer(customers, row["customer"], "en")
                if row["language"]:
                    customers[customer_id]["language"] = row["language"]
                if row["avg_days_late"] is not None:
                    customers[customer_id]["avg_days_late"] = row["avg_days_late"]
            invoice_id = row["invoice_id"]
            if not invoice_id:
                number = free_number(number, used)
                invoice_id, number = "INV-%03d" % number, number + 1
            invoices.append(new_invoice(invoice_id, customer_id, row["amount"], row["due_date"],
                                        row["paid_amount"], row["promise_date"]))
        state["customers"], state["invoices"] = customers, invoices
        if replace:
            state["activity"] = []
        store.log(state, today, "import", "Imported %d invoices from CSV (%s)." % (len(rows), mode))
        return {"imported": len(rows)}
    return change(today, work)


def second_opinion(body, today):
    with LOCK:
        state = store.load()
    invoice = get_invoice(state, body.get("id"))
    customer_id = invoice["customer_id"]
    own = [i for i in state["invoices"] if i["customer_id"] == customer_id]
    events = [e for e in state["activity"] if e["customer_id"] == customer_id]  # oldest first
    opinion = agent.investigate(invoice, customer_of(state, invoice), own, events, today,
                                state["settings"])
    return {"ok": True, "opinion": opinion}


def reset(body, today):
    with LOCK:
        state = store.reset()
    return view(state, today)


ACTIONS = {
    "/api/approve": approve, "/api/reply": reply, "/api/payment": payment,
    "/api/decide": owner_decision, "/api/invoice/add": add_invoice,
    "/api/invoice/edit": edit_invoice, "/api/invoice/delete": delete_invoice,
    "/api/customer/edit": edit_customer, "/api/settings": save_settings,
    "/api/template": save_template, "/api/import": import_csv,
    "/api/second-opinion": second_opinion, "/api/reset": reset,
}


# ---------- reads ----------

def current_state():
    with LOCK:
        return store.load()


def state_view(query):
    return view(current_state(), parse_day(query.get("today")))


def plan_view(query):
    today = parse_day(query.get("today"))
    days = parse_int(query.get("days", "14"), "Days", 1, 60)
    state = current_state()
    return {"ok": True, "plan": agent.plan(state["invoices"], state["customers"], today,
                                           days, state["settings"])}


def export_csv(query):
    """Return (file name, CSV bytes)."""
    today = parse_day(query.get("today"))
    kind = query.get("kind", "invoices")
    state = current_state()
    if kind == "invoices":
        columns = ["invoice_id", "customer", "language", "amount", "paid_amount", "balance",
                   "due_date", "days_overdue", "action", "reason", "promise_date",
                   "last_reminder", "avg_days_late"]
        rows = []
        for invoice in state["invoices"]:
            customer, decision = customer_of(state, invoice), decide(state, invoice, today)
            rows.append(dict(invoice, invoice_id=invoice["id"], customer=customer["name"],
                             language=customer["language"], balance=balance_of(invoice),
                             avg_days_late=customer["avg_days_late"], action=decision["action"],
                             reason=decision["reason"], days_overdue=decision["days_overdue"]))
    elif kind == "activity":
        columns = ["date", "type", "invoice_id", "customer", "text", "amount"]
        rows = [dict(e, customer=state["customers"].get(e["customer_id"], {}).get("name"))
                for e in state["activity"]]
    else:
        raise BadInput("Export kind must be invoices or activity.")
    # utf-8-sig adds a mark so that Excel shows Tamil correctly.
    return "%s-%s.csv" % (kind, today.isoformat()), csvio.to_csv(rows, columns).encode("utf-8-sig")


def sample_csv(query):
    with open(SAMPLE_CSV, "rb") as f:
        return "invoices_sample.csv", f.read()


GET_JSON = {"/api/state": state_view, "/api/plan": plan_view}
GET_FILES = {"/api/export": export_csv, "/api/sample.csv": sample_csv}


def web_file(path):
    """The file inside web/ for this URL path, or None."""
    name = unquote(path).lstrip("/") or "index.html"
    if "\\" in name or ":" in name or "\0" in name:
        return None
    root = os.path.realpath(WEB_DIR)
    full = os.path.realpath(os.path.join(root, name))
    if (full.startswith(root + os.sep) and os.path.splitext(full)[1] in TYPES
            and os.path.isfile(full)):
        return full
    return None


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    timeout = 15  # seconds; drop a stuck connection

    def send(self, status, body, content_type="application/json", download=None):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if download:
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % download)
        self.end_headers()
        self.wfile.write(body)

    def fail(self, status, message):
        self.send(status, {"ok": False, "error": message})

    def local_names(self):
        port = self.server.server_address[1]
        return ["127.0.0.1:%d" % port, "localhost:%d" % port]

    def run(self, work, respond=None):
        """Do the work and turn any problem into a clean error."""
        try:
            result = work()
            (respond or (lambda data: self.send(200, data)))(result)
        except BadInput as error:
            self.fail(400, str(error))
        except Exception:
            traceback.print_exc()
            self.fail(500, "Server error. See the terminal for details.")

    def do_GET(self):
        if self.headers.get("Host") not in self.local_names():
            return self.fail(403, "Open the app at http://127.0.0.1")
        url = urlsplit(self.path)
        query = {key: values[0] for key, values in parse_qs(url.query).items()}
        if url.path in GET_JSON:
            return self.run(lambda: GET_JSON[url.path](query))
        if url.path in GET_FILES:
            return self.run(lambda: GET_FILES[url.path](query),
                            lambda file: self.send(200, file[1], "text/csv", download=file[0]))
        full = web_file(url.path)
        if full is None:
            return self.fail(404, "Not found.")
        with open(full, "rb") as f:
            self.send(200, f.read(), TYPES[os.path.splitext(full)[1]])

    def read_body(self, limit):
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise BadInput("The request has no valid length.")
        if length < 0:
            raise BadInput("The request has no valid length.")
        if length > limit:
            left = min(length, 5_000_000)
            while left > 0:  # read and throw away, so the page can get the answer
                chunk = self.rfile.read(min(left, 65_536))
                if not chunk:
                    break
                left -= len(chunk)
            raise BadInput("The request is too big.")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError):
            raise BadInput("The request is not valid JSON.")
        if not isinstance(body, dict):
            raise BadInput("The request must be a JSON object.")
        return body

    def do_POST(self):
        # Stop other websites from changing the data through your browser.
        origin = self.headers.get("Origin")
        allowed = ["http://" + name for name in self.local_names()]
        content_type = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if (self.headers.get("Host") not in self.local_names()
                or (origin is not None and origin not in allowed)):
            return self.fail(403, "Request from another site is blocked.")
        if content_type != "application/json":
            return self.fail(400, "Send the request as application/json.")
        path = urlsplit(self.path).path
        action = ACTIONS.get(path)
        if action is None:
            return self.fail(404, "Not found.")

        def work():
            body = self.read_body(MAX_IMPORT_BODY if path == "/api/import" else MAX_BODY)
            return action(body, parse_day(body.get("today")))
        self.run(work)


class Server(ThreadingHTTPServer):
    request_queue_size = 50  # do not drop quick double clicks


def main():
    try:
        port = int(os.environ.get("PORT", "8000"))
        server = Server((HOST, port), Handler)
    except (ValueError, OverflowError, OSError) as error:
        sys.exit("Cannot start: %s. Set PORT to a free number, for example 8001." % error)
    print("Payment Reminder Agent: http://%s:%d  (AI: %s)" % (HOST, port, llm.provider()))
    print("Press Ctrl+C to stop. No message is ever sent.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
