"""Fuzzy vs extended Boolean vs GVSM vs LSI on the 107-pose knowledge base.

Why a second evaluation
-----------------------
``evaluate.py`` judges 12 queries over the 30 pose guides, and those guides
were written alongside the queries. This module runs the four newer models on
a larger corpus whose relevance labels came with the data, to get numbers that
say more about how the models would behave on a real collection.

Ground truth
------------
Each judged query names an information need ("relieve lower back pain") and a
rule over the CSV's label columns (pain_area contains Lower back, Sciatica or
Disc). Every pose whose labels satisfy the rule is relevant; every other pose
is not. The label columns are not indexed (see ``knowledge_base.py``), so a
model can only find relevant poses through their descriptions, benefits,
instructions and cautions. The queries and their Boolean forms were written
once, before any model was run on them, and were not tuned afterwards.

What each model receives
------------------------
    GVSM, LSI          the natural-language query (operators mean nothing to them)
    Fuzzy, Ext Boolean the Boolean form of the same need

Retrieval as classification
---------------------------
A query splits the 107 poses into retrieved / not retrieved, compared with
relevant / not relevant: TP, FP, FN, TN, then accuracy, precision, recall and
F1 (``evaluate.confusion``). Extended Boolean retrieves its result set. The
other three produce scores, so they need a cut-off:

    Fuzzy       retrieve if membership ≥ α
    GVSM, LSI   retrieve if cosine ≥ θ

Picking the cut-off by looking at the test results would flatter the model, so
the headline numbers use **leave-one-query-out** cross-validation: for each
query, the cut-off is the one with the best mean F1 on the *other* queries,
then applied to the held-out one. The fixed defaults (α = θ = 0.5) and a full
sweep are reported alongside.

Further experiments
-------------------
    ranked      P@10, R-precision and MAP — no cut-off needed
    k sweep     GVSM and LSI with 10 … 100 latent concepts
    leakage     the same evaluation with the label columns indexed
    bootstrap   95% confidence intervals for mean F1 over queries
    paired      per-query F1 wins / ties / losses between every pair of models

Run ``python -m ir.kb_evaluate --markdown > ../docs/IR_KB_RESULTS.md``.
"""

import argparse
import random
from dataclasses import dataclass
from functools import lru_cache

from .evaluate import average_precision, confusion, precision_at
from .extended_boolean import extended_boolean_search
from .fuzzy import fuzzy_search
from .gvsm import gvsm_search
from .knowledge_base import KnowledgeBaseIndex, get_kb_index
from .latent import DEFAULT_K
from .lsi import lsi_search


@dataclass(frozen=True)
class KBQuery:
    id: str
    text: str                                  # natural language, for GVSM / LSI
    boolean: str                               # Boolean form, for fuzzy / extended Boolean
    rule: tuple[tuple[str, tuple[str, ...]], ...]   # (label column, accepted values) — any match


def _r(**columns: tuple[str, ...]) -> tuple:
    return tuple(columns.items())


