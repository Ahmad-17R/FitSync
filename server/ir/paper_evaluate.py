"""Comparative evaluation of every retrieval technique for the research paper.

Set-based (Boolean, Fuzzy, Extended Boolean), probabilistic (BIM, BIM with
feedback, BM25, BM25F), latent and semantic (GVSM, LSI, Dense) and fusion
(weighted, RRF) techniques, all on the same 107 poses, 35 queries and
relevance judgments.

    python -m ir.paper_evaluate              # plain text
    python -m ir.paper_evaluate --markdown   # docs/IR_PAPER_RESULTS.md
    python -m ir.paper_evaluate --json out.json

What it adds to ``fusion_evaluate``:

* Mean reciprocal rank (MRR) and the rank of the first relevant pose per query,
  for every model, on the same 107 poses, 35 queries and relevance rules.
* Paired permutation tests on reciprocal rank and on AP, with Holm correction
  over the whole family of tests.
* Repeated random query splits (tune LSI's k on 20 queries, test on the other 15)
  so that every reported ranked number also has an unseen-query version.
* Case studies: the queries whose first relevant pose moved most, up and down,
  with the top five under each rule.
* Optional dense baseline: rankings written by ``tools/dense_baseline/run.py`` to
  ``ir/data/dense_rankings.json`` are picked up if present. The server itself
  never imports an embedding library.

Ranked metrics need no score cut-off, so the only tuned value in this module is
LSI's number of concepts k, which the split experiment tunes on training queries
only. Weighted fusion uses its leave-one-query-out weight from ``fusion_evaluate``.
"""

import argparse
import csv
import json
import random
from pathlib import Path

from .boolean import boolean_search
from .evaluate import average_precision, confusion, precision_at, reciprocal_rank
from .extended_boolean import extended_boolean_search
from .fusion import RRF_K, reciprocal_rank_fusion, weighted_fusion
from .fusion_evaluate import evaluate_fusion, paired_permutation_test
from .fuzzy import fuzzy_search
from .gvsm import gvsm_search
from .kb_evaluate import K_SWEEP, KB_QUERIES, relevant_ids
from .knowledge_base import get_kb_index
from .latent import DEFAULT_K
from .lsi import lsi_search
from .ranking import ScoredDoc, bim_search, bm25_search, bm25f_search


DENSE_PATH = Path(__file__).parent / "data" / "dense_rankings.json"
KB_CSV = Path(__file__).parent / "data" / "yoga_knowledge_base.csv"
SENSITIVITY_MODELS = ("BM25F", "Extended Boolean", "LSI", "Dense",
                      "RRF (LSI + EB)", "RRF (Dense + LSI)")
SPLITS = 1000
TRAIN_SIZE = 20
SPLIT_SEED = 2026


def _ids(ranking):
    return [r.doc_id for r in ranking]


def _first_relevant_rank(order, relevant):
    for rank, doc_id in enumerate(order, start=1):
        if doc_id in relevant:
            return rank
    return None


def _metrics(order, relevant):
    return {
        "RR": reciprocal_rank(order, relevant),
        "AP": average_precision(order, relevant),
        "P@10": precision_at(order, relevant, 10),
        "R-precision": precision_at(order, relevant, len(relevant)),
        "first_relevant": _first_relevant_rank(order, relevant),
        "retrieved": len(order),
    }


def _load_dense():
    if not DENSE_PATH.exists():
        return None
    data = json.loads(DENSE_PATH.read_text())
    return {
        "model": data["model"],
        "rankings": {qid: [ScoredDoc(int(d), float(s)) for d, s in ranking]
                     for qid, ranking in data["rankings"].items()},
    }


def _holm(p_values: dict[str, float]) -> dict[str, float]:
    """Holm–Bonferroni adjusted p-values (step-down, monotone)."""
    ordered = sorted(p_values.items(), key=lambda kv: kv[1])
    m = len(ordered)
    adjusted, running = {}, 0.0
    for i, (name, p) in enumerate(ordered):
        running = max(running, min(1.0, (m - i) * p))
        adjusted[name] = running
    return adjusted


