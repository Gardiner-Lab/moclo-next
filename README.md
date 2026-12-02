# MoClo Library — rebuilt

The MoClo Library Tool in the shape the rest of Trellis Tools settled on, running
beside the tool it would replace and reading the live library **read-only** so it can
be tested against real data without being able to damage any.

```bash
docker compose -f dev/compose.dev.yml up -d --build
```

Then add `dev/nginx-location.conf` to the suite's `nginx/default.conf` — **above** the
catch-all `location /`, which is the old MoClo tool — and reload the proxy:

```bash
docker exec lab-proxy nginx -s reload
```

It is then at `/moclo2/` on the suite's port, signed in by the suite like every other
module. `/moclo2/about` says what it can see and what is deliberately missing.

## Why

MoClo is the oldest tool in the suite and the only one still built the way it was at the
start: `app/api/`, `app/models/` and `app/services/` layered over two SQLite files, its own
sign-in beside the suite's, 37,400 lines in all. Every module written since — the notebook,
stocks, the map, booking — settled on something flatter. This is MoClo in that shape.

| | MoClo 1.25.1 | this |
|---|---|---|
| layout | `app/{api,models,services}` | flat `app/*.py`, one module per thing |
| identity | own `auth.py` + `user.py` + `api/auth.py`, ~975 lines | `people.py`, the suite's shared file |
| databases | two, each with a `parts` table | one |
| MoClo rules | `validation.py` + `compatibility.py` + `backbone_compatibility.py`, 1,278 lines | `grammar.py`, as data |
| visibility rule | `library_access.py`, plus a second copy in the editor | `library.py`, offered at `/api/visible` |
| drawing | `visualization.py` + `circular_map.py` + `plasmid_map.py`, 1,780 lines | `diagram.py` — the linear one only; maps are the editor's |
| dead code | `part_genbank_parser.py`, 528 unused lines | — |

## What is here

* The library as **one list** — parts, backbones, transcription units and constructs —
  with type filters, "only mine", "only my lab", and search by name, person, lab **or
  overhang**. (The editor learned this in 0.28.7.)
* Every record's page: its linear diagram, its Type IIS sites, what it is made of, what it
  joins to before and after, which backbones take it, and **what was built from it** —
  a property of every part rather than the repair script suite 2.74.x needed.
* **Why** you can see each record, stated on every row: yours, your chair group, or a
  reference kit. The rule applied visibly instead of invisibly.
* "Check a part": the write-time rules asked without writing. Paste a plasmid and see what
  each enzyme would release — the part is that fragment, not the plasmid.
* `/api/records`, `/api/records/<kind>/<id>`, `/api/visible`, `/api/grammar`, `/api/check`.

## What is deliberately not here

* **Writing anything.** This reads a real library; read-only is the point of the preview.
* **Circular maps and SnapGene export** — the [Sequence Editor](https://github.com/Gardiner-Lab/plasmid-editor)
  already draws maps, reads features and writes `.dna`. A finished construct should be handed
  to it, not drawn twice.
* **The CRISPR Guide Designer** (3,180 lines) — genome work in a cloning tool. Off-target
  search wants indexed genomes and a costed job queue, which the Genome Browser built for
  motif search. MoClo keeps the cloning half: turning chosen guides into L0 modules.
* **The protocol page** (2,205 lines of document) — the notebook has a protocol library and
  a MoClo SOP.

## The one thing that must happen first

`moclo.db`'s `users` table **is** the suite's account directory: the notebook, stocks, the
map, booking, the genome browser and the editor all read it through `MOCLO_DATABASE_PATH`.
MoClo cannot be rebuilt freely while it is also the suite's plumbing.

Step one is therefore a suite release, not a MoClo one: move `users` into `suite.db`, where
labs, chair groups, display names and who has left already live. Every module's `people.py`
already falls back through two or three table shapes, so the same compatibility trick applies
— read `suite.db`, fall back to `moclo.db`. Display names then work everywhere; today only
the notebook shows them.

After that, in order: one database; strip the dead parser, the own auth and the overlapping
compatibility layers with the tests pinned first; move the guide designer out; hand maps and
sequence export to the editor; flatten the rest module by module with **URLs and part ids
unchanged**, because the notebook, the editor's cards, the walkthrough guide pages and the
demo all reference them.

## What is kept exactly as it is

The correctness, all of it hard-won and recent: a part is the fragment its enzyme releases;
that invariant checked on **every** write, not only at upload; a Level 1 unit checked for BpiI
only; the multi-pair Type IIS explanation that refuses to guess which fragment is the part;
source-plasmid features carried over; the chair-group and reference-kit rule; the demo
library kept to itself.

## Tests

```bash
docker run --rm moclo-next:local python -m pytest tests -q
```

31 tests: the grammar's rules (including the guide-module and whole-plasmid bugs, kept as
tests so a rebuild cannot lose them) and the visibility rule over a small two-chair-group
library.
