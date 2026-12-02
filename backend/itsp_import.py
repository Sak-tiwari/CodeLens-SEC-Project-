"""Import the ITSP dataset into the CodeLens database (Student 1).

Mapping (README section 7):
    each ITSP problem        -> one ASSIGNMENT  (external_ref = "itsp:<problem id>")
    each in/out file pair    -> one TEST_CASE
    each <id>_buggy.c        -> SUBMISSION version 1 of user "ITSP <id>"
    each <id>_correct.c      -> SUBMISSION version 2 of the same user

The dataset's results note (numPass, verdicts, hidden test inputs) is removed
by the parser and is NEVER stored in the database, so students cannot see it.
Its pass count is only used here to check that our GCC runner agrees with the
grades recorded in the dataset.

Importing is idempotent: a problem whose assignment already exists is skipped.

Usage (from the repository root):
    git clone --depth 1 https://github.com/jyi/ITSP.git datasets/ITSP
    python -m backend.itsp_import                       # all 74 problems, compile + test
    python -m backend.itsp_import --labs Lab-3 Lab-4    # only some labs
    python -m backend.itsp_import --problems 2810 2811  # only some problems
    python -m backend.itsp_import --no-run              # import without compiling
"""
import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from analysis.dataset.itsp_parser import check_dataset, parse_itsp
from backend import database as db
from backend import services as svc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATASET = os.path.join(ROOT, "datasets", "ITSP", "dataset")
VERSION_ORDER = {"buggy": 0, "correct": 1}   # buggy is the earlier attempt, so it becomes version 1


def select_problems(problems, labs=None, problem_ids=None):
    """Keep only the requested labs / problem IDs (None = keep everything)."""
    labs = set(labs or [])
    problem_ids = {str(p) for p in (problem_ids or [])}
    return [p for p in problems
            if (not labs or p["lab"] in labs) and (not problem_ids or p["problem_id"] in problem_ids)]


def _assignment_title(problem):
    title = problem["title"] or "ITSP problem"
    return f"ITSP {problem['lab']} #{problem['problem_id']}: {title}"


def import_problem(problem):
    """Insert one problem with its tests and submissions.

    Returns (assignment_id, [(submission_id, dataset_submission), ...]) or
    (None, []) when the problem was imported before.
    """
    ref = "itsp:" + problem["problem_id"]
    if svc.one("SELECT 1 x FROM assignments WHERE external_ref=?", (ref,)):
        return None, []

    with db.connect() as c:
        aid = c.execute(
            "INSERT INTO assignments(title, description, external_ref) VALUES (?,?,?)",
            (_assignment_title(problem), problem["statement"], ref),
        ).lastrowid
        c.executemany(
            "INSERT INTO test_cases(assignment_id, input_data, expected_output) VALUES (?,?,?)",
            [(aid, t["input"], t["expected"]) for t in problem["tests"]],
        )

    created = []
    subs = sorted(problem["submissions"], key=lambda s: (s["external_id"], VERSION_ORDER[s["version"]]))
    for s in subs:
        uid = svc.get_or_create_user("ITSP " + s["external_id"])
        sid = svc.create_submission(aid, uid, s["code"], origin="itsp-" + s["version"])
        created.append((sid, s))
    return aid, created


def import_itsp(dataset_dir=None, labs=None, problem_ids=None, evaluate=True,
                workers=4, timeout=2.0, progress=None):
    """Import (part of) ITSP and optionally compile and test every program.

    Returns a summary dict. `progress(done, total)` is called while evaluating.
    """
    start = time.perf_counter()
    db.init_db()
    problems = select_problems(parse_itsp(dataset_dir or DEFAULT_DATASET), labs, problem_ids)
    if not problems:
        raise ValueError("No ITSP problems match the given labs/problems")

    assignments, skipped, created = 0, 0, []
    for p in problems:
        aid, subs = import_problem(p)
        if aid is None:
            skipped += 1
        else:
            assignments += 1
            created += subs

    summary = {
        "problems_selected": len(problems),
        "assignments_created": assignments,
        "assignments_skipped": skipped,
        "tests_created": sum(len(p["tests"]) for p in problems) if assignments else 0,
        "submissions_created": len(created),
        "warnings": check_dataset(problems),
        "evaluated": 0,
    }

    if evaluate and created:
        statuses, agree, compared = {}, 0, 0
        done = 0
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {pool.submit(svc.evaluate_submission, sid, timeout): s for sid, s in created}
            for fut in as_completed(futures):
                s, result = futures[fut], fut.result()
                statuses[result["overall_status"]] = statuses.get(result["overall_status"], 0) + 1
                # Compare with the grade recorded in the dataset, when the test count matches.
                if s["num_pass"] is not None and s["num_total"] == result["total"]:
                    compared += 1
                    agree += s["num_pass"] == result["passed"]
                done += 1
                if progress:
                    progress(done, len(created))
        summary.update(
            evaluated=len(created),
            statuses=dict(sorted(statuses.items())),
            dataset_agreement={"compared": compared, "same_pass_count": agree,
                               "rate": round(agree / compared, 4) if compared else None},
        )

    summary["seconds"] = round(time.perf_counter() - start, 1)
    return summary


def format_summary(s):
    lines = [
        f"Problems selected:    {s['problems_selected']}",
        f"Assignments created:  {s['assignments_created']} (skipped, already imported: {s['assignments_skipped']})",
        f"Submissions created:  {s['submissions_created']}",
    ]
    if s.get("statuses"):
        lines.append("Outcomes:             " + ", ".join(f"{k} {v}" for k, v in s["statuses"].items()))
        a = s["dataset_agreement"]
        if a["compared"]:
            lines.append(f"Agrees with ITSP:     {a['same_pass_count']}/{a['compared']} programs "
                         f"have the same pass count as the dataset ({a['rate']:.1%})")
    for w in s["warnings"]:
        lines.append("Warning: " + w)
    lines.append(f"Time:                 {s['seconds']} s")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Import the ITSP dataset into the CodeLens database.")
    ap.add_argument("--dataset", default=DEFAULT_DATASET, help="ITSP 'dataset' folder (has Lab-3 ... Lab-12 and test/)")
    ap.add_argument("--labs", nargs="*", help="only these labs, e.g. Lab-3 Lab-4")
    ap.add_argument("--problems", nargs="*", help="only these problem IDs, e.g. 2810 2811")
    ap.add_argument("--no-run", action="store_true", help="import without compiling and testing")
    ap.add_argument("--workers", type=int, default=4, help="parallel compile/test workers (default 4)")
    args = ap.parse_args(argv)

    def progress(done, total):
        if done == total or done % 50 == 0:
            print(f"  evaluated {done}/{total}", flush=True)

    s = import_itsp(args.dataset, args.labs, args.problems, evaluate=not args.no_run,
                    workers=args.workers, progress=progress)
    print(format_summary(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
