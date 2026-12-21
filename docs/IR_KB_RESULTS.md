# Four models on the 107-pose knowledge base

35 judged queries, relevance from the CSV's label columns (not indexed), k = 50 concepts for GVSM and LSI.

## Headline: cut-offs chosen by leave-one-query-out

| Model | Accuracy | Precision | Recall | F1 | F1 95% CI | Cut-off |
|---|---|---|---|---|---|---|
| Fuzzy | 0.868 | 0.493 | 0.694 | 0.500 | 0.446–0.553 | 0.35 (0.35–0.45) |
| Extended Boolean | 0.861 | 0.464 | 0.762 | 0.518 | 0.459–0.581 | result set |
| GVSM | 0.685 | 0.351 | 0.708 | 0.361 | 0.284–0.440 | 0.50 (0.50–0.60) |
| LSI | 0.888 | 0.507 | 0.642 | 0.523 | 0.453–0.594 | 0.25 (0.25–0.25) |

## Fixed cut-off α = θ = 0.5

| Model | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
| Fuzzy | 0.889 | 0.561 | 0.610 | 0.517 |
| Extended Boolean | 0.861 | 0.464 | 0.762 | 0.518 |
| GVSM | 0.688 | 0.381 | 0.752 | 0.404 |
| LSI | 0.903 | 0.594 | 0.197 | 0.266 |

## Ranked metrics (no cut-off)

| Model | P@10 | R-precision | MAP |
|---|---|---|---|
| Fuzzy | 0.549 | 0.531 | 0.519 |
| Extended Boolean | 0.580 | 0.552 | 0.568 |
| GVSM | 0.546 | 0.550 | 0.596 |
| LSI | 0.557 | 0.556 | 0.600 |

## Per-query F1: wins / ties / losses

| A vs B | A wins | Ties | B wins |
|---|---|---|---|
| Fuzzy vs Extended Boolean | 7 | 15 | 13 |
| Fuzzy vs GVSM | 28 | 0 | 7 |
| Fuzzy vs LSI | 13 | 0 | 22 |
| Extended Boolean vs GVSM | 29 | 0 | 6 |
| Extended Boolean vs LSI | 15 | 1 | 19 |
| GVSM vs LSI | 9 | 0 | 26 |

## Cut-off sweep (mean F1)

| Cut-off | Fuzzy | GVSM | LSI |
|---|---|---|---|
| 0.05 | 0.518 | 0.187 | 0.320 |
| 0.10 | 0.518 | 0.188 | 0.409 |
| 0.15 | 0.518 | 0.194 | 0.460 |
| 0.20 | 0.518 | 0.212 | 0.511 |
| 0.25 | 0.518 | 0.238 | 0.523 |
| 0.30 | 0.521 | 0.274 | 0.508 |
| 0.35 | 0.528 | 0.317 | 0.477 |
| 0.40 | 0.528 | 0.348 | 0.410 |
| 0.45 | 0.528 | 0.384 | 0.340 |
| 0.50 | 0.517 | 0.404 | 0.266 |
| 0.55 | 0.507 | 0.393 | 0.226 |
| 0.60 | 0.471 | 0.396 | 0.158 |
| 0.65 | 0.459 | 0.378 | 0.109 |
| 0.70 | 0.424 | 0.321 | 0.057 |
| 0.75 | 0.379 | 0.250 | 0.036 |
| 0.80 | 0.326 | 0.113 | 0.016 |
| 0.85 | 0.263 | 0.040 | 0.011 |
| 0.90 | 0.229 | 0.000 | 0.000 |
| 0.95 | 0.177 | 0.000 | 0.000 |

## Number of latent concepts k (cross-validated F1 / MAP)

| k | GVSM F1 | GVSM MAP | LSI F1 | LSI MAP |
|---|---|---|---|---|
| 10 | 0.407 | 0.530 | 0.455 | 0.539 |
| 20 | 0.406 | 0.586 | 0.445 | 0.590 |
| 30 | 0.411 | 0.584 | 0.509 | 0.585 |
| 50 | 0.361 | 0.596 | 0.523 | 0.600 |
| 80 | 0.379 | 0.594 | 0.518 | 0.575 |
| 100 | 0.284 | 0.590 | 0.496 | 0.564 |

## Leakage check: label columns indexed

| Model | F1 (labels hidden) | F1 (labels indexed) | MAP (hidden) | MAP (indexed) |
|---|---|---|---|---|
| Fuzzy | 0.500 | 0.683 | 0.519 | 0.765 |
| Extended Boolean | 0.518 | 0.580 | 0.568 | 0.816 |
| GVSM | 0.361 | 0.558 | 0.596 | 0.821 |
| LSI | 0.523 | 0.751 | 0.600 | 0.856 |