def build_rankings(k=DEFAULT_K):
    """Every model's full ranking for every query, plus the relevance sets."""
    index = get_kb_index(include_labels=False)
    fusion = evaluate_fusion(k=k)
    weights = fusion["loocv_chosen_weights"]
    dense = _load_dense()

    per_query = []
    for i, query in enumerate(KB_QUERIES):
        lsi = lsi_search(query.text, index, k=k)
        eb = extended_boolean_search(query.boolean, index)
        try:
            eb_text = extended_boolean_search(query.text, index)
        except ValueError:
            eb_text = []
        runs = {
            "BIM": bim_search(query.text, index),
            "BIM + feedback": bim_search(query.text, index, feedback=True),
            "BM25": bm25_search(query.text, index),
            "BM25F": bm25f_search(query.text, index),
            "Fuzzy": fuzzy_search(query.boolean, index),
            "Extended Boolean": eb,
            "Extended Boolean (free text)": eb_text,
            "GVSM": gvsm_search(query.text, index, k=k),
            "LSI": lsi,
            "RRF (LSI + EB)": reciprocal_rank_fusion({"LSI": lsi, "EB": eb}, k=RRF_K),
            "RRF (LSI + EB, free text)": reciprocal_rank_fusion({"LSI": lsi, "EB": eb_text}, k=RRF_K),
            "Weighted (LSI + EB)": weighted_fusion(lsi, eb, index.doc_ids, weights[i]),
        }
        if dense is not None:
            d = dense["rankings"][query.id]
            runs["Dense"] = d
            runs["RRF (Dense + EB)"] = reciprocal_rank_fusion({"Dense": d, "EB": eb}, k=RRF_K)
            runs["RRF (Dense + LSI)"] = reciprocal_rank_fusion({"Dense": d, "LSI": lsi}, k=RRF_K)
        per_query.append({
            "query": query,
            "relevant": relevant_ids(query, index),
            "runs": {name: _ids(r) for name, r in runs.items()},
            # Exact Boolean returns an unordered set: set metrics only, no ranking.
            "boolean_set": set(boolean_search(query.boolean, index).doc_ids),
        })
    return index, per_query, dense["model"] if dense else None


def _split_experiment(index, per_query):
    """Tune LSI's k on TRAIN_SIZE random queries, test on the rest; repeat SPLITS times."""
    n = len(per_query)
    # Precompute AP and RR at every k, for LSI alone and for RRF over LSI + EB.
    table = {"LSI": {}, "RRF (LSI + EB)": {}}
    for k in K_SWEEP:
        table["LSI"][k], table["RRF (LSI + EB)"][k] = [], []
        for row in per_query:
            q, rel = row["query"], row["relevant"]
            lsi = lsi_search(q.text, index, k=k)
            rrf = reciprocal_rank_fusion(
                {"LSI": lsi, "EB": extended_boolean_search(q.boolean, index)}, k=RRF_K)
            for name, ranking in (("LSI", lsi), ("RRF (LSI + EB)", rrf)):
                order = _ids(ranking)
                table[name][k].append({"AP": average_precision(order, rel),
                                       "RR": reciprocal_rank(order, rel)})

    rng = random.Random(SPLIT_SEED)
    ids = list(range(n))
    results = {name: {"MRR": [], "MAP": [], "k": []} for name in table}
    wins = {"MRR": 0, "MAP": 0}
    differences = {"MRR": [], "MAP": []}
    for _ in range(SPLITS):
        rng.shuffle(ids)
        train, test = ids[:TRAIN_SIZE], ids[TRAIN_SIZE:]
        split = {}
        for name, by_k in table.items():
            # Choose k by training MAP; ties go to the smaller k.
            best_k = max(K_SWEEP, key=lambda k: (sum(by_k[k][i]["AP"] for i in train), -k))
            split[name] = {
                "MRR": sum(by_k[best_k][i]["RR"] for i in test) / len(test),
                "MAP": sum(by_k[best_k][i]["AP"] for i in test) / len(test),
            }
            results[name]["MRR"].append(split[name]["MRR"])
            results[name]["MAP"].append(split[name]["MAP"])
            results[name]["k"].append(best_k)
        for metric in wins:
            differences[metric].append(split["RRF (LSI + EB)"][metric] - split["LSI"][metric])
            if split["RRF (LSI + EB)"][metric] > split["LSI"][metric]:
                wins[metric] += 1

    def pct(values, q):
        s = sorted(values)
        return s[int(q * (len(s) - 1))]

    return {
        "splits": SPLITS, "train": TRAIN_SIZE, "test": n - TRAIN_SIZE, "k_grid": list(K_SWEEP),
        "models": {
            name: {
                metric: {"mean": sum(v) / len(v), "low": pct(v, 0.025), "high": pct(v, 0.975)}
                for metric, v in (("MRR", r["MRR"]), ("MAP", r["MAP"]))
            } | {"k_chosen": {k: r["k"].count(k) for k in K_SWEEP if r["k"].count(k)}}
            for name, r in results.items()
        },
        "rrf_beats_lsi": {metric: count / SPLITS for metric, count in wins.items()},
        "differences": differences,
    }


