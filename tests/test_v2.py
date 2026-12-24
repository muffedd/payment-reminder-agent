"""Version 2: every new endpoint and rule, CSV import, dashboard sums and attack cases."""
import csv
import io
import json
import os
import re
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from unittest import mock

from helpers import ROOT, TODAY, Base   # also puts the app on sys.path

import llm        # noqa: E402
import messages   # noqa: E402
import store      # noqa: E402

HEAD = "customer,amount,due_date"


class V2(Base):
    def get(self, path, headers=None):
        """Return (status, headers, bytes)."""
        request = urllib.request.Request(self.base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.headers, error.read()

    def refused(self, path, **body):
        """The request must fail with 400 and must not change the data."""
        self.state()
        before = self.stored()
        status, data = self.post(path, **body)
        self.assertEqual(status, 400, (path, body, data.get("error")))
        self.assertGreater(len(data["error"]), 5)
        self.assertEqual(self.stored(), before)
        return data["error"]

    def customer(self, data, customer_id):
        return next(c for c in data["customers"] if c["id"] == customer_id)

    def fake_ai(self, answer):
        messages._cache.clear()
        self.addCleanup(messages._cache.clear)
        for patch in (mock.patch.dict(os.environ, {"GROQ_API_KEY": "fake"}),
                      mock.patch.object(llm, "ask", return_value=answer)):
            patch.start()
            self.addCleanup(patch.stop)

    # ---------- state, queue, groups, dashboard ----------

    def test_state_shape_and_queues(self):
        data = self.state()
        for row in data["invoices"]:
            self.assertTrue(row["trace"] and row["next_text"], row["id"])
            self.assertEqual(row["trace"][-1]["step"], "Result")
            self.assertTrue(0 <= row["priority"] <= 100)
            self.assertEqual(bool(row["message"]), row["action"] in ("GENTLE", "FIRM"), row["id"])
            self.assertEqual(bool(row["wa_link"]), bool(row["message"]))
        self.assertEqual(set(data["queue"]["approve"]),
                         {"INV-001", "INV-002", "INV-003", "INV-004", "INV-008", "INV-012"})
        self.assertEqual(data["queue"]["decide"], ["INV-005", "INV-007"])

    def test_one_message_for_two_bills(self):
        groups = self.state()["groups"]
        self.assertEqual(len(groups), 1)
        group = groups[0]
        self.assertEqual((group["customer_id"], group["total"]), ("C8", 9000))
        self.assertEqual(sorted(group["invoice_ids"]), ["INV-008", "INV-012"])
        self.assertIn("₹9,000", group["message"])
        self.assertEqual(self.link_fields(group["upi_link"])["am"], "9000")
        data = self.ok("/api/approve", ids=group["invoice_ids"])
        self.assertEqual(data["groups"], [])
        for invoice_id in group["invoice_ids"]:
            self.assertEqual(self.inv(data, invoice_id)["action"], "SKIP")

    def test_dashboard_sums_checked_by_hand(self):
        d = self.state()["dashboard"]
        self.assertEqual((d["outstanding"], d["overdue"], d["overdue_count"]), (75200, 71200, 10))
        self.assertEqual([b["amount"] for b in d["ageing"]], [4000, 17200, 32000, 0, 22000])
        self.assertEqual([b["count"] for b in d["ageing"]], [1, 4, 5, 0, 1])
        self.assertEqual([b["amount"] for b in d["expected"]], [10800, 12500, 31000, 20900])
        self.assertEqual(d["recovered_30d"], 13000)      # 6500 + 2500 + 4000
        self.assertEqual(d["recovered_sample"], 13000)   # all of it is sample history
        self.assertEqual([b["label"] for b in d["expected"]][2], "Needs your action")   # 22000 + 9000
        self.assertEqual(len(d["top_risk"]), 5)
        d = self.ok("/api/payment", id="INV-001", amount=1000)["dashboard"]
        self.assertEqual((d["outstanding"], d["recovered_30d"], d["recovered_sample"]), (74200, 14000, 13000))

    # ---------- approve, reply, payment, decide ----------

    def test_approve_is_all_or_nothing(self):
        self.refused("/api/approve", ids=["INV-001", "INV-005"])
        self.refused("/api/approve", ids=["INV-001", "NOPE"])
        for ids in ([], "INV-001", [1], None):
            self.refused("/api/approve", ids=ids)
        data = self.ok("/api/approve", ids=["INV-001", "INV-001"])
        self.assertEqual(len([e for e in self.inv(data, "INV-001")["events"] if e["type"] == "approve"]), 1)

    def test_replies(self):
        data = self.ok("/api/reply", id="INV-001", text="ok sir")
        self.assertIn("decide", self.inv(data, "INV-001")["needs_owner"].lower())
        self.assertIn("INV-001", data["queue"]["decide"])
        data = self.ok("/api/reply", id="INV-004", text="friday kandippa tharen")   # old promise broken
        self.assertEqual(self.customer(data, "C4")["broken_promises"], 1)
        self.assertEqual(self.inv(data, "INV-004")["promise_date"], "2026-12-25")
        for text in ("", "   ", None, 5, "a" * 1001):
            self.refused("/api/reply", id="INV-001", text=text)

    def test_payment_updates_what_the_agent_knows(self):
        data = self.ok("/api/payment", id="INV-003", amount=8500)    # 3 days late
        customer = self.customer(data, "C3")
        self.assertEqual((customer["avg_days_late"], customer["paid_count"]), (19, 6))  # (22*5+3)/6
        self.assertEqual(data["activity"][0]["type"], "learned")
        self.refused("/api/payment", id="INV-003", amount=1)

    def test_owner_decisions(self):
        row = self.inv(self.ok("/api/decide", id="INV-001", decision="pause", until="2026-12-30"), "INV-001")
        self.assertEqual((row["action"], row["rule"], row["message"]), ("SKIP", 11, None))
        self.assertEqual(self.inv(self.state("2026-12-31"), "INV-001")["action"], "GENTLE")
        row = self.inv(self.ok("/api/decide", id="INV-001", decision="resume"), "INV-001")
        self.assertEqual(row["action"], "GENTLE")
        row = self.inv(self.ok("/api/decide", id="INV-005", decision="give_time", until="2026-12-30"), "INV-005")
        self.assertEqual((row["action"], row["rule"]), ("SKIP", 4))
        row = self.inv(self.ok("/api/decide", id="INV-007", decision="resolve_dispute"), "INV-007")
        self.assertFalse(row["disputed"])
        self.ok("/api/reply", id="INV-003", text="I already paid")
        row = self.inv(self.ok("/api/decide", id="INV-003", decision="not_paid"), "INV-003")
        self.assertEqual((row["needs_check"], row["needs_owner"], row["balance"]), (False, "", 8500))
        self.ok("/api/reply", id="INV-003", text="I already paid")
        row = self.inv(self.ok("/api/decide", id="INV-003", decision="confirm_paid"), "INV-003")
        self.assertEqual((row["balance"], row["action"], row["needs_owner"]), (0, "SKIP", ""))

    def test_called_leaves_the_list_for_one_day(self):
        data = self.ok("/api/decide", id="INV-005", decision="called")
        self.assertNotIn("INV-005", data["queue"]["decide"])
        self.assertIn("INV-005", self.state("2026-12-25")["queue"]["decide"])

    def test_bad_decisions(self):
        self.refused("/api/decide", id="INV-001", decision="delete_all")
        self.refused("/api/decide", id="INV-001", decision=["pause"])
        self.refused("/api/decide", id="NOPE", decision="done")
        for until in (None, "", "2026-12-23", "2026-02-30", "30-12-2026", 5):
            self.refused("/api/decide", id="INV-001", decision="pause", until=until)

    # ---------- invoices and customers ----------

    def test_add_edit_delete(self):
        data = self.ok("/api/invoice/add", customer_name="arun stores", amount="750.5", due_date="2026-12-01")
        new_id = data["invoice_id"]
        self.assertEqual(new_id, "INV-013")
        self.assertEqual((self.inv(data, new_id)["customer_id"], len(data["customers"])), ("C1", 8))
        data = self.ok("/api/invoice/edit", id=new_id, amount=900, due_date="2026-12-30")
        self.assertEqual((self.inv(data, new_id)["balance"], self.inv(data, new_id)["rule"]), (900, 3))
        self.refused("/api/invoice/edit", id="INV-008", amount=3999, due_date="2026-12-14")
        data = self.ok("/api/invoice/delete", id="INV-001")
        self.assertNotIn("INV-001", [i["id"] for i in data["invoices"]])
        for path, extra in (("/api/invoice/delete", {}), ("/api/payment", {"amount": 1}),
                            ("/api/reply", {"text": "hi"}), ("/api/approve", {}),
                            ("/api/second-opinion", {}), ("/api/decide", {"decision": "done"})):
            self.refused(path, id="INV-001", **extra)
        data = self.ok("/api/invoice/add", customer_name="New", amount=5, due_date="2026-12-01", id="INV-001")
        self.assertEqual([e["type"] for e in self.inv(data, "INV-001")["events"]], ["invoice"])

    def test_bad_invoices(self):
        good = {"customer_name": "A", "amount": 5, "due_date": "2026-12-01"}
        for change in ({"customer_name": ""}, {"customer_name": "x" * 61}, {"customer_name": 5},
                       {"amount": 0}, {"amount": -1}, {"amount": "12,500"}, {"amount": 1000000001},
                       {"amount": float("inf")}, {"due_date": "2026-02-30"}, {"due_date": "1999-01-01"},
                       {"due_date": ""}, {"id": "a b"}, {"id": "=1+1"}, {"id": "INV-001"},
                       {"id": "inv-001"}, {"language": "fr"}):
            try:
                self.refused("/api/invoice/add", **dict(good, **change))
            except AssertionError as error:
                raise AssertionError("%s: %s" % (change, error))
        self.ok("/api/invoice/add", **dict(good, amount=1000000000))
        self.assertEqual(self.get("/api/state?today=abc")[0], 400)

    def test_numbers_stay_unique_after_a_very_large_one(self):
        good = {"customer_name": "Big", "amount": 1, "due_date": "2026-12-01"}
        self.ok("/api/invoice/add", id="INV-999999999", **good)
        self.ok("/api/invoice/add", **good)
        ids = [i["id"] for i in self.ok("/api/invoice/add", **good)["invoices"]]
        self.assertEqual(len(ids), len(set(ids)), ids)

    def test_hostile_names_stay_plain_text(self):
        name = '<img src=x onerror=alert(1)> {link} "a",b'
        data = self.ok("/api/invoice/add", customer_name=name + "\n\t", amount=100, due_date="2026-12-20")
        row = self.inv(data, data["invoice_id"])
        self.assertEqual(row["customer_name"], name)
        self.assertIn(name, row["message"])
        self.assertEqual(row["message"].count("upi://"), 1)
        data = self.ok("/api/invoice/add", customer_name="முருகன் ஸ்டோர்ஸ்", amount=100,
                       due_date="2026-12-20", language="ta")
        self.assertIn("முருகன் ஸ்டோர்ஸ்", self.inv(data, data["invoice_id"])["message"])

    def test_customer_edit(self):
        data = self.ok("/api/customer/edit", id="C1", tone="firm", language="tl", notes="pays on salary day")
        self.assertEqual(self.inv(data, "INV-001")["action"], "FIRM")
        self.assertIn("Vanakkam", self.inv(data, "INV-001")["message"])
        self.assertEqual(self.inv(data, "INV-009")["action"], "SKIP")
        data = self.ok("/api/customer/edit", id="C5", tone="gentle")
        self.assertEqual(self.inv(data, "INV-005")["action"], "ESCALATE")
        for extra in ({"tone": "angry"}, {"language": "xx"}, {"name": ""}, {"name": "Meena Traders"},
                      {"notes": "n" * 501}, {"notes": 5}):
            self.refused("/api/customer/edit", id="C1", **extra)
        for bad_id in ("C99", None, ["C1"], "__class__"):
            self.refused("/api/customer/edit", id=bad_id)

    # ---------- settings and templates ----------

    def test_settings_change_the_rules(self):
        data = self.ok("/api/settings", min_gap_days=1)
        self.assertNotEqual(self.inv(data, "INV-011")["rule"], 6)
        data = self.ok("/api/settings", escalate_after_days=60, broken_limit=10)
        self.assertEqual(self.inv(data, "INV-005")["action"], "FIRM")
        data = self.ok("/api/settings", escalate_after_days=5)
        self.assertEqual(self.inv(data, "INV-002")["rule"], 5)
        data = self.ok("/api/settings", business_name="Siva & Sons", upi_id="siva.k@okaxis")
        row = next(i for i in data["invoices"] if i["upi_link"])
        self.assertEqual((self.link_fields(row["upi_link"])["pa"], self.link_fields(row["upi_link"])["pn"]),
                         ("siva.k@okaxis", "Siva & Sons"))

    def test_bad_settings(self):
        for extra in ({"upi_id": "nope"}, {"upi_id": "a b@upi"}, {"upi_id": "demo@upi&am=1"},
                      {"min_gap_days": 0}, {"min_gap_days": 366}, {"min_gap_days": 1.5},
                      {"min_gap_days": True}, {"broken_limit": 11}, {"business_name": ""},
                      {"business_name": "ok", "upi_id": "bad"}):
            self.refused("/api/settings", **extra)

    def test_templates(self):
        mine = "Dear {customer}, pay ₹{balance} for {invoice}: {link}"
        data = self.ok("/api/template", key="en.gentle", text=mine)
        self.assertTrue(self.inv(data, "INV-001")["message"].startswith("Dear Arun Stores, pay ₹5,000"))
        self.assertEqual(data["templates"]["custom"], {"en.gentle": mine})
        for text in ("no placeholders", "{balance} only", "{balance} {link} {secret}",
                     "{balance} {link} {0.__class__}", "{balance} {link} {", "{balance}{link}" + "a" * 800):
            self.refused("/api/template", key="en.gentle", text=text)
        for key in ("en.rude", "__class__", None, ["en.gentle"]):
            self.refused("/api/template", key=key, text=mine)
        self.assertEqual(self.ok("/api/template", key="en.gentle", text="")["templates"]["custom"], {})

    # ---------- plan ----------

    def test_plan(self):
        start = self.state()
        before = self.stored()
        status, _, raw = self.get("/api/plan?today=%s&days=14" % TODAY)
        plan = json.loads(raw)["plan"]
        self.assertEqual((status, len(plan), plan[0]["date"], plan[-1]["date"]),
                         (200, 14, TODAY, "2027-01-06"))
        self.assertEqual(sorted(i["id"] for i in plan[0]["items"]),
                         sorted(start["queue"]["approve"] + start["queue"]["decide"]))
        self.assertEqual(plan[1]["items"], [])          # nobody is reminded two days in a row
        escalated = [i["id"] for d in plan for i in d["items"] if i["action"] == "ESCALATE"]
        self.assertEqual(len(escalated), len(set(escalated)))
        self.assertEqual(self.stored(), before)
        for days in ("0", "61", "abc", "-1", "1e3"):
            self.assertEqual(self.get("/api/plan?today=%s&days=%s" % (TODAY, days))[0], 400, days)

    # ---------- CSV ----------

    def load(self, text, mode="add"):
        return self.ok("/api/import", csv=text, mode=mode)

    def test_import_formats(self):
        text = ('\ufeffCustomer,Amount,Due Date,Language,Paid Amount,Promise Date\r\n'
                '"Kumar, Sons","₹12,500",20-12-2026,Tamil,500,\r\n'
                '"Two\nLines",Rs. 100.50,20/12/2026,,,27-12-2026\r\n,,,,,\r\n')
        data = self.load(text)
        self.assertEqual(data["imported"], 2)
        first, second = data["invoices"][-2:]
        self.assertEqual((first["customer_name"], first["balance"], first["language"], first["due_date"]),
                         ("Kumar, Sons", 12000, "ta", "2026-12-20"))
        self.assertEqual((second["customer_name"], second["amount"], second["rule"]), ("Two Lines", 100.5, 4))

    def test_import_errors_change_nothing(self):
        rows = lambda *r: HEAD + ",invoice_id,paid_amount\n" + "\n".join(r)
        for text in ("", "a,b,c\n1,2,3", HEAD, rows(",5,2026-12-01,,"), rows("A,abc,2026-12-01,,"),
                     rows("A,-5,2026-12-01,,"), rows("A,1e9,2026-12-01,,"), rows("A,5,31/02/2026,,"),
                     rows("A,5,12/31/2026,,"), rows("A,5,2026-12-01,=cmd,"), rows("A,5,2026-12-01,,6"),
                     rows("A,5,2026-12-01,X1,", "B,5,2026-12-01,x1,"), rows("A,5,2026-12-01,INV-001,"),
                     rows("A,5,2026-12-01,,", "B,bad,2026-12-01,,"), rows(*["A,5,2026-12-01,,"] * 501),
                     HEAD + ",amount\nA,5,2026-12-01,6", HEAD + '\n"' + "x" * 200000):
            self.refused("/api/import", csv=text, mode="add")
        self.refused("/api/import", csv=HEAD + "\nA,5,2026-12-01", mode="wipe")
        self.refused("/api/import", csv="a" * 1_100_000, mode="add")

    def test_import_refuses_a_row_with_too_many_cells(self):
        # "12,500" without quotes must not be read as 12 rupees.
        self.refused("/api/import", csv="customer,due_date,amount\nA,2026-12-01,12,500\n", mode="add")

    def test_import_replace_keeps_what_the_agent_knows(self):
        data = self.load(HEAD + "\nravi hardware,10,2026-12-01\nNew Shop,5,2026-12-01", mode="replace")
        self.assertEqual([c["name"] for c in data["customers"]], ["Ravi Hardware", "New Shop"])
        self.assertEqual(data["customers"][0]["broken_promises"], 2)
        self.assertEqual([i["id"] for i in data["invoices"]], ["INV-001", "INV-002"])

    def test_sample_csv_imports(self):
        status, headers, raw = self.get("/api/sample.csv")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertGreater(self.load(raw.decode("utf-8-sig"), mode="replace")["imported"], 2)

    def export(self, kind):
        status, headers, raw = self.get("/api/export?kind=%s&today=%s" % (kind, TODAY))
        self.assertEqual(status, 200)
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn("text/csv", headers["Content-Type"])
        return raw.decode("utf-8-sig")

    def test_export_has_no_formulas(self):
        for name in ("=HYPERLINK(1)", "+1", "-1", "@SUM(1)", "  =2"):
            self.ok("/api/invoice/add", customer_name=name, amount=5, due_date="2026-12-01")
        self.ok("/api/reply", id="INV-001", text="=cmd|' /C calc'!A0")
        for kind in ("invoices", "activity"):
            for row in csv.reader(io.StringIO(self.export(kind))):
                for cell in row:
                    if re.fullmatch(r"-?[0-9.]+", cell):   # our own numbers
                        continue
                    self.assertNotIn(cell.lstrip()[:1], ("=", "+", "-", "@"), (kind, cell))
        self.assertEqual(self.get("/api/export?kind=state")[0], 400)

    def test_export_can_be_imported_again(self):
        start = self.state()
        data = self.load(self.export("invoices"), mode="replace")
        keys = ("id", "customer_name", "amount", "paid_amount", "due_date", "language", "promise_date")
        self.assertEqual([[i[k] for k in keys] for i in data["invoices"]],
                         [[i[k] for k in keys] for i in start["invoices"]])

    # ---------- AI cannot take over ----------

    def test_second_opinion_off_without_a_key(self):
        self.assertFalse(self.ok("/api/second-opinion", id="INV-001")["opinion"]["available"])

    def test_second_opinion_rules_veto(self):
        for invoice_id, proposal, accepted in (
                ("INV-009", "FIRM", False), ("INV-005", "GENTLE", False), ("INV-001", "SKIP", False),
                ("INV-001", "ESCALATE", True), ("INV-001", "FIRM", True)):
            self.fake_ai(json.dumps({"final": {"action": proposal, "why": "see http://evil.example now"}}))
            before = self.stored()
            opinion = self.ok("/api/second-opinion", id=invoice_id)["opinion"]
            self.assertTrue(opinion["available"], (invoice_id, proposal, opinion))
            self.assertEqual((opinion["proposal"], opinion["accepted"]), (proposal, accepted), invoice_id)
            self.assertNotIn("evil", opinion["why"])
            self.assertEqual(self.stored(), before)

    def test_second_opinion_junk(self):
        for answer in (None, "", "yes", "{}", "[1]", "}{", '{"final":{"action":"PAY_ME","why":"x"}}',
                       '{"final":{"action":["FIRM"],"why":"x"}}', '{"final":{"action":"FIRM","why":5}}',
                       '{"final":{"action":"FIRM","why":"x","amount":1}}', '{"tool":"delete_invoice"}',
                       '{"tool":["get_history"]}', '{"tool":"get_history","final":{}}',
                       'Sure! {"final":{"action":"FIRM","why":"x"}}', "[" * 100000):
            self.fake_ai(answer)
            before = self.stored()
            opinion = self.ok("/api/second-opinion", id="INV-001")["opinion"]
            self.assertEqual((opinion["available"], opinion["proposal"]), (False, None), str(answer)[:60])
            self.assertEqual(self.stored(), before)

    def test_ai_cannot_turn_a_refusal_or_claim_into_payment(self):
        self.fake_ai('{"type":"PROMISE","promise_date":"2027-06-01"}')
        for text, kind in (("I will not pay", "OTHER"), ("I already paid", "PAID_CLAIM"),
                           ("amount is wrong", "DISPUTE"), ("hmm", "OTHER")):
            self.assertEqual(messages.read_reply(text, date.fromisoformat(TODAY))["type"], kind, text)

    def test_more_replies(self):
        today = date.fromisoformat(TODAY)
        for text, kind in (("pay panniten", "PAID_CLAIM"), ("online transfer pannitten", "PAID_CLAIM"),
                           ("innum pay pannala", "OTHER"), ("Friday pay panren", "PROMISE"),
                           ("kandippa friday", "PROMISE"), ("send me upi id", "OTHER"),
                           ("half today half monday", "PROMISE")):
            self.assertEqual(messages.read_reply(text, today)["type"], kind, text)

    def test_polite_tamil_is_not_a_dispute(self):
        # "Don't take it wrongly, I will pay tomorrow" is a promise.
        for text in ("thappa nenaikadheenga, naalaikku tharen",
                     "தப்பா நினைக்காதீங்க, நாளைக்கு தருகிறேன்"):
            self.assertEqual(messages.read_reply(text, date.fromisoformat(TODAY))["type"], "PROMISE", text)

    # ---------- old data, many clicks, files ----------

    def test_old_state_file_still_works(self):
        old = {"business": {"name": "Demo Traders", "upi_id": "demo@upi"},
               "customers": {"C1": {"name": "Old", "language": "en", "avg_days_late": 2,
                                    "broken_promises": 0}},
               "invoices": [{"id": "INV-001", "customer_id": "C1", "amount": 500, "paid_amount": 0,
                             "due_date": "2026-12-20", "promise_date": None, "last_reminder": None,
                             "disputed": False, "needs_check": False, "last_reply": None}]}
        with open(store.STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(old, f)
        data = self.state()
        self.assertEqual(data["invoices"][0]["action"], "GENTLE")
        self.ok("/api/payment", id="INV-001", amount=500)

    def test_many_changes_at_once(self):
        results = []

        def add(n):
            results.append(self.post("/api/invoice/add", customer_name="P%d" % (n % 3),
                                     amount=1, due_date="2026-12-01")[0])
        threads = [threading.Thread(target=add, args=(n,)) for n in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        data = self.state()
        ids = [i["id"] for i in data["invoices"]]
        self.assertEqual((results, len(ids), len(set(ids)), len(data["customers"])),
                         ([200] * 20, 32, 32, 11))

    def test_web_files(self):
        status, _, page = self.get("/")
        self.assertEqual(status, 200)
        scripts = re.findall(r'<script src="(/[^"]+)"', page.decode("utf-8"))
        self.assertGreater(len(scripts), 3)
        for path in scripts + ["/style.css"]:
            self.assertEqual(self.get(path)[0], 200, path)
        for path in ("/js/../../server.py", "/js/%2e%2e/%2e%2e/store.py", "/..%2fserver.py",
                     "/data/state.json", "/samples/invoices_sample.csv", "/js"):
            self.assertEqual(self.get(path)[0], 404, path)
        self.assertEqual(self.get("/api/state", {"Host": "evil.example"})[0], 403)
        folder = os.path.join(ROOT, "web", "js")
        for name in os.listdir(folder):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                code = re.sub(r"//.*", "", f.read())
            self.assertNotRegex(code, r"innerHTML|insertAdjacentHTML|outerHTML|document\.write|\beval\(", name)


if __name__ == "__main__":
    unittest.main()
