"""C tokenizer (Student 1).

A tokenizer splits source code into small labelled pieces called tokens,
the way a sentence is split into words:

    for(i=0;i<n;i++)          FOR LPAREN ID ASSIGN NUMBER SEMICOLON
        sum += a[i];    ->    ID LESS_THAN ID SEMICOLON ID INCREMENT RPAREN
                              ID PLUS_ASSIGN ID LBRACKET ID RBRACKET SEMICOLON

This is a lightweight tokenizer, not a full C parser: it labels the pieces
but does not check whether the program is valid C. That is enough for
comparing the structure of introductory programs.

Every token remembers where it came from in the source (start and end
positions). Other modules use this to edit the original text safely, for
example to remove comments or rename variables without touching strings.
"""
import re
from collections import namedtuple

# ---------------------------------------------------------------------------
# Words that belong to the C language itself
# ---------------------------------------------------------------------------
# These keep their own label (FOR, IF, INT, ...) because they show the
# program's structure: loops, conditions, types.
KEYWORDS = {
    "auto", "break", "case", "char", "const", "continue", "default", "do",
    "double", "else", "enum", "extern", "float", "for", "goto", "if", "inline",
    "int", "long", "register", "return", "short", "signed", "sizeof", "static",
    "struct", "switch", "typedef", "union", "unsigned", "void", "volatile",
    "while",
}

# ---------------------------------------------------------------------------
# Operators and punctuation, with the label each one gets
# ---------------------------------------------------------------------------
OP_NAMES = {
    # three characters
    "<<=": "LSHIFT_ASSIGN", ">>=": "RSHIFT_ASSIGN", "...": "ELLIPSIS",
    # two characters
    "++": "INCREMENT", "--": "DECREMENT", "->": "ARROW", "<<": "LSHIFT",
    ">>": "RSHIFT", "<=": "LESS_EQUAL", ">=": "GREATER_EQUAL", "==": "EQUAL",
    "!=": "NOT_EQUAL", "&&": "AND", "||": "OR", "+=": "PLUS_ASSIGN",
    "-=": "MINUS_ASSIGN", "*=": "MUL_ASSIGN", "/=": "DIV_ASSIGN",
    "%=": "MOD_ASSIGN", "&=": "AND_ASSIGN", "|=": "OR_ASSIGN",
    "^=": "XOR_ASSIGN",
    # one character
    "+": "PLUS", "-": "MINUS", "*": "STAR", "/": "SLASH",
    "%": "PERCENT", "=": "ASSIGN", "<": "LESS_THAN", ">": "GREATER_THAN",
    "!": "NOT", "&": "AMPERSAND", "|": "PIPE", "^": "CARET", "~": "TILDE",
    "?": "QUESTION", ":": "COLON", ".": "DOT", ",": "COMMA", ";": "SEMICOLON",
    "(": "LPAREN", ")": "RPAREN", "{": "LBRACE", "}": "RBRACE",
    "[": "LBRACKET", "]": "RBRACKET",
}

# Longest operators first, so "<=" is read as ONE token (LESS_EQUAL)
# instead of "<" followed by "=". This is called the longest-match rule.
_OPERATORS = sorted(OP_NAMES, key=len, reverse=True)

# ---------------------------------------------------------------------------
# What each kind of token looks like (regular expressions)
# ---------------------------------------------------------------------------
# The order matters: at each position the FIRST pattern that matches wins.
# Comments and strings come before operators, so "//" inside a string and
# "/" at the start of a comment are handled correctly.
TOKEN_PATTERNS = [
    # // until end of line,  or  /* ... */ (can span several lines)
    ("comment", r"//[^\n]*|/\*.*?\*/"),
    # a whole #include / #define line (must start the line)
    ("preproc", r"^[ \t]*#[^\n]*"),
    # "text", where \" inside does not end the string
    ("string", r'"(?:\\.|[^"\\\n])*"'),
    # 'a', '\n', '\''
    ("char", r"'(?:\\.|[^'\\\n])+'"),
    # 0x1F, 10, 3.14, .5, 1e-3, 2.0f, 100L
    ("number", r"0[xX][0-9a-fA-F]+[uUlL]*"
               r"|(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?[fFuUlL]*"),
    # names: sum, main, _tmp, x1  (keywords are picked out later)
    ("ident", r"[A-Za-z_]\w*"),
    # operators and punctuation, longest first
    ("op", "|".join(re.escape(op) for op in _OPERATORS)),
]

# Join all patterns into one big pattern: (?P<comment>...)|(?P<preproc>...)|...
# re.S lets "." match newlines (for /* multi-line */ comments).
# re.M lets "^" match at the start of every line (for # lines).
_TOKEN_RE = re.compile(
    "|".join(f"(?P<{kind}>{pattern})" for kind, pattern in TOKEN_PATTERNS),
    re.S | re.M,
)

