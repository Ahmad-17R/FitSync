"""Write data/kb_extra.json (classification, k-sweep and leakage numbers).

    cd server && .venv/bin/python ../paper/data/make_kb_extra.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server"))
from ir.kb_evaluate import kb_evaluate  # noqa: E402

r = kb_evaluate()
f = r["fusion"]
out = {
    "classification": {**{m: r["summary"][m] for m in ("Fuzzy", "GVSM")}, **f["summary"]},
    "k_sweep": r["k_sweep"],
    "leakage": {"ranked": r["leakage"]["ranked"], "summary": r["leakage"]["summary"]},
    "no_leak_ranked": r["ranked"],
    "fusion_cutoffs": f["cutoffs"],
}
path = Path(__file__).parent / "kb_extra.json"
path.write_text(json.dumps(out, indent=1))
print("wrote", path)
