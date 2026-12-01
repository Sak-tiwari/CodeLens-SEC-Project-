"""ITSP dataset parser (Student 1).

Reads the IIT Kanpur ITSP dataset and turns its loose files into simple
Python dictionaries that the rest of CodeLens can use.

How the dataset folder looks
----------------------------
    dataset/
        Lab-3/ ... Lab-12/
            2810/                  <- one folder per problem (problem ID)
                Main.c             <- problem statement + instructor solution
                270010_buggy.c     <- a student's program that fails a test
                270010_correct.c   <- the same student's later, passing version
        test/
            in.2810.1.txt          <- input of test 1 for problem 2810
            out.2810.1.txt         <- expected output of test 1 for problem 2810

What we get after parsing
-------------------------
    74 problems, 1,322 student programs (661 buggy + 661 correct), 485 tests.

How to get the dataset
----------------------
    git clone --depth 1 https://github.com/jyi/ITSP.git datasets/ITSP
"""

import re
from pathlib import Path

# File name patterns.
#   270010_buggy.c   -> student ID "270010", version "buggy"
#   in.2810.1.txt    -> kind "in", problem "2810", test number "1"
STUDENT_FILE = re.compile(r"^(\d+)_(buggy|correct)\.c$")
TEST_FILE = re.compile(r"^(in|out)\.(\d+)\.(\d+)\.txt$")

# Pass counts written at the top of every student file, e.g. "numPass=0, numTotal=4".
PASS_COUNTS = re.compile(r"numPass=(\d+),\s*numTotal=(\d+)")


# ---------------------------------------------------------------------------
# Step 1: read one file safely
# ---------------------------------------------------------------------------

def read_file(path):
    """Read a text file without crashing, and use \\n for every line ending.

    Some ITSP files use Windows line endings (\\r\\n) and one contains a
    non-UTF-8 byte, so we replace bad bytes instead of raising an error.
    """
    text = Path(path).read_bytes().decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


# ---------------------------------------------------------------------------
# Step 2: separate the dataset's results note from the student's code
# ---------------------------------------------------------------------------

def split_results_note(text):
    """Return (note, code) for one student file.

    Every student file starts with a note the dataset added, for example:

        /*numPass=0, numTotal=4
        Verdict:WRONG_ANSWER, Visibility:1, Input:"1 1", ...
        */

    The student did not write it, so it must NOT be compared with other
    programs. It also contains hidden test cases, so never show it to students.
    Files without a note are returned unchanged with an empty note.
    """
    if text.startswith("/*numPass="):
        end = text.find("*/")
        if end != -1:
            note = text[:end + 2]
            code = text[end + 2:].lstrip("\n")
            return note, code
    return "", text


# ---------------------------------------------------------------------------
# Step 3: read the problem statement from Main.c
# ---------------------------------------------------------------------------

def read_problem(main_c_path):
    """Return (statement, instructor_code) from a Main.c file.

    The problem statement is the first /* ... */ comment in Main.c.
    Everything after it is the instructor's solution.
    Main.c is NOT a student submission.
    """
    text = read_file(main_c_path).lstrip()
    if text.startswith("/*"):
        end = text.find("*/")
        if end != -1:
            statement = text[2:end].strip()
            instructor_code = text[end + 2:].lstrip("\n")
            return statement, instructor_code
    return "", text


def make_title(statement):
    """Short title = first line of the real task.

    Many statements begin with a marks ANNOUNCEMENT, so we skip it.
    """
    # The announcement usually ends with a line of dashes: "-------"
    task = re.split(r"\n-{5,}\n", statement)[-1].strip()
    # Some statements have no dash line, only a blank line after the announcement.
    if task.startswith("ANNOUNCEMENT"):
        task = task.split("\n\n", 1)[-1].strip()
    first_line = task.split("\n")[0]
    return first_line[:80]


# ---------------------------------------------------------------------------
# Step 4: read all test cases
# ---------------------------------------------------------------------------

def read_tests(test_folder):
    """Read every test file and group them by problem.

    Returns: {problem_id: [{"test_no": 1, "input": "...", "expected": "..."}, ...]}

    All tests live in ONE flat folder (dataset/test), not inside each problem
    folder, so we use the problem ID written in each file name.
    """
    grouped = {}   # {problem_id: {test_no: {"input": ..., "expected": ...}}}

    for path in sorted(Path(test_folder).glob("*.txt")):
        match = TEST_FILE.match(path.name)
        if match is None:
            continue
        kind, problem_id, test_no = match.groups()
        field = "input" if kind == "in" else "expected"

        tests_of_problem = grouped.setdefault(problem_id, {})
        one_test = tests_of_problem.setdefault(int(test_no), {"input": "", "expected": ""})
        one_test[field] = read_file(path)

    # Turn the inner dictionaries into sorted lists.
    result = {}
    for problem_id, tests in grouped.items():
        result[problem_id] = [
            {"test_no": no, "input": t["input"], "expected": t["expected"]}
            for no, t in sorted(tests.items())
        ]
    return result


