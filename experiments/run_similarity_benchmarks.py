import argparse
import csv
import os
import sys
import json
import time
import pickle
import numpy as np
import pandas as pd

# Ensure parent directory is accessible for package imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Import metrics, graph, and pipeline engines
from analysis.similarity.metrics import (
    calculate_raw_similarity,
    calculate_cosine_similarity,
    calculate_jaccard_similarity,
    calculate_length_similarity,
    calculate_lcs_similarity,
    calculate_composite_score
)
from analysis.graph.network import (
    build_similarity_graph,
    find_connected_components
)
from analysis.pipeline import SimilarityAnalyzer
from analysis.prepare import prepare_submission

# Import visualization helper routines
from experiments.visualization_helpers import (
    plot_similarity_matrix_heatmap,
    plot_pairwise_scalability,
    plot_graph_topology,
    plot_candidate_filtering,
    plot_ngram_sensitivity,
    plot_zscore_distribution,
    plot_explainable_breakdown
)



# --- Pre-processed Data Ingestion & Validation ---
def load_itsp_submissions(filepath):
    """Loads and transforms Student 1's ITSP submissions file."""
    if not os.path.exists(filepath):
        print(f"ERROR: Submissions file not found at path: {filepath}")
        return []

    if filepath.endswith('.pkl') or filepath.endswith('.pickle'):
        with open(filepath, 'rb') as f:
            raw_data = pickle.load(f)
    else:
        with open(filepath, 'r') as f:
            raw_data = json.load(f)

    formatted_data = []
    for item in raw_data:
        formatted_data.append({
            'id': item.get('submission_id', ''),
            'text': " ".join(item.get('tokens', [])),
            'tokens': item.get('tokens', []),
            'freq': item.get('token_frequencies', {}),
            'ngrams': set(item.get('ngrams', [])),
            'length': item.get('length', 0),
            'problem_id': item.get('problem_id', '')
        })

    return formatted_data


def load_sscd_pairs(filepath):
    """Loads SSCD known clone pairs as order-independent sorted tuples."""
    if not os.path.exists(filepath):
        print(f"ERROR: SSCD clone pairs file not found at path: {filepath}")
        return set()

    if filepath.endswith('.pkl') or filepath.endswith('.pickle'):
        with open(filepath, 'rb') as f:
            raw_pairs = pickle.load(f)
    else:
        with open(filepath, 'r') as f:
            raw_pairs = json.load(f)

    return set(tuple(sorted([pair[0], pair[1]])) for pair in raw_pairs)


def load_sscd_fragments(sscd_dir, n=3):
    """Load the SSCD C clone pairs as code fragments plus the set of known clone pairs.

    Each side of a pair (file + line range from dataset_c.csv) becomes one
    "submission" with the same fields as the ITSP records, so the clone pairs
    can be looked up in the pairwise results by ID. Returns (fragments, clone_pairs).
    """
    csv_path = os.path.join(sscd_dir, "dataset_c.csv")
    if not os.path.exists(csv_path):
        print(f"ERROR: SSCD dataset_c.csv not found in: {sscd_dir}")
        return [], set()

    fragments, clone_pairs = {}, set()
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ids = []
            for path_col, start_col, end_col in (("private_path", "private_start_line", "private_end_line"),
                                                 ("os_path", "os_path_start_line", "os_path_end_line")):
                rel, start, end = row[path_col], int(row[start_col]), int(row[end_col])
                frag_id = f"{rel}:{start}-{end}"
                if frag_id not in fragments:
                    with open(os.path.join(sscd_dir, rel), encoding="utf-8", errors="replace") as src:
                        code = "\n".join(src.read().splitlines()[start - 1:end])
                    p = prepare_submission(frag_id, code, n)
                    p["text"] = " ".join(p["tokens"])      # same raw-text representation as the ITSP records
                    fragments[frag_id] = p
                ids.append(frag_id)
            clone_pairs.add(tuple(sorted(ids)))
    return list(fragments.values()), clone_pairs


