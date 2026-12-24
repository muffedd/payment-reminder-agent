"""Numbers for the dashboard. Plain sums, no AI."""
from datetime import date, timedelta

import messages

AGEING = [("Not due", 0), ("1-7 days", 7), ("8-14 days", 14), ("15-30 days", 30),
          ("Over 30 days", None)]


def _add(total, amount):
    return round(total + amount, 2)


def _expected_bucket(invoice, today):
    """Estimate only: the promised date, else due date + the customer's usual delay."""
    if (invoice["disputed"] or invoice["needs_check"] or invoice["needs_owner"]
            or invoice["action"] == "ESCALATE"):
        return "Needs your action"
    if invoice["promise_date"]:
        when = date.fromisoformat(invoice["promise_date"])
    else:
        when = date.fromisoformat(invoice["due_date"]) + timedelta(days=invoice["avg_days_late"])
    days = (when - today).days
    if days < 0 or days > 30:  # the date is past (we cannot guess) or far away
        return "Later / unsure"
    return "Next 7 days" if days <= 7 else "8-30 days"


def grade(customer, passed=0):
    """Payment habit as a letter, and the plain reason for it."""
    late, broken, paid = customer["avg_days_late"], customer["broken_promises"], customer["paid_count"]
    if not paid and not late and not broken and not passed:
        return "New", "No payment history yet."
    habit = "Usually pays %d %s late" % (late, "day" if late == 1 else "days") if late else "Usually pays on time"
    missed = "%d broken %s" % (broken, "promise" if broken == 1 else "promises") if broken else "no broken promises"
    why = "%s, with %s." % (habit, missed)
    if passed:  # an open promise date that went by is not yet in "broken_promises"
        why += " %d payment %s passed with no payment." % (passed, "date" if passed == 1 else "dates")
    if broken >= 2 or late > 15:
        return "C", why
    return ("A" if not broken and not passed and late <= 5 else "B"), why


def promises(invoices, today):
    """Payment dates on open invoices, soonest first. by = who gave the date."""
    now = today.isoformat()
    found = []
    for invoice in invoices:
        when = invoice["promise_date"]
        if when and invoice["balance"] > 0:
            status = "passed" if when < now else "due today" if when == now else "upcoming"
            found.append({"invoice_id": invoice["id"], "customer_id": invoice["customer_id"],
                          "customer_name": invoice["customer_name"], "amount": invoice["balance"],
                          "date": when, "by": "owner" if invoice["promise_by"] == "owner" else "customer",
                          "status": status})
    return sorted(found, key=lambda p: (p["date"], p["invoice_id"]))


def _rupees(amount):
    return "₹" + messages.inr(amount)


def summary(invoices, queue, groups, to_collect, today):
    """A short report for the owner. Same counts as the lists on the screen."""
    by_id = {i["id"]: i for i in invoices}
    grouped = {invoice_id for g in groups for invoice_id in g["invoice_ids"]}
    drafted = len(groups) + sum(1 for i in queue["approve"] if i not in grouped)
    waiting = len(queue["decide"])
    held = sum(1 for i in invoices if i["action"] == "SKIP" and not i["approved_today"])
    approved = sum(1 for i in invoices if i["approved_today"])
    needs_amount = 0
    for invoice_id in queue["decide"]:
        needs_amount = _add(needs_amount, by_id[invoice_id]["balance"])
    top = sorted((by_id[i] for i in queue["approve"] + queue["decide"]), key=lambda i: -i["priority"])[:3]

    lines = ["Agent report, %s" % messages.nice_date(today.isoformat()),
             "To collect: %s" % _rupees(to_collect),
             "Messages ready for you to approve: %d" % drafted]
    if approved:
        lines.append("Invoices you approved today: %d" % approved)
    lines.append("Invoices that need your decision: %d (%s)" % (waiting, _rupees(needs_amount)))
    lines.append("Invoices not messaged: %d" % held)
    if top:
        lines.append("Do these first:")
        for number, i in enumerate(top, 1):
            lines.append("%d. %s, %s, %s: %s" % (number, i["customer_name"], i["id"],
                                                 _rupees(i["balance"]), i["needs_owner"] or i["reason"]))
    lines.append("Nothing was sent by the app.")
    return {"drafted": drafted, "waiting": waiting, "held": held, "to_collect": to_collect,
            "needs_owner_amount": needs_amount, "text": "\n".join(lines)}


def dashboard(invoices, activity, today):
    ageing = [{"label": label, "amount": 0, "count": 0} for label, _ in AGEING]
    expected = {"Next 7 days": 0, "8-30 days": 0, "Needs your action": 0, "Later / unsure": 0}
    outstanding = overdue = recovered = sample = 0
    overdue_count = 0
    unpaid = [i for i in invoices if i["balance"] > 0]

    for invoice in unpaid:
        balance, days = invoice["balance"], invoice["days_overdue"]
        outstanding = _add(outstanding, balance)
        if days > 0:
            overdue = _add(overdue, balance)
            overdue_count += 1
        for bucket, (_, limit) in zip(ageing, AGEING):
            if limit is None or days <= limit:
                bucket["amount"] = _add(bucket["amount"], balance)
                bucket["count"] += 1
                break
        label = _expected_bucket(invoice, today)
        expected[label] = _add(expected[label], balance)

    since = (today - timedelta(days=30)).isoformat()
    for entry in activity:
        if entry["type"] == "payment" and since < entry["date"] <= today.isoformat():
            recovered = _add(recovered, entry["amount"] or 0)
            if entry.get("sample"):  # made-up history from seed.json
                sample = _add(sample, entry["amount"] or 0)

    top = sorted(unpaid, key=lambda i: (-i["priority"], i["id"]))[:5]
    return {"outstanding": outstanding, "overdue": overdue, "overdue_count": overdue_count,
            "recovered_30d": recovered, "recovered_sample": sample, "ageing": ageing,
            "expected": [{"label": k, "amount": v} for k, v in expected.items()],
            "top_risk": [i["id"] for i in top]}
