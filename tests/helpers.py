"""Shared set-up: a real HTTP server on a temporary copy of the data, with no API key."""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock
from urllib.parse import parse_qs, urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import server     # noqa: E402
import store      # noqa: E402

TODAY = "2026-12-24"
KEYS = ("GROQ_API_KEY", "GEMINI_API_KEY", "GROQ_MODEL", "GEMINI_MODEL")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ)
        cls.env.start()
        for name in KEYS:
            os.environ.pop(name, None)
        cls.temp = tempfile.mkdtemp()
        shutil.copy(store.SEED_FILE, os.path.join(cls.temp, "seed.json"))
        cls.paths = mock.patch.multiple(store, SEED_FILE=os.path.join(cls.temp, "seed.json"),
                                        STATE_FILE=os.path.join(cls.temp, "state.json"))
        cls.paths.start()
        cls.quiet = mock.patch.object(server.Handler, "log_message", lambda *a: None)
        cls.quiet.start()
        cls.http = server.Server(("127.0.0.1", 0), server.Handler)
        cls.base = "http://127.0.0.1:%d" % cls.http.server_address[1]
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.quiet.stop()
        cls.paths.stop()
        cls.env.stop()
        shutil.rmtree(cls.temp)

    def setUp(self):
        self.post("/api/reset")

    # ---------- helpers ----------

    def send(self, request):
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def raw_post(self, path, data, headers=None):
        headers = headers or {"Content-Type": "application/json"}
        return self.send(urllib.request.Request(self.base + path, data=data, headers=headers))

    def post(self, path, today=TODAY, **body):
        body["today"] = today
        return self.raw_post(path, json.dumps(body).encode("utf-8"))

    def ok(self, path, today=TODAY, **body):
        status, data = self.post(path, today, **body)
        self.assertEqual(status, 200, data)
        return data

    def state(self, today=TODAY):
        status, data = self.send(urllib.request.Request(self.base + "/api/state?today=" + today))
        self.assertEqual(status, 200, data)
        return data

    def inv(self, data, invoice_id):
        return next(i for i in data["invoices"] if i["id"] == invoice_id)

    def stored(self):
        with open(store.STATE_FILE, encoding="utf-8") as f:
            return f.read()

    def link_fields(self, link):
        parts = urlsplit(link)
        self.assertEqual((parts.scheme, parts.netloc), ("upi", "pay"))
        return {k: v[0] for k, v in parse_qs(parts.query).items()}
