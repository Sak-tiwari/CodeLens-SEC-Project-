"""Tests for Student 1's code processing.

Covers each part in Task 56 order:
    1. ITSP dataset parsing      4. tokenizer
    2. preprocessing             5. identifier (and literal) normalization
    3. comment removal           6. n-grams

Run:  python -m pytest tests/test_student1_code_processing.py -v
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from analysis.dataset.itsp_parser import (  # noqa: E402
    check_dataset, make_title, parse_itsp, split_results_note)
from analysis.prepare import prepare_submission  # noqa: E402
from analysis.preprocessing.comments import strip_comments  # noqa: E402
from analysis.preprocessing.normalizer import canonical_text, normalize_whitespace  # noqa: E402
from analysis.tokenizer.c_tokenizer import scan, token_names, tokenize, user_identifiers  # noqa: E402
from analysis.tokenizer.ngrams import ngram_list, ngram_set, token_frequencies  # noqa: E402


def names(code):
    """Labels of all tokens, with identifiers and literals normalized."""
    return token_names(code)


# ---------------------------------------------------------------------------
# 1. ITSP dataset parsing
# ---------------------------------------------------------------------------

class TestDatasetParsing(unittest.TestCase):
    """Builds a tiny fake ITSP folder with the same layout as the real one."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="itsp_test_"))
        problem = self.root / "Lab-3" / "2810"
        problem.mkdir(parents=True)
        (self.root / "test").mkdir()

        (problem / "Main.c").write_text(
            "/*\nANNOUNCEMENT: marks for comments\n----------\n\n"
            "Write a C program to add two numbers.\n*/\nint main(){return 0;}\n")
        (problem / "100_buggy.c").write_text(
            "/*numPass=0, numTotal=2\nVerdict:WRONG_ANSWER, Input:\"1 2\"\n*/\n"
            "int main(){return 1;}\n")
        (problem / "100_correct.c").write_bytes(
            b"/*numPass=2, numTotal=2\r\nVerdict:ACCEPTED\r\n*/\r\nint main(){return 0;}\r\n")
        for no in (1, 2):
            (self.root / "test" / f"in.2810.{no}.txt").write_text(f"{no} {no}\n")
            (self.root / "test" / f"out.2810.{no}.txt").write_text(f"{2 * no}\n")

    def test_counts_and_fields(self):
        problems = parse_itsp(self.root)
        self.assertEqual(len(problems), 1)
        p = problems[0]
        self.assertEqual((p["lab"], p["problem_id"]), ("Lab-3", "2810"))
        self.assertEqual(p["title"], "Write a C program to add two numbers.")
        self.assertEqual(len(p["tests"]), 2)
        self.assertEqual(p["tests"][1], {"test_no": 2, "input": "2 2\n", "expected": "4\n"})

    def test_main_c_is_not_a_submission(self):
        subs = parse_itsp(self.root)[0]["submissions"]
        self.assertEqual(sorted(s["version"] for s in subs), ["buggy", "correct"])

    def test_results_note_removed_and_counts_kept(self):
        subs = {s["version"]: s for s in parse_itsp(self.root)[0]["submissions"]}
        self.assertNotIn("numPass", subs["buggy"]["code"])
        self.assertEqual((subs["buggy"]["num_pass"], subs["buggy"]["num_total"]), (0, 2))
        self.assertEqual(subs["correct"]["num_pass"], 2)

    def test_windows_line_endings_normalized(self):
        correct = [s for s in parse_itsp(self.root)[0]["submissions"] if s["version"] == "correct"][0]
        self.assertNotIn("\r", correct["code"])

    def test_mismatched_test_count_is_reported(self):
        (self.root / "test" / "in.2810.3.txt").write_text("3 3\n")
        (self.root / "test" / "out.2810.3.txt").write_text("6\n")
        warnings = check_dataset(parse_itsp(self.root))
        self.assertEqual(len(warnings), 1)
        self.assertIn("2810", warnings[0])

    def test_wrong_folder_gives_clear_error(self):
        with self.assertRaises(FileNotFoundError):
            parse_itsp(self.root / "Lab-3")

    def test_split_results_note_without_note(self):
        self.assertEqual(split_results_note("int x;"), ("", "int x;"))

    def test_title_without_dash_line(self):
        self.assertEqual(make_title("ANNOUNCEMENT: marks\n- indent\n\nFind the max."), "Find the max.")


