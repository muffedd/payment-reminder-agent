"""Read and write CSV files."""
import csv
import io
import math
import re
from datetime import date

REQUIRED = ["customer", "amount", "due_date"]
OPTIONAL = ["invoice_id", "paid_amount", "language", "promise_date", "avg_days_late"]
# Other names a shop's own file may use for the customer column, best first.
CUSTOMER_ALIASES = ["customer_name", "party_name", "name"]
MAX_ROWS = 500
MAX_AMOUNT = 1_000_000_000
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,29}")
LANGUAGES = {"en": "en", "english": "en", "ta": "ta", "tamil": "ta", "tl": "tl", "tanglish": "tl"}


def parse_money(text):
    """'12,500' or '₹12500' or 'Rs. 12500' -> 12500. None if it is not money."""
    text = re.sub(r"^(₹|rs\.?|inr)", "", text.strip(), flags=re.I)
    text = text.replace(",", "").strip()
    if not re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", text):
        return None
    number = float(text)
    if not math.isfinite(number) or number > MAX_AMOUNT:
        return None
    return int(number) if number == int(number) else number


def parse_date(text):
    """YYYY-MM-DD, DD-MM-YYYY or DD/MM/YYYY (year 2026 or 26) -> 'YYYY-MM-DD'. None if wrong."""
    text = text.strip()
    match = re.fullmatch(r"([0-9]{4})-([0-9]{1,2})-([0-9]{1,2})", text)
    if match:
        year, month, day = match.groups()
    else:
        match = re.fullmatch(r"([0-9]{1,2})([-/])([0-9]{1,2})\2([0-9]{4}|[0-9]{2})", text)
        if not match:
            return None
        day, _, month, year = match.groups()
        if len(year) == 2:
            year = "20" + year
    try:
        value = date(int(year), int(month), int(day))
    except ValueError:
        return None
    return value.isoformat() if 2000 <= value.year <= 2100 else None


def _read_row(cells, number, errors):
    """Check one row. Problems go into `errors`."""
    def problem(text):
        errors.append("Row %d: %s" % (number, text))

    row = {"row": number, "customer": " ".join(cells.get("customer", "").split()),
           "invoice_id": cells.get("invoice_id", ""), "paid_amount": 0,
           "language": None, "promise_date": None, "avg_days_late": None}
    if not row["customer"]:
        problem("customer is empty.")
    elif len(row["customer"]) > 60 or not row["customer"].isprintable():
        problem("customer name must be normal text, 60 characters or fewer.")

    row["amount"] = parse_money(cells.get("amount", ""))
    if not row["amount"]:
        problem("amount must be a number above 0.")
    row["due_date"] = parse_date(cells.get("due_date", ""))
    if not row["due_date"]:
        problem("due_date must be a real date: YYYY-MM-DD or DD-MM-YYYY.")

    if row["invoice_id"] and not ID_PATTERN.fullmatch(row["invoice_id"]):
        problem("invoice_id can use letters, numbers and - _ . / (30 or fewer).")
    if cells.get("paid_amount"):
        row["paid_amount"] = parse_money(cells["paid_amount"])
        if row["paid_amount"] is None:
            problem("paid_amount must be a number, 0 or more.")
        elif row["amount"] and row["paid_amount"] > row["amount"]:
            problem("paid_amount is more than amount.")
    if cells.get("language"):
        row["language"] = LANGUAGES.get(cells["language"].lower())
        if not row["language"]:
            problem("language must be en, ta or tl.")
    if cells.get("promise_date"):
        row["promise_date"] = parse_date(cells["promise_date"])
        if not row["promise_date"]:
            problem("promise_date must be a real date.")
    if cells.get("avg_days_late"):
        text = cells["avg_days_late"]
        if re.fullmatch(r"[0-9]{1,3}", text) and int(text) <= 365:
            row["avg_days_late"] = int(text)
        else:
            problem("avg_days_late must be a whole number from 0 to 365.")
    return row


def parse_csv(text):
    """Return (rows, errors). If there is any error, the caller imports nothing."""
    rows, errors, seen = [], [], set()
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""))
    try:
        header = [h.strip().lower().replace(" ", "_") for h in next(reader, [])]
        if "customer" not in header:
            for alias in CUSTOMER_ALIASES:
                if alias in header:
                    header[header.index(alias)] = "customer"
                    break
        missing = [name for name in REQUIRED if name not in header]
        if missing:
            return [], ["The first line must name the columns. Missing: %s." % ", ".join(missing)]
        repeated = sorted({h for h in header if h in REQUIRED + OPTIONAL and header.count(h) > 1})
        if repeated:
            return [], ["A column is there two times: %s." % ", ".join(repeated)]
        for number, values in enumerate(reader, start=2):
            if not any(v.strip() for v in values):
                continue  # empty line
            if len(rows) >= MAX_ROWS:
                return [], ["Too many rows. The limit is %d." % MAX_ROWS]
            if any(v.strip() for v in values[len(header):]):
                # Often an amount like 12,500 without quotes. It would import as 12.
                errors.append('Row %d: too many values. Put quotes around amounts with commas, '
                              'like "12,500".' % number)
            row = _read_row({h: v.strip() for h, v in zip(header, values)}, number, errors)
            key = row["invoice_id"].lower()
            if key and key in seen:
                errors.append("Row %d: invoice_id %s is in the file two times." % (number, key.upper()))
            seen.add(key)
            rows.append(row)
    except csv.Error:
        return [], ["This file is not a valid CSV file."]
    if not rows and not errors:
        errors.append("The file has no invoice rows.")
    return ([], errors) if errors else (rows, [])


def _safe(value):
    """Excel runs a cell that starts with = + - @ as a formula. A quote stops that."""
    if value is None:
        return ""
    if isinstance(value, str) and value.lstrip(" ")[:1] in ("=", "+", "-", "@", "\t", "\r", "\n"):
        return "'" + value
    return value


def to_csv(rows, columns):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_safe(row.get(column)) for column in columns])
    return out.getvalue()
