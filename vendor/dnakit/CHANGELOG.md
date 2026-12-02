# Changelog

## 1.0.0 — 2026-12-02

Split out of the Sequence Editor (`plasmid-editor/dnakit/`) into its own repository, so the
suite has one copy of this code instead of several. Unchanged apart from packaging: the
modules are byte-for-byte the editor's, and its 1,080 lines of dnakit tests came with them.

- `pip install "dnakit @ git+…@v1.0.0"`; `dnakit[primers]` adds primer3 for `primers` and
  `bisulfite`, so a tool that only reads files need not build a compiled extension.
- Ends the two hand-synchronised copies of `snapgene.py` (editor `dnakit/snapgene.py` and
  MoClo `app/services/snapgene.py`, identical by discipline alone).
