"""
The library's records: parts, backbones, transcription units and constructs.

They are one list with filters, not four pages — the Sequence Editor learned
that in 0.28.7 ("My sequences" as one list with type filters and "Only my lab")
and it is the right shape here too: people look for a thing by name far more
often than they browse a category.

Every record comes back in the same shape, whatever table it came from:

    id, kind, name, level, type, length, overhang_5prime, overhang_3prime,
    owner, shown_owner, lab, created_at, visible_because

`kind` is 'part', 'backbone', 'unit' or 'construct'. A unit is a Level 1
transcription unit (the old tool's `cassettes`), a construct a Level 2
assembly (`final_plasmids`); they are read here as the records they are rather
than as the tables they happen to live in.
"""

from typing import Dict, List, Optional

from app import annotation, db, grammar, library, people, plasmids

KINDS = ('part', 'backbone', 'unit', 'construct')


# How a record's visibility is said in a sentence. The reason is shown on every record
# because the chair-group rule is otherwise invisible, and a rule nobody can see is a rule
# nobody can check.
WHY_PHRASE = {
    'yours': 'it is yours',
    'your chair group': 'it belongs to your chair group',
    'reference kit': 'it is a reference kit everyone can see',
    'administrator': 'you are an administrator',
    'no labs set up': 'this suite has no labs set up yet',
    'not yours': 'it belongs to a lab outside your chair group',
}

# What to call a list of records, so the count says what is actually in it.
KIND_PLURAL = {'part': 'parts', 'backbone': 'backbones', 'unit': 'transcription units',
               'construct': 'constructs'}


def listed_as(kinds) -> str:
    named = [KIND_PLURAL[k] for k in KIND_PLURAL if k in kinds]
    if len(named) == len(KIND_PLURAL):
        return 'parts, backbones, transcription units and constructs in one list'
    if len(named) == 1:
        return named[0]
    return ', '.join(named[:-1]) + ' and ' + named[-1]


def _row(kind: str, row, names: Dict[str, str], viewer: library.Viewer,
         known: Optional[Dict[str, dict]] = None) -> dict:
    owner = viewer.owner_username(row['owner'] if 'owner' in row.keys() else None)
    sequence = row['sequence'] if 'sequence' in row.keys() else ''
    part_type = row['part_type'] if 'part_type' in row.keys() else None
    # The plasmid is the number people need: a test digest, a sequencing primer and a
    # gel are all about the plasmid, not the fragment. The fragment's length stays
    # beside it, because that is what assembly is about.
    plasmid = (known or {}).get(row['id'])
    fragment_length = len(grammar.clean(sequence))
    why = viewer.why(_as_kind(kind), row['id'], row['owner'] if 'owner' in row.keys() else None)
    return {
        'id': row['id'],
        'kind': kind,
        'plasmid': plasmid,
        'plasmid_name': (plasmid or {}).get('name'),
        'plasmid_length': (plasmid or {}).get('length'),
        'fragment_length': fragment_length,
        'size': (plasmid or {}).get('length') or fragment_length,
        'size_is_plasmid': bool(plasmid),
        'name': row['name'],
        'type': part_type,
        'type_label': grammar.label(part_type) if kind == 'part' else _kind_label(kind),
        'colour': grammar.colour(part_type) if kind == 'part' else _kind_colour(kind),
        'level': _level(kind, part_type, row, sequence),
        'length': fragment_length,
        'overhang_5prime': (row['overhang_5prime'] if 'overhang_5prime' in row.keys() else '') or '',
        'overhang_3prime': (row['overhang_3prime'] if 'overhang_3prime' in row.keys() else '') or '',
        'owner': owner,
        'shown_owner': people.shown(owner, names),
        'lab': (row['lab_source'] if 'lab_source' in row.keys() else None) or '',
        'created_at': (row['created_at'] if 'created_at' in row.keys() else None) or '',
        'visible_because': why,
        'why_phrase': WHY_PHRASE.get(why, why),
    }


def _level(kind: str, part_type, row, sequence: str) -> str:
    """
    A record's level. A backbone's is what it ACCEPTS, read from its own sites: the
    `level` column is NULL for every backbone in this library, so trusting it labelled
    the Level 2 acceptors "Level 0".
    """
    stored = row['level'] if 'level' in row.keys() else None
    if kind == 'backbone' and not (stored or '').strip():
        return grammar.acceptor_level(sequence) or '?'
    return grammar.level_of(part_type, stored)


def _as_kind(kind: str) -> str:
    """The visibility rule's name for this kind of record (its marks predate units)."""
    return {'part': 'part', 'backbone': 'backbone', 'construct': 'plasmid', 'unit': 'plasmid'}[kind]


