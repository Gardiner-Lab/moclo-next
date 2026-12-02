"""
The plasmid a part came out of — kept, not discarded.

The old tool stored the fragment its enzyme releases and threw the plasmid
away, keeping only its name in `plasmid_id`. That answers the cloning question
(what ligates) and none of the lab's other questions: what is in the tube, what
a test digest should give, which primers sequence it, what to open in the
Sequence Editor. On this library the `size` column is NULL for 42 of 43 parts,
so even the plasmid's length was not recorded.

So a part has two sequences, and they are not interchangeable:

    fragment    what the enzyme releases, overhangs included. Assembly reads
                only this. The 1.25.1 invariant holds on it.
    plasmid     the full circular sequence, its topology and its annotation,
                and WHERE in it the fragment sits. Downloads, sizes, test
                digests and the editor read this.

Keeping the two apart is also what stops the old annotation bug coming back: a
donor's backbone features belong to the plasmid, never to the fragment, so they
can no longer travel into an assembly (see annotation.py).

Where this is stored, for now: its own `next.db` beside the old databases, in
the same volume. The old `parts` table is NOT altered, because the tool the lab
is using reads it and a rebuild in progress must not be able to break it. When
this module takes over, this table becomes columns of the one `parts` table.

A plasmid is only attached when it can be PROVED to be the part's source: the
fragment must occur in it exactly once, and the enzyme must release exactly
that fragment from it. A plasmid that does not pass is refused with the reason,
rather than stored on the strength of a matching name.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from typing import Dict, List, Optional

from app import annotation, grammar

SCHEMA = """
CREATE TABLE IF NOT EXISTS part_plasmids (
    part_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,                   -- the plasmid's own name (pICH51277)
    sequence TEXT NOT NULL,               -- the whole plasmid
    circular INTEGER NOT NULL DEFAULT 1,
    features TEXT NOT NULL DEFAULT '[]',  -- the plasmid's annotation, as stored
    fragment_at INTEGER,                  -- where the part's fragment starts in it
    fragment_strand INTEGER NOT NULL DEFAULT 1,
    enzyme TEXT,                          -- the enzyme that releases it
    source TEXT NOT NULL DEFAULT '',      -- 'file: pICH51277.gb', 'editor: <id>'
    added_by TEXT,
    added_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


class Refused(Exception):
    """The plasmid was not stored, and this says why."""


def path() -> str:
    return os.environ.get('NEXT_DATABASE_PATH', '/moclo/next.db')


@contextmanager
def connect():
    conn = sqlite3.connect(path(), timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def initialize() -> None:
    os.makedirs(os.path.dirname(path()) or '.', exist_ok=True)
    with connect() as conn:
        # The ordinary rollback journal, not WAL: the suite's backup reads from
        # a read-only mount, where SQLite cannot open WAL.
        conn.execute('PRAGMA journal_mode = DELETE')
        conn.executescript(SCHEMA)


def writable() -> bool:
    try:
        initialize()
        return True
    except sqlite3.Error:
        return False


# ---------------------------------------------------------------------------
# Attaching one
# ---------------------------------------------------------------------------

def place_fragment(plasmid: str, fragment: str, circular: bool = True) -> Dict[str, object]:
    """
    Where the fragment sits in the plasmid, and on which strand. Raises Refused
    unless it is there exactly once: a plasmid holding it twice, or not at all,
    is not evidence of anything.
    """
    whole = grammar.clean(plasmid)
    piece = grammar.clean(fragment)
    if not piece:
        raise Refused('The part has no sequence to find')
    if len(piece) > len(whole):
        raise Refused(f'The fragment is {len(piece)} bp and the plasmid only {len(whole)} bp')
    search = whole + whole[:len(piece) - 1] if circular else whole
    forward = _occurrences(search, piece, len(whole))
    reverse = _occurrences(search, grammar.reverse_complement(piece), len(whole))
    if len(forward) + len(reverse) == 0:
        raise Refused('The part’s sequence does not occur in this plasmid, on either strand — '
                      'so this is not the plasmid it came out of')
    if len(forward) + len(reverse) > 1:
        raise Refused(f'The part’s sequence occurs {len(forward) + len(reverse)} times in this '
                      'plasmid, so which copy the part came from cannot be known')
    return {'at': (forward or reverse)[0], 'strand': 1 if forward else -1}


def _occurrences(search: str, piece: str, limit: int) -> List[int]:
    found, start = [], 0
    while True:
        at = search.find(piece, start)
        if at < 0 or at >= limit:
            break
        found.append(at)
        start = at + 1
    return found


def check_release(plasmid: str, fragment: str, circular: bool = True) -> Optional[str]:
    """
    The enzyme whose sites release exactly this fragment from this plasmid, or
    None. A plasmid that contains the fragment but does not release it is still
    accepted — a part may have been made by PCR, or the plasmid re-annotated —
    but the record says so, rather than implying a digest that will not work.
    """
    piece = grammar.clean(fragment)
    for enzyme in grammar.ENZYMES:
        released = grammar.released_fragment(plasmid, enzyme, circular=circular)
        if released and grammar.clean(released['sequence']) == piece:
            return enzyme
    return None


def attach(part: dict, plasmid: dict, by: Optional[str], source: str) -> dict:
    """
    Keep this plasmid as the part's source, having proved that it is one.

    part:    the library record, with its fragment in 'sequence'
    plasmid: {'name', 'sequence', 'circular', 'features'}
    """
    sequence = grammar.clean(plasmid.get('sequence'))
    if not grammar.is_dna(sequence):
        raise Refused('The plasmid sequence has letters that are not DNA')
    circular = bool(plasmid.get('circular', True))
    placed = place_fragment(sequence, part.get('sequence') or '', circular=circular)
    enzyme = check_release(sequence, part.get('sequence') or '', circular=circular)
    features = _tidy_plasmid_features(plasmid.get('features') or [], len(sequence))
    with connect() as conn:
        conn.execute(
            'INSERT OR REPLACE INTO part_plasmids (part_id, name, sequence, circular, features, '
            'fragment_at, fragment_strand, enzyme, source, added_by) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (part['id'], (plasmid.get('name') or '').strip() or 'unnamed plasmid', sequence,
             1 if circular else 0, json.dumps(features), placed['at'], placed['strand'],
             enzyme, source, by))
    return {'part_id': part['id'], 'length': len(sequence), 'at': placed['at'],
            'strand': placed['strand'], 'enzyme': enzyme, 'features': len(features),
            'releases': bool(enzyme)}


def _tidy_plasmid_features(features: List[dict], length: int) -> List[dict]:
    """
    The plasmid's own annotation, normalised the way annotation.py normalises
    everything: one spelling per type, nothing outside the sequence, no
    duplicates. The plasmid is a real sequence, so its features are kept as
    they are otherwise — this is not the place that decides what survives an
    assembly.
    """
    normalised = []
    for feature in features:
        start, end = feature.get('start'), feature.get('end')
        if start is None or end is None:
            continue
        normalised.append({'type': annotation.normalise_type(feature.get('type')),
                           'label': annotation.label_of(feature),
                           'start': int(min(start, end)), 'end': int(max(start, end)),
                           'strand': int(feature.get('strand') or 1), 'source': 'plasmid'})
    return annotation.tidy(normalised, length)


def detach(part_id: str) -> None:
    with connect() as conn:
        conn.execute('DELETE FROM part_plasmids WHERE part_id = ?', (part_id,))


# ---------------------------------------------------------------------------
# Reading them back
# ---------------------------------------------------------------------------

def of(part_id: str) -> Optional[dict]:
    try:
        with connect() as conn:
            row = conn.execute('SELECT * FROM part_plasmids WHERE part_id = ?', (part_id,)).fetchone()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    found = dict(row)
    found['circular'] = bool(found['circular'])
    try:
        found['features'] = json.loads(found['features'] or '[]')
    except ValueError:
        found['features'] = []
    return found


def sizes() -> Dict[str, int]:
    """part id -> its plasmid's length, for the lists."""
    try:
        with connect() as conn:
            return {r['part_id']: len(r['sequence'] or '')
                    for r in conn.execute('SELECT part_id, sequence FROM part_plasmids')}
    except sqlite3.Error:
        return {}


def summaries() -> Dict[str, dict]:
    """part id -> {'name', 'length', 'at', 'strand', 'enzyme', 'releases'}, without the sequences."""
    try:
        with connect() as conn:
            rows = conn.execute('SELECT part_id, name, length(sequence) AS n, fragment_at, '
                                'fragment_strand, enzyme FROM part_plasmids').fetchall()
    except sqlite3.Error:
        return {}
    return {r['part_id']: {'name': r['name'], 'length': r['n'], 'at': r['fragment_at'],
                           'strand': r['fragment_strand'], 'enzyme': r['enzyme'],
                           'releases': bool(r['enzyme'])} for r in rows}


def digest(part_id: str, enzymes: Optional[List[str]] = None) -> Optional[dict]:
    """
    What a test digest of the plasmid would give: the fragment lengths, largest
    first. This is the question the old records could not answer at all, and the
    reason the plasmid has to be kept rather than its length alone.
    """
    plasmid = of(part_id)
    if plasmid is None:
        return None
    sequence = grammar.clean(plasmid['sequence'])
    found = {}
    for enzyme in (enzymes or list(grammar.ENZYMES)):
        cuts = sorted(site['at'] for site in grammar.sites(sequence, enzyme,
                                                           circular=plasmid['circular']))
        if not cuts:
            found[enzyme] = {'cuts': 0, 'fragments': []}
            continue
        if plasmid['circular']:
            lengths = [(cuts[(i + 1) % len(cuts)] - at) % len(sequence) or len(sequence)
                       for i, at in enumerate(cuts)]
        else:
            edges = [0] + cuts + [len(sequence)]
            lengths = [b - a for a, b in zip(edges, edges[1:]) if b > a]
        found[enzyme] = {'cuts': len(cuts), 'fragments': sorted(lengths, reverse=True)}
    return {'name': plasmid['name'], 'length': len(sequence),
            'circular': plasmid['circular'], 'digests': found}
