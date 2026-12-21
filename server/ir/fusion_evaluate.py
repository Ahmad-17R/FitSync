"""Evaluate LSI, BM25, Extended Boolean and fusion on the knowledge base.

Fusion parameters are selected strictly by leave-one-query-out cross-validation:
for each held-out query, a weight/cut-off is chosen using only the other 34.

Extended Boolean is run twice: once on each query's hand-written Boolean
expression (the main setting), and once on the plain query text, the way the
live search page calls it. The free-text run checks that the fusion gain does
not come only from the extra hand-written query.
"""

import argparse
import random

from .evaluate import average_precision, confusion, precision_at
from .extended_boolean import extended_boolean_search
from .fusion import RRF_K, WEIGHT_GRID, reciprocal_rank_fusion, weighted_fusion
from .kb_evaluate import KB_QUERIES, relevant_ids
from .knowledge_base import get_kb_index
from .lsi import lsi_search
from .ranking import bm25_search


THRESHOLD_GRID = tuple(round(0.05 * i, 2) for i in range(1, 20))
RRF_THRESHOLD_GRID = tuple(round(0.001 * i, 3) for i in range(1, 41))
PERMUTATIONS = 100_000


def _retrieved(ranking, cutoff):
    if cutoff is None:
        return {doc_id for doc_id, _ in ranking}
    return {doc_id for doc_id, score in ranking if score >= cutoff}


def _mean(rows, key):
    return sum(row[key] for row in rows) / len(rows)


def _loocv(table, n_queries):
    totals = {cutoff: sum(row["f1"] for row in rows)
              for cutoff, rows in table.items()}
    chosen, held_out_rows = [], []
    for held_in in range(n_queries):
        best_cutoff = max(
            table,
            key=lambda cutoff: (
                totals[cutoff] - table[cutoff][held_in]["f1"],
                -cutoff,
            ),
        )
        chosen.append(best_cutoff)
        held_out_rows.append(table[best_cutoff][held_in])
    return chosen, held_out_rows


def paired_permutation_test(differences, permutations=PERMUTATIONS, seed=2026):
    """Two-sided paired permutation test on the mean AP difference."""
    differences = list(differences)
    observed = sum(differences) / len(differences)
    rng = random.Random(seed)
    count = 0
    for _ in range(permutations):
        permuted = sum(d * (1 if rng.getrandbits(1) else -1) for d in differences)
        permuted /= len(differences)
        if abs(permuted) >= abs(observed):
            count += 1
    p_value = (count + 1) / (permutations + 1)
    return {"observed_mean_difference": observed, "p_value": p_value,
            "permutations": permutations}


def _extended_or_empty(expression, index):
    try:
        return extended_boolean_search(expression, index)
    except ValueError:
        return []


# Display name -> key in each query's ``rankings`` entry.
RANKED_MODELS = {
    "LSI": "LSI",
    "Extended Boolean": "Extended Boolean",
    "Extended Boolean (free text)": "Extended Boolean (free text)",
    "BM25": "BM25",
    "RRF (LSI + EB)": "RRF",
    "RRF (LSI + EB, free text)": "RRF (free text)",
}


