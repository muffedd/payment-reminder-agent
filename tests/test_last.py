"""Last pass: no invented history, owner-given time, and a shop's own CSV headers."""
import unittest
from datetime import date

import agent
import csvio
import server


def invoice(**more):
    return dict({"id": "INV-1", "amount": 1000, "paid_amount": 0, "due_date": "2026-12-20"}, **more)


class LastPass(unittest.TestCase):
    def test_new_customer_has_no_invented_history(self):
        new = {"name": "New Shop", "avg_days_late": 0, "paid_count": 0}
        d = agent.decide(invoice(), new, date(2026, 12, 24))
        self.assertEqual((d["action"], d["rule"]), ("GENTLE", 8))
        text = d["reason"] + " ".join(t["detail"] for t in d["trace"])
        self.assertIn("No payment history yet.", text)
        self.assertNotIn("0 days late", text)
        known = dict(new, paid_count=2)
        self.assertIn("Usually 0 days late", agent.decide(invoice(), known, date(2026, 12, 24))["reason"])

    def test_owner_date_is_not_a_broken_promise(self):
        customer = {"name": "A", "broken_promises": 0, "avg_days_late": 2, "paid_count": 3}
        row = invoice(promise_date=None, promise_by=None)
        server.new_promise(customer, row, date(2026, 12, 24), "2026-12-26", by_owner=True)
        d = agent.decide(row, customer, date(2026, 12, 28))
        self.assertEqual(d["action"], "FIRM")
        self.assertIn("time you gave", d["reason"])
        self.assertNotIn("promise", d["reason"].lower())
        server.new_promise(customer, row, date(2026, 12, 28), "2026-12-30")   # customer's own date
        self.assertEqual((customer["broken_promises"], row["promise_by"]), (0, None))
        server.new_promise(customer, row, date(2026, 12, 31), "2027-01-02")   # that one was broken
        self.assertEqual(customer["broken_promises"], 1)

    def test_csv_header_aliases_and_short_years(self):
        for head in ("customer_name", "Customer Name", "name", "Party_Name", "party name"):
            rows, errors = csvio.parse_csv(head + ",amount,due_date\nRavi,500,01/12/26\n")
            self.assertEqual(errors, [], head)
            self.assertEqual((rows[0]["customer"], rows[0]["due_date"]), ("Ravi", "2026-12-01"))
        self.assertEqual(csvio.parse_date("5-1-27"), "2027-01-05")
        self.assertIsNone(csvio.parse_date("01/12/026"))
        rows, errors = csvio.parse_csv("customer,name,amount,due_date\nShop,Ravi,500,2026-12-01\n")
        self.assertEqual((errors, rows[0]["customer"]), ([], "Shop"))


if __name__ == "__main__":
    unittest.main()
