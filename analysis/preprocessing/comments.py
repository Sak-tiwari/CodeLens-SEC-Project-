"""Comment removal: normalization level 2 (Student 1).

Comments are notes for humans. The compiler ignores them, so two programs
that differ only in their comments do the same thing. We remove them before
comparing programs.

The tricky part
---------------
Text that looks like a comment can appear inside a string:

    printf("Visit http://site.com /* not a comment */");

A simple "delete everything after //" rule would break this line. To avoid
that, we let the tokenizer read the code from left to right. When it reaches
the opening quote, it reads the whole string as ONE token, so the // and /*
inside it are never seen as comments.

Example
-------
    int x; // counter            int x;
    /* main loop */        ->      for(...)
    for(...)
"""
from analysis.tokenizer.c_tokenizer import scan


def strip_comments(code):
    """Remove // and /* */ comments without touching string/char literals.

    - A /* block */ comment is replaced by one space, so `int/**/x` becomes
      `int x` and does not merge into the single word `intx`.
    - A // line comment is removed up to the end of its line; the line break
      itself stays, so the next line does not move up.
    - A /* that is never closed is not treated as a comment; the text stays.
    """
    pieces = []
    copied_up_to = 0          # position in `code` we have already copied

    for token in scan(code):
        if token.kind != "comment":
            continue

        # Copy the code between the previous comment and this one.
        pieces.append(code[copied_up_to:token.start])

        # Replace the comment itself.
        if token.lexeme.startswith("/*"):
            pieces.append(" ")   # block comment -> one space
        # line comment -> nothing

        copied_up_to = token.end

    # Copy whatever is left after the last comment.
    pieces.append(code[copied_up_to:])
    return "".join(pieces)
