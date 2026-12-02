# Changelog

## 0.1.0 — 2026-12-02

The first running sketch of the rebuilt module: the MoClo Library in the shape the rest of
Trellis Tools uses, beside the tool it would replace, reading the live library read-only.

- The library as one list — parts, backbones, transcription units and constructs — with type
  filters, "only mine", "only my lab", and search by name, person, lab or overhang.
- Each record's page: linear diagram, Type IIS sites, what it is made of, what it joins to,
  which backbones take it, and what was built from it.
- Why each record is visible, stated on every row: the chair-group rule made visible.
- "Check a part": the write-time rules asked without writing; what each enzyme releases.
- `/api/records`, `/api/records/<kind>/<id>`, `/api/visible`, `/api/grammar`, `/api/check`.
  `/api/visible` exists so the Sequence Editor need not carry a second copy of the rule.
- `people.py` is the suite's shared identity file, and display names are used everywhere.
- 31 tests, the grammar's and the visibility rule's.

Not here on purpose: writing of any kind, circular maps and SnapGene export (the editor's),
the CRISPR Guide Designer (the genome browser's queue), the protocol document (the notebook's).