# One token:
#   kind    "keyword", "ident", "number", "string", "char", "op", "preproc" or "comment"
#   lexeme  the exact text, e.g. "sum" or "+="
#   start   where it starts in the source code
#   end     where it ends in the source code
#   name    its label, e.g. "ID", "FOR", "PLUS_ASSIGN", "NUMBER"
Token = namedtuple("Token", "kind lexeme start end name")


def _label(kind, lexeme):
    """Return (kind, name) for one matched piece of text."""
    if kind == "ident":
        if lexeme in KEYWORDS:
            return "keyword", lexeme.upper()     # for -> FOR
        return "ident", "ID"                     # sum -> ID
    if kind == "number":
        return kind, "NUMBER"
    if kind == "string":
        return kind, "STRING"
    if kind == "char":
        return kind, "CHAR"
    if kind == "preproc":
        return kind, "PREPROC"
    if kind == "op":
        return kind, OP_NAMES[lexeme]            # += -> PLUS_ASSIGN
    return kind, "COMMENT"


def scan(code):
    """Yield every token in the code, comments included.

    Characters that match no pattern (spaces, tabs, newlines, or stray
    symbols such as @ or $) are skipped.
    """
    for match in _TOKEN_RE.finditer(code):
        matched_kind = match.lastgroup        # which pattern matched
        lexeme = match.group()
        kind, name = _label(matched_kind, lexeme)
        if kind == "preproc":
            lexeme = lexeme.strip()           # drop indentation before '#'
        yield Token(kind, lexeme, match.start(), match.end(), name)


def tokenize(code):
    """All tokens except comments."""
    return [t for t in scan(code) if t.kind != "comment"]


# ---------------------------------------------------------------------------
# Literal and identifier normalization (levels 3 and 4)
# ---------------------------------------------------------------------------
# Variable names are the programmer's free choice: one student writes `sum`,
# another writes `total` for the same job. Numbers and texts change easily
# too. So for comparison we replace them with general labels:
#
#   sum, total, x   -> ID        (identifier normalization, level 4)
#   10, 3.14        -> NUMBER    (literal normalization, level 3)
#   "hello"         -> STRING
#   'a'             -> CHAR
#
# Keywords (for, if, int) and operators (+=, <=) keep their own labels,
# because they describe the program's structure.

# Library names that are part of the language environment, not names the
# student chose. user_identifiers() leaves these out.
STD_NAMES = {
    "main", "printf", "scanf", "puts", "gets", "fgets", "getchar", "putchar",
    "malloc", "calloc", "realloc", "free", "strlen", "strcpy", "strcmp",
    "strcat", "strncpy", "abs", "sqrt", "pow", "NULL", "EOF", "size_t", "FILE",
    "stdin", "stdout", "stderr", "fopen", "fclose", "exit", "rand", "srand",
    "atoi", "memset", "memcpy", "fprintf", "fscanf", "sprintf", "sscanf",
}

_LITERAL_KINDS = ("number", "string", "char")


def token_names(code, normalize_identifiers=True, normalize_literals=True):
    """Token sequence used by the similarity measures.

    With both flags on (default) user identifiers become ID and literals
    become NUMBER / STRING / CHAR while keywords and operators are preserved.

        int sum = 10;     ->   INT ID ASSIGN NUMBER SEMICOLON
        int total = 25;   ->   INT ID ASSIGN NUMBER SEMICOLON   (same!)

    Turn a flag off to keep the real text instead, which is useful for the
    before/after experiments:

        token_names("int sum = 10;", normalize_identifiers=False)
            -> ["INT", "sum", "ASSIGN", "NUMBER", "SEMICOLON"]

    Note: every identifier becomes ID, including library names such as
    printf. #include lines appear as one PREPROC token.
    """
    names = []
    for token in tokenize(code):
        if token.kind == "ident" and not normalize_identifiers:
            names.append(token.lexeme)           # keep the real name
        elif token.kind in _LITERAL_KINDS and not normalize_literals:
            names.append(token.lexeme)           # keep the real value
        else:
            names.append(token.name)             # use the general label
    return names


def user_identifiers(code):
    """Set of names the student chose (not keywords, not library names).

        user_identifiers('int sum; printf("%d", sum);')  ->  {"sum"}

    Used by the dashboard to explain a pair, e.g. "identifiers mostly renamed".
    """
    return {
        token.lexeme
        for token in tokenize(code)
        if token.kind == "ident" and token.lexeme not in STD_NAMES
    }
