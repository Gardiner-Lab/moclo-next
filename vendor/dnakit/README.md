# dnakit

DNA sequence editing and cloning for the Gardiner Lab tools — the one copy.

Pure Python on Biopython, with no web framework in it, so every tool in
[Trellis Tools](https://github.com/Gardiner-Lab/Trellis-Tools) can share it instead of
carrying its own. Modelled on ApE, A Plasmid Editor, by M. Wayne Davis
(Davis & Jorgensen 2022, *Front. Bioinform.* 2:818619); an independent
re-implementation, not ApE code.

```bash
pip install "dnakit @ git+https://github.com/Gardiner-Lab/dnakit@v1.0.0"
# with primer design (needs a compiler for primer3):
pip install "dnakit[primers] @ git+https://github.com/Gardiner-Lab/dnakit@v1.0.0"
```

## What is in it

| module | what it does |
|---|---|
| `model` | the sequence document, features, reverse complement, IUPAC |
| `seqio` | GenBank and FASTA in and out |
| `snapgene` | SnapGene `.dna` read **and write** — Biopython reads but cannot write, and drops feature colours |
| `restriction` | REBASE enzymes, site finding, digests, Type IIS |
| `goldengate` | Golden Gate / MoClo assembly from released fragments |
| `assembly` | Gibson, ligation, Gateway |
| `features` | annotating a sequence from a feature library |
| `translate` | reading frames, ORFs, the genetic codes |
| `align` | pairwise alignment, for Sanger reads |
| `clones` | comparing a read against the expected clone |
| `primers` | primer design and Tm *(needs the `primers` extra)* |
| `bisulfite` | bisulfite primer design *(needs the `primers` extra)* |

## Why it is its own repository

It was two copies. `snapgene.py` lived in both the Sequence Editor
(`dnakit/snapgene.py`) and the MoClo Library Tool (`app/services/snapgene.py`), held
identical by hand, under a comment asking whoever read it to keep them that way — and
MoClo separately re-implemented restriction sites and translation. One repository, one
version, pinned by each tool, is the answer the suite already used when the Genome
Browser was split out of it.

Each tool pins a tag. **Tag and publish dnakit before the tools that pin it**, as the
suite's tool images are published before the suite tag that pins them. dnakit never
depends on the suite or on any tool, so the ordering stays one-way.

## Tests

```bash
pip install -e ".[primers,dev]" && pytest
```