KB_QUERIES = (
    # Pain and body areas (pain_area)
    KBQuery("K1", "relieve lower back pain", "lower AND back AND (pain OR relief OR relieve)",
            _r(pain_area=("Lower back", "Sciatica", "Disc"))),
    KBQuery("K2", "sciatica nerve pain relief", "sciatica OR sciatic OR piriformis",
            _r(pain_area=("Sciatica", "Piriformis"))),
    KBQuery("K3", "stretch tight hamstrings", "hamstring AND stretch",
            _r(pain_area=("Hamstring",), muscle_targets=("Hamstrings",))),
    KBQuery("K4", "shoulder pain and stiffness", "shoulder AND (pain OR stiff OR stiffness OR tension)",
            _r(pain_area=("Shoulder", "Frozen shoulder", "Rotator cuff"))),
    KBQuery("K5", "relieve neck tension", "neck AND (tension OR pain OR relief OR relieve)",
            _r(pain_area=("Neck", "Tech neck"))),
    KBQuery("K6", "knee pain and knee strength", "knee AND (pain OR strengthen OR strength)",
            _r(pain_area=("Knee", "Knee rehabilitation"))),
    KBQuery("K7", "strengthen weak ankles", "ankle AND (strengthen OR strength OR stability)",
            _r(pain_area=("Ankle",))),
    KBQuery("K8", "wrist pain and carpal tunnel", "wrist OR carpal",
            _r(pain_area=("Wrist", "Carpal tunnel"))),
    KBQuery("K9", "upper back and thoracic spine mobility", "thoracic OR (upper AND back)",
            _r(pain_area=("Thoracic spine", "Upper back"))),
    KBQuery("K10", "stretch the groin and inner thighs", "groin OR (inner AND thigh)",
            _r(pain_area=("Groin", "Inner thigh"))),
    KBQuery("K11", "outer hip and IT band tightness", "iliotibial OR band OR (outer AND hip)",
            _r(pain_area=("IT band", "Outer hip"))),
    KBQuery("K12", "stretch tight hip flexors", "hip AND flexor",
            _r(pain_area=("Hip flexor",), muscle_targets=("Hip flexors", "Psoas"))),
    KBQuery("K13", "improve posture", "posture OR alignment",
            _r(pain_area=("Posture", "General posture"))),
    # Health and wellbeing (pain_area)
    KBQuery("K14", "reduce stress and anxiety", "stress OR anxiety OR calm",
            _r(pain_area=("Stress", "Anxiety"))),
    KBQuery("K15", "help with insomnia and sleep", "insomnia OR sleep",
            _r(pain_area=("Insomnia",))),
    KBQuery("K16", "improve digestion", "digestion OR digestive OR abdominal",
            _r(pain_area=("Digestion", "Gas"))),
    KBQuery("K17", "thyroid health", "thyroid",
            _r(pain_area=("Thyroid",))),
    KBQuery("K18", "relieve headache and migraine", "headache OR migraine",
            _r(pain_area=("Headache", "Migraine"))),
    KBQuery("K19", "lower high blood pressure", "blood AND pressure AND (lower OR reduce OR reduces)",
            _r(pain_area=("Blood pressure", "High blood pressure"))),
    KBQuery("K20", "menstrual cramps relief", "menstrual OR cramps",
            _r(pain_area=("Menstrual",))),
    KBQuery("K21", "boost energy and fight fatigue", "energy OR energise OR energizes OR fatigue",
            _r(pain_area=("Energy", "Fatigue"))),
    KBQuery("K22", "improve focus and concentration", "focus OR concentration OR meditation",
            _r(pain_area=("Focus", "Concentration", "Meditation"))),
    KBQuery("K23", "lung capacity and respiratory health", "lung OR lungs OR respiratory",
            _r(pain_area=("Respiratory", "Lungs"))),
    KBQuery("K24", "improve circulation", "circulation OR blood flow",
            _r(pain_area=("Circulation",))),
    # Kinds of pose (pose_type)
    KBQuery("K25", "hip opening poses", "hip AND open",
            _r(pose_type=("Hip Opener",))),
    KBQuery("K26", "backbends that open the chest", "backbend OR (chest AND open)",
            _r(pose_type=("Backbend",))),
    KBQuery("K27", "inversions upside down", "inversion OR inverted OR upside",
            _r(pose_type=("Inversion",))),
    KBQuery("K28", "spinal twists", "twist",
            _r(pose_type=("Twist",))),
    KBQuery("K29", "restorative relaxation poses", "restorative OR relax OR relaxation OR rest",
            _r(pose_type=("Restorative",))),
    KBQuery("K30", "arm balance poses", "arm AND balance",
            _r(pose_type=("Arm Balance",))),
    KBQuery("K31", "breathing exercises pranayama", "pranayama OR (breath AND technique)",
            _r(pose_type=("Pranayama", "Breathwork", "Breathing"))),
    KBQuery("K32", "seated forward folds", "seated AND forward AND (bend OR fold)",
            _r(pose_type=("Forward Bend",))),
    KBQuery("K33", "standing balance poses", "standing AND balance",
            _r(pose_type=("Balance",), pain_area=("Balance",))),
    # Muscles (muscle_targets, pain_area)
    KBQuery("K34", "strengthen the core and abs", "core AND (strengthen OR strength OR abdominal)",
            _r(pain_area=("Core",), pose_type=("Core", "Strengthening"))),
    KBQuery("K35", "strengthen the glutes", "glute OR glutes OR buttocks",
            _r(muscle_targets=("Glutes",))),
)

