"""
Writing to the library.

Every write in this module comes through here, and every write is checked by
`grammar.problems()` first. That is the whole point of the file. The old tool
validated at upload time and trusted itself everywhere else, so the paths that
did not go through upload — assembly registering its product as a part, the
CRISPR designer writing its guide modules — wrote parts holding a whole plasmid
under the overhangs of the fragment it releases. Nothing noticed for months,
because nothing downstream reads a sequence: the chain walks the declared
overhangs.

So: one door, and the rules are at the door. A caller cannot add a record
without the check, because there is no other function that writes one.

`Refused` carries the reasons in the words a person needs, and the caller is
expected to show them rather than swallow them. A refusal is information — it
is the module saying what is wrong with the DNA, which is a thing a cloning
tool should be good at.
"""

import json
import uuid
from typing import Dict, List, Optional

from . import annotation, db, grammar


class Refused(Exception):
    """
    A write the rules do not allow. `reasons` is the list to show the person;
    `record` is what they tried to write, so a form can be filled back in
    rather than cleared.
    """

    def __init__(self, reasons: List[str], record: Optional[dict] = None):
        self.reasons = reasons
        self.record = record or {}
        super().__init__('; '.join(reasons))


def _id() -> str:
    return str(uuid.uuid4())


def _text(value) -> str:
    return (value or '').strip()


def _require(record: dict, fields) -> List[str]:
    """The fields every library record needs, named as the form names them."""
    missing = [name.replace('_', ' ') for name in fields if not _text(record.get(name))]
    return [f'{name.capitalize()} is needed' for name in missing]


# ---------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------

def add_part(record: dict, author: str, note: str = '') -> dict:
    """
    Add a part: the fragment its enzyme releases, overhangs included.

    The sequence is stored as given, not as the uploader's plasmid. Where a
    whole plasmid is what the person has, `plasmids.check_release()` takes the
    fragment out of it first and this sees only the fragment — which is why the
    check here can be absolute rather than advisory.
    """
    problems = _require(record, ('name', 'part_type', 'sequence',
                                 'overhang_5prime', 'overhang_3prime', 'lab_source'))
    if record.get('part_type') and record['part_type'] not in grammar.PART_TYPES:
        problems.append(f"{record['part_type']} is not a part type this module knows")
    problems += grammar.problems(record)
    if problems:
        raise Refused(problems, record)

    row = {
        'id': record.get('id') or _id(),
        'name': _text(record['name']),
        'part_type': record['part_type'],
        'level': grammar.level_of(record.get('part_type'), record.get('level')),
        'sequence': grammar.clean(record['sequence']),
        'overhang_5prime': grammar.clean(record['overhang_5prime']),
        'overhang_3prime': grammar.clean(record['overhang_3prime']),
        'lab_source': _text(record['lab_source']),
        'contributor': author,
        'source_plasmid': _text(record.get('source_plasmid')) or None,
        'features': json.dumps(annotation.tidy(record.get('features') or [],
                                               len(grammar.clean(record['sequence'])))),
        'description': _text(record.get('description')) or None,
    }
    with db.writable() as conn:
        conn.execute(
            'INSERT INTO parts (id, name, part_type, level, sequence, overhang_5prime, '
            'overhang_3prime, lab_source, contributor, source_plasmid, features, description) '
            'VALUES (:id, :name, :part_type, :level, :sequence, :overhang_5prime, '
            ':overhang_3prime, :lab_source, :contributor, :source_plasmid, :features, '
            ':description)', row)
        if note:
            _note(conn, 'part', row['id'], note, author)
    return row


def update_part(part_id: str, changes: dict, author: str, note: str = '') -> dict:
    """
    Change a part, re-checking the whole record rather than the changed fields.

    A rule can be broken by a change to a field it does not mention: editing
    only the overhangs leaves a sequence that no longer starts with them. So
    the stored row is read, the changes laid over it, and the result put
    through the same check `add_part` uses.
    """
    rows = db.query('SELECT * FROM parts WHERE id = ?', (part_id,), db.parts_live_in())
    if not rows:
        raise Refused([f'No part with id {part_id}'])
    merged = dict(rows[0])
    merged.update({k: v for k, v in changes.items() if k != 'id'})

    problems = grammar.problems(merged)
    if problems:
        raise Refused(problems, merged)

    sequence = grammar.clean(merged['sequence'])
    row = {
        'id': part_id,
        'name': _text(merged['name']),
        'part_type': merged['part_type'],
        'level': grammar.level_of(merged.get('part_type'), merged.get('level')),
        'sequence': sequence,
        'overhang_5prime': grammar.clean(merged['overhang_5prime']),
        'overhang_3prime': grammar.clean(merged['overhang_3prime']),
        'lab_source': _text(merged.get('lab_source')),
        'source_plasmid': _text(merged.get('source_plasmid')) or None,
        'features': json.dumps(annotation.tidy(_features(merged.get('features')), len(sequence))),
        'description': _text(merged.get('description')) or None,
    }
    with db.writable() as conn:
        conn.execute(
            'UPDATE parts SET name = :name, part_type = :part_type, level = :level, '
            'sequence = :sequence, overhang_5prime = :overhang_5prime, '
            'overhang_3prime = :overhang_3prime, lab_source = :lab_source, '
            'source_plasmid = :source_plasmid, features = :features, '
            'description = :description WHERE id = :id', row)
        _note(conn, 'part', part_id, note or 'Edited.', author)
    return row


