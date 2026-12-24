"""Small JSON file storage. seed.json is the start data, state.json is the working copy."""
import json
import os
import threading

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SEED_FILE = os.path.join(DATA_DIR, "seed.json")
STATE_FILE = os.path.join(DATA_DIR, "state.json")
# Only one thread reads or writes the file at a time. RLock: load() may call reset().
FILE_LOCK = threading.RLock()

MAX_ACTIVITY = 500
DEFAULT_SETTINGS = {"min_gap_days": 3, "escalate_after_days": 30, "broken_limit": 2,
                    "max_reminders": 3}
CUSTOMER_DEFAULTS = {"language": "en", "avg_days_late": 0, "broken_promises": 0,
                     "paid_count": 0, "tone": "auto", "notes": ""}
INVOICE_DEFAULTS = {"paid_amount": 0, "promise_date": None, "promise_by": None, "last_reminder": None,
                    "hold_until": None, "disputed": False, "needs_check": False,
                    "last_reply": None, "needs_owner": "", "handled_on": None,
                    "reminders_sent": 0, "ack": None, "approved_text": None, "approved_link": None}


def _fill(record, defaults):
    for key, value in defaults.items():
        record.setdefault(key, value)


def fill_defaults(state):
    """An old state.json has no new keys. Add them, so it still works."""
    state.setdefault("business", {"name": "Demo Traders", "upi_id": "demo@upi"})
    _fill(state.setdefault("settings", {}), DEFAULT_SETTINGS)
    state.setdefault("templates", {})
    state.setdefault("activity", [])
    for customer in state.setdefault("customers", {}).values():
        _fill(customer, CUSTOMER_DEFAULTS)
    for invoice in state.setdefault("invoices", []):
        _fill(invoice, INVOICE_DEFAULTS)
    return state


def _read(path):
    with open(path, encoding="utf-8") as f:
        return fill_defaults(json.load(f))


def save(state):
    # Write a temp file first, then swap it in. A crash cannot leave half a file.
    temp = STATE_FILE + ".tmp"
    with FILE_LOCK:
        with open(temp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(temp, STATE_FILE)


def reset():
    """Copy the start data over the working copy."""
    with FILE_LOCK:
        state = _read(SEED_FILE)
        save(state)
        return state


def load():
    with FILE_LOCK:
        if not os.path.exists(STATE_FILE):
            return reset()
        return _read(STATE_FILE)


def find_invoice(state, invoice_id):
    for invoice in state["invoices"]:
        if invoice["id"] == invoice_id:
            return invoice
    return None


def log(state, today, kind, text, invoice_id=None, customer_id=None, amount=None):
    """Add one line to the activity log (newest last)."""
    state["activity"].append({"date": today.isoformat(), "invoice_id": invoice_id,
                              "customer_id": customer_id, "type": kind,
                              "text": text, "amount": amount})
    del state["activity"][:-MAX_ACTIVITY]