MODELS = ("Fuzzy", "Extended Boolean", "GVSM", "LSI")
THRESHOLD_MODELS = ("Fuzzy", "GVSM", "LSI")
METRICS = ("accuracy", "precision", "recall", "f1")
FIXED_CUTOFF = 0.5
GRID = tuple(round(0.05 * i, 2) for i in range(1, 20))     # 0.05 … 0.95
K_SWEEP = (10, 20, 30, 50, 80, 100)
BOOTSTRAP_SAMPLES = 2000


def relevant_ids(query: KBQuery, index: KnowledgeBaseIndex) -> set[int]:
    """Poses whose labels satisfy the query's rule (case-insensitive, whole labels)."""
    out = set()
    for doc in index.documents:
        for column, wanted in query.rule:
            have = {v.lower() for v in doc["labels"][column]}
            if have & {w.lower() for w in wanted}:
                out.add(doc["id"])
                break
    return out


_SEARCH = {
    "Fuzzy": lambda q, ix, k: fuzzy_search(q.boolean, ix),
    "Extended Boolean": lambda q, ix, k: extended_boolean_search(q.boolean, ix),
    "GVSM": lambda q, ix, k: gvsm_search(q.text, ix, k=k),
    "LSI": lambda q, ix, k: lsi_search(q.text, ix, k=k),
}


def model_scores(query: KBQuery, index: KnowledgeBaseIndex, k: int = DEFAULT_K,
                 models: tuple[str, ...] = MODELS) -> dict[str, list[tuple[int, float]]]:
    """Each model's ranking for one query: [(doc_id, score)], best first.
    Extended Boolean's list is exactly its result set (every score is 1.0)."""
    return {m: [(s.doc_id, s.score) for s in _SEARCH[m](query, index, k)] for m in models}


def _retrieved(ranking: list[tuple[int, float]], cutoff: float | None) -> set[int]:
    if cutoff is None:
        return {d for d, _ in ranking}
    return {d for d, s in ranking if s >= cutoff}


def _mean(rows: list[dict], key: str) -> float:
    return sum(r[key] for r in rows) / len(rows) if rows else 0.0


def _summary(rows: list[dict]) -> dict:
    return {m: _mean(rows, m) for m in METRICS}


def _loocv(table: dict[float, list[dict]]) -> tuple[list[float], list[dict]]:
    """Leave-one-query-out cut-off selection.

    ``table[c][i]`` is query i's confusion at cut-off c. For each i, choose
    the c with the highest mean F1 over the other queries (ties: lower c), and
    report query i's confusion at that c.
    """
    n = len(next(iter(table.values())))
    totals = {c: sum(r["f1"] for r in rows) for c, rows in table.items()}
    chosen, rows = [], []
    for i in range(n):
        best = max(table, key=lambda c: (totals[c] - table[c][i]["f1"], -c))
        chosen.append(best)
        rows.append(table[best][i])
    return chosen, rows


def _bootstrap_ci(values: list[float], samples: int = BOOTSTRAP_SAMPLES, seed: int = 7) -> tuple[float, float]:
    """95% percentile bootstrap interval for the mean, resampling queries."""
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(samples))
    return means[int(0.025 * samples)], means[int(0.975 * samples) - 1]