## Per query (F1)

| Query | Need | Relevant | Fuzzy | Extended Boolean | GVSM | LSI |
|---|---|---|---|---|---|---|
| K1 | relieve lower back pain | 19 | 0.36 | 0.44 | 0.34 | 0.48 |
| K2 | sciatica nerve pain relief | 5 | 0.56 | 0.56 | 0.33 | 0.59 |
| K3 | stretch tight hamstrings | 30 | 0.54 | 0.87 | 0.68 | 0.61 |
| K4 | shoulder pain and stiffness | 29 | 0.17 | 0.20 | 0.62 | 0.29 |
| K5 | relieve neck tension | 9 | 0.44 | 0.47 | 0.30 | 0.52 |
| K6 | knee pain and knee strength | 13 | 0.34 | 0.27 | 0.24 | 0.39 |
| K7 | strengthen weak ankles | 9 | 0.52 | 0.52 | 0.20 | 0.56 |
| K8 | wrist pain and carpal tunnel | 12 | 0.71 | 0.71 | 0.85 | 0.80 |
| K9 | upper back and thoracic spine mobility | 5 | 0.57 | 0.50 | 0.13 | 0.40 |
| K10 | stretch the groin and inner thighs | 10 | 0.59 | 0.59 | 0.27 | 0.75 |
| K11 | outer hip and IT band tightness | 4 | 0.57 | 0.50 | 0.28 | 0.62 |
| K12 | stretch tight hip flexors | 25 | 0.57 | 0.68 | 0.48 | 0.60 |
| K13 | improve posture | 6 | 0.32 | 0.32 | 0.15 | 0.48 |
| K14 | reduce stress and anxiety | 26 | 0.62 | 0.66 | 0.38 | 0.56 |
| K15 | help with insomnia and sleep | 5 | 0.48 | 0.48 | 0.40 | 0.36 |
| K16 | improve digestion | 16 | 0.44 | 0.48 | 0.28 | 0.67 |
| K17 | thyroid health | 8 | 0.82 | 0.89 | 0.55 | 0.89 |
| K18 | relieve headache and migraine | 4 | 0.19 | 0.19 | 0.07 | 0.27 |
| K19 | lower high blood pressure | 3 | 0.14 | 0.23 | 0.02 | 0.00 |
| K20 | menstrual cramps relief | 4 | 0.50 | 0.50 | 0.00 | 0.40 |
| K21 | boost energy and fight fatigue | 8 | 0.48 | 0.48 | 0.00 | 0.44 |
| K22 | improve focus and concentration | 8 | 0.62 | 0.62 | 0.39 | 0.55 |
| K23 | lung capacity and respiratory health | 7 | 0.57 | 0.55 | 0.22 | 0.20 |
| K24 | improve circulation | 4 | 0.25 | 0.25 | 0.08 | 0.00 |
| K25 | hip opening poses | 10 | 0.44 | 0.38 | 0.22 | 0.50 |
| K26 | backbends that open the chest | 15 | 0.68 | 0.60 | 0.46 | 0.74 |
| K27 | inversions upside down | 13 | 0.73 | 0.78 | 0.56 | 0.67 |
| K28 | spinal twists | 8 | 0.78 | 0.80 | 0.93 | 1.00 |
| K29 | restorative relaxation poses | 10 | 0.44 | 0.44 | 0.53 | 0.62 |
| K30 | arm balance poses | 3 | 0.33 | 0.26 | 0.13 | 0.24 |
| K31 | breathing exercises pranayama | 9 | 0.78 | 0.84 | 0.17 | 0.67 |
| K32 | seated forward folds | 11 | 0.60 | 0.60 | 0.62 | 0.75 |
| K33 | standing balance poses | 20 | 0.33 | 0.45 | 0.76 | 0.65 |
| K34 | strengthen the core and abs | 11 | 0.56 | 0.56 | 0.56 | 0.70 |
| K35 | strengthen the glutes | 22 | 0.47 | 0.47 | 0.46 | 0.36 |

## Fusion experiment: LSI + Extended Boolean
## Fusion experiment: LSI + Extended Boolean

Run: `python -m ir.fusion_evaluate --markdown`

### Setup

The 107-pose hidden-label corpus and the 35 queries and relevance rules in `kb_evaluate.py` are unchanged. Two fusion methods were tested:

- **Reciprocal rank fusion (RRF)** with fixed $k=60$: each document scores $\sum 1/(60 + \text{rank})$ over the models that retrieved it.
- **Weighted fusion**: each model's scores are min-max normalised per query and combined as $a \cdot \text{LSI} + (1-a) \cdot \text{EB}$, with $a$ from 0.0 to 1.0 in steps of 0.1. Extended Boolean scores every retrieved pose 1.0, so its part is effectively a fixed bonus of $1-a$ for poses inside its result set.

