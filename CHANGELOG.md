# Changelog

## 0.2.0 — the plasmid, the annotation rule, and the shared packages

Added after the first sketch, in response to the lab's reading of it.

- **The plasmid a part came out of is kept** (`plasmids.py`), on evidence: the fragment
  must occur in it exactly once. Sizes in the library are the plasmid's with the fragment
  beside them, a download is the plasmid with the part marked inside it (GenBank or
  SnapGene), and `/api/parts/<id>/digest` answers what a test digest would give.
- **An assembled plasmid's annotation is the inserts plus the backbone minus what was
  removed** (`annotation.py`). The old assembly kept an acceptor's lacZ through its own
  excision and dragged each part's source-plasmid backbone along with it; `/annotation`
  reports the damage on records already written (661 features across 26 records here, 153
  past the end of their own sequence).
- **Depends on `dnakit` and `trellis-common`** instead of carrying their code. The sixth
  copy of `people.py` is gone and so is this module's file-format code; `.dna` files are
  read and written as a result.
- A UX pass and a bug pass over the running module: see below.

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
