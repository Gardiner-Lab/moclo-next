"""
The library's database.

The rebuilt module has ONE database, moclo.db. The old tool kept two files —
moclo.db (accounts, cassettes, backbones, assembled constructs, saved items)
and parts.db (the parts themselves) — each with its own `parts` table, only one
of which was ever live. Nothing was gained by the split and a good deal was
lost: two connection managers, two schema initialisers, and a `models/migrate_*.py`
per column added. Here there is one `connect()` and one SCHEMA, brought up to
date in place, the way every other module in the suite does it.

While this runs beside the old tool on a test suite, both live files are opened
READ-ONLY and read as if they were one: a rebuild in progress cannot damage a
real library. `one_database()` says which shape is in force, and the pages say
so too, so nobody mistakes a read-only preview for the finished module.
"""

import os
import sqlite3
from contextlib import contextmanager
from typing import List, Optional

# Where the old tool's two files are, as the suite mounts them.
MAIN = 'MOCLO_DATABASE_PATH'
PARTS = 'PARTS_DATABASE_PATH'

# The rebuilt module's own schema: everything in one file. Not yet created
# while reading the live library read-only, but this is the shape ported to.
SCHEMA = """
-- Parts, backbones and assembled constructs are all library records with a
-- lab, a contributor and a sequence; they differ in what they are FOR, not in
-- how they are stored. They keep separate tables because their columns differ,
-- but the common columns are named the same in each, which the old schema did
-- not do (a part has `contributor`, a backbone `owner_id`, holding sometimes a
-- username and sometimes an account id — see library.owner_username).
CREATE TABLE IF NOT EXISTS parts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    part_type TEXT NOT NULL,
    level TEXT,
    sequence TEXT NOT NULL,                   -- the fragment the enzyme RELEASES, overhangs included
    overhang_5prime TEXT NOT NULL,
    overhang_3prime TEXT NOT NULL,
    lab_source TEXT NOT NULL,
    contributor TEXT NOT NULL,                -- a username
    source_plasmid TEXT,                      -- the plasmid it was taken out of, if any
    features TEXT,                            -- JSON, carried over from the source plasmid
    description TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS parts_by_type ON parts (part_type);
CREATE INDEX IF NOT EXISTS parts_by_overhangs ON parts (overhang_5prime, overhang_3prime);
"""

_memory: Optional[sqlite3.Connection] = None


def one_database() -> bool:
    """True once the module owns its data; False while it reads the old tool's two files."""
    return os.environ.get('MOCLO_ONE_DATABASE') == '1'


def path(which: str = MAIN) -> str:
    defaults = {MAIN: '/moclo/moclo.db', PARTS: '/moclo/parts.db'}
    return os.environ.get(which, defaults[which])


@contextmanager
def connect(which: str = MAIN):
    """
    The library, read-only. Read-only is deliberate for now: this module runs
    beside the tool that owns the data, and a preview must not write to it.
    """
    target = path(which)
    if not os.path.exists(target):
        raise Missing(f'{target} is not there')
    conn = sqlite3.connect(f'file:{target}?mode=ro', uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


class Missing(Exception):
    """The database is not mounted here."""


def query(sql: str, args=(), which: str = MAIN) -> List[sqlite3.Row]:
    try:
        with connect(which) as conn:
            return conn.execute(sql, args).fetchall()
    except (Missing, sqlite3.Error):
        return []


def columns(table: str, which: str = MAIN) -> set:
    """What a table actually has, so one query serves old and new databases alike."""
    return {r['name'] for r in query(f'PRAGMA table_info({table})', (), which)}


def parts_live_in() -> str:
    """
    Which file the parts are really in. The old tool writes them to parts.db and
    leaves moclo.db's identical `parts` table empty; a merged database has only
    the one. Decided by where the rows are, not by which file exists.
    """
    if one_database():
        return MAIN
    rows = query('SELECT COUNT(*) AS n FROM parts', (), PARTS)
    return PARTS if rows and rows[0]['n'] else MAIN


def health() -> dict:
    """What this module can see, for /health and the About page."""
    found = {}
    for which in (MAIN, PARTS):
        target = path(which)
        found[which] = {'path': target, 'present': os.path.exists(target)}
    counts = {}
    for table, which in (('parts', parts_live_in()), ('backbones', MAIN),
                         ('cassettes', MAIN), ('final_plasmids', MAIN), ('users', MAIN)):
        rows = query(f'SELECT COUNT(*) AS n FROM {table}', (), which)
        counts[table] = rows[0]['n'] if rows else None
    return {'databases': found, 'counts': counts, 'one_database': one_database()}
