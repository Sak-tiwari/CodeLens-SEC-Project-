import math

from analysis.similarity.fast_edit import lcs_length, levenshtein

def levenshtein_distance_dp(text_a, text_b):
    """Textbook O(|A|*|B|) dynamic program for the edit distance (reference version).

    Kept for teaching and for tests; calculate_raw_similarity uses the
    bit-parallel version in fast_edit.py, which gives identical results.
    """
    len_a, len_b = len(text_a), len(text_b)
    prev = list(range(len_b + 1))
    for i in range(1, len_a + 1):
        cur = [i] + [0] * len_b
        for j in range(1, len_b + 1):
            cost = 0 if text_a[i - 1] == text_b[j - 1] else 1
            cur[j] = min(prev[j] + 1,          # Deletion
                         cur[j - 1] + 1,       # Insertion
                         prev[j - 1] + cost)   # Substitution
        prev = cur
    return prev[len_b]


def calculate_raw_similarity(text_a, text_b):
    """S_raw = 1 - D(A,B) / max(|A|,|B|) with Levenshtein distance D.

    Uses the bit-parallel algorithm (fast_edit.levenshtein): memory grows with
    the text length instead of length squared, so two 50 KB programs no longer
    need gigabytes of RAM.
    """
    len_a, len_b = len(text_a), len(text_b)

    # Guard against division by zero
    if len_a == 0 and len_b == 0:
        return 1.0

    distance = levenshtein(text_a, text_b)
    return 1.0 - (distance / max(len_a, len_b))


def calculate_cosine_similarity(freq_a, freq_b):
    mag_a = math.sqrt(sum(count ** 2 for count in freq_a.values()))
    mag_b = math.sqrt(sum(count ** 2 for count in freq_b.values()))

    # Guard against division by zero
    if mag_a == 0.0 or mag_b == 0.0:
        return 0.0

    dot_product = sum(freq_a.get(token, 0) * count for token, count in freq_b.items())

    return dot_product / (mag_a * mag_b)


def calculate_jaccard_similarity(set_a, set_b):
    set_a = set(set_a)
    set_b = set(set_b)

# Guard against division by zero
    if not set_a and not set_b:
        return 1.0

    intersection_size = len(set_a.intersection(set_b))
    union_size = len(set_a.union(set_b))

    if union_size == 0:
        return 0.0

    return intersection_size / union_size


def calculate_length_similarity(len_a, len_b):
    # Guard against division by zero
    if len_a == 0 and len_b == 0:
        return 1.0

    min_len = min(len_a, len_b)
    max_len = max(len_a, len_b)

    if max_len == 0:
        return 0.0

    return min_len / max_len


def lcs_length_dp(tokens_a, tokens_b):
    """Textbook dynamic program for the LCS length (reference version)."""
    prev = [0] * (len(tokens_b) + 1)
    for i in range(1, len(tokens_a) + 1):
        cur = [0] * (len(tokens_b) + 1)
        for j in range(1, len(tokens_b) + 1):
            if tokens_a[i - 1] == tokens_b[j - 1]:
                cur[j] = prev[j - 1] + 1
            else:
                cur[j] = max(prev[j], cur[j - 1])
        prev = cur
    return prev[len(tokens_b)]


def calculate_lcs_similarity(tokens_a, tokens_b, max_len=1500):
    len_a, len_b = len(tokens_a), len(tokens_b)

    # Prevent computational slowdown for very large lists
    if len_a > max_len or len_b > max_len:
        return 0.0

    # Guard against division by zero
    if len_a == 0 and len_b == 0:
        return 1.0

    return lcs_length(tokens_a, tokens_b) / max(len_a, len_b)


def calculate_composite_score(scores_dict, weights_dict):
    composite_score = 0.0

    for metric, weight in weights_dict.items():
        score = scores_dict.get(metric, 0.0)
        composite_score += score * weight

    return composite_score