def _contraindicated(per_query):
    """Per query, the poses whose contraindications name the very condition asked about.

    A pose counts when its contraindications text contains one of the query's
    pain_area label values (case-insensitive substring), e.g. a pose judged
    relevant to "lower high blood pressure" that lists "High blood pressure"
    as a contraindication. Queries without a pain_area rule have none.
    """
    contra = {int(r["doc_id"]): r["contraindications"].lower()
              for r in csv.DictReader(open(KB_CSV))}
    out = []
    for row in per_query:
        phrases = [v.lower() for col, vals in row["query"].rule if col == "pain_area" for v in vals]
        out.append({d for d, text in contra.items() if any(p in text for p in phrases)})
    return out


def _sensitivity(per_query):
    """Re-score with conflicting judgments removed, and count unsafe top results."""
    flagged = _contraindicated(per_query)
    conflicts = sum(len(row["relevant"] & f) for row, f in zip(per_query, flagged))
    total = sum(len(row["relevant"]) for row in per_query)
    condition_queries = sum(1 for row in per_query
                            if any(c == "pain_area" for c, _ in row["query"].rule))
    models = [m for m in SENSITIVITY_MODELS if m in per_query[0]["runs"]]

    cleaned = [row["relevant"] - f for row, f in zip(per_query, flagged)]
    keep = [i for i, rel in enumerate(cleaned) if rel]
    scores = {}
    for m in models:
        rows = [_metrics(per_query[i]["runs"][m], cleaned[i]) for i in keep]
        unsafe10 = sum(len(set(row["runs"][m][:10]) & f) for row, f in zip(per_query, flagged))
        scores[m] = {
            "MRR": sum(r["RR"] for r in rows) / len(rows),
            "MAP": sum(r["AP"] for r in rows) / len(rows),
            "unsafe_in_top10": unsafe10,
            "unsafe_share_top10": unsafe10 / (10 * condition_queries),
            "_ap": [r["AP"] for r in rows],
        }
    tests = {}
    for a, b in (("RRF (LSI + EB)", "BM25F"), ("RRF (LSI + EB)", "LSI")):
        if a in scores and b in scores:
            t = paired_permutation_test([x - y for x, y in zip(scores[a]["_ap"], scores[b]["_ap"])])
            tests[f"{a} vs {b} (AP)"] = {"mean_difference": t["observed_mean_difference"],
                                         "p": t["p_value"]}
    for v in scores.values():
        del v["_ap"]
    return {"conflicting_judgments": conflicts, "total_judgments": total,
            "queries_kept": len(keep), "condition_queries": condition_queries,
            "models": scores, "tests": tests}


def _case(index, row, a="LSI", b="RRF (LSI + EB)", top=5):
    rel = row["relevant"]
    def listing(order):
        return [{"rank": r, "name": index.summary(d)["name"], "relevant": d in rel}
                for r, d in enumerate(order[:top], start=1)]
    return {
        "id": row["query"].id, "text": row["query"].text, "boolean": row["query"].boolean,
        "n_relevant": len(rel),
        a: {"first_relevant": _first_relevant_rank(row["runs"][a], rel),
            "AP": average_precision(row["runs"][a], rel), "top": listing(row["runs"][a])},
        b: {"first_relevant": _first_relevant_rank(row["runs"][b], rel),
            "AP": average_precision(row["runs"][b], rel), "top": listing(row["runs"][b])},
    }