# ---------------------------------------------------------------------------
# Step 5: read the student programs of one problem
# ---------------------------------------------------------------------------

def read_submissions(problem_folder):
    """Read every <id>_buggy.c and <id>_correct.c file in one problem folder."""
    submissions = []

    for path in sorted(Path(problem_folder).glob("*.c")):
        match = STUDENT_FILE.match(path.name)
        if match is None:          # skips Main.c (and anything unexpected)
            continue

        student_id, version = match.groups()
        note, code = split_results_note(read_file(path))
        counts = PASS_COUNTS.search(note)

        submissions.append({
            "external_id": student_id,       # number from the file name
            "version": version,              # "buggy" or "correct"
            "path": str(path),
            "code": code,                    # student code only (note removed)
            "results_note": note,            # keep private: has hidden tests
            "num_pass": int(counts.group(1)) if counts else None,
            "num_total": int(counts.group(2)) if counts else None,
        })
    return submissions


# ---------------------------------------------------------------------------
# Step 6: parse the whole dataset
# ---------------------------------------------------------------------------

def parse_itsp(dataset_folder):
    """Parse the whole ITSP dataset.

    dataset_folder is the folder that contains Lab-3 ... Lab-12 and test/.

    Returns a list with one dictionary per problem:
        {
          "lab": "Lab-3",
          "problem_id": "2810",
          "title": "Write a C program to calculate the area of ...",
          "statement": "...full problem text...",
          "instructor_code": "...",
          "tests": [{"test_no": 1, "input": "...", "expected": "..."}, ...],
          "submissions": [{"external_id": "270010", "version": "buggy", ...}, ...]
        }
    """
    root = Path(dataset_folder)
    if not (root / "test").is_dir():
        raise FileNotFoundError(
            f"'{root}' has no 'test' folder. Pass the ITSP 'dataset' folder, "
            "e.g. datasets/ITSP/dataset")

    all_tests = read_tests(root / "test")

    # Sort labs by number so Lab-10 comes after Lab-9, not after Lab-1.
    lab_folders = [p for p in root.glob("Lab-*") if p.is_dir()]
    lab_folders.sort(key=lambda p: int(p.name.split("-")[1]))

    problems = []
    for lab in lab_folders:
        for problem_folder in sorted(p for p in lab.iterdir() if p.is_dir()):
            problem_id = problem_folder.name

            main_c = problem_folder / "Main.c"
            if main_c.exists():
                statement, instructor_code = read_problem(main_c)
            else:
                statement, instructor_code = "", ""

            problems.append({
                "lab": lab.name,
                "problem_id": problem_id,
                "title": make_title(statement),
                "statement": statement,
                "instructor_code": instructor_code,
                "tests": all_tests.get(problem_id, []),
                "submissions": read_submissions(problem_folder),
            })
    return problems


def all_submissions(problems):
    """Flatten the problems into one list of (problem, submission) pairs."""
    return [(p, s) for p in problems for s in p["submissions"]]


# ---------------------------------------------------------------------------
# Step 7: check the data and report problems (never fix them silently)
# ---------------------------------------------------------------------------

def check_dataset(problems):
    """Return a list of warning messages about the parsed data."""
    warnings = []
    for p in problems:
        if not p["tests"]:
            warnings.append(f"Problem {p['problem_id']} has no tests")

        # The results note says how many tests existed; compare with the folder.
        mismatched = [s for s in p["submissions"]
                      if s["num_total"] is not None and s["num_total"] != len(p["tests"])]
        if mismatched:
            warnings.append(
                f"Problem {p['problem_id']}: note says {mismatched[0]['num_total']} tests, "
                f"folder has {len(p['tests'])} ({len(mismatched)} files)")
    return warnings


def summary(problems):
    """Short text summary, e.g. for printing in a notebook."""
    subs = [s for _, s in all_submissions(problems)]
    buggy = sum(1 for s in subs if s["version"] == "buggy")
    lines = [
        f"Labs:          {len({p['lab'] for p in problems})}",
        f"Problems:      {len(problems)}",
        f"Student files: {len(subs)} ({buggy} buggy, {len(subs) - buggy} correct)",
        f"Test cases:    {sum(len(p['tests']) for p in problems)}",
    ]
    warnings = check_dataset(problems)
    lines.append(f"Warnings:      {len(warnings)}")
    lines += ["  - " + w for w in warnings]
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    folder = sys.argv[1] if len(sys.argv) > 1 else "datasets/ITSP/dataset"
    print(summary(parse_itsp(folder)))