**Two query formulations.** Each judged query has a free-text form (used by LSI and BM25) and a hand-written Boolean expression (used by Extended Boolean in the earlier experiments). So the main fusion run gives the two models *different inputs*. To separate the effect of fusion from the effect of the extra hand-written query, RRF was also run with Extended Boolean given only the free text, which is how the live search box calls it.

**Parameter selection.** For every held-out query, the weighted-fusion weight $a$ and every score cut-off (LSI, BM25, both RRF runs, weighted fusion) were chosen using only the other 34 queries, by mean F1. Extended Boolean has no cut-off: it returns its result set directly. Ranked metrics for weighted fusion use each query's held-out $a$.

### Ranked metrics

| Model | P@10 | R-precision | MAP |
|---|---:|---:|---:|
| LSI | 0.557 | 0.556 | 0.600 |
| Extended Boolean | 0.580 | 0.552 | 0.568 |
| Extended Boolean (free text) | 0.211 | 0.195 | 0.196 |
| BM25 | 0.489 | 0.524 | 0.557 |
| RRF (LSI + EB) | 0.589 | 0.584 | 0.638 |
| RRF (LSI + EB, free text) | 0.557 | 0.554 | 0.602 |
| Weighted (LSI + EB) | 0.571 | 0.571 | 0.618 |

### Leave-one-query-out classification metrics

| Model | Accuracy | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| LSI | 0.888 | 0.507 | 0.642 | 0.523 |
| Extended Boolean | 0.861 | 0.464 | 0.762 | 0.518 |
| Extended Boolean (free text) | 0.889 | 0.418 | 0.237 | 0.226 |
| BM25 | 0.793 | 0.359 | 0.801 | 0.447 |
| RRF (LSI + EB) | 0.917 | 0.622 | 0.579 | 0.552 |
| RRF (LSI + EB, free text) | 0.886 | 0.509 | 0.622 | 0.509 |
| Weighted (LSI + EB) | 0.858 | 0.452 | 0.651 | 0.472 |

Cut-offs chosen across the 35 folds, median (range): LSI 0.250 (0.250–0.250), BM25 0.900 (0.900–0.950), RRF 0.028 (0.027–0.028), RRF free text 0.014 (0.014–0.014), weighted fusion 0.400 (0.300–0.750). The weighted-fusion LSI share had median $a=0.8$, ranging from 0.3 to 0.9.

### Per-query AP differences from LSI

