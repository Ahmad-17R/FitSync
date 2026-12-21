"""Draw every figure in the paper from the evaluation outputs.

    # once: regenerate the data (from server/)
    .venv/bin/python -m ir.paper_evaluate --json ../paper/data/results.json
    # then (any Python with matplotlib):
    python paper/figures/make_figures.py

Reads paper/data/results.json and paper/data/kb_extra.json and writes one PDF
per figure next to this script.
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
R = json.loads((DATA / "results.json").read_text())
X = json.loads((DATA / "kb_extra.json").read_text())

# One colour per family, used in every figure (Okabe–Ito, colour-blind safe).
FAMILY = {
    "Set-based": "#E69F00",
    "Probabilistic": "#56B4E9",
    "Latent / semantic": "#009E73",
    "Fusion": "#CC79A7",
}
MODELS = [  # (name in results, label, family)
    ("Fuzzy", "Fuzzy", "Set-based"),
    ("Extended Boolean", "Extended Boolean", "Set-based"),
    ("BIM", "BIM", "Probabilistic"),
    ("BIM + feedback", "BIM + PRF", "Probabilistic"),
    ("BM25", "BM25", "Probabilistic"),
    ("BM25F", "BM25F", "Probabilistic"),
    ("GVSM", "GVSM", "Latent / semantic"),
    ("LSI", "LSI", "Latent / semantic"),
    ("Dense", "Dense (BGE-small)", "Latent / semantic"),
    ("Weighted (LSI + EB)", "Weighted (LSI+EB)", "Fusion"),
    ("RRF (LSI + EB)", "RRF (LSI+EB)", "Fusion"),
    ("RRF (Dense + EB)", "RRF (Dense+EB)", "Fusion"),
    ("RRF (Dense + LSI)", "RRF (Dense+LSI)", "Fusion"),
]
GREY = "#555555"

plt.rcParams.update({
    "font.family": "serif", "font.size": 8.5, "axes.titlesize": 9, "axes.labelsize": 8.5,
    "legend.fontsize": 7.5, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": "#dddddd", "grid.linewidth": 0.5, "axes.axisbelow": True,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})


def save(fig, name):
    fig.savefig(HERE / f"{name}.pdf")
    plt.close(fig)
    print("wrote", name)


def family_legend(ax, loc="lower right"):
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in FAMILY.values()]
    ax.legend(handles, FAMILY.keys(), loc=loc, frameon=False)


# 1. MRR and MAP for every ranked technique --------------------------------
def fig_overview():
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.2), sharey=True)
    labels = [m[1] for m in MODELS]
    y = np.arange(len(MODELS))[::-1]
    for ax, metric in zip(axes, ("MRR", "MAP")):
        vals = [R["summary"][m[0]][metric] for m in MODELS]
        ax.barh(y, vals, color=[FAMILY[m[2]] for m in MODELS], height=0.7)
        for yi, v in zip(y, vals):
            ax.text(v + 0.008, yi, f"{v:.3f}", va="center", fontsize=6.8)
        ax.set_xlim(0, 1.05 if metric == "MRR" else 0.75)
        ax.set_xlabel(metric)
        ax.grid(axis="y", visible=False)
    axes[0].set_yticks(y, labels)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in FAMILY.values()]
    fig.legend(handles, FAMILY.keys(), loc="lower center", ncol=4, frameon=False,
               bbox_to_anchor=(0.55, -0.13))
    save(fig, "fig_overview")


# 2. Histogram: rank of the first relevant pose ------------------------------
def fig_first_rank():
    bins = [(1, 1, "1"), (2, 2, "2"), (3, 3, "3"), (4, 5, "4–5"), (6, 10, "6–10"), (11, 10**6, ">10")]
    chosen = [("BM25F", "BM25F"), ("LSI", "LSI"), ("RRF (LSI + EB)", "RRF (LSI+EB)"),
              ("RRF (Dense + LSI)", "RRF (Dense+LSI)")]
    colours = [FAMILY["Probabilistic"], FAMILY["Latent / semantic"], FAMILY["Fusion"], "#882255"]
    fig, ax = plt.subplots(figsize=(3.4, 2.4))
    x = np.arange(len(bins))
    w = 0.2
    for i, ((name, label), c) in enumerate(zip(chosen, colours)):
        ranks = R["scores"][name]["first_relevant"]
        counts = [sum(1 for r in ranks if r is not None and lo <= r <= hi) for lo, hi, _ in bins]
        ax.bar(x + (i - 1.5) * w, counts, w, label=label, color=c)
    ax.set_xticks(x, [b[2] for b in bins])
    ax.set_xlabel("Rank of the first relevant pose")
    ax.set_ylabel("Number of queries")
    ax.legend(frameon=False)
    ax.grid(axis="x", visible=False)
    save(fig, "fig_first_rank")


# 3. Per-query AP difference, RRF (LSI+EB) minus BM25F ----------------------
def fig_ap_difference():
    ids = [q["id"] for q in R["per_query"]]
    diff = np.array(R["scores"]["RRF (LSI + EB)"]["AP"]) - np.array(R["scores"]["BM25F"]["AP"])
    order = np.argsort(diff)[::-1]
    fig, ax = plt.subplots(figsize=(7.0, 2.2))
    colours = [FAMILY["Fusion"] if d > 0 else (GREY if d < 0 else "#bbbbbb") for d in diff[order]]
    ax.bar(range(len(diff)), diff[order], color=colours, width=0.75)
    ax.axhline(0, color="black", linewidth=0.6)
    ax.set_xticks(range(len(diff)), [ids[i] for i in order], rotation=90)
    ax.set_ylabel("AP difference")
    ax.set_xlim(-0.6, len(diff) - 0.4)
    ax.grid(axis="x", visible=False)
    better, worse = int((diff > 1e-12).sum()), int((diff < -1e-12).sum())
    ax.text(0.99, 0.95, f"better on {better} queries, worse on {worse}; mean {diff.mean():+.3f}",
            transform=ax.transAxes, ha="right", va="top", fontsize=7.5)
    save(fig, "fig_ap_difference")


# 4. Histogram: relevant poses per query (dataset) --------------------------
def fig_relevant_per_query():
    n = R["n_relevant"]
    fig, ax = plt.subplots(figsize=(3.4, 2.2))
    ax.hist(n, bins=range(0, 34, 3), color=FAMILY["Latent / semantic"], edgecolor="white")
    ax.axvline(np.mean(n), color="black", linestyle="--", linewidth=0.8)
    ax.text(np.mean(n) + 0.6, ax.get_ylim()[1] * 0.9, f"mean {np.mean(n):.1f}", fontsize=7.5)
    ax.set_xlabel("Relevant poses per query")
    ax.set_ylabel("Number of queries")
    ax.grid(axis="x", visible=False)
    save(fig, "fig_relevant_per_query")


# 5. Histograms: unseen-query splits -----------------------------------------
def fig_splits():
    d = R["splits"]["differences"]
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.3), sharey=True)
    for ax, metric in zip(axes, ("MAP", "MRR")):
        vals = np.array(d[metric])
        ax.hist(vals, bins=30, color=FAMILY["Fusion"], edgecolor="white", linewidth=0.3)
        ax.axvline(0, color="black", linewidth=0.8)
        ax.set_xlabel(f"Test {metric}: RRF (LSI+EB) minus LSI")
        share = (vals > 0).mean()
        ax.text(0.98, 0.95, f"RRF higher in {share:.1%} of splits", transform=ax.transAxes,
                ha="right", va="top", fontsize=7.5)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("Number of splits")
    save(fig, "fig_splits")


# 6. Classification view: precision, recall, F1 ------------------------------
def fig_classification():
    names = [("Fuzzy", "Fuzzy"), ("Extended Boolean", "Ext. Boolean"), ("BM25", "BM25"),
             ("GVSM", "GVSM"), ("LSI", "LSI"), ("Weighted (LSI + EB)", "Weighted"),
             ("RRF (LSI + EB)", "RRF (LSI+EB)")]
    metrics = [("precision", "Precision", "#0072B2"), ("recall", "Recall", "#E69F00"),
               ("f1", "F1", "#009E73")]
    fig, ax = plt.subplots(figsize=(7.0, 2.4))
    x = np.arange(len(names))
    w = 0.26
    for i, (key, label, c) in enumerate(metrics):
        vals = [X["classification"][n][key] for n, _ in names]
        ax.bar(x + (i - 1) * w, vals, w, label=label, color=c)
    ax.set_xticks(x, [n[1] for n in names])
    ax.set_ylim(0, 0.9)
    ax.set_ylabel("Score (macro-averaged)")
    ax.legend(frameon=False, ncol=3, loc="upper left")
    ax.grid(axis="x", visible=False)
    save(fig, "fig_classification")


# 7. LSI / GVSM sensitivity to the number of concepts k ----------------------
def fig_k_sweep():
    ks = [row["k"] for row in X["k_sweep"]]
    fig, ax = plt.subplots(figsize=(3.4, 2.3))
    for model, c, marker in (("LSI", FAMILY["Latent / semantic"], "o"), ("GVSM", "#666666", "s")):
        ax.plot(ks, [row[model]["MAP"] for row in X["k_sweep"]], marker=marker, color=c,
                label=f"{model} MAP", linewidth=1.2, markersize=3.5)
        ax.plot(ks, [row[model]["f1"] for row in X["k_sweep"]], marker=marker, color=c,
                linestyle="--", label=f"{model} F1", linewidth=1.0, markersize=3.5)
    ax.axvline(50, color="#bbbbbb", linewidth=0.8)
    ax.set_xlabel("Number of latent concepts k")
    ax.set_ylabel("Score")
    ax.legend(frameon=False, ncol=2, loc="lower center")
    ax.set_ylim(0.2, 0.7)
    save(fig, "fig_k_sweep")


# 8. Contraindicated poses in the top 10 -------------------------------------
def fig_unsafe():
    s = R["sensitivity"]["models"]
    fam = {"BM25F": "Probabilistic", "Extended Boolean": "Set-based", "LSI": "Latent / semantic",
           "Dense": "Latent / semantic", "RRF (LSI + EB)": "Fusion", "RRF (Dense + LSI)": "Fusion"}
    names = list(s)
    vals = [100 * s[n]["unsafe_share_top10"] for n in names]
    fig, ax = plt.subplots(figsize=(3.4, 2.3))
    ax.bar(range(len(names)), vals, color=[FAMILY[fam[n]] for n in names], width=0.65)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.5, f"{v:.0f}%", ha="center", fontsize=7)
    short = {"BM25F": "BM25F", "Extended Boolean": "Ext.\nBoolean", "LSI": "LSI", "Dense": "Dense",
             "RRF (LSI + EB)": "RRF\nLSI+EB", "RRF (Dense + LSI)": "RRF\nDense+LSI"}
    ax.set_xticks(range(len(names)), [short[n] for n in names], fontsize=6.8)
    ax.set_ylabel("Top-10 slots contraindicated (%)")
    ax.set_ylim(0, 30)
    ax.grid(axis="x", visible=False)
    save(fig, "fig_unsafe")


# 9. Effect of index leakage --------------------------------------------------
def fig_leakage():
    models = ["Fuzzy", "Extended Boolean", "GVSM", "LSI"]
    clean = [X["no_leak_ranked"][m]["MAP"] for m in models]
    leak = [X["leakage"]["ranked"][m]["MAP"] for m in models]
    fig, ax = plt.subplots(figsize=(3.4, 2.2))
    x = np.arange(len(models))
    ax.bar(x - 0.18, clean, 0.36, label="labels hidden (reported)", color=FAMILY["Latent / semantic"])
    ax.bar(x + 0.18, leak, 0.36, label="labels indexed (leaky)", color="#bbbbbb")
    ax.set_xticks(x, ["Fuzzy", "Ext. Boolean", "GVSM", "LSI"])
    ax.set_ylabel("MAP")
    ax.set_ylim(0, 1)
    ax.legend(frameon=False, loc="upper left")
    ax.grid(axis="x", visible=False)
    save(fig, "fig_leakage")


if __name__ == "__main__":
    fig_overview()
    fig_first_rank()
    fig_ap_difference()
    fig_relevant_per_query()
    fig_splits()
    fig_classification()
    fig_k_sweep()
    fig_unsafe()
    fig_leakage()
