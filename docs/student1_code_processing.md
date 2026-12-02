# Student 1: Code Processing

Task 56 gives Student 1 six jobs. Together they turn raw C files into clean,
comparable forms that the similarity engine (Student 2) can score.

```
ITSP files ─► parse ─► remove comments ─► clean whitespace ─► tokens ─► ID / NUMBER ─► n-grams ─► similarity
             (1)          (3)                  (2)             (4)         (5)           (6)
```

## Where each part lives

| # | Task 56 item | File | Main functions |
|---|---|---|---|
| 1 | ITSP dataset parsing | `analysis/dataset/itsp_parser.py` | `parse_itsp`, `check_dataset`, `summary` |
| 2 | Preprocessing | `analysis/preprocessing/normalizer.py` | `normalize_whitespace`, `canonical_text`, `representations` |
| 3 | Comments | `analysis/preprocessing/comments.py` | `strip_comments` |
| 4 | Tokenizer | `analysis/tokenizer/c_tokenizer.py` | `scan`, `tokenize` |
| 5 | Identifier normalization | `analysis/tokenizer/c_tokenizer.py` | `token_names`, `user_identifiers` |
| 6 | N-grams | `analysis/tokenizer/ngrams.py` | `ngram_list`, `ngram_set`, `token_frequencies` |
| – | Hand-over to Student 2 | `analysis/prepare.py` | `prepare_submission` |
| – | Export for experiments | `experiments/build_itsp_submissions.py` | writes `output/itsp_submissions.json` |
| – | Tests | `tests/test_student1_code_processing.py` | 39 tests |

## One example, step by step

```c
// add the marks
int total = 0;
total += 10;
```

| Step | Result |
|---|---|
| Remove comments | `int total = 0;` / `total += 10;` |
| Canonical text | `int total=0;total+=10;` |
| Tokens | `INT total ASSIGN 0 SEMICOLON total PLUS_ASSIGN 10 SEMICOLON` |
| Normalize names and values | `INT ID ASSIGN NUMBER SEMICOLON ID PLUS_ASSIGN NUMBER SEMICOLON` |
| 3-grams | `INT ID ASSIGN`, `ID ASSIGN NUMBER`, `ASSIGN NUMBER SEMICOLON`, ... |

A program that uses `sum` and `25` instead gives exactly the same tokens.

## How to run

```bash
# 1. Download the dataset (not committed to this repo)
git clone --depth 1 https://github.com/jyi/ITSP.git datasets/ITSP

# 2. Check the dataset
python -m analysis.dataset.itsp_parser datasets/ITSP/dataset

# 3. Build the file for the similarity experiments
python -m experiments.build_itsp_submissions            # all 1,322 programs
python -m experiments.build_itsp_submissions --only correct

# 4. Run the tests
python -m pytest tests/test_student1_code_processing.py -v
```

## Facts about the ITSP dataset

- 10 labs, 74 problems, 485 test cases.
- **661 is the number of pairs.** Each student has a buggy and a correct
  version, so there are **1,322** student programs. `Main.c` (the problem
  statement and instructor solution) is not a submission.
- Every student file starts with a **results note** added by the dataset
  (`numPass`, verdicts, inputs). The parser removes it before any comparison
  and keeps the pass counts separately. The note includes hidden tests, so it
  must never be shown to students.
- All tests are in one folder, `dataset/test/`, matched to problems by the
  number in the file name.
- **Known data issue:** problems 2932, 3105 and 3294 have one more test file
  than their notes report (21 student files). `check_dataset` reports this.

## Design decisions to explain

- **Comments are removed with the tokenizer, not a plain regex.** The
  tokenizer reads a whole string as one token, so `"http://x.com"` is never
  mistaken for a comment.
- **A `/* */` comment becomes one space**, so `int/**/x` stays `int x`.
- **Longest match:** operators are tried longest first, so `<=` is one token.
- **Keywords keep their labels** (`FOR`, `IF`, `INT`) because they show
  structure; user names become `ID` because they are free choices.
- **Every identifier becomes `ID`, including `printf`.** `user_identifiers`
  still separates the student's own names from library names.
- **N-grams keep order;** token frequencies do not. Both are produced.
  For a program shorter than *n*, the whole program is used as one n-gram.

## Limitations

- Not a full C parser: it labels pieces but does not check grammar.
- Changes such as `for` → `while` or `x += y` → `x = x + y` change the tokens
  a little, so similarity drops slightly.
- Every identifier becomes `ID`, so `a = b;` and `b = a;` look the same.
- High similarity is a signal for human review, never proof of plagiarism.