def run(index: KnowledgeBaseIndex, k: int = DEFAULT_K, detail: bool = True,
        models: tuple[str, ...] = MODELS) -> dict:
    """The classification evaluation of the given models on one index."""
    N = index.N
    rankings, relevant = [], []
    for q in KB_QUERIES:
        rankings.append(model_scores(q, index, k, models))
        relevant.append(relevant_ids(q, index))

    def conf(model: str, i: int, cutoff: float | None) -> dict:
        return confusion(_retrieved(rankings[i][model], cutoff), relevant[i], N)

    n = len(KB_QUERIES)
    fixed = {m: [conf(m, i, None if m == "Extended Boolean" else FIXED_CUTOFF) for i in range(n)]
             for m in models}

    sweep, cv_rows, cv_cutoffs = {}, {}, {}
    for m in (m for m in THRESHOLD_MODELS if m in models):
        table = {c: [conf(m, i, c) for i in range(n)] for c in GRID}
        sweep[m] = [{"cutoff": c, **_summary(rows)} for c, rows in table.items()]
        cv_cutoffs[m], cv_rows[m] = _loocv(table)
    if "Extended Boolean" in models:
        cv_rows["Extended Boolean"] = fixed["Extended Boolean"]

    ranked = {}
    for m in models:
        ap, p10, rprec = [], [], []
        for i in range(n):
            order = [d for d, _ in rankings[i][m]]
            ap.append(average_precision(order, relevant[i]))
            p10.append(precision_at(order, relevant[i], 10))
            rprec.append(precision_at(order, relevant[i], len(relevant[i])))
        ranked[m] = {"P@10": sum(p10) / n, "R-precision": sum(rprec) / n, "MAP": sum(ap) / n}

    result = {
        "n_docs": N,
        "n_queries": n,
        "k": k,
        "fixed_cutoff": FIXED_CUTOFF,
        "summary": {m: _summary(cv_rows[m]) for m in models},
        "fixed_summary": {m: _summary(fixed[m]) for m in models},
        "cv_cutoffs": {m: {"median": sorted(c)[len(c) // 2], "min": min(c), "max": max(c)}
                       for m, c in cv_cutoffs.items()},
        "ranked": ranked,
    }
    if not detail:
        return result

    by_slug = lambda d: index.by_id[d]["slug"]
    result["sweep"] = sweep
    result["bootstrap"] = {
        m: dict(zip(("low", "high"), _bootstrap_ci([r["f1"] for r in cv_rows[m]]))) for m in MODELS
    }
    result["paired"] = [
        {"a": a, "b": b,
         "wins": sum(x["f1"] > y["f1"] + 1e-9 for x, y in zip(cv_rows[a], cv_rows[b])),
         "ties": sum(abs(x["f1"] - y["f1"]) <= 1e-9 for x, y in zip(cv_rows[a], cv_rows[b])),
         "losses": sum(x["f1"] < y["f1"] - 1e-9 for x, y in zip(cv_rows[a], cv_rows[b]))}
        for i, a in enumerate(MODELS) for b in MODELS[i + 1:]
    ]
    result["queries"] = [
        {
            "id": q.id,
            "text": q.text,
            "boolean": q.boolean,
            "rule": {col: list(vals) for col, vals in q.rule},
            "relevant": sorted(by_slug(d) for d in relevant[i]),
            "models": {
                m: {
                    "cutoff": None if m == "Extended Boolean" else cv_cutoffs[m][i],
                    "retrieved": [by_slug(d) for d, s in rankings[i][m]
                                  if m == "Extended Boolean" or s >= cv_cutoffs[m][i]],
                    **cv_rows[m][i],
                }
                for m in MODELS
            },
        }
        for i, q in enumerate(KB_QUERIES)
    ]
    return result


@lru_cache(maxsize=1)
def kb_evaluate() -> dict:
    """Everything the app and the report show. Cached: the corpus is fixed."""
    main = run(get_kb_index())
    main["k_sweep"] = [
        {"k": k, **{m: {"f1": r["summary"][m]["f1"], "MAP": r["ranked"][m]["MAP"]}
                    for m in ("GVSM", "LSI")}}
        for k in K_SWEEP
        for r in [run(get_kb_index(), k=k, detail=False, models=("GVSM", "LSI"))]
    ]
    leaky = run(get_kb_index(include_labels=True), detail=False)
    main["leakage"] = {"summary": leaky["summary"], "ranked": leaky["ranked"]}
    from .fusion_evaluate import evaluate_fusion
    main["fusion"] = evaluate_fusion(k=main["k"])
    return main


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _table(headers: list[str], rows: list[list[str]], markdown: bool) -> str:
    if markdown:
        lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
        return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows])
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    fmt = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths))
    return "\n".join([fmt(headers), fmt(["-" * w for w in widths]), *map(fmt, rows)])


