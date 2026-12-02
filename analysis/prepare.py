"""Turn C source into the dictionary shape expected by analysis.pipeline.

This is where Student 1's code processing hands over to Student 2's
similarity engine. One call does every step for one program:

    raw code -> remove comments -> tokens -> ID / NUMBER labels -> n-grams
"""
import hashlib

from analysis.preprocessing.normalizer import canonical_text
from analysis.tokenizer.c_tokenizer import token_names, user_identifiers
# ngram_set is imported here too, so `from analysis.prepare import ngram_set` keeps working.
from analysis.tokenizer.ngrams import ngram_set, token_frequencies


def prepare_submission(sub_id, code, n=3):
    """Every representation of one program that the similarity measures need.

    Returned keys:
        id           the submission's ID
        hash         fingerprint of the exact code (spots identical files)
        text         raw code, for the raw-text baseline (format-sensitive on purpose)
        norm_text    comments and extra whitespace removed
        tokens       normalized token list, e.g. ["INT", "ID", "ASSIGN", ...]
        freq         how often each token appears (for cosine similarity)
        ngrams       set of token n-grams (for Jaccard similarity)
        length       number of tokens (for length similarity)
        identifiers  names the student chose (for explanations)
    """
    tokens = token_names(code)
    return {
        "id": sub_id,
        "hash": hashlib.sha1(code.encode("utf-8", "replace")).hexdigest(),
        "text": code,
        "norm_text": canonical_text(code),
        "tokens": tokens,
        "freq": token_frequencies(tokens),
        "ngrams": ngram_set(tokens, n),
        "length": len(tokens),
        "identifiers": user_identifiers(code),
    }