# ---------------------------------------------------------------------------
# 2. Preprocessing (whitespace)
# ---------------------------------------------------------------------------

class TestPreprocessing(unittest.TestCase):
    def test_whitespace_keeps_lines_but_cleans_them(self):
        self.assertEqual(normalize_whitespace("    int   x;\n\n\n  x = 1;  "), "int x;\nx = 1;")

    def test_brief_example_becomes_identical(self):
        self.assertEqual(canonical_text("if(x>0){y++;}"),
                         canonical_text("if (x > 0)\n{\n    y++;\n}\n"))

    def test_words_are_not_merged(self):
        self.assertEqual(canonical_text("int   x ;  return  0 ;"), "int x;return 0;")

    def test_include_line_stays_separate(self):
        self.assertEqual(canonical_text("#include <stdio.h>\nint main() { }"),
                         "#include <stdio.h>\nint main(){}")

    def test_canonical_drops_comments(self):
        self.assertEqual(canonical_text("int x; // note\n/* c */ x = 1;"), "int x;x=1;")


# ---------------------------------------------------------------------------
# 3. Comment removal
# ---------------------------------------------------------------------------

class TestCommentRemoval(unittest.TestCase):
    def test_line_comment(self):
        self.assertEqual(strip_comments("int a; // x\nint b;"), "int a; \nint b;")

    def test_block_comment_becomes_space(self):
        self.assertEqual(strip_comments("int/**/x;"), "int x;")

    def test_comment_marks_inside_string_are_kept(self):
        src = 'printf("http://x.com /* not a comment */");'
        self.assertEqual(strip_comments(src), src)

    def test_escaped_quote_inside_string(self):
        src = r'p = "a\"//b";'
        self.assertEqual(strip_comments(src), src)

    def test_quote_character(self):
        self.assertEqual(strip_comments("c = '\"'; // q"), "c = '\"'; ")

    def test_multiline_block_comment(self):
        self.assertEqual(strip_comments("a;/* one\ntwo */b;"), "a; b;")

    def test_unclosed_block_comment_is_kept(self):
        self.assertEqual(strip_comments("int a; /* open"), "int a; /* open")


# ---------------------------------------------------------------------------
# 4. Tokenizer
# ---------------------------------------------------------------------------