def report(markdown: bool = False) -> str:
    r = kb_evaluate()
    h = "## " if markdown else ""
    f = lambda x: f"{x:.3f}"
    out = [f"{'# ' if markdown else ''}Four models on the {r['n_docs']}-pose knowledge base\n",
           f"{r['n_queries']} judged queries, relevance from the CSV's label columns "
           f"(not indexed), k = {r['k']} concepts for GVSM and LSI.\n"]

    def cut(m: str) -> str:
        if m == "Extended Boolean":
            return "result set"
        c = r["cv_cutoffs"][m]
        return f"{c['median']:.2f} ({c['min']:.2f}–{c['max']:.2f})"

    out.append(f"{h}Headline: cut-offs chosen by leave-one-query-out\n")
    out.append(_table(["Model", "Accuracy", "Precision", "Recall", "F1", "F1 95% CI", "Cut-off"],
                      [[m, *(f(r["summary"][m][k]) for k in METRICS),
                        f"{f(r['bootstrap'][m]['low'])}–{f(r['bootstrap'][m]['high'])}", cut(m)]
                       for m in MODELS], markdown))

    out.append(f"\n{h}Fixed cut-off α = θ = {r['fixed_cutoff']}\n")
    out.append(_table(["Model", "Accuracy", "Precision", "Recall", "F1"],
                      [[m, *(f(r["fixed_summary"][m][k]) for k in METRICS)] for m in MODELS], markdown))

    out.append(f"\n{h}Ranked metrics (no cut-off)\n")
    out.append(_table(["Model", "P@10", "R-precision", "MAP"],
                      [[m, *(f(r["ranked"][m][k]) for k in ("P@10", "R-precision", "MAP"))] for m in MODELS],
                      markdown))

    out.append(f"\n{h}Per-query F1: wins / ties / losses\n")
    out.append(_table(["A vs B", "A wins", "Ties", "B wins"],
                      [[f"{p['a']} vs {p['b']}", str(p["wins"]), str(p["ties"]), str(p["losses"])]
                       for p in r["paired"]], markdown))

    out.append(f"\n{h}Cut-off sweep (mean F1)\n")
    out.append(_table(["Cut-off", *THRESHOLD_MODELS],
                      [[f"{row['cutoff']:.2f}", *(f(r["sweep"][m][j]["f1"]) for m in THRESHOLD_MODELS)]
                       for j, row in enumerate(r["sweep"]["Fuzzy"])], markdown))

    out.append(f"\n{h}Number of latent concepts k (cross-validated F1 / MAP)\n")
    out.append(_table(["k", "GVSM F1", "GVSM MAP", "LSI F1", "LSI MAP"],
                      [[str(row["k"]), f(row["GVSM"]["f1"]), f(row["GVSM"]["MAP"]),
                        f(row["LSI"]["f1"]), f(row["LSI"]["MAP"])] for row in r["k_sweep"]], markdown))

    out.append(f"\n{h}Leakage check: label columns indexed\n")
    out.append(_table(["Model", "F1 (labels hidden)", "F1 (labels indexed)", "MAP (hidden)", "MAP (indexed)"],
                      [[m, f(r["summary"][m]["f1"]), f(r["leakage"]["summary"][m]["f1"]),
                        f(r["ranked"][m]["MAP"]), f(r["leakage"]["ranked"][m]["MAP"])] for m in MODELS],
                      markdown))

    out.append(f"\n{h}Per query (F1)\n")
    out.append(_table(["Query", "Need", "Relevant", *MODELS],
                      [[q["id"], q["text"], str(len(q["relevant"])),
                        *(f"{q['models'][m]['f1']:.2f}" for m in MODELS)] for q in r["queries"]], markdown))
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--markdown", action="store_true", help="emit Markdown tables")
    print(report(markdown=parser.parse_args().markdown))


if __name__ == "__main__":
    main()
