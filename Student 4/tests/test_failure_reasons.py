"""A failed test must say why: wrong line, crash code, timeout, or compile failure."""
import os
import sqlite3
import tempfile
import unittest

from backend import database as db, execution, services


class TestFailureReason(unittest.TestCase):
    def test_passed_test_has_no_reason(self):
        self.assertEqual(services.failure_reason("PASS", "1", "1", ""), "")

    def test_wrong_answer_names_the_first_differing_line(self):
        r = services.failure_reason("WRONG_ANSWER", "15\n", "14\n", "")
        self.assertIn("Line 1", r); self.assertIn("'15'", r); self.assertIn("'14'", r)
        r = services.failure_reason("WRONG_ANSWER", "a\nb\nc", "a\nx\nc", "")
        self.assertIn("Line 2", r)

    def test_wrong_answer_variants(self):
        self.assertIn("printed nothing", services.failure_reason("WRONG_ANSWER", "5", "   \n", ""))
        self.assertIn("stops early", services.failure_reason("WRONG_ANSWER", "a\nb", "a", ""))
        self.assertIn("Extra output", services.failure_reason("WRONG_ANSWER", "a", "a\nb", ""))

    def test_runtime_timeout_and_compile_reasons(self):
        self.assertIn("Exited with code 3", services.failure_reason("RUNTIME_ERROR", "1", "", "Exited with code 3"))
        self.assertIn("2.0 s", services.failure_reason("TIMEOUT", "1", "", "Exceeded 2.0 s time limit"))
        self.assertIn("did not compile", services.failure_reason("COMPILATION_ERROR", "1", "", ""))


class TestOldDatabaseIsUpgraded(unittest.TestCase):
    def test_note_column_is_added_to_an_existing_database(self):
        old, tmp = db.DB_PATH, tempfile.mkdtemp()
        db.DB_PATH = os.path.join(tmp, "old.db")
        try:
            with sqlite3.connect(db.DB_PATH) as c:   # the schema as it was before the note column
                c.executescript("CREATE TABLE executions (execution_id INTEGER PRIMARY KEY AUTOINCREMENT, submission_id INTEGER, "
                                "test_id INTEGER, status TEXT NOT NULL, execution_time REAL, actual_output TEXT);")
            db.init_db()
            with db.connect() as c:
                self.assertIn("note", [r["name"] for r in c.execute("PRAGMA table_info(executions)")])
        finally:
            db.DB_PATH = old


@unittest.skipUnless(execution.GCC, "GCC not installed")
class TestReasonsEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old, cls.tmp = db.DB_PATH, tempfile.mkdtemp()
        db.DB_PATH = os.path.join(cls.tmp, "e2e.db")
        services.seed(reset=True)

    @classmethod
    def tearDownClass(cls):
        db.DB_PATH = cls.old

    def run_code(self, code):
        uid = services.get_or_create_user("Reason Tester")
        sid = services.add_submission(1, uid, code, origin="test")
        return services.submission_detail(sid)

    def test_wrong_output_gets_a_reason_for_every_failed_test(self):
        r = self.run_code('#include <stdio.h>\nint main(void){printf("0\\n");return 0;}')
        failed = [e for e in r["executions"] if e["status"] != "PASS"]
        self.assertTrue(failed)
        self.assertTrue(all(e["reason"] for e in failed))

    def test_crash_exit_code_is_saved_and_shown(self):
        r = self.run_code('int main(void){return 7;}')
        self.assertTrue(all("Exited with code 7" in e["reason"] for e in r["executions"]))
        self.assertTrue(all(e["note"] == "Exited with code 7" for e in r["executions"]))   # stored, not recomputed


if __name__ == "__main__":
    unittest.main()
