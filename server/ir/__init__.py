"""Information retrieval over FitSync's pose guides.

Given a posture mistake the live coach detected, or a goal a user typed,
retrieve the pose guide that answers it.

    text.py        tokenize -> stopwords -> stem, shared by documents and queries
    index.py       the corpus, inverted / per-field / positional indexes, regions
    boolean.py     Boolean model (set operations, precedence, parentheses)
    ranking.py     Binary Independence Model, BM25, BM25F
    structured.py  non-overlapped lists and overlapped lists (region queries)
    query_parser.py  AND / OR / NOT parse tree shared by the next two
    fuzzy.py       fuzzy set model (normalised TF-IDF memberships, min / max / 1 − μ)
    extended_boolean.py  set logic for inclusion, BM25F for order
    latent.py      TF-IDF matrix + truncated SVD (numpy), shared by the next two
    gvsm.py        Generalized Vector Space Model (term concept vectors)
    lsi.py         Latent Semantic Indexing (documents in concept space)
    evaluate.py    judged queries, P@k / MAP / MRR, model comparison
    knowledge_base.py  the 107-pose CSV as a second corpus (labels kept out of the index)
    kb_evaluate.py     fuzzy / extended Boolean / GVSM / LSI: accuracy, precision, recall, F1

Exposed over HTTP by ``api/search_routes.py``.
"""
