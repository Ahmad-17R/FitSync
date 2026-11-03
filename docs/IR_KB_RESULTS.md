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
