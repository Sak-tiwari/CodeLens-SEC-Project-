"""Token n-grams and token frequencies (Student 1).

After tokenizing, a program is a list of labels such as:

    INT ID ASSIGN NUMBER SEMICOLON

Two simple ways to describe that list for comparison:

1. Token frequencies: how many times each label appears.
       {"INT": 1, "ID": 1, "ASSIGN": 1, "NUMBER": 1, "SEMICOLON": 1}
   Quick to compare (cosine similarity), but it ignores ORDER: two different
   programs can use the same number of loops and assignments.

2. N-grams: every run of n neighbouring tokens. With n = 3:
       "INT ID ASSIGN", "ID ASSIGN NUMBER", "ASSIGN NUMBER SEMICOLON"
   These keep the local order of the code, so they separate programs that
   have similar counts but different logic (Jaccard similarity).

Choosing n: small n (2) matches patterns found in almost every C program;
large n (5) is stricter but breaks after small edits. The project tests
n = 2, 3, 4 and 5 (Experiment 4). The default is 3.
"""
from collections import Counter


def ngram_list(tokens, n):
    """All n-grams in order, each joined into one string.

        ngram_list(["A", "B", "C", "D"], 3)  ->  ["A B C", "B C D"]

    A list of L tokens has L - n + 1 n-grams. If the list is shorter than n,
    there are none.
    """
    return [" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)]


def ngram_set(tokens, n):
    """The set of distinct n-grams, used for Jaccard similarity.

        ngram_set(["A", "B", "A", "B"], 2)  ->  {"A B", "B A"}

    Repeated n-grams are counted once, because Jaccard works on sets.

    Special cases:
      - no tokens               -> empty set
      - fewer than n tokens     -> the whole program as one n-gram, so very
                                   short programs can still be compared
    """
    if not tokens:
        return set()
    if len(tokens) < n:
        return {" ".join(tokens)}
    return set(ngram_list(tokens, n))


def token_frequencies(tokens):
    """How many times each token appears, used for cosine similarity.

        token_frequencies(["ID", "ASSIGN", "ID"])  ->  {"ID": 2, "ASSIGN": 1}
    """
    return dict(Counter(tokens))
