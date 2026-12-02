"""CLIENT_INFO: contact-form messages are stored, validated, private to teachers and survive a demo reset."""
import os
import tempfile
import unittest

from backend import app as app_module, auth, database as db, services
from backend.app import create_app

GOOD = {"name": "Asha Rao", "email": "asha@example.com", "topic": "Bug report", "message": "The heatmap did not load for me."}


class TestClientInfo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old_path = db.DB_PATH
        cls._tmp = tempfile.mkdtemp()
        db.DB_PATH = os.path.join(cls._tmp, "test.db")        # never touch the real codelens.db
        services.seed(reset=True)
        cls.c = create_app(seed_if_empty=False, require_login=True).test_client()

    @classmethod
    def tearDownClass(cls):
        create_app(seed_if_empty=False, require_login=False)
        db.DB_PATH = cls._old_path

    def setUp(self):
        auth.reset()
        app_module._contact_hits.clear()
        with db.connect() as c:
            c.execute("DELETE FROM CLIENT_INFO")

    def teacher(self):
        r = self.c.post("/api/login", json={"role": "instructor", "password": "Teacher@0123"})
        return {"Authorization": "Bearer " + r.get_json()["token"]}

    def test_table_exists_with_expected_columns(self):
        with db.connect() as c:
            cols = [r["name"] for r in c.execute("PRAGMA table_info(CLIENT_INFO)")]
        self.assertEqual(cols, ["client_id", "name", "email", "topic", "message", "submitted_at"])

    def test_visitor_can_submit_without_signing_in_and_row_is_stored(self):
        r = self.c.post("/api/contact", json=GOOD)
        self.assertEqual(r.status_code, 201)
        rows = self.c.get("/api/client-info", headers=self.teacher()).get_json()
        self.assertEqual(len(rows), 1)
        for k in ("name", "email", "topic", "message"):
            self.assertEqual(rows[0][k], GOOD[k])
        self.assertTrue(rows[0]["submitted_at"])

    def test_bad_input_is_refused_and_nothing_is_stored(self):
        bad = [dict(GOOD, name=""), dict(GOOD, email="not-an-email"), dict(GOOD, topic=""),
               dict(GOOD, message="short"), dict(GOOD, message="x" * 2001), dict(GOOD, name="n" * 81), dict(GOOD, name=123)]
        for payload in bad:
            self.assertEqual(self.c.post("/api/contact", json=payload).status_code, 400, payload)
        self.assertEqual(self.c.post("/api/contact", data="not json").status_code, 400)
        self.assertEqual(self.c.get("/api/client-info", headers=self.teacher()).get_json(), [])

    def test_only_teachers_can_read_the_messages(self):
        self.c.post("/api/contact", json=GOOD)
        self.assertEqual(self.c.get("/api/client-info").status_code, 401)
        s = self.c.get("/api/login/students").get_json()[0]
        r = self.c.post("/api/login", json={"role": "student", "password": "Student@0123", "user_id": s["user_id"]})
        h = {"Authorization": "Bearer " + r.get_json()["token"]}
        self.assertEqual(self.c.get("/api/client-info", headers=h).status_code, 403)
        self.assertNotEqual(self.c.get("/api/contact").status_code, 200)   # the public route cannot be used to read

    def test_sql_in_a_field_is_stored_as_plain_text(self):
        evil = dict(GOOD, name="x'); DROP TABLE CLIENT_INFO;--")
        self.assertEqual(self.c.post("/api/contact", json=evil).status_code, 201)
        rows = self.c.get("/api/client-info", headers=self.teacher()).get_json()
        self.assertEqual(rows[0]["name"], evil["name"])

    def test_messages_survive_a_demo_reset(self):
        self.c.post("/api/contact", json=GOOD)
        services.seed(reset=True)
        with db.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) n FROM CLIENT_INFO").fetchone()["n"], 1)
            self.assertGreater(c.execute("SELECT COUNT(*) n FROM submissions").fetchone()["n"], 0)   # demo data is back

    def test_flooding_is_throttled(self):
        for _ in range(app_module.CONTACT_LIMIT):
            self.assertEqual(self.c.post("/api/contact", json=GOOD).status_code, 201)
        self.assertEqual(self.c.post("/api/contact", json=GOOD).status_code, 429)


if __name__ == "__main__":
    unittest.main()
