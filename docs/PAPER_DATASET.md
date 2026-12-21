# Dataset notes for the paper

Facts for the paper's dataset section, checked against
`server/ir/data/yoga_knowledge_base.csv` and `server/ir/kb_evaluate.py`.
Numbers come from `python -m ir.paper_evaluate` (`docs/IR_PAPER_RESULTS.md`).

## Collection

- **107 poses** (asanas, pranayama and therapeutic poses), one row each, 17 columns.
- **Text fields (indexed):** name, Sanskrit name, description, variations,
  benefits, contraindications, instructions, breathing, awareness.
- **Label fields (not indexed, used only for judging):** pain_area,
  pain_keywords, pose_type, difficulty, muscle_targets.
- **Vocabulary:** 914 stemmed terms after lower-casing, stop-word removal
  (including the domain words *pose*, *yoga*, *asana*) and Porter2 stemming.
- **Schema** modelled on public yoga resources: alexcumplido/yoga-api,
  LunaticPrakash/yoga-api, the omergoshen/yoga_poses Hugging Face dataset and
  Wolfram's yoga-pose entity data.
- **Content** authored with LLM assistance (Claude, Anthropic). Not extracted
  from those resources, and not clinically validated. Therapeutic statements
  are checked against NCCIH guidance and Büssing et al. (2012).

### The `source` column (provenance of the pose inventory)

Each row has a `source` tag naming the reference group(s) the pose was
selected from. The tags describe **which poses are in the collection**, not
where the text came from:

| Tag | Meaning | Poses tagged |
|---|---|---:|
| `yoga_api` | pose appears in the public yoga APIs / datasets used for the schema | 66 |
| `hatha` | classical hatha-yoga pose inventory (traditional asanas and pranayama) | 55 |
| `pain_to_yoga` | pose included because it is commonly recommended for a pain area or condition (therapeutic coverage) | 53 |

56 of the 107 poses carry more than one tag. In the paper: *"Pose selection
drew on three groups: poses common to public yoga APIs and datasets, the
classical hatha inventory, and poses commonly recommended for specific pain
areas. Each entry records its group(s) in a provenance field; all descriptive
text was written for this collection with LLM assistance."*

## Queries and relevance judgments

- **35 queries**, each with a natural-language form (used by BIM, BM25, BM25F,
  GVSM, LSI, Dense) and a Boolean form (used by Boolean, Fuzzy, Extended Boolean).
- Query types: body areas and pain, health conditions, kinds of pose, muscles.
- **Judgments are rule-based:** a pose is relevant when one of its label values
  matches the query's rule (e.g. K17 "thyroid health" → pain_area = Thyroid).
  This gives **401 relevant judgments**, 11.5 per query on average (range 3–30).
- Labels, queries and rules were generated with the same LLM during corpus
  construction, and fixed before any model was run.
- Because the labels are excluded from the index, a model cannot score well by
  matching the answer key. Including them (the leakage check in
  `kb_evaluate.py`) inflates every model, which confirms the separation matters.

### What is generated, and the limitation

Everything in the collection is generated: pose text, labels, queries, Boolean
forms and relevance rules. The paper must say so. The limitation is
**circularity**: the same model wrote the text and the labels, so their
wording overlaps, and lexical models may benefit.

### Judgment consistency check (replaces a human audit)

64 of the 401 relevant judgments (16%) name a pose whose contraindications list
the very condition the query asks about (e.g. Seated Forward Bend judged
relevant to "relieve lower back pain" while contraindicated for slipped disc).
The evaluation is repeated with those 64 removed. The main comparison holds:
RRF (LSI + EB) still beats BM25F on MAP (+0.054, p = 0.0043). Human relevance
assessment by a yoga professional is future work.

## Parameter tuning (state exactly this)

- LSI and GVSM concept count k = 50. A k sweep (10–100) is reported, and the
  random-split check tunes k on 20 queries and tests on the other 15.
- Score cut-offs (for F1) and the weighted-fusion weight are chosen by
  leave-one-query-out: never on the query being tested.
- RRF uses the standard constant k = 60 (Cormack et al., 2009) and is not tuned.
- BM25 / BM25F use standard k1 and b, which are not tuned on these queries.
