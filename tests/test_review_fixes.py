"""Regression tests for problems found while testing the whole project."""
import importlib.util
import json
import os
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
os.environ.setdefault("CODELENS_DB", os.path.join(tempfile.mkdtemp(prefix="codelens_test_"), "test.db"))

from analysis.similarity.fast_edit import lcs_length, levenshtein  # noqa: E402
from analysis.similarity.metrics import (  # noqa: E402
    calculate_lcs_similarity, calculate_raw_similarity, lcs_length_dp, levenshtein_distance_dp)
from analysis.transforms import whitespace  # noqa: E402
from backend import execution  # noqa: E402


class TestFastEditDistance(unittest.TestCase):
    def test_matches_textbook_dp(self):
        rng = random.Random(3)
        for _ in range(300):
            a = "".join(rng.choice("ab c;{}") for _ in range(rng.randint(0, 50)))
            b = "".join(rng.choice("ab c;{}") for _ in range(rng.randint(0, 50)))
            self.assertEqual(levenshtein(a, b), levenshtein_distance_dp(a, b), (a, b))
            self.assertEqual(lcs_length(a.split(), b.split()), lcs_length_dp(a.split(), b.split()))

    def test_textbook_values_unchanged(self):
        self.assertAlmostEqual(calculate_raw_similarity("kitten", "sitting"), 1 - 3 / 7)
        self.assertEqual(calculate_lcs_similarity(["a", "b", "c"], ["a", "c"]), 2 / 3)

    def test_50kb_programs_are_fast(self):
        a = ("int x%d = 1;\n" * 5000)[:50_000]
        start = time.perf_counter()
        calculate_raw_similarity(a, a.replace("1", "2"))
        self.assertLess(time.perf_counter() - start, 10)   # was minutes and gigabytes of RAM


class TestWhitespaceTransform(unittest.TestCase):
    def test_always_changes_the_text(self):
        for code in ("int main() {\n    return 0;\n}\n", "int main() {\n\treturn 0;\n}\n",
                     "int main() {\n  return 0;\n}\n"):
            for seed in range(4):
                self.assertNotEqual(whitespace(code, seed), code, (code, seed))


@unittest.skipUnless(execution.GCC, "GCC not installed")
class TestTimeoutRetry(unittest.TestCase):
    def test_infinite_loop_retries_only_once(self):
        loop = "int main(){ for(;;); return 0; }"
        tests = [{"test_id": i, "input_data": "", "expected_output": "x"} for i in range(5)]
        start = time.perf_counter()
        r = execution.evaluate(loop, tests, timeout=0.5)
        took = time.perf_counter() - start
        self.assertEqual(r["overall_status"], "TIMEOUT")
        self.assertTrue(all(e["status"] == "TIMEOUT" for e in r["executions"]))
        self.assertLess(took, 4.5)   # 6 runs x 0.5 s (+ compile); retrying every test would be 10 runs


@unittest.skipUnless(execution.GCC, "GCC not installed")
class TestApiValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend import services
        from backend.app import create_app
        services.seed(reset=True)
        cls.c = create_app(seed_if_empty=False).test_client()

    def post(self, path, body):
        return self.c.post(path, json=body)

    def test_submit_bad_user_ids(self):
        code = "int main(){return 0;}"
        self.assertEqual(self.post("/api/assignments/1/submissions", {"user_id": "abc", "source_code": code}).status_code, 400)
        self.assertEqual(self.post("/api/assignments/1/submissions", {"user_id": 99999, "source_code": code}).status_code, 404)
        self.assertEqual(self.post("/api/assignments/1/submissions", {"user_id": 2, "source_code": 123}).status_code, 400)

    def test_compare_validation(self):
        self.assertEqual(self.post("/api/demo/compare", {"a": "int x;", "b": "int y;", "threshold": "abc"}).status_code, 400)
        self.assertEqual(self.post("/api/demo/compare", {"a": "int x;", "b": "int y;", "n": 9}).status_code, 400)
        self.assertEqual(self.post("/api/demo/compare", {"a": "int x;", "b": "int y;", "weights": [1]}).status_code, 400)
        self.assertEqual(self.post("/api/demo/compare", {"a": 5, "b": "int y;"}).status_code, 400)
        self.assertEqual(self.post("/api/demo/compare", {"a": "int x;", "b": "int y;"}).status_code, 200)

    def test_oversized_code_is_rejected_not_truncated(self):
        big = "x" * 50_001
        self.assertEqual(self.post("/api/demo/compare", {"a": big, "b": "int y;"}).status_code, 400)
        self.assertEqual(self.post("/api/demo/pipeline", {"code": big}).status_code, 400)

    def test_plant_validation(self):
        self.assertEqual(self.post("/api/demo/plant", {"submission_id": 1, "kind": "nope"}).status_code, 400)
        self.assertEqual(self.post("/api/demo/plant", {"submission_id": "x"}).status_code, 400)


@unittest.skipUnless(importlib.util.find_spec("pandas") and importlib.util.find_spec("seaborn"),
                     "experiment packages not installed")
class TestBenchmarkSscdLoader(unittest.TestCase):
    def test_fragments_and_pairs_use_matching_ids(self):
        from experiments.run_similarity_benchmarks import load_sscd_fragments
        root = Path(tempfile.mkdtemp(prefix="sscd_fake_"))
        (root / "dataset_c" / "1" / "private").mkdir(parents=True)
        (root / "dataset_c" / "1" / "open_source").mkdir(parents=True)
        (root / "dataset_c" / "1" / "private" / "a.c").write_text("x\nint f(int a){return a+1;}\ny\n")
        (root / "dataset_c" / "1" / "open_source" / "b.c").write_text("int g(int b){return b+1;}\n")
        (root / "dataset_c.csv").write_text(
            "private_path,private_start_line,private_end_line,os_path,os_path_start_line,os_path_end_line,granularity\n"
            "dataset_c/1/private/a.c,2,2,dataset_c/1/open_source/b.c,1,1,function\n")
        frags, pairs = load_sscd_fragments(str(root))
        self.assertEqual(len(frags), 2)
        self.assertEqual(pairs, {tuple(sorted(f["id"] for f in frags))})
        self.assertTrue(all(f["tokens"][:2] == ["INT", "ID"] for f in frags))


if __name__ == "__main__":
    unittest.main()
