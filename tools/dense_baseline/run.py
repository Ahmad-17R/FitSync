"""Dense-retrieval baseline: embed the 107 poses and 35 queries, rank by cosine.

    python -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python run.py [--model BAAI/bge-small-en-v1.5]

Writes server/ir/data/dense_rankings.json, which `python -m ir.paper_evaluate`
picks up. The document text is exactly what the sparse models index: the label
columns used as ground truth are excluded (include_labels=False).
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

SERVER = Path(__file__).resolve().parents[2] / "server"
sys.path.insert(0, str(SERVER))

from ir.kb_evaluate import KB_QUERIES  # noqa: E402
from ir.knowledge_base import get_kb_index  # noqa: E402


def document_text(doc: dict) -> str:
    parts = [doc["name"], doc["sanskrit"], doc["overview"], " ".join(doc["steps"]),
             doc["benefits"], doc["cautions"]]
    return "\n".join(p for p in parts if p)


def main():
    from fastembed import TextEmbedding

    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="BAAI/bge-small-en-v1.5")
    args = parser.parse_args()

    index = get_kb_index(include_labels=False)
    docs = index.documents
    model = TextEmbedding(model_name=args.model)

    doc_vecs = np.array(list(model.passage_embed([document_text(d) for d in docs])))
    query_vecs = np.array(list(model.query_embed([q.text for q in KB_QUERIES])))
    doc_vecs /= np.linalg.norm(doc_vecs, axis=1, keepdims=True)
    query_vecs /= np.linalg.norm(query_vecs, axis=1, keepdims=True)

    sims = query_vecs @ doc_vecs.T
    ids = [d["id"] for d in docs]
    rankings = {}
    for q, row in zip(KB_QUERIES, sims):
        order = sorted(range(len(ids)), key=lambda j: (-row[j], ids[j]))
        rankings[q.id] = [[ids[j], round(float(row[j]), 6)] for j in order]

    out = SERVER / "ir" / "data" / "dense_rankings.json"
    out.write_text(json.dumps({"model": args.model, "rankings": rankings}, indent=1))
    print(f"wrote {out} ({len(rankings)} queries x {len(ids)} poses, model {args.model})")


if __name__ == "__main__":
    main()