def validate_datasets(submissions, clone_pairs):
    """Verifies schema structure and reports errors if datasets are missing or invalid."""
    print("--- Dataset Validation Report ---")
    if not submissions:
        print("CRITICAL ERROR: Submissions dataset is empty or invalid. Halting execution.")
        return False

    sample = submissions[0]
    required_keys = {'id', 'tokens', 'freq', 'ngrams', 'length'}
    missing_keys = required_keys - set(sample.keys())

    if missing_keys:
        print(f"CRITICAL ERROR: Dataset missing required fields from Student 1: {missing_keys}")
        return False

    print(f"Total Submissions Loaded: {len(submissions)}")
    print(f"Total SSCD Clone Pairs Loaded: {len(clone_pairs)}")
    print("Schema Validation Status: PASS\n")
    return True



# --- Explainable Similarity Generator ---
def generate_explainable_similarity(submission_a, submission_b, weights=None):
    """Calculates multi-layer scores and returns diagnostic explanations."""
    if weights is None:
        weights = {'raw': 0.10, 'cosine': 0.25, 'ngram': 0.55, 'length': 0.10, 'lcs': 0.0}

    scores = {
        'length': calculate_length_similarity(submission_a.get('length', 0), submission_b.get('length', 0)),
        'raw': calculate_raw_similarity(submission_a.get('text', ''), submission_b.get('text', '')),
        'cosine': calculate_cosine_similarity(submission_a.get('freq', {}), submission_b.get('freq', {})),
        'ngram': calculate_jaccard_similarity(set(submission_a.get('ngrams', [])), set(submission_b.get('ngrams', []))),
        'lcs': calculate_lcs_similarity(submission_a.get('tokens', []), submission_b.get('tokens', []))
    }

    composite = calculate_composite_score(scores, weights)
    explanations = []

    if (scores['cosine'] > 0.8 or scores['ngram'] > 0.8) and scores['raw'] < 0.5:
        explanations.append("Identifiers renamed or reformatted, but core logical structure is identical.")
    if scores['length'] > 0.8 and scores['cosine'] < 0.5:
        explanations.append("Similar program size, but completely different logic.")
    if scores['lcs'] > 0.7:
        explanations.append("Strong sequence alignment indicating structural code reordering or shared code segments.")

    if not explanations:
        explanations.append("No unusual metric divergence detected.")

    explanation_text = " ".join(explanations)

    return {
        'sub_a_id': submission_a.get('id'),
        'sub_b_id': submission_b.get('id'),
        'scores': scores,
        'composite': composite,
        'explanation': explanation_text
    }