def paper_evaluate(k=DEFAULT_K):
    index, per_query, dense_model = build_rankings(k)
    models = list(per_query[0]["runs"])

    scores = {m: [_metrics(row["runs"][m], row["relevant"]) for row in per_query] for m in models}
    n = len(per_query)
    summary = {
        m: {
            "MRR": sum(s["RR"] for s in rows) / n,
            "MAP": sum(s["AP"] for s in rows) / n,
            "P@10": sum(s["P@10"] for s in rows) / n,
            "R-precision": sum(s["R-precision"] for s in rows) / n,
            "first_relevant_at_1": sum(1 for s in rows if s["first_relevant"] == 1) / n,
            "no_relevant_retrieved": sum(1 for s in rows if s["first_relevant"] is None),
        }
        for m, rows in scores.items()
    }

    boolean_rows = [confusion(row["boolean_set"], row["relevant"], index.N) for row in per_query]
    boolean_set = {m: sum(r[m] for r in boolean_rows) / n
                   for m in ("accuracy", "precision", "recall", "f1")}
    boolean_set["empty_results"] = sum(1 for row in per_query if not row["boolean_set"])

    comparisons = [("LSI", "BM25F"), ("Extended Boolean", "BM25F"), ("RRF (LSI + EB)", "BM25F"),
                   ("RRF (LSI + EB)", "LSI"), ("RRF (LSI + EB)", "Extended Boolean"),
                   ("RRF (LSI + EB, free text)", "LSI"), ("Weighted (LSI + EB)", "LSI")]
    if dense_model:
        comparisons += [("Dense", "LSI"), ("RRF (Dense + EB)", "Dense"),
                        ("RRF (Dense + EB)", "RRF (LSI + EB)"), ("RRF (Dense + LSI)", "LSI"),
                        ("RRF (Dense + LSI)", "BM25F")]
    tests = {}
    for a, b in comparisons:
        for metric in ("RR", "AP"):
            diffs = [x[metric] - y[metric] for x, y in zip(scores[a], scores[b])]
            t = paired_permutation_test(diffs)
            tests[f"{a} vs {b} ({metric})"] = {
                "mean_difference": t["observed_mean_difference"], "p": t["p_value"],
                "better": sum(d > 1e-12 for d in diffs), "worse": sum(d < -1e-12 for d in diffs),
                "tied": sum(abs(d) <= 1e-12 for d in diffs),
            }
    for name, adj in _holm({name: t["p"] for name, t in tests.items()}).items():
        tests[name]["p_holm"] = adj

    rows = []
    for row, lsi, rrf, rrf_text in zip(per_query, scores["LSI"], scores["RRF (LSI + EB)"],
                                       scores["RRF (LSI + EB, free text)"]):
        rows.append({
            "id": row["query"].id, "text": row["query"].text, "n_relevant": len(row["relevant"]),
            "LSI first": lsi["first_relevant"], "RRF first": rrf["first_relevant"],
            "RRF free-text first": rrf_text["first_relevant"],
            "LSI RR": lsi["RR"], "RRF RR": rrf["RR"], "RRF free-text RR": rrf_text["RR"],
            "LSI AP": lsi["AP"], "RRF AP": rrf["AP"],
        })

    # Case studies: biggest gain in AP with a changed first-relevant rank, and biggest loss.
    by_gain = sorted(range(n), key=lambda i: scores["RRF (LSI + EB)"][i]["AP"] - scores["LSI"][i]["AP"])
    worst_lsi = max(range(n), key=lambda i: scores["LSI"][i]["first_relevant"] or n + 1)
    cases = {
        "failing search": [_case(index, per_query[worst_lsi])],
        "improved": [_case(index, per_query[i]) for i in by_gain[::-1][:2]],
        "worsened": [_case(index, per_query[i]) for i in by_gain[:2]],
    }

    return {
        "n_docs": index.N, "n_queries": n, "k": k, "rrf_k": RRF_K, "dense_model": dense_model,
        "summary": summary, "boolean_set": boolean_set, "tests": tests,
        "scores": {m: {"AP": [x["AP"] for x in rows], "RR": [x["RR"] for x in rows],
                       "first_relevant": [x["first_relevant"] for x in rows]}
                   for m, rows in scores.items()},
        "n_relevant": [len(row["relevant"]) for row in per_query], "per_query": rows, "cases": cases,
        "splits": _split_experiment(index, per_query),
        "sensitivity": _sensitivity(per_query),
    }


# --------------------------------------------------------------------------- #
# Report