def evaluate_fusion(k=50):
    index = get_kb_index(include_labels=False)
    n_docs = index.N
    n_queries = len(KB_QUERIES)

    rankings = []
    relevant = []
    for query in KB_QUERIES:
        lsi = lsi_search(query.text, index, k=k)
        extended = extended_boolean_search(query.boolean, index)
        extended_text = _extended_or_empty(query.text, index)
        bm25 = bm25_search(query.text, index)
        rrf = reciprocal_rank_fusion(
            {"LSI": lsi, "Extended Boolean": extended},
            k=RRF_K,
        )
        rrf_text = reciprocal_rank_fusion(
            {"LSI": lsi, "Extended Boolean": extended_text},
            k=RRF_K,
        )
        weighted = {
            a: weighted_fusion(lsi, extended, index.doc_ids, a)
            for a in WEIGHT_GRID
        }
        rankings.append({
            "LSI": [(r.doc_id, r.score) for r in lsi],
            "Extended Boolean": [(r.doc_id, r.score) for r in extended],
            "Extended Boolean (free text)": [(r.doc_id, r.score) for r in extended_text],
            "BM25": [(r.doc_id, r.score) for r in bm25],
            "RRF": [(r.doc_id, r.score) for r in rrf],
            "RRF (free text)": [(r.doc_id, r.score) for r in rrf_text],
            "Weighted": {a: [(r.doc_id, r.score) for r in weight_ranking]
                         for a, weight_ranking in weighted.items()},
        })
        relevant.append(relevant_ids(query, index))

    def confusion_rows(model, cutoff_grid, cutoff=None):
        if cutoff is not None:
            return [confusion(_retrieved(rankings[i][model], cutoff), relevant[i], n_docs)
                    for i in range(n_queries)]
        table = {}
        for candidate in cutoff_grid:
            table[candidate] = [
                confusion(_retrieved(rankings[i][model], candidate), relevant[i], n_docs)
                for i in range(n_queries)
            ]
        return _loocv(table, n_queries)

    lsi_cutoffs, lsi_rows = confusion_rows("LSI", THRESHOLD_GRID)
    bm25_cutoffs, bm25_rows = confusion_rows("BM25", THRESHOLD_GRID)
    rrf_cutoffs, rrf_rows = confusion_rows("RRF", RRF_THRESHOLD_GRID)
    rrf_text_cutoffs, rrf_text_rows = confusion_rows("RRF (free text)", RRF_THRESHOLD_GRID)

    eb_rows = [
        confusion(_retrieved(rankings[i]["Extended Boolean"], None), relevant[i], n_docs)
        for i in range(n_queries)
    ]
    eb_text_rows = [
        confusion(_retrieved(rankings[i]["Extended Boolean (free text)"], None), relevant[i], n_docs)
        for i in range(n_queries)
    ]

    weighted_cutoffs = []
    weighted_rows = []
    weighted_weights = []

    for held_in in range(n_queries):
        candidates = []
        for a in WEIGHT_GRID:
            table = {}
            for cutoff in THRESHOLD_GRID:
                rows = [
                    confusion(_retrieved(rankings[i]["Weighted"][a], cutoff), relevant[i], n_docs)
                    for i in range(n_queries) if i != held_in
                ]
                table[cutoff] = _mean(rows, "f1")
            best_for_a = max(table, key=lambda c: (table[c], -c))
            candidates.append((table[best_for_a], a, -best_for_a, best_for_a))

        _, best_a, _, best_cutoff = max(
            candidates,
            key=lambda c: (c[0], c[1], c[2]),
        )
        held_out_row = confusion(
            _retrieved(rankings[held_in]["Weighted"][best_a], best_cutoff),
            relevant[held_in],
            n_docs,
        )
        weighted_weights.append(best_a)
        weighted_cutoffs.append(best_cutoff)
        weighted_rows.append(held_out_row)

    models = {
        "LSI": lsi_rows,
        "Extended Boolean": eb_rows,
        "Extended Boolean (free text)": eb_text_rows,
        "BM25": bm25_rows,
        "RRF (LSI + EB)": rrf_rows,
        "RRF (LSI + EB, free text)": rrf_text_rows,
        "Weighted (LSI + EB)": weighted_rows,
    }

    summary = {
        name: {
            "accuracy": _mean(rows, "accuracy"),
            "precision": _mean(rows, "precision"),
            "recall": _mean(rows, "recall"),
            "f1": _mean(rows, "f1"),
        }
        for name, rows in models.items()
    }

    ranked = {}
    per_query_ap = {}
    for name, key in RANKED_MODELS.items():
        ap = []
        p10 = []
        rprec = []
        for i in range(n_queries):
            order = [doc_id for doc_id, _ in rankings[i][key]]
            ap.append(average_precision(order, relevant[i]))
            p10.append(precision_at(order, relevant[i], 10))
            rprec.append(precision_at(order, relevant[i], len(relevant[i])))
        ranked[name] = {
            "P@10": sum(p10) / n_queries,
            "R-precision": sum(rprec) / n_queries,
            "MAP": sum(ap) / n_queries,
        }
        per_query_ap[name] = ap

    weighted_ap = []
    weighted_p10 = []
    weighted_rprec = []
    lsi_ap = per_query_ap["LSI"]
    rrf_ap = per_query_ap["RRF (LSI + EB)"]
    rrf_text_ap = per_query_ap["RRF (LSI + EB, free text)"]

    for i in range(n_queries):
        a = weighted_weights[i]
        weighted_order = [doc_id for doc_id, _ in rankings[i]["Weighted"][a]]
        weighted_ap.append(average_precision(weighted_order, relevant[i]))
        weighted_p10.append(precision_at(weighted_order, relevant[i], 10))
        weighted_rprec.append(precision_at(weighted_order, relevant[i], len(relevant[i])))

    ranked["Weighted (LSI + EB)"] = {
        "P@10": sum(weighted_p10) / n_queries,
        "R-precision": sum(weighted_rprec) / n_queries,
        "MAP": sum(weighted_ap) / n_queries,
    }

    per_query = []
    for i, query in enumerate(KB_QUERIES):
        per_query.append({
            "id": query.id,
            "need": query.text,
            "LSI AP": lsi_ap[i],
            "RRF AP": rrf_ap[i],
            "RRF - LSI": rrf_ap[i] - lsi_ap[i],
            "RRF free-text AP": rrf_text_ap[i],
            "RRF free-text - LSI": rrf_text_ap[i] - lsi_ap[i],
            "Weighted AP": weighted_ap[i],
            "Weighted - LSI": weighted_ap[i] - lsi_ap[i],
        })

    return {
        "n_docs": n_docs,
        "n_queries": n_queries,
        "k": k,
        "rrf_k": RRF_K,
        "summary": summary,
        "ranked": ranked,
        "cutoffs": {
            "LSI": {"median": sorted(lsi_cutoffs)[n_queries // 2],
                    "min": min(lsi_cutoffs), "max": max(lsi_cutoffs)},
            "BM25": {"median": sorted(bm25_cutoffs)[n_queries // 2],
                     "min": min(bm25_cutoffs), "max": max(bm25_cutoffs)},
            "RRF (LSI + EB)": {"median": sorted(rrf_cutoffs)[n_queries // 2],
                                "min": min(rrf_cutoffs), "max": max(rrf_cutoffs)},
            "RRF (LSI + EB, free text)": {"median": sorted(rrf_text_cutoffs)[n_queries // 2],
                                          "min": min(rrf_text_cutoffs),
                                          "max": max(rrf_text_cutoffs)},
            "Weighted (LSI + EB)": {"median": sorted(weighted_cutoffs)[n_queries // 2],
                                    "min": min(weighted_cutoffs), "max": max(weighted_cutoffs)},
            "Weighted a": {"median": sorted(weighted_weights)[n_queries // 2],
                           "min": min(weighted_weights), "max": max(weighted_weights)},
        },
        "per_query": per_query,
        "significance": {
            "RRF vs LSI": paired_permutation_test(
                [row["RRF - LSI"] for row in per_query]
            ),
            "Weighted vs LSI": paired_permutation_test(
                [row["Weighted - LSI"] for row in per_query]
            ),
            "RRF free text vs LSI": paired_permutation_test(
                [row["RRF free-text - LSI"] for row in per_query]
            ),
        },
        "loocv_chosen_weights": weighted_weights,
        "loocv_chosen_cutoffs": weighted_cutoffs,
    }


def _table(headers, rows):
    widths = [max(len(h), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    fmt = lambda cells: "  ".join(str(c).ljust(w) for c, w in zip(cells, widths))
    return "\n".join([
        fmt(headers),
        fmt(["-" * w for w in widths]),
        *(fmt(row) for row in rows),
    ])


def report(markdown=False):
    r = evaluate_fusion()
    f = lambda x: f"{x:.3f}"
    h = "## " if markdown else ""

    out = [f"{h}Fusion experiment on {r['n_docs']} poses, {r['n_queries']} queries\n"]
    out.append(f"{h}Ranked metrics\n")
    headers = ["Model", "P@10", "R-precision", "MAP"]
    rows = [[name, f(vals["P@10"]), f(vals["R-precision"]), f(vals["MAP"])]
            for name, vals in r["ranked"].items()]
    if markdown:
        out.append("| " + " | ".join(headers) + " |\n|" + "---|" * len(headers) + "\n" +
                   "\n".join("| " + " | ".join(map(str, row)) + " |" for row in rows))
    else:
        out.append(_table(headers, rows))

    out.append(f"\n{h}LOOCV classification metrics\n")
    headers = ["Model", "Accuracy", "Precision", "Recall", "F1"]
    rows = [[name, *(f(vals[m]) for m in ("accuracy", "precision", "recall", "f1"))]
            for name, vals in r["summary"].items()]
    if markdown:
        out.append("| " + " | ".join(headers) + " |\n|" + "---|" * len(headers) + "\n" +
                   "\n".join("| " + " | ".join(map(str, row)) + " |" for row in rows))
    else:
        out.append(_table(headers, rows))

    out.append(f"\n{h}Selected cut-offs and weighted-fusion weight\n")
    if markdown:
        out.append("| Setting | Median | Range |\n|---|---:|---:|")
        for name in ("LSI", "BM25", "RRF (LSI + EB)", "RRF (LSI + EB, free text)",
                     "Weighted (LSI + EB)"):
            c = r["cutoffs"][name]
            out.append(f"| {name} | {c['median']:.3f} | {c['min']:.3f}–{c['max']:.3f} |")
        a = r["cutoffs"]["Weighted a"]
        out.append(f"| Weighted a (LSI share) | {a['median']:.1f} | {a['min']:.1f}–{a['max']:.1f} |")
    else:
        out.append(str(r["cutoffs"]))

    out.append(f"\n{h}Per-query AP differences versus LSI\n")
    headers = ["Query", "Need", "LSI AP", "RRF AP", "RRF-LSI", "RRF text AP", "RRF text-LSI",
               "Weighted AP", "Weighted-LSI"]
    rows = [[row["id"], row["need"], f(row["LSI AP"]), f(row["RRF AP"]),
             f(row["RRF - LSI"]), f(row["RRF free-text AP"]), f(row["RRF free-text - LSI"]),
             f(row["Weighted AP"]), f(row["Weighted - LSI"])]
            for row in r["per_query"]]
    if markdown:
        out.append("| " + " | ".join(headers) + " |\n|" + "---|" * len(headers) + "\n" +
                   "\n".join("| " + " | ".join(map(str, row)) + " |" for row in rows))
    else:
        out.append(_table(headers, rows))

    out.append(f"\n{h}Paired permutation tests on AP difference from LSI\n")
    for name in ("RRF vs LSI", "RRF free text vs LSI", "Weighted vs LSI"):
        test = r["significance"][name]
        out.append(f"- {name}: mean difference {test['observed_mean_difference']:+.4f}; "
                   f"two-sided p = {test['p_value']:.4f} ({test['permutations']} permutations).")

    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    print(report(markdown=args.markdown))


if __name__ == "__main__":
    main()
