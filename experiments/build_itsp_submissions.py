"""Build itsp_submissions.json for the similarity experiments (Student 1).

Runs Student 1's whole pipeline on every ITSP student program:

    parse dataset -> remove comments -> tokenize -> ID / NUMBER labels -> n-grams

and saves the result in the format that experiments/run_similarity_benchmarks.py
reads (see load_itsp_submissions there). Each record looks like:

    {
      "submission_id": "2810_270010_correct",
      "problem_id": "2810",
      "version": "correct",
      "tokens": ["INT", "ID", "LPAREN", ...],
      "token_frequencies": {"ID": 21, "SEMICOLON": 9, ...},
      "ngrams": ["INT ID LPAREN", ...],
      "length": 118
    }

Usage:
    git clone --depth 1 https://github.com/jyi/ITSP.git datasets/ITSP
    python -m experiments.build_itsp_submissions
    python -m experiments.build_itsp_submissions --only correct --n 3 --out output/itsp_submissions.json
"""
import argparse
import json
import os
import sys
import time

# Allow running as a plain script too: python experiments/build_itsp_submissions.py
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from analysis.dataset.itsp_parser import all_submissions, parse_itsp, summary  # noqa: E402
from analysis.preprocessing.comments import strip_comments  # noqa: E402
from analysis.tokenizer.c_tokenizer import token_names  # noqa: E402
from analysis.tokenizer.ngrams import ngram_set, token_frequencies  # noqa: E402


def build_record(problem, submission, n):
    """Student 1's representation of one student program."""
    # token_names skips comments itself; strip_comments is called here so the
    # comment-removal step is visible and can be timed on its own.
    code = strip_comments(submission["code"])
    tokens = token_names(code)
    return {
        "submission_id": f"{problem['problem_id']}_{submission['external_id']}_{submission['version']}",
        "problem_id": problem["problem_id"],
        "version": submission["version"],
        "tokens": tokens,
        "token_frequencies": token_frequencies(tokens),
        "ngrams": sorted(ngram_set(tokens, n)),   # JSON has no sets, so save a sorted list
        "length": len(tokens),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", default="datasets/ITSP/dataset",
                        help="ITSP 'dataset' folder (contains Lab-3 ... Lab-12 and test/)")
    parser.add_argument("--out", default="output/itsp_submissions.json")
    parser.add_argument("--n", type=int, default=3, help="n-gram size (default 3)")
    parser.add_argument("--only", choices=["buggy", "correct"],
                        help="keep only buggy or only correct versions")
    args = parser.parse_args()

    start = time.perf_counter()
    problems = parse_itsp(args.dataset)
    print(summary(problems))

    records = []
    for problem, submission in all_submissions(problems):
        if args.only and submission["version"] != args.only:
            continue
        records.append(build_record(problem, submission, args.n))

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(records, f)

    seconds = time.perf_counter() - start
    print(f"\nSaved {len(records)} submissions (n = {args.n}) to {args.out} in {seconds:.1f} s")


if __name__ == "__main__":
    main()
