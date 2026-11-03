"""The 107-pose yoga knowledge base (``data/yoga_knowledge_base.csv``).

A second, larger corpus next to the 30 hand-written pose guides. It exists so
the models can be evaluated on something closer to a real collection: more
documents, terser text, and relevance labels written by someone else.

Indexed text vs. labels
-----------------------
Every row has free-text columns (description, benefits, instructions, ...) and
label columns (pain_area, pose_type, muscle_targets, difficulty, plus
pain_keywords, a keyword paraphrase of pain_area). The evaluation in
``kb_evaluate.py`` takes its relevance judgments from the label columns, so by
default those columns are **not indexed**: otherwise the answer key would sit
inside the documents and every model would look better than it is. Pass
``include_labels=True`` to index them anyway (used only as a sensitivity check).

Each row becomes a document with the same fields as a pose guide, so the same
``PoseIndex`` — and therefore every retrieval model — works on it unchanged:

    name      pose_name (sanskrit_name)
    overview  description, variations
    steps     instructions (one unit per sentence), breathing, awareness
    benefits  benefits
    cautions  contraindications
    tags      empty, or the label columns when include_labels=True
    mistakes  empty — the knowledge base has none
"""

import csv
import re
from functools import lru_cache
from pathlib import Path

from .index import PoseIndex

KB_PATH = Path(__file__).parent / "data" / "yoga_knowledge_base.csv"

# Columns the relevance judgments are built from. Kept out of the index by default.
LABEL_COLUMNS = ("pain_area", "pain_keywords", "pose_type", "difficulty", "muscle_targets")


def split_list(value: str) -> list[str]:
    """'Back|Lower back|' -> ['Back', 'Lower back']."""
    return [part.strip() for part in value.split("|") if part.strip()]


def _sentences(text: str) -> list[str]:
    parts = [p.strip() for p in text.replace("!", ".").split(".")]
    return [p + "." for p in parts if p]


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def row_to_document(row: dict, include_labels: bool = False) -> dict:
    """One CSV row -> a document shaped like a pose guide."""
    labels = {
        "pain_area": split_list(row["pain_area"]),
        "pose_type": split_list(row["pose_type"]),
        "muscle_targets": split_list(row["muscle_targets"]),
        "difficulty": row["difficulty"].strip(),
    }
    overview = row["description"].strip()
    if row["variations"].strip():
        overview += " Variations: " + ", ".join(split_list(row["variations"])) + "."

    doc = {
        "id": int(row["doc_id"]),
        "slug": _slug(row["pose_name"]),
        "name": row["pose_name"].strip(),
        "sanskrit": row["sanskrit_name"].strip(),
        "overview": overview,
        "steps": _sentences(row["instructions"])
        + [s for s in (row["breathing"].strip(), row["awareness"].strip()) if s],
        "benefits": ". ".join(split_list(row["benefits"])) + ".",
        "cautions": ". ".join(split_list(row["contraindications"])) + ".",
        "mistakes": [],
        "trackable": False,
        # Read by PoseIndex for the "tags" field. Left empty unless the labels
        # are deliberately indexed.
        "level": labels["difficulty"] if include_labels else "",
        "category": " ".join(labels["pose_type"]) if include_labels else "",
        "body_parts": (labels["pain_area"] + labels["muscle_targets"]
                       + [row["pain_keywords"].strip()]) if include_labels else [],
        # Display and judging only.
        "labels": labels,
    }
    return doc


class KnowledgeBaseIndex(PoseIndex):
    """A PoseIndex over the knowledge base. Only the summary differs: the
    level and category shown on a result card come from the labels, which are
    displayed even when they are not indexed."""

    def summary(self, doc_id: int) -> dict:
        d = self.by_id[doc_id]
        return {
            "id": d["id"],
            "slug": d["slug"],
            "name": d["name"],
            "sanskrit": d["sanskrit"],
            "level": d["labels"]["difficulty"],
            "category": " · ".join(d["labels"]["pose_type"]),
            "trackable": False,
            "overview": d["overview"],
        }


def load_rows(path: Path = KB_PATH) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=2)
def get_kb_index(include_labels: bool = False) -> KnowledgeBaseIndex:
    return KnowledgeBaseIndex([row_to_document(r, include_labels) for r in load_rows()])