| Query | LSI AP | RRF AP | RRF − LSI | RRF free-text AP | Free-text − LSI | Weighted AP | Weighted − LSI |
|---|---:|---:|---:|---:|---:|---:|---:|
| K1 | 0.415 | 0.439 | +0.024 | 0.418 | +0.003 | 0.451 | +0.035 |
| K2 | 0.876 | 0.943 | +0.067 | 0.876 | 0.000 | 0.927 | +0.050 |
| K3 | 0.787 | 0.859 | +0.072 | 0.787 | 0.000 | 0.853 | +0.066 |
| K4 | 0.469 | 0.442 | −0.027 | 0.469 | 0.000 | 0.452 | −0.017 |
| K5 | 0.577 | 0.717 | +0.139 | 0.669 | +0.092 | 0.714 | +0.137 |
| K6 | 0.281 | 0.341 | +0.061 | 0.281 | 0.000 | 0.278 | −0.003 |
| K7 | 0.457 | 0.558 | +0.100 | 0.457 | 0.000 | 0.471 | +0.014 |
| K8 | 0.919 | 0.955 | +0.036 | 0.919 | 0.000 | 0.921 | +0.002 |
| K9 | 0.729 | 0.636 | −0.093 | 0.729 | 0.000 | 0.729 | 0.000 |
| K10 | 0.925 | 0.956 | +0.030 | 0.879 | −0.046 | 0.938 | +0.012 |
| K11 | 0.893 | 0.775 | −0.118 | 0.893 | 0.000 | 0.775 | −0.118 |
| K12 | 0.611 | 0.775 | +0.164 | 0.611 | 0.000 | 0.658 | +0.046 |
| K13 | 0.509 | 0.402 | −0.107 | 0.583 | +0.074 | 0.507 | −0.002 |
| K14 | 0.769 | 0.806 | +0.037 | 0.769 | 0.000 | 0.802 | +0.033 |
| K15 | 0.318 | 0.444 | +0.126 | 0.318 | 0.000 | 0.381 | +0.063 |
| K16 | 0.649 | 0.834 | +0.186 | 0.541 | −0.107 | 0.666 | +0.017 |
| K17 | 0.959 | 0.929 | −0.030 | 0.959 | 0.000 | 0.959 | 0.000 |
| K18 | 0.327 | 0.365 | +0.038 | 0.327 | 0.000 | 0.335 | +0.009 |
| K19 | 0.053 | 0.225 | +0.173 | 0.080 | +0.027 | 0.088 | +0.035 |
| K20 | 0.394 | 0.296 | −0.098 | 0.394 | 0.000 | 0.439 | +0.045 |
| K21 | 0.368 | 0.418 | +0.050 | 0.368 | 0.000 | 0.393 | +0.025 |
| K22 | 0.385 | 0.430 | +0.046 | 0.385 | 0.000 | 0.398 | +0.013 |
| K23 | 0.512 | 0.601 | +0.090 | 0.512 | 0.000 | 0.512 | 0.000 |
| K24 | 0.083 | 0.160 | +0.076 | 0.083 | 0.000 | 0.133 | +0.049 |
| K25 | 0.717 | 0.708 | −0.009 | 0.708 | −0.009 | 0.700 | −0.017 |
| K26 | 0.824 | 0.865 | +0.040 | 0.869 | +0.045 | 0.828 | +0.003 |
| K27 | 0.799 | 0.830 | +0.031 | 0.799 | 0.000 | 0.830 | +0.031 |
| K28 | 1.000 | 1.000 | 0.000 | 1.000 | 0.000 | 1.000 | 0.000 |
| K29 | 0.594 | 0.662 | +0.068 | 0.611 | +0.017 | 0.638 | +0.044 |
| K30 | 0.361 | 0.500 | +0.139 | 0.500 | +0.139 | 0.489 | +0.128 |
| K31 | 0.552 | 0.739 | +0.187 | 0.552 | 0.000 | 0.573 | +0.020 |
| K32 | 0.902 | 0.827 | −0.075 | 0.827 | −0.075 | 0.827 | −0.075 |
| K33 | 0.742 | 0.684 | −0.058 | 0.684 | −0.058 | 0.718 | −0.025 |
| K34 | 0.719 | 0.641 | −0.078 | 0.719 | 0.000 | 0.701 | −0.019 |
| K35 | 0.510 | 0.585 | +0.075 | 0.510 | 0.000 | 0.545 | +0.035 |

### Significance

A paired, two-sided permutation test (100,000 random sign flips, seed 2026) was run on the 35 per-query AP differences from LSI:

- RRF vs LSI: mean AP difference `+0.0388`, $p=0.0120$.
- Weighted fusion vs LSI: mean AP difference `+0.0182`, $p=0.0222$.
- RRF (free text) vs LSI: mean AP difference `+0.0028`, $p=0.6935$.

With a Bonferroni correction for three tests (threshold 0.0167), only RRF stays significant. Weighted fusion ($p=0.022$) is significant on its own, but not after the correction.

### Findings

1. **RRF with the hand-written Boolean query is the best configuration.** MAP rose from 0.600 to 0.638, P@10 from 0.557 to 0.589, R-precision from 0.556 to 0.584, and held-out F1 from 0.523 to 0.552. The F1 gain comes from precision (0.507 → 0.622); recall fell (0.642 → 0.579). Its cut-off was stable across folds (0.027–0.028), meaning in practice "retrieved high by both models".
2. **Weighted fusion improves the ranking but not classification.** Its MAP (0.618) beat LSI, but its held-out F1 (0.472) was *lower* than LSI's (0.523), as were accuracy and precision. Its chosen cut-off (0.30–0.75) and weight (0.3–0.9) varied a lot between folds, so no single setting generalises well.
3. **The gain comes from the extra query, not from fusion alone.** With Extended Boolean given the free text, RRF matched LSI (MAP 0.602 vs 0.600, $p=0.69$). Free-text Extended Boolean ANDs every query word, so it often returns very few poses (recall 0.237), and fusing it adds almost nothing. On 23 of 35 queries the free-text RRF ranking has the same AP as LSI.

### Recommendation

For the evaluation: report RRF over LSI and Extended Boolean as the best result, **with the condition stated**: it needs a Boolean formulation of the query as well as the free text. Fusion works here because the two inputs carry different evidence. Fusing two views of the same free text does not help.

For the live search page: fusion currently falls back to the free text when no `boolean` parameter is given, so users get roughly LSI-level quality. Getting the evaluated gain in the app would need a Boolean expression per query, either typed by the user (as the Compare tab already allows) or generated from the free text. Weighted fusion is not recommended: it did not beat LSI on classification and its parameters were unstable.

The live weighted-fusion model uses the fixed $a=0.8$, the median of the weights chosen across folds, and applies no cut-off.