def _kind_label(kind: str) -> str:
    return {'backbone': 'Backbone', 'unit': 'Transcription unit', 'construct': 'Construct'}[kind]


def _kind_colour(kind: str) -> str:
    return {'backbone': '#8b5a2b', 'unit': '#7a4a8f', 'construct': '#2b8040'}[kind]


def all_records(viewer: library.Viewer, kinds=KINDS, query: str = '',
                mine_only: bool = False, lab_only: bool = False) -> List[dict]:
    """Every record this person may see, newest first, filtered as asked."""
    names = people.display_names()
    known = plasmids.summaries()
    found: List[dict] = []
    if 'part' in kinds:
        where = db.parts_live_in()
        rows = db.query('SELECT id, name, part_type, level, sequence, overhang_5prime, overhang_3prime, '
                        'lab_source, contributor AS owner, upload_date AS created_at '
                        'FROM parts ORDER BY upload_date DESC', (), where)
        found += [_row('part', r, names, viewer, known) for r in rows]
    if 'backbone' in kinds:
        rows = db.query('SELECT id, name, level, sequence, overhang_5prime, overhang_3prime, lab_source, '
                        'owner_id AS owner, created_at FROM backbones ORDER BY created_at DESC')
        found += [_row('backbone', r, names, viewer, known) for r in rows]
    if 'unit' in kinds:
        rows = db.query("SELECT id, name, level, assembled_sequence AS sequence, '' AS overhang_5prime, "
                        "'' AS overhang_3prime, owner_id AS owner, created_at FROM cassettes "
                        'ORDER BY created_at DESC')
        found += [_row('unit', r, names, viewer, known) for r in rows]
    if 'construct' in kinds:
        rows = db.query("SELECT id, name, '2' AS level, assembled_sequence AS sequence, "
                        "'' AS overhang_5prime, '' AS overhang_3prime, owner_id AS owner, created_at "
                        'FROM final_plasmids ORDER BY created_at DESC')
        found += [_row('construct', r, names, viewer, known) for r in rows]

    found = [r for r in found if r['visible_because'] != 'not yours']
    if query:
        q = query.casefold()
        found = [r for r in found if q in (r['name'] or '').casefold()
                 or q in (r['owner'] or '').casefold() or q in (r['lab'] or '').casefold()
                 or q == (r['overhang_5prime'] or '').casefold() or q == (r['overhang_3prime'] or '').casefold()]
    if mine_only:
        found = [r for r in found if r['visible_because'] == 'yours']
    if lab_only:
        mine = {(lab or '').casefold() for lab in _own_labs(viewer)}
        found = [r for r in found if (r['lab'] or '').casefold() in mine]
    found.sort(key=lambda r: r['created_at'] or '', reverse=True)
    return found


def _own_labs(viewer: library.Viewer) -> List[str]:
    person = viewer.person
    return [m['lab'] for m in (person.labs if person else []) if m.get('lab')]


def one(viewer: library.Viewer, kind: str, record_id: str) -> Optional[dict]:
    """One record in full: its row, its sequence, and what it is made of."""
    records = [r for r in all_records(viewer, kinds=(kind,)) if r['id'] == record_id]
    if not records:
        return None
    record = records[0]
    record['sequence'] = _sequence(kind, record_id)
    record['sites'] = grammar.site_counts(record['sequence'], circular=kind in ('backbone', 'construct'))
    if kind == 'part':
        record['problems'] = grammar.problems({
            'sequence': record['sequence'], 'overhang_5prime': record['overhang_5prime'],
            'overhang_3prime': record['overhang_3prime'], 'part_type': record['type'],
            'level': record['level']})
    record['made_of'] = made_of(viewer, kind, record_id)
    return record


def _sequence(kind: str, record_id: str) -> str:
    table, column, where = {
        'part': ('parts', 'sequence', db.parts_live_in()),
        'backbone': ('backbones', 'sequence', db.MAIN),
        'unit': ('cassettes', 'assembled_sequence', db.MAIN),
        'construct': ('final_plasmids', 'assembled_sequence', db.MAIN),
    }[kind]
    rows = db.query(f'SELECT {column} AS sequence FROM {table} WHERE id = ?', (record_id,), where)
    return grammar.clean(rows[0]['sequence']) if rows else ''