class TestTokenizer(unittest.TestCase):
    def test_brief_example(self):
        self.assertEqual(names("for(i=0;i<n;i++)\n    sum += a[i];"), [
            "FOR", "LPAREN", "ID", "ASSIGN", "NUMBER", "SEMICOLON", "ID", "LESS_THAN", "ID",
            "SEMICOLON", "ID", "INCREMENT", "RPAREN", "ID", "PLUS_ASSIGN", "ID", "LBRACKET",
            "ID", "RBRACKET", "SEMICOLON"])

    def test_longest_match(self):
        self.assertEqual(names("a<=b"), ["ID", "LESS_EQUAL", "ID"])
        self.assertEqual(names("x+++y"), ["ID", "INCREMENT", "PLUS", "ID"])
        self.assertEqual(names("a<<=1"), ["ID", "LSHIFT_ASSIGN", "NUMBER"])

    def test_keyword_inside_a_name_is_not_a_keyword(self):
        self.assertEqual(names("format"), ["ID"])
        self.assertEqual(names("for"), ["FOR"])

    def test_number_formats(self):
        numbers = [t.lexeme for t in tokenize("3.14 .5 1e-3 0x1F 10L 2.0f")]
        self.assertEqual(numbers, ["3.14", ".5", "1e-3", "0x1F", "10L", "2.0f"])

    def test_char_keyword_and_char_literal_differ(self):
        self.assertEqual(names("char c = 'a';"), ["CHAR", "ID", "ASSIGN", "CHAR", "SEMICOLON"])
        kinds = [t.kind for t in tokenize("char c = 'a';")]
        self.assertEqual(kinds, ["keyword", "ident", "op", "char", "op"])

    def test_include_is_one_token(self):
        tokens = tokenize("  #include <stdio.h>\nint x;")
        self.assertEqual(tokens[0].name, "PREPROC")
        self.assertEqual(tokens[0].lexeme, "#include <stdio.h>")

    def test_token_positions_point_into_source(self):
        src = "int total = 5;"
        for t in tokenize(src):
            if t.kind == "ident":
                self.assertEqual(src[t.start:t.end], "total")

    def test_comments_only_in_scan(self):
        src = "x; // c"
        self.assertIn("comment", [t.kind for t in scan(src)])
        self.assertNotIn("comment", [t.kind for t in tokenize(src)])

    def test_empty_code(self):
        self.assertEqual(tokenize(""), [])


# ---------------------------------------------------------------------------
# 5. Identifier and literal normalization
# ---------------------------------------------------------------------------

class TestIdentifierNormalization(unittest.TestCase):
    def test_renamed_variables_give_same_tokens(self):
        self.assertEqual(names("int sum = 0; sum += x;"), names("int total = 0; total += y;"))

    def test_changed_values_give_same_tokens(self):
        self.assertEqual(names('x = 10; printf("hi");'), names('x = 25; printf("bye");'))

    def test_keywords_kept(self):
        self.assertEqual(names("while (x) return y;")[0], "WHILE")
        self.assertIn("RETURN", names("while (x) return y;"))

    def test_flags_keep_real_text(self):
        self.assertEqual(token_names("int sum = 10;", normalize_identifiers=False),
                         ["INT", "sum", "ASSIGN", "NUMBER", "SEMICOLON"])
        self.assertEqual(token_names("int sum = 10;", normalize_literals=False),
                         ["INT", "ID", "ASSIGN", "10", "SEMICOLON"])

    def test_user_identifiers_skip_library_names(self):
        self.assertEqual(user_identifiers('int sum; printf("%d", sum); main();'), {"sum"})


# ---------------------------------------------------------------------------
# 6. N-grams and token frequencies
# ---------------------------------------------------------------------------

class TestNgrams(unittest.TestCase):
    def test_ngram_list(self):
        self.assertEqual(ngram_list(["A", "B", "C", "D"], 3), ["A B C", "B C D"])

    def test_ngram_set_removes_repeats(self):
        self.assertEqual(ngram_set(["A", "B", "A", "B"], 2), {"A B", "B A"})

    def test_short_and_empty_programs(self):
        self.assertEqual(ngram_set([], 3), set())
        self.assertEqual(ngram_set(["A"], 3), {"A"})
        self.assertEqual(ngram_list(["A"], 3), [])

    def test_token_frequencies(self):
        self.assertEqual(token_frequencies(["ID", "ASSIGN", "ID"]), {"ID": 2, "ASSIGN": 1})

    def test_prepare_submission_shape(self):
        sub = prepare_submission("s1", "int a = 1; // note\nint b = a;")
        self.assertEqual(sub["length"], 10)
        self.assertEqual(sub["freq"]["ID"], 3)
        self.assertIn("INT ID ASSIGN", sub["ngrams"])
        self.assertEqual(sub["identifiers"], {"a", "b"})
        self.assertEqual(sub["norm_text"], "int a=1;int b=a;")


if __name__ == "__main__":
    unittest.main()