def _md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" if i == 0 else "---:"
                                                         for i in range(len(headers))) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def report(r):
    f = lambda x: f"{x:.3f}"
    fr = lambda x: "—" if x is None else str(x)
    out = [f"# Comparative evaluation of retrieval techniques\n",
           f"Generated by `python -m ir.paper_evaluate --markdown`. {r['n_docs']} poses, "
           f"{r['n_queries']} queries, LSI k = {r['k']}, RRF k = {r['rrf_k']}. "
           + (f"Dense model: `{r['dense_model']}`." if r["dense_model"] else
              "Dense baseline: **not run** (no `ir/data/dense_rankings.json`).") + "\n",
           "A relevant pose the model never returns counts as reciprocal rank 0.\n",
           "## Ranked metrics (all 35 queries)\n"]
    out.append(_md_table(
        ["Model", "MRR", "MAP", "P@10", "R-precision", "Relevant at rank 1", "No relevant retrieved"],
        [[m, f(s["MRR"]), f(s["MAP"]), f(s["P@10"]), f(s["R-precision"]),
          f"{s['first_relevant_at_1']:.0%}", s["no_relevant_retrieved"]]
         for m, s in r["summary"].items()]))

    b = r["boolean_set"]
    out.append(f"\nExact Boolean returns an unordered set, so it has no ranked metrics. As a set: "
               f"precision {b['precision']:.3f}, recall {b['recall']:.3f}, F1 {b['f1']:.3f}, "
               f"accuracy {b['accuracy']:.3f}; {b['empty_results']} of {r['n_queries']} queries "
               "returned nothing.\n")
    out.append("\n## Paired permutation tests (100,000 sign flips, two-sided, Holm-corrected)\n")
    out.append(_md_table(
        ["Comparison", "Mean diff.", "p", "p (Holm)", "Better / worse / tied"],
        [[name, f"{t['mean_difference']:+.4f}", f"{t['p']:.4f}", f"{t['p_holm']:.4f}",
          f"{t['better']} / {t['worse']} / {t['tied']}"] for name, t in r["tests"].items()]))

    s = r["splits"]
    out.append(f"\n## Unseen-query check: {s['splits']} random splits, "
               f"LSI k tuned on {s['train']} queries, tested on {s['test']}\n")
    out.append(f"k chosen from {s['k_grid']} by training MAP. Intervals are the 2.5th–97.5th "
               "percentiles over splits.\n")
    out.append(_md_table(
        ["Model", "Test MRR", "Test MAP", "k chosen (count)"],
        [[name, f"{m['MRR']['mean']:.3f} ({m['MRR']['low']:.3f}–{m['MRR']['high']:.3f})",
          f"{m['MAP']['mean']:.3f} ({m['MAP']['low']:.3f}–{m['MAP']['high']:.3f})",
          ", ".join(f"{k}: {c}" for k, c in m["k_chosen"].items())]
         for name, m in s["models"].items()]))
    out.append(f"\nRRF beat LSI on test MRR in {s['rrf_beats_lsi']['MRR']:.0%} of splits "
               f"and on test MAP in {s['rrf_beats_lsi']['MAP']:.0%}.\n")

    v = r["sensitivity"]
    out.append("## Sensitivity: judgments that conflict with contraindications\n")
    out.append(f"{v['conflicting_judgments']} of {v['total_judgments']} relevant judgments name a pose "
               "whose contraindications list the very condition the query asks about. Below, those "
               f"judgments are removed and every model is re-scored ({v['queries_kept']} queries keep at "
               "least one relevant pose). *Unsafe in top 10* counts such poses among each model's first "
               f"ten results over the {v['condition_queries']} condition queries.\n")
    out.append(_md_table(
        ["Model", "MRR", "MAP", "Unsafe in top 10", "Share of top-10 slots"],
        [[m, f(s_["MRR"]), f(s_["MAP"]), s_["unsafe_in_top10"], f"{s_['unsafe_share_top10']:.0%}"]
         for m, s_ in v["models"].items()]))
    out.append("\n" + "\n".join(f"- {name}: mean difference {t['mean_difference']:+.4f}, p = {t['p']:.4f}"
                                  for name, t in v["tests"].items()) + "\n")

    out.append("## Rank of the first relevant pose, per query\n")
    out.append(_md_table(
        ["Query", "Need", "Rel.", "LSI", "RRF", "RRF free text", "LSI RR", "RRF RR"],
        [[q["id"], q["text"], q["n_relevant"], fr(q["LSI first"]), fr(q["RRF first"]),
          fr(q["RRF free-text first"]), f(q["LSI RR"]), f(q["RRF RR"])] for q in r["per_query"]]))

    out.append("\n## Case studies\n")
    for kind, cases in r["cases"].items():
        for c in cases:
            out.append(f"### {kind.capitalize()}: {c['id']} “{c['text']}” "
                       f"(Boolean: `{c['boolean']}`, {c['n_relevant']} relevant)\n")
            for model in ("LSI", "RRF (LSI + EB)"):
                m = c[model]
                out.append(f"**{model}**: first relevant at rank {fr(m['first_relevant'])}, "
                           f"AP {m['AP']:.3f}\n")
                out.append("\n".join(f"{t['rank']}. {t['name']}{' ✓' if t['relevant'] else ''}"
                                     for t in m["top"]) + "\n")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--json", metavar="PATH")
    args = parser.parse_args()
    r = paper_evaluate()
    if args.json:
        Path(args.json).write_text(json.dumps(r, indent=2, default=str))
    print(report(r))


if __name__ == "__main__":
    main()
