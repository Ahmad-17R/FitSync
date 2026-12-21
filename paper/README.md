# Paper: Pose Guide Retrieval for AI-Powered Real-Time Yoga Instructor using Information Retrieval Techniques

Target journal: *Expert Systems with Applications* (Elsevier, `elsarticle` class).

```
main.tex              the paper
references.bib        bibliography (elsarticle-harv style)
figures/*.pdf         the nine figures
figures/make_figures.py
data/results.json     output of server/ir/paper_evaluate.py
data/kb_extra.json    classification, k-sweep and leakage numbers from kb_evaluate
```

## Build

On Overleaf: upload this folder and compile `main.tex` with pdfLaTeX (`elsarticle`
is preinstalled). Locally: `pdflatex main && bibtex main && pdflatex main && pdflatex main`.

## Regenerate the numbers and figures

```
cd server
.venv/bin/python -m ir.paper_evaluate --json ../paper/data/results.json
.venv/bin/python ../paper/data/make_kb_extra.py
cd ..
tools/dense_baseline/.venv/bin/python paper/figures/make_figures.py
```

The dense baseline (`tools/dense_baseline/run.py`) must have written
`server/ir/data/dense_rankings.json` first.

## Before submission

- Add the corresponding author's e-mail (`\ead{...}` in main.tex).
- Check the current ESWA Guide for Authors for length limits and required files
  (highlights are included in the manuscript; ESWA may also ask for them as a
  separate file).
- Keep the generative-AI declaration accurate.
