"""Grades, account statements, the promise list and the daily report."""
import unittest

from helpers import Base


class Round5(Base):
    def customer(self, data, customer_id):
        return next(c for c in data["customers"] if c["id"] == customer_id)

    def test_grades(self):
        data = self.state()
        for c in data["customers"]:
            self.assertIn(c["grade"], ("A", "B", "C", "New"))
            self.assertTrue(c["grade_why"])
        self.assertEqual(self.customer(data, "C1")["grade"], "A")   # 2 days, no broken promise
        self.assertEqual(self.customer(data, "C3")["grade"], "C")   # 22 days late
        self.assertEqual(self.customer(data, "C4")["grade"], "B")   # 10 days late
        added = self.ok("/api/invoice/add", customer_name="Brand New Shop", amount=100, due_date="2026-12-01")
        new = next(c for c in added["customers"] if c["name"] == "Brand New Shop")
        self.assertEqual(new["grade"], "New")

    def test_statement_total_and_link(self):
        data = self.state()
        for c in data["customers"]:
            statement = c["statement"]
            if not statement:
                continue
            rows = [self.inv(data, i) for i in statement["invoice_ids"]]
            self.assertTrue(all(r["days_overdue"] > 0 and r["balance"] > 0 for r in rows))
            self.assertFalse(any(r["disputed"] or r["needs_check"] for r in rows))
            self.assertEqual(statement["total"], sum(r["balance"] for r in rows))
            self.assertEqual(self.link_fields(statement["upi_link"])["am"], str(statement["total"]))
            self.assertIn(statement["upi_link"], statement["text"])
            self.assertTrue(statement["wa_link"].startswith("https://wa.me/?text="))
        self.assertIsNone(self.customer(data, "C7")["statement"])   # disputed
        self.assertEqual(self.customer(data, "C8")["statement"]["total"], 9000)

    def test_paused_bill_leaves_statement(self):
        data = self.ok("/api/decide", id="INV-012", decision="pause", until="2026-12-30")
        self.assertEqual(self.customer(data, "C8")["statement"]["invoice_ids"], ["INV-008"])

    def test_promises_sorted_with_status(self):
        data = self.state()
        dates = [p["date"] for p in data["promises"]]
        self.assertEqual(dates, sorted(dates))
        by_id = {p["invoice_id"]: p for p in data["promises"]}
        self.assertEqual(by_id["INV-004"]["status"], "passed")
        self.assertEqual(by_id["INV-010"]["status"], "upcoming")
        data = self.ok("/api/decide", id="INV-001", decision="give_time", until="2026-12-24")
        mine = next(p for p in data["promises"] if p["invoice_id"] == "INV-001")
        self.assertEqual((mine["by"], mine["status"]), ("owner", "due today"))

    def test_summary_matches_lists(self):
        for data in (self.state(), self.ok("/api/approve", ids=["INV-001"])):
            summary, queue, groups = data["summary"], data["queue"], data["groups"]
            grouped = {i for g in groups for i in g["invoice_ids"]}
            self.assertEqual(summary["drafted"],
                             len(groups) + len([i for i in queue["approve"] if i not in grouped]))
            self.assertEqual(summary["waiting"], len(queue["decide"]))
            self.assertEqual(summary["held"], sum(1 for i in data["invoices"]
                         if i["action"] == "SKIP" and not i["approved_today"]))
            self.assertEqual(summary["to_collect"], data["totals"]["outstanding"])
            self.assertEqual(summary["needs_owner_amount"],
                             sum(self.inv(data, i)["balance"] for i in queue["decide"]))
            self.assertIn("Nothing was sent", summary["text"])
        self.assertIn("approved today: 1", data["summary"]["text"])


if __name__ == "__main__":
    unittest.main()
