"""Fuzzy set retrieval model.

Big idea
--------
In the Boolean model a guide either belongs to the set of "guides about knee"
or it does not: membership is 0 or 1. In the fuzzy model a guide belongs to that
set to some *degree*, a membership value

    μ_knee(d) ∈ [0, 1]

A guide that is all about knees is close to 1, one that mentions a knee in
passing is close to 0, and one that never says "knee" is exactly 0. The answer
to a query is then a ranking by degree of membership, not a yes/no set.

Step 1 — membership of one word (normalised TF-IDF)
---------------------------------------------------
For a word (term) t and a guide d:

    w(t, d) = (1 + ln tf(t, d)) × ln(1 + N / df(t))      TF-IDF weight
    c(t, d) = w(t, d) / ||d||                            cosine-normalised
    μ_t(d)  = c(t, d) / max over all guides d' of c(t, d')

    tf(t, d)  how many times t occurs in d
    df(t)     how many of the N guides contain t
    ||d||     length of d's whole TF-IDF vector: sqrt of the sum of w² over
              every distinct word in d

* (1 + ln tf): more occurrences raise the weight, with diminishing returns.
* ln(1 + N/df): rarer words carry more weight than common ones.
* Dividing by ||d|| makes the value about *focus*: a short guide built around a
  word beats a long guide that mentions it just as often, because the word is a
  bigger share of everything the short guide says.
* Dividing by the maximum puts the best guide for each word at exactly 1, so
  memberships of different words share one scale before they are combined.

A field-scoped word (``cautions:knee``) uses that field's own counts instead.

Step 2 — combine the words (Zadeh's fuzzy-set operators)
--------------------------------------------------------
    A AND B  = min(μ_A, μ_B)     as strong as the weakest condition
    A OR B   = max(μ_A, μ_B)     as strong as the strongest condition
    NOT A    = 1 − μ_A           the complement

Adjacent words mean AND, the same convention as the Boolean model, so the query
``tree balance`` is ``tree AND balance``.

Worked example
--------------
Query ``tree AND balance``. Tree Pose has μ_tree = 1.00 (it is the only guide
containing "tree") and μ_balance = 0.80, so its score is min(1.00, 0.80) = 0.80.
A guide with μ_tree = 0 scores 0 however much it talks about balance.

Output
------
The same ``ScoredDoc`` shape as ``ranking.py`` (doc_id, score, per-term
evidence), so the API, the result cards and the "Why this rank?" table work
unchanged. Uses the shared ``PoseIndex``; nothing is re-indexed.
"""

import math

from .index import PoseIndex
from .query_parser import describe, parse_query
from .ranking import ScoredDoc

# --------------------------------------------------------------------------- #
# Cache
# --------------------------------------------------------------------------- #

# Work that depends only on the corpus, not on the query, is done once per
# index and kept here:
#   * norms  — ||d|| for every guide (needed by every membership calculation)
#   * tables — μ tables already computed, keyed by (stem, field)
# Keyed by id(index). The index object itself is stored too: if the index were
# garbage-collected, Python could hand its id to a new object, and the identity
# check in _state() stops a stale entry from being used for it.
_CACHE: dict[int, tuple[PoseIndex, dict, dict]] = {}


def _state(index: PoseIndex) -> tuple[dict, dict]:
    """Return (norms, tables) for this index, computing the norms on first use."""
    entry = _CACHE.get(id(index))
    if entry is None or entry[0] is not index:
        norms = {}
        for doc_id in index.doc_ids:
            # ||d|| = sqrt( sum of w(t, d)² over every distinct word t in d )
            total = 0.0
            for term in set(index.doc_terms[doc_id]):
                total += _weight(index.tf(term, doc_id), index.df(term), index.N) ** 2
            # "or 1.0" guards against an empty guide (length 0): dividing by 1
            # instead of 0 simply leaves its weights unchanged.
            norms[doc_id] = math.sqrt(total) or 1.0
        entry = (index, norms, {})   # the {} is the empty membership-table cache
        _CACHE[id(index)] = entry
    return entry[1], entry[2]


# --------------------------------------------------------------------------- #
# Step 1: membership of a single word
# --------------------------------------------------------------------------- #

def _weight(tf: int, df: int, N: int) -> float:
    """TF-IDF weight w(t, d) = (1 + ln tf) × ln(1 + N / df).

    Returns 0 when the word does not occur (tf = 0) or occurs nowhere (df = 0),
    which also keeps log() away from 0.
    """
    if tf <= 0 or df <= 0:
        return 0.0
    return (1 + math.log(tf)) * math.log(1 + N / df)


