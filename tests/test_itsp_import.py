"""Tests for importing ITSP into the database (Student 1).

Uses a tiny fake ITSP folder with the real layout, so the real dataset is not needed.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
os.environ.setdefault("CODELENS_DB", os.path.join(tempfile.mkdtemp(prefix="codelens_test_"), "test.db"))

from backend import database as db  # noqa: E402
from backend import execution, itsp_import  # noqa: E402
from backend import services as svc  # noqa: E402

CORRECT = "#include <stdio.h>\nint main(){int a,b;scanf(\"%d %d\",&a,&b);printf(\"%d\\n\",a+b);return 0;}\n"
BUGGY = "#include <stdio.h>\nint main(){int a,b;scanf(\"%d %d\",&a,&b);printf(\"%d\\n\",a-b);return 0;}\n"


def make_fake_itsp():
    root = Path(tempfile.mkdtemp(prefix="itsp_fake_"))
    problem = root / "Lab-3" / "2810"
    problem.mkdir(parents=True)
    (root / "test").mkdir()
    (problem / "Main.c").write_text("/*\nAdd two numbers.\n*/\nint main(){return 0;}\n")
    # Dataset grades: buggy passes 1 of 2 (1 1 -> 0 is wrong, 0 0 -> 0 is right), correct passes 2 of 2.
    (problem / "100_buggy.c").write_text("/*numPass=1, numTotal=2\nVerdict:WRONG_ANSWER, Input:\"1 1\"\n*/\n" + BUGGY)
    (problem / "100_correct.c").write_text("/*numPass=2, numTotal=2\nVerdict:ACCEPTED\n*/\n" + CORRECT)
    for no, (inp, out) in enumerate([("1 1\n", "2\n"), ("0 0\n", "0\n")], start=1):
        (root / "test" / f"in.2810.{no}.txt").write_text(inp)
        (root / "test" / f"out.2810.{no}.txt").write_text(out)
    return root


class TestItspImport(unittest.TestCase):
    def setUp(self):
        db.reset_db()
        svc.ANALYSIS.clear()
        self.root = make_fake_itsp()

    def test_mapping_without_running(self):
        s = itsp_import.import_itsp(self.root, evaluate=False)
        self.assertEqual((s["assignments_created"], s["submissions_created"]), (1, 2))
        a = svc.one("SELECT assignment_id, title, external_ref FROM assignments")
        self.assertEqual(a["external_ref"], "itsp:2810")
        self.assertIn("Add two numbers.", a["title"])
        self.assertEqual(svc.one("SELECT COUNT(*) n FROM test_cases")["n"], 2)
        subs = svc.rows("SELECT s.version, s.origin, u.name, u.role FROM submissions s JOIN users u USING(user_id) ORDER BY s.version")
        self.assertEqual([(r["version"], r["origin"]) for r in subs], [(1, "itsp-buggy"), (2, "itsp-correct")])
        self.assertEqual({(r["name"], r["role"]) for r in subs}, {("ITSP 100", "student")})

    def test_results_note_is_never_stored(self):
        itsp_import.import_itsp(self.root, evaluate=False)
        for r in svc.rows("SELECT source_code FROM submissions"):
            self.assertNotIn("numPass", r["source_code"])
            self.assertNotIn("Verdict", r["source_code"])

    def test_second_import_is_skipped(self):
        itsp_import.import_itsp(self.root, evaluate=False)
        s = itsp_import.import_itsp(self.root, evaluate=False)
        self.assertEqual((s["assignments_created"], s["assignments_skipped"], s["submissions_created"]), (0, 1, 0))
        self.assertEqual(svc.one("SELECT COUNT(*) n FROM submissions")["n"], 2)

    def test_filters(self):
        with self.assertRaises(ValueError):
            itsp_import.import_itsp(self.root, labs=["Lab-12"], evaluate=False)
        s = itsp_import.import_itsp(self.root, problem_ids=["2810"], evaluate=False)
        self.assertEqual(s["assignments_created"], 1)

    @unittest.skipUnless(execution.GCC, "GCC not installed")
    def test_evaluation_agrees_with_dataset(self):
        s = itsp_import.import_itsp(self.root, evaluate=True, workers=2)
        self.assertEqual(s["statuses"], {"PASS": 1, "WRONG_ANSWER": 1})
        self.assertEqual(s["dataset_agreement"], {"compared": 2, "same_pass_count": 2, "rate": 1.0})


@unittest.skipUnless(execution.GCC, "GCC not installed")
class TestOldStyleC(unittest.TestCase):
    """ITSP programs use pre-C99 habits that GCC 14+ / recent Clang reject by default."""

    def test_pre_c99_program_compiles_and_passes(self):
        old = ("main(){int a,b; scanf(\"%d %d\",&a,&b);\n"   # implicit int, no #include
               "if (0 <= a < 100) printf(\"%d\\n\", add(a,b)); return 0;}\n"  # chained comparison
               "add(x, y){return x + y;}\n")                   # implicit int parameters
        r = execution.evaluate(old, [{"test_id": 1, "input_data": "2 3\n", "expected_output": "5\n"}], timeout=1.0)
        self.assertEqual(r["overall_status"], "PASS", r["compile_log"])


class TestOutputComparison(unittest.TestCase):
    def test_whitespace_inside_lines_is_ignored(self):
        self.assertEqual(execution.normalize_output("Sum =  5\t\n"), execution.normalize_output("Sum = 5"))
        self.assertEqual(execution.normalize_output("  1 2   3  \r\n\n\n"), "1 2 3")

    def test_line_breaks_and_content_still_matter(self):
        self.assertNotEqual(execution.normalize_output("1\n2"), execution.normalize_output("1 2"))
        self.assertNotEqual(execution.normalize_output("Sum=5"), execution.normalize_output("Sum = 5"))


class TestItspImportApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.app import create_app
        cls.c = create_app(seed_if_empty=False).test_client()

    def setUp(self):
        db.reset_db()
        self.saved = itsp_import.DEFAULT_DATASET

    def tearDown(self):
        itsp_import.DEFAULT_DATASET = self.saved

    def test_student_cannot_import(self):
        self.assertEqual(self.c.post("/api/admin/import/itsp", json={}, headers={"X-Role": "student"}).status_code, 403)

    def test_missing_dataset_gives_clear_error(self):
        itsp_import.DEFAULT_DATASET = "/nonexistent/itsp"
        r = self.c.post("/api/admin/import/itsp", json={"evaluate": False})
        self.assertEqual(r.status_code, 400)
        self.assertIn("git clone", r.get_json()["error"])

    def test_instructor_import(self):
        itsp_import.DEFAULT_DATASET = str(make_fake_itsp())
        r = self.c.post("/api/admin/import/itsp", json={"evaluate": False})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["submissions_created"], 2)


if __name__ == "__main__":
    unittest.main()
