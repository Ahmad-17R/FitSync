"""Extended Boolean retrieval: exact set logic, ranked output.

Big idea
--------
The classic Boolean model (``boolean.py``) answers with an unordered set, so on
screen its results appear in document-id order, which means nothing. This
model keeps the same precise include/exclude logic, then ranks what is
included, in three steps:

    1. Evaluate the query as set operations over posting lists
         A OR B   = union          (guides containing A, B, or both)
         A AND B  = intersection   (guides containing both)
         NOT A    = complement     (all N guides minus those containing A)
       Precedence NOT > AND > OR, parentheses allowed, adjacent words mean AND,
       and ``field:word`` restricts a word to one field (``cautions:knee``).
    2. Every guide in the result set scores 1.0. Every guide outside it scores
       0.0 and is dropped.
    3. Ties among the 1.0s are broken by BM25F over the query's positive words
       (those not under a NOT), so the guide most about the query comes first.

Worked example
--------------
Query ``(beginner OR intermediate) AND balance``:

    beginner     -> {guides containing "beginner"}
    intermediate -> {guides containing "intermediate"}
    OR           -> the union of those two sets
    balance      -> {guides containing "balance"}
    AND          -> the intersection: guides with a level word and "balance"

Each of those guides scores 1.0. They are then ordered by their BM25F score
for "beginner intermediate balance".

A note on the name
------------------
In IR textbooks the "extended Boolean model" usually means Salton's p-norm
model, which gives partial matches graded scores. This implementation is
deliberately stricter: set membership alone decides inclusion, and BM25F only
orders, so an excluded guide can never creep back in on a high score.

Output
------
The same ``ScoredDoc`` shape as ``ranking.py``, so the API, the result cards and
the "Why this rank?" table work unchanged.
"""

from .index import PoseIndex
from .query_parser import describe, parse_query
from .ranking import ScoredDoc, bm25f_search


# --------------------------------------------------------------------------- #
# Step 1: set operations over the query tree
# --------------------------------------------------------------------------- #

def _docs(index: PoseIndex, node) -> set[int]:
    """The set of guide ids that satisfy a query (sub)tree.

    The tree comes from query_parser.parse_query():
        ("term", field, [stems], text)   a word
        ("not", child)                   NOT child
        ("and", [children])              child AND child AND ...
        ("or",  [children])              child OR child OR ...
    Evaluation is recursive: each node first evaluates its children.
    """
    kind = node[0]

    if kind == "term":
        # A word -> the guides that contain it (its posting list), in the given
        # field if one was named. A hyphenated word ("cat-cow") is several
        # stems, and all of them must be present: intersect their sets.
        _, field, stems, _ = node
        result = None
        for s in stems:
            posting = set(index.posting(s, field))    # ids of guides containing s
            result = posting if result is None else result & posting
        return result or set()

    if kind == "not":
        # Complement: every guide in the collection except those matching child.
        return set(index.doc_ids) - _docs(index, node[1])

    # AND / OR: evaluate all children, then combine their sets.
    sets = [_docs(index, child) for child in node[1]]
    if kind == "and":
        return set.intersection(*sets)   # in every child's set
    return set.union(*sets)              # in at least one child's set


def _leaves_with_sign(node, negated: bool = False) -> list[tuple[tuple, bool]]:
    """Every query word, paired with whether it sits under a NOT.

    "Under a NOT" means an odd number of NOTs above it: NOT (NOT a) is not
    negated. Used to keep excluded words out of the BM25F tie-break and to mark
    them in the evidence table.
    """
    if node is None:
        return []
    if node[0] == "term":
        return [(node, negated)]
    if node[0] == "not":
        return _leaves_with_sign(node[1], not negated)    # flip on each NOT
    return [pair for child in node[1] for pair in _leaves_with_sign(child, negated)]


def positive_words(query: str) -> list[str]:
    """The query's words that are not under a NOT, without field prefixes.

    The API uses this to choose which words to highlight in result snippets:
    an excluded word lighting up would wrongly look like the reason a guide
    matched.
    """
    return [
        " ".join(leaf[2])                                  # leaf[2] = the word's stems
        for leaf, negated in _leaves_with_sign(parse_query(query))
        if not negated
    ]


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #

def extended_boolean_search(query: str, index: PoseIndex) -> list[ScoredDoc]:
    """Guides in the query's result set, each scored 1.0, ordered by BM25F.

    Steps:
      1. Parse the query into a tree.
      2. Evaluate it with set operations: this decides inclusion.
      3. Run BM25F on the positive words: this decides the order.
      4. Build per-word evidence for the "Why this rank?" table.

    Raises ``ValueError`` on malformed syntax, such as "tree AND" or "(tree".
    """
    # 1. Parse. A query of only stopwords ("the") parses to None: no results.
    tree = parse_query(query)
    if tree is None:
        return []

    # 2. Inclusion: the exact set of guides satisfying the expression.
    included = _docs(index, tree)
    marked = _leaves_with_sign(tree)

    # 3. Order: BM25F over the positive words only. A word the user excluded
    #    must never be what pushes a guide up the list.
    positive = [" ".join(leaf[2]) for leaf, negated in marked if not negated]
    tiebreak = {s.doc_id: s for s in bm25f_search(" ".join(positive), index)} if positive else {}

    results = []
    for doc_id in included:
        bm = tiebreak.get(doc_id)                          # this guide's BM25F result, if any
        by_term = {t["term"]: t for t in bm.terms} if bm else {}

        # 4. Evidence: one row per query word.
        evidence = []
        for leaf, negated in marked:
            _, field, stems, _ = leaf
            label = "+".join(stems)
            present = all(doc_id in index.posting(s, field) for s in stems)
            bm_term = None if negated else by_term.get(stems[0])
            evidence.append({
                "term": f"{field}:{label}" if field else label,  # e.g. "balanc" or "cautions:knee"
                "df": len(index.posting(stems[0], field)),        # guides containing the word
                "matched": present,                               # does this guide contain it?
                "negated": negated,                               # True if under a NOT
                "fields": bm_term["fields"] if bm_term else {},   # where it occurs, for the table
                # This word's share of the BM25F tie-break; 0 for excluded words.
                "contribution": bm_term["contribution"] if bm_term else 0.0,
            })

        # Every included guide scores exactly 1.0. Its BM25F score is kept next
        # to it only for sorting.
        results.append((bm.score if bm else 0.0, ScoredDoc(doc_id, 1.0, evidence)))

    # Sort by BM25F, highest first; equal BM25F scores ordered by id.
    results.sort(key=lambda pair: (-pair[0], pair[1].doc_id))
    return [doc for _, doc in results]


def extended_boolean_expression(query: str) -> str:
    """The parsed query, fully bracketed, for display, e.g. "((beginn OR intermedi) AND balanc)"."""
    return describe(parse_query(query))