# --- Main Experiment Suite Runner ---
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def main(argv=None):
    ap = argparse.ArgumentParser(description="CodeLens similarity experiments (4, 5, 7, 8, 9) with plots.")
    ap.add_argument("--itsp", default=os.path.join(ROOT, "output", "itsp_submissions.json"),
                    help="ITSP records from: python -m experiments.build_itsp_submissions")
    ap.add_argument("--sscd-dir", default=os.path.join(ROOT, "datasets", "SSCD", "dataset-01"),
                    help="SSCD folder containing dataset_c.csv and dataset_c/")
    ap.add_argument("--limit", type=int, default=300,
                    help="use the first N ITSP programs for experiments 7/8 and the plots "
                         "(all 1,322 = 873k pairs, which takes very long; default 300)")
    ap.add_argument("--out", default=os.path.join(ROOT, "output", "figures"), help="folder for the PNG charts")
    args = ap.parse_args(argv)
    itsp_path, sscd_dir = os.path.abspath(args.itsp), os.path.abspath(args.sscd_dir)

    # 1. Ingest Data
    itsp_data = load_itsp_submissions(itsp_path)
    if args.limit and len(itsp_data) > args.limit:
        print(f"Using the first {args.limit} of {len(itsp_data)} ITSP programs (--limit).")
        itsp_data = itsp_data[:args.limit]
    sscd_frags, sscd_clone_pairs = load_sscd_fragments(sscd_dir)

    # 2. Validate Data Integrity (Halt execution on missing/invalid input)
    if not validate_datasets(itsp_data, sscd_clone_pairs) or not sscd_frags:
        sys.exit(1)

    os.makedirs(args.out, exist_ok=True)
    os.chdir(args.out)          # the plot helpers save PNGs to the current folder
    analyzer = SimilarityAnalyzer()

    # EXPERIMENT 5: SSCD Clone Detection Evaluation
    # Known clones are SSCD fragment pairs, so they are scored among the SSCD
    # fragments (not among ITSP programs, which never contain them).
    print("--- Experiment 5: SSCD Clone Detection Evaluation ---")
    print(f"{len(sscd_frags)} fragments, {len(sscd_frags) * (len(sscd_frags) - 1) // 2} pairs, "
          f"{len(sscd_clone_pairs)} known clones")
    sscd_pairwise = analyzer.analyze_all_submissions(sscd_frags).get('pairwise_results', [])

    thresholds_exp5 = [0.50, 0.60, 0.70, 0.80, 0.90]
    for t in thresholds_exp5:
        detected = flagged_other = 0
        for res in sscd_pairwise:
            if res['scores']['composite'] >= t:
                if tuple(sorted([res['sub_a'], res['sub_b']])) in sscd_clone_pairs:
                    detected += 1
                else:
                    flagged_other += 1

        recall = detected / len(sscd_clone_pairs) if sscd_clone_pairs else 0.0
        print(f"Threshold T={t:.2f} | CloneRecall(T) = {recall:.2%} ({detected}/{len(sscd_clone_pairs)}) "
              f"| other pairs flagged: {flagged_other}")

    # ITSP analysis used by experiments 7 and the plots
    analysis_results = analyzer.analyze_all_submissions(itsp_data)
    pairwise = analysis_results.get('pairwise_results', [])

    # EXPERIMENT 4: Token N-Gram Evaluation
    print("\n--- Experiment 4: Token N-Gram Evaluation ---")
    def get_ngrams(tokens, n):
        return set("_".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1))

    # Mean over all pairs of DIFFERENT students solving the same problem. (A single
    # pair is not representative, and a student's own buggy/correct versions are
    # often token-identical, which gives 1.0 for every n.)
    def student_of(rec):
        parts = str(rec['id']).split('_')
        return parts[1] if len(parts) >= 3 else rec['id']

    first_problem = [x for x in itsp_data if x.get('problem_id') == itsp_data[0].get('problem_id')]
    sample_pairs_n = [(a['tokens'], b['tokens']) for i, a in enumerate(first_problem)
                      for b in first_problem[i + 1:] if student_of(a) != student_of(b)]
    if not sample_pairs_n:
        sample_pairs_n = [(itsp_data[0]['tokens'], itsp_data[1]['tokens'])]
    print(f"Problem {itsp_data[0].get('problem_id')}: mean over {len(sample_pairs_n)} pairs of different students")
    n_sizes = [2, 3, 4, 5]
    n_gram_scores = []

    for n in n_sizes:
        sims = [calculate_jaccard_similarity(get_ngrams(a, n), get_ngrams(b, n)) for a, b in sample_pairs_n]
        sim = sum(sims) / len(sims)
        n_gram_scores.append(sim)
        print(f"N={n} | Mean Jaccard Similarity: {sim:.4f}")

    plot_ngram_sensitivity(n_sizes, n_gram_scores)


  
    # EXPERIMENT 7: Graph Threshold Topology Analysis
    print("\n--- Experiment 7: Graph Threshold Topology Analysis ---")
    topology_results = []
    thresholds_exp7 = [0.50, 0.60, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
    matrix = analysis_results['similarity_matrix']
    sub_ids = [sub['id'] for sub in itsp_data]

    t_vals, edges_list, comps_list, max_c_list, avg_deg_list, iso_list = [], [], [], [], [], []

    for t in thresholds_exp7:
        graph = build_similarity_graph(sub_ids, matrix, threshold=t)
        comps = find_connected_components(graph)

        edge_count = sum(len(neighbors) for neighbors in graph.values()) // 2
        comp_count = len(comps)
        max_comp = max((len(c) for c in comps), default=0) if comps else 0
        isolated = sum(1 for v in graph.values() if not v)
        avg_deg = (2 * edge_count / len(sub_ids)) if sub_ids else 0.0

        t_vals.append(t)
        edges_list.append(edge_count)
        comps_list.append(comp_count)
        max_c_list.append(max_comp)
        avg_deg_list.append(avg_deg)
        iso_list.append(isolated)

        topology_results.append({
            "Threshold": t,
            "Edge Count": edge_count,
            "Component Count": comp_count,
            "Max Component Size": max_comp,
            "Isolated Nodes": isolated
        })

    df_topology = pd.DataFrame(topology_results)
    print(df_topology.to_string(index=False))
    plot_graph_topology(t_vals, edges_list, comps_list, max_c_list, avg_deg_list, iso_list)

    
    # EXPERIMENT 8: Pairwise Runtime Scalability
    print("\n--- Experiment 8: Pairwise Runtime Scalability ---")
    sizes = [50, 100, 200, 400, 600]
    scalability_results = []
    valid_n_vals, exec_times = [], []

    for n in sizes:
        if n > len(itsp_data):
            continue

        data_n = itsp_data[:n]
        start = time.time()
        analyzer.analyze_all_submissions(data_n, candidate_ratio=0.7)
        exec_time = time.time() - start

        valid_n_vals.append(n)
        exec_times.append(exec_time)

        scalability_results.append({
            "N": n,
            "Theoretical P(N)": (n * (n - 1)) / 2,
            "Execution Time (s)": round(exec_time, 4)
        })

    df_scalability = pd.DataFrame(scalability_results)
    print(df_scalability.to_string(index=False))
    if valid_n_vals:
        plot_pairwise_scalability(valid_n_vals, exec_times)

    
    # EXPERIMENT 9: Candidate Filtering Efficiency
    print("\n--- Experiment 9: Candidate Filtering Efficiency ---")
    filter_thresholds = [0.4, 0.5, 0.6, 0.7, 0.8]
    # Measured on the SSCD fragments, where the known clones are.
    n_subs = len(sscd_frags)
    total_pairs = (n_subs * (n_subs - 1)) // 2

    precomputed_ratios = []
    for i in range(n_subs):
        len_a = sscd_frags[i]['length']
        id_a = sscd_frags[i]['id']

        for j in range(i + 1, n_subs):
            len_b = sscd_frags[j]['length']
            id_b = sscd_frags[j]['id']

            ratio = min(len_a, len_b) / max(len_a, len_b) if max(len_a, len_b) > 0 else 1.0
            is_clone = tuple(sorted([id_a, id_b])) in sscd_clone_pairs
            precomputed_ratios.append((ratio, is_clone))

    red_pct_list, ret_pct_list = [], []
    for t_l in filter_thresholds:
        candidates = sum(1 for r, _ in precomputed_ratios if r >= t_l)
        retained_clones = sum(1 for r, is_c in precomputed_ratios if r >= t_l and is_c)

        reduction_pct = (1 - (candidates / total_pairs)) * 100 if total_pairs else 0.0
        retention_pct = (retained_clones / len(sscd_clone_pairs)) * 100 if sscd_clone_pairs else 0.0

        red_pct_list.append(reduction_pct)
        ret_pct_list.append(retention_pct)

        print(f"TL={t_l:.1f} | Reduction: {reduction_pct:.2f}% | Clone Retention: {retention_pct:.2f}%")

    plot_candidate_filtering(filter_thresholds, red_pct_list, ret_pct_list)


  
    # Generate Heatmap, Z-Score Distribution, and Explainable Breakdown Plots
    if len(sub_ids) >= 2:
        plot_similarity_matrix_heatmap(np.array(matrix)[:30, :30], sub_ids[:30])

    composite_scores = [res['scores']['composite'] for res in pairwise]
    if composite_scores:
        plot_zscore_distribution(composite_scores)

    # Generate Explainable breakdown on actual dataset sample pairs
    report_data = []
    sample_pairs = [
        ("Identical/Self", itsp_data[0], itsp_data[0]),
        ("Pair 1-2", itsp_data[0], itsp_data[1])
    ]
    if len(itsp_data) > 2:
        sample_pairs.append(("Pair 1-3", itsp_data[0], itsp_data[2]))

    for case_label, sub_a, sub_b in sample_pairs:
        diag = generate_explainable_similarity(sub_a, sub_b)
        for m_name, s_val in diag['scores'].items():
            report_data.append({'Case': case_label, 'Metric': m_name.capitalize(), 'Score': s_val})
        report_data.append({'Case': case_label, 'Metric': 'Composite', 'Score': diag['composite']})

    plot_explainable_breakdown(pd.DataFrame(report_data))
    print(f"\nExperiment suite execution complete. PNG charts saved in {os.getcwd()}")


if __name__ == "__main__":
    main()
