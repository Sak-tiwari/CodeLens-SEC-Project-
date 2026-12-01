"""Preprocessing: normalization levels from the CodeLens methodology (Student 1).

Each level removes one kind of difference that does not change what a
program does, so that similarity measures look at structure instead:

    Level 0  raw text                 the code exactly as submitted (baseline)
    Level 1  whitespace normalization extra spaces, tabs, blank lines removed
    Level 2  comment removal          // and /* */ comments removed
    Level 3  literal normalization    10 -> NUMBER, "hi" -> STRING, 'a' -> CHAR
    Level 4  identifier normalization sum, total, x -> ID

Levels 3 and 4 work on tokens, so they live in analysis/tokenizer/c_tokenizer.py
(see token_names). This file handles the text levels and puts all levels
side by side for the dashboard's pipeline viewer.
"""
import re

from analysis.tokenizer.c_tokenizer import scan, tokenize, token_names

# A "word character" is a letter, digit or underscore.
_WORD = re.compile(r"[A-Za-z0-9_]")


def strip_comments(code):
    """Remove // and /* */ comments without touching string/char literals."""
    out, pos = [], 0
    for t in scan(code):
        if t.kind == "comment":
            out.append(code[pos:t.start])
            out.append(" " if t.lexeme.startswith("/*") else "")
            pos = t.end
    out.append(code[pos:])
    return "".join(out)


# ---------------------------------------------------------------------------
# Level 1: whitespace normalization
# ---------------------------------------------------------------------------

def normalize_whitespace(code):
    """Clean up spacing but keep one line per source line.

    - runs of spaces and tabs become one space
    - spaces at the start and end of each line are removed (indentation)
    - empty lines are dropped

    Example:
        "    int   x;\\n\\n\\n  x = 1;"   ->   "int x;\\nx = 1;"

    Line breaks are kept on purpose: a // comment ends at the end of its
    line, so joining lines here could turn code into comment text.
    """
    cleaned_lines = []
    for line in code.splitlines():
        line = re.sub(r"[ \t]+", " ", line)   # many spaces/tabs -> one space
        line = line.strip()                   # remove indentation and trailing spaces
        if line:                              # skip empty lines
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


# ---------------------------------------------------------------------------
# Levels 1 + 2 together: canonical text
# ---------------------------------------------------------------------------

def _needs_space(previous, current):
    """True if two neighbouring tokens would merge without a space.

    "int" + "x"  -> needs a space, otherwise it becomes "intx"
    "x"   + "="  -> no space needed, "x=" is still two tokens
    """
    if previous in ("", "\n"):       # start of text, or right after a # line
        return False
    return bool(_WORD.match(previous[-1])) and bool(_WORD.match(current[0]))


def canonical_text(code):
    """Comment-free text with all unnecessary whitespace removed.

    `if(x>0){y++;}` and the same statement spread over four indented lines
    produce identical output:

        if (x > 0)
        {                 ->   if(x>0){y++;}
            y++;
        }

    How it works: we rebuild the program from its tokens (comments are not
    tokens, so they disappear) and put a space only where two words would
    otherwise merge. #include / #define lines stay on their own line,
    because in C a directive ends at the end of its line.
    """
    pieces = []
    previous = ""       # text of the previous token

    for token in tokenize(code):
        if token.kind == "preproc":
            pieces.append("\n" + token.lexeme + "\n")
            previous = "\n"
            continue

        if _needs_space(previous, token.lexeme):
            pieces.append(" ")
        pieces.append(token.lexeme)
        previous = token.lexeme

    return "".join(pieces).strip()


# ---------------------------------------------------------------------------
# All levels side by side
# ---------------------------------------------------------------------------

def representations(code):
    """All normalization stages for one program (used by the pipeline viewer).

    Keys, from least to most normalized:
        raw              Level 0: code as submitted
        whitespace       Level 1: spacing cleaned
        no_comments      Levels 1 + 2: comments removed, spacing cleaned
        canonical        Levels 1 + 2: compact single-line form
        tokens_literals  Level 3: token list, real names kept, literals -> NUMBER/STRING/CHAR
        tokens           Level 4: token list, names -> ID as well
    """
    no_comments = strip_comments(code)
    return {
        "raw": code,
        "whitespace": normalize_whitespace(code),
        "no_comments": normalize_whitespace(no_comments),
        "canonical": canonical_text(code),
        "tokens_literals": token_names(code, normalize_identifiers=False, normalize_literals=True),
        "tokens": token_names(code),
    }
