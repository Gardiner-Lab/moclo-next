"""
What this module reads from the other tools, never changing it.

    Plasmids    from the Sequence Editor's library: the plasmid a part came out
                of can be attached from there instead of uploading a file
                again. Read-only — the editor owns its own library.

Every other module in the suite has a file with this name and this job (see
lab-stocks/app/sources.py), so that what a tool reads from its neighbours is
written down in one place rather than discovered by grep.

What is deliberately NOT here: pushing a plasmid INTO the editor's library.
That is a write to another tool's database, which no module in this suite does
to another; it needs the editor to offer it, and until then a construct is
handed over as a GenBank download.
"""

import os
import sqlite3
from typing import List, Optional

from app import annotation, library


def _read(path: str, sql: str, args=()) -> List[sqlite3.Row]:
    if not path or not os.path.exists(path):
        return []
    try:
        conn = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return []


def editor_path() -> str:
    return os.environ.get('EDITOR_DATABASE_PATH', '/editor/plasmid_editor.db')


def _public_column(path: str) -> str:
    """The editor's "Public" flag, or none in an editor database from before it."""
    names = {r['name'] for r in _read(path, 'PRAGMA table_info(sequences)')}
    return 's.public' if 'public' in names else '0 AS public'


def editor_plasmids(viewer: 'library.Viewer', query: str = '', limit: int = 25) -> List[dict]:
    """Plasmids in the editor's library this person may open, best matches first."""
    path = editor_path()
    q = (query or '').strip()
    rows = _read(path,
                 f'SELECT s.id, s.name, length(s.sequence) AS length, s.circular, '
                 f'{_public_column(path)}, u.username AS owner FROM sequences s '
                 'LEFT JOIN users u ON u.id = s.owner_id '
                 "WHERE (? = '' OR s.name LIKE ?) ORDER BY "
                 'CASE WHEN s.name LIKE ? THEN 0 ELSE 1 END, s.updated_at DESC LIMIT 400',
                 (q, f'%{q}%', f'{q}%'))
    found = []
    for r in rows:
        if _may_open(viewer, r):
            found.append({'id': r['id'], 'name': r['name'], 'length': r['length'],
                          'circular': bool(r['circular']), 'owner': r['owner']})
        if len(found) >= limit:
            break
    return found


def editor_plasmid(viewer: 'library.Viewer', sequence_id: str) -> Optional[dict]:
    """
    One plasmid from the editor's library, in the shape plasmids.attach wants,
    or None when it is not there or not this person's to open.
    """
    path = editor_path()
    rows = _read(path, f'SELECT s.id, s.name, s.sequence, s.circular, s.features, '
                       f'{_public_column(path)}, u.username AS owner FROM sequences s '
                       'LEFT JOIN users u ON u.id = s.owner_id WHERE s.id = ?',
                 (sequence_id or '',))
    if not rows or not _may_open(viewer, rows[0]):
        return None
    row = rows[0]
    return {'name': row['name'], 'sequence': row['sequence'],
            'circular': bool(row['circular']), 'features': _features(row['features'])}


def _may_open(viewer: 'library.Viewer', row) -> bool:
    person = viewer.person
    if viewer.everything:
        return True
    if person is None:
        return False
    owner = row['owner'] if 'owner' in row.keys() else None
    public = row['public'] if 'public' in row.keys() else 0
    return bool(public) or person.oversees(owner) or person.shares_lab(owner)


def _features(stored) -> List[dict]:
    """
    The editor's annotation, as it stores it. Kept as given: what survives an
    assembly is annotation.py's decision, never this module's.
    """
    import json
    if not stored:
        return []
    try:
        found = json.loads(stored)
    except (ValueError, TypeError):
        return []
    if not isinstance(found, list):
        return []
    kept = []
    for feature in found:
        if not isinstance(feature, dict):
            continue
        start = feature.get('start', feature.get('from'))
        end = feature.get('end', feature.get('to'))
        if start is None or end is None:
            continue
        kept.append({'type': annotation.normalise_type(feature.get('type')),
                     'label': annotation.label_of(feature),
                     'start': int(start), 'end': int(end),
                     'strand': int(feature.get('strand') or 1)})
    return kept