def made_of(viewer: library.Viewer, kind: str, record_id: str) -> List[dict]:
    """
    What a unit or construct was built from, in assembly order: the records
    themselves where this person may see them, their names where not.
    """
    if kind == 'unit':
        rows = db.query('SELECT part_ids FROM cassettes WHERE id = ?', (record_id,))
        ids = _ids(rows[0]['part_ids']) if rows else []
        return _resolve(viewer, 'part', ids)
    if kind == 'construct':
        rows = db.query('SELECT backbone_id, cassette_ids FROM final_plasmids WHERE id = ?', (record_id,))
        if not rows:
            return []
        parts = _resolve(viewer, 'backbone', [rows[0]['backbone_id']])
        return parts + _resolve(viewer, 'unit', _ids(rows[0]['cassette_ids']))
    return []


def built_from(viewer: library.Viewer, part_id: str) -> List[dict]:
    """
    The units and constructs built from this part — the read-only list suite
    2.74.x added so a lab could see what a wrongly stored part had gone into.
    Here it is a property of every record, not a repair script.
    """
    found = []
    for row in db.query('SELECT id, name, part_ids, owner_id AS owner FROM cassettes'):
        if part_id in _ids(row['part_ids']) and viewer.sees('plasmid', row['id'], row['owner']):
            found.append({'kind': 'unit', 'id': row['id'], 'name': row['name']})
    units = {f['id'] for f in found}
    for row in db.query('SELECT id, name, cassette_ids, owner_id AS owner FROM final_plasmids'):
        if (units & set(_ids(row['cassette_ids']))) and viewer.sees('plasmid', row['id'], row['owner']):
            found.append({'kind': 'construct', 'id': row['id'], 'name': row['name']})
    return found


def _ids(stored) -> List[str]:
    """A stored list of ids: JSON in newer rows, comma-separated in older ones."""
    import json
    if not stored:
        return []
    if isinstance(stored, (list, tuple)):
        return [str(i) for i in stored]
    text = str(stored).strip()
    if text.startswith('['):
        try:
            return [str(i) for i in json.loads(text)]
        except ValueError:
            return []
    return [piece.strip() for piece in text.split(',') if piece.strip()]


def _resolve(viewer: library.Viewer, kind: str, ids: List[str]) -> List[dict]:
    known = {r['id']: r for r in all_records(viewer, kinds=(kind,))}
    found = []
    for record_id in ids:
        record = known.get(record_id)
        found.append(record if record else
                     {'id': record_id, 'kind': kind, 'name': '(not in your library)', 'type_label': '',
                      'colour': '#b9b2a6', 'overhang_5prime': '', 'overhang_3prime': '', 'length': 0,
                      'visible_because': 'not yours'})
    return found


def compatible(viewer: library.Viewer, record: dict) -> Dict[str, List[dict]]:
    """
    What this record joins to, by the grammar: records whose 5' overhang is its
    3', and the other way round. One query of the library, not three services
    disagreeing about which overhangs count.
    """
    same_level = [r for r in all_records(viewer, kinds=('part',)) if r['id'] != record['id']]
    before = [r for r in same_level if grammar.joins(r, record)]
    after = [r for r in same_level if grammar.joins(record, r)]
    backbones = [b for b in all_records(viewer, kinds=('backbone',)) if grammar.accepts(b, record)]
    return {'before': before, 'after': after, 'backbones': backbones}


def stored_features(kind: str, record_id: str) -> List[dict]:
    """The annotation a record carries as the old tool wrote it."""
    import json
    table, column, where = {
        'part': ('parts', 'features', db.parts_live_in()),
        'backbone': ('backbones', 'genbank_data', db.MAIN),
        'unit': ('cassettes', 'parts_metadata', db.MAIN),
        'construct': ('final_plasmids', 'features', db.MAIN),
    }[kind]
    if column not in db.columns(table, where):
        return []
    rows = db.query(f'SELECT {column} AS stored FROM {table} WHERE id = ?', (record_id,), where)
    if not rows or not rows[0]['stored']:
        return []
    try:
        found = json.loads(rows[0]['stored'])
    except (ValueError, TypeError):
        return []
    return found if isinstance(found, list) else []


def annotation_audit(viewer: library.Viewer) -> List[dict]:
    """
    Every assembled record this person can see, with what is wrong with its
    annotation as stored. Read-only: it reports, it does not repair.
    """
    found = []
    for kind in ('construct', 'unit'):
        for record in all_records(viewer, kinds=(kind,)):
            stored = stored_features(kind, record['id'])
            if not stored:
                continue
            report = annotation.audit(stored, record['length'])
            report.update({'id': record['id'], 'kind': kind, 'name': record['name'],
                           'type_label': record['type_label']})
            found.append(report)
    found.sort(key=lambda r: (-(r['past_end'] + r['repeated']), r['name']))
    return found