def membership(index: PoseIndex, stem: str, field: str | None = None) -> dict[int, float]:
    """μ_stem(d) for every guide that contains the stem.

    Returns {doc_id: membership}. Guides that do not contain the stem are simply
    absent from the dict, which callers read as membership 0.

    ``field`` restricts the word to one field of the guide (for example
    "cautions"); None means the whole guide.
    """
    norms, tables = _state(index)

    # Memberships depend only on the corpus, so each (stem, field) pair is
    # computed once and reused for every later query and every guide.
    key = (stem, field)
    if key in tables:
        return tables[key]

    # posting = {doc_id: tf} for the guides containing the stem
    posting = index.posting(stem, field)

    if field is None:
        # Whole guide: cosine-normalised TF-IDF, c(t, d) = w(t, d) / ||d||.
        df = index.df(stem)
        raw = {d: _weight(tf, df, index.N) / norms[d] for d, tf in posting.items()}
    else:
        # One field only. The idf factor would be the same number for every
        # guide here, so the rescale below would cancel it out; the log-scaled
        # count alone already gives the right order.
        raw = {d: 1 + math.log(tf) for d, tf in posting.items()}

    # Rescale so the strongest guide for this word has membership exactly 1.
    # top is 0 only when no guide contains the word, and then raw is empty too.
    top = max(raw.values(), default=0.0)
    table = {d: (v / top if top > 0 else 0.0) for d, v in raw.items()}

    tables[key] = table
    return table


def _leaf_value(index: PoseIndex, leaf: tuple, doc_id: int) -> float:
    """Membership of one guide for one query word (a "term" node of the tree).

    A leaf looks like ("term", field, [stems], original_text). A hyphenated word
    such as "cat-cow" becomes several stems; all of them must hold, so their
    memberships are combined with min(), the fuzzy AND.
    """
    _, field, stems, _ = leaf
    return min(membership(index, s, field).get(doc_id, 0.0) for s in stems)


# --------------------------------------------------------------------------- #
# Step 2: combine memberships through the query tree
# --------------------------------------------------------------------------- #

def _evaluate(index: PoseIndex, node, doc_id: int) -> float:
    """Score one guide against a query (sub)tree with Zadeh's operators.

    The tree comes from query_parser.parse_query():
        ("term", field, [stems], text)   a word
        ("not", child)                   NOT child
        ("and", [children])              child AND child AND ...
        ("or",  [children])              child OR child OR ...
    Evaluation is recursive: each node first evaluates its children.
    """
    kind = node[0]
    if kind == "term":
        return _leaf_value(index, node, doc_id)            # μ of one word
    if kind == "not":
        return 1.0 - _evaluate(index, node[1], doc_id)     # NOT A = 1 − μ_A
    values = [_evaluate(index, child, doc_id) for child in node[1]]
    return min(values) if kind == "and" else max(values)   # AND = min, OR = max


def _negated_leaves(node, negated: bool = False) -> list[tuple[tuple, bool]]:
    """Every query word, paired with whether it sits under a NOT.

    Used only to build the evidence table. "Under a NOT" means an odd number of
    NOTs above it: NOT (NOT a) is not negated.
    """
    if node is None:
        return []
    if node[0] == "term":
        return [(node, negated)]
    if node[0] == "not":
        return _negated_leaves(node[1], not negated)       # flip on each NOT
    return [pair for child in node[1] for pair in _negated_leaves(child, negated)]


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #

def fuzzy_search(query: str, index: PoseIndex, keep_zero: bool = False) -> list[ScoredDoc]:
    """Rank every guide by its degree of membership in the query's fuzzy set.

    Steps:
      1. Parse the query into a tree (AND / OR / NOT, parentheses, field:word).
      2. For each of the N guides, evaluate the tree to a score in [0, 1].
      3. Record per-word evidence for the "Why this rank?" table.
      4. Sort by score, highest first (ties by id, so the order is stable).

    Guides scoring 0 are left out unless ``keep_zero`` is True; then all N are
    returned, which a NOT-only query or the evaluation code needs.
    Raises ``ValueError`` on malformed syntax, such as "tree AND" or "(tree".
    """
    # 1. Parse. A query of only stopwords ("the") parses to None: no results.
    tree = parse_query(query)
    if tree is None:
        return []

    # Each query word with its NOT flag, worked out once for the whole query.
    marked = _negated_leaves(tree)

    results = []
    for doc_id in index.doc_ids:
        # 2. Score this guide.
        score = _evaluate(index, tree, doc_id)
        if score <= 0.0 and not keep_zero:
            continue

        # 3. Evidence: one row per query word, explaining the score.
        evidence = []
        for leaf, negated in marked:
            _, field, stems, _ = leaf
            mu = _leaf_value(index, leaf, doc_id)
            label = "+".join(stems)
            evidence.append({
                "term": f"{field}:{label}" if field else label,  # e.g. "balanc" or "cautions:knee"
                "df": len(index.posting(stems[0], field)),        # guides containing the word
                "tf": min(index.posting(s, field).get(doc_id, 0) for s in stems),  # occurrences here
                "membership": round(mu, 4),                       # μ of this word for this guide
                "negated": negated,                               # True if under a NOT
                # The value this word feeds into min/max: μ, or 1 − μ under a NOT.
                "contribution": round(1.0 - mu if negated else mu, 4),
            })
        results.append(ScoredDoc(doc_id, round(score, 4), evidence))

    # 4. Highest membership first; equal scores ordered by id.
    results.sort(key=lambda s: (-s.score, s.doc_id))
    return results


def fuzzy_expression(query: str) -> str:
    """The parsed query, fully bracketed, for display, e.g. "(tree AND balanc)"."""
    return describe(parse_query(query))


__all__ = ["fuzzy_search", "fuzzy_expression", "membership"]