def delete_part(part_id: str, author: str) -> dict:
    """
    Remove a part, refusing while something is built from it.

    A part is not a standalone record once it is in an assembly: the assembly
    names it as what it is made of, and deleting it turns that into a dangling
    id. The old tool deleted it and left the cassette pointing at nothing.
    """
    used_by = [r['name'] for r in db.query('SELECT name, made_of FROM assemblies')
               if part_id in _ids(r['made_of'])]
    if used_by:
        raise Refused([f'{len(used_by)} assembly/assemblies are built from this part: '
                       + ', '.join(sorted(used_by)[:5])
                       + ('…' if len(used_by) > 5 else '')
                       + '. Delete those first, or keep the part.'])
    with db.writable() as conn:
        conn.execute('DELETE FROM parts WHERE id = ?', (part_id,))
        conn.execute('DELETE FROM record_notes WHERE kind = ? AND record_id = ?',
                     ('part', part_id))
    return {'deleted': part_id, 'by': author}


# ---------------------------------------------------------------------------
# Backbones
# ---------------------------------------------------------------------------

def add_backbone(record: dict, author: str, note: str = '') -> dict:
    """
    Add an acceptor.

    A backbone is the whole circular plasmid, so it is NOT checked for holding
    its overhangs — it holds its recognition sites, which is exactly what makes
    it an acceptor. What is checked is that it has a slot at all: a pair of
    inward-facing sites that release something. Without one it cannot receive
    an insert, whatever it is called.
    """
    problems = _require(record, ('name', 'sequence', 'lab_source'))
    sequence = grammar.clean(record.get('sequence'))
    if sequence and not grammar.is_dna(sequence):
        problems.append('The sequence has letters that are not DNA')
    level = grammar.acceptor_level(sequence) if sequence else None
    if sequence and level is None:
        problems.append(
            'No pair of Type IIS sites facing each other, so nothing would be cut out and '
            'an insert has nowhere to go. An acceptor carries two inward-facing sites of '
            'one enzyme.')
    if problems:
        raise Refused(problems, record)

    # The scars the backbone keeps, which the insert must present. Read from
    # the sequence by grammar.slot(), never typed in — and NOT from
    # released_fragment(), which answers the mirror-image question and hands
    # back the two ends the wrong way round for an acceptor.
    found = grammar.slot(sequence)
    row = {
        'id': record.get('id') or _id(),
        'name': _text(record['name']),
        'sequence': sequence,
        'overhang_5prime': found['overhang_5prime'] if found else None,
        'overhang_3prime': found['overhang_3prime'] if found else None,
        'lab_source': _text(record['lab_source']),
        'contributor': author,
        'features': json.dumps(annotation.tidy(record.get('features') or [], len(sequence))),
        'description': _text(record.get('description')) or None,
    }
    with db.writable() as conn:
        conn.execute(
            'INSERT INTO backbones (id, name, sequence, overhang_5prime, overhang_3prime, '
            'lab_source, contributor, features, description) VALUES (:id, :name, :sequence, '
            ':overhang_5prime, :overhang_3prime, :lab_source, :contributor, :features, '
            ':description)', row)
        if note:
            _note(conn, 'backbone', row['id'], note, author)
    row['accepts_level'] = level
    return row


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

def _note(conn, kind: str, record_id: str, note: str, author: str) -> None:
    conn.execute('INSERT INTO record_notes (kind, record_id, note, author) '
                 'VALUES (?, ?, ?, ?)', (kind, record_id, note, author))


def notes(kind: str, record_id: str) -> List[dict]:
    """What has been done to this record, newest first."""
    return [dict(r) for r in db.query(
        'SELECT note, author, created_at FROM record_notes WHERE kind = ? AND record_id = ? '
        'ORDER BY id DESC', (kind, record_id))]


def _features(stored) -> List[dict]:
    if isinstance(stored, list):
        return stored
    try:
        found = json.loads(stored or '[]')
        return found if isinstance(found, list) else []
    except (TypeError, ValueError):
        return []


def _ids(stored) -> List[str]:
    try:
        found = json.loads(stored or '[]')
        return [str(i) for i in found] if isinstance(found, list) else []
    except (TypeError, ValueError):
        return []
