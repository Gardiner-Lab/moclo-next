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

-- An acceptor. `level` is NOT stored: every backbone in the real library has it
-- NULL, and trusting the column labelled every Level 2 acceptor "Level 0". A
-- backbone is named for what it receives, and grammar.acceptor_level() reads
-- that from its own sites, the way the Type IIS sites are re-derived rather
-- than carried.
CREATE TABLE IF NOT EXISTS backbones (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sequence TEXT NOT NULL,                   -- the whole circular acceptor
    overhang_5prime TEXT,                     -- the scars it retains, read from its slot
    overhang_3prime TEXT,
    lab_source TEXT NOT NULL,
    contributor TEXT NOT NULL,
    features TEXT,
    description TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- A transcription unit (Level 1) and a multigene construct (Level 2) differ in
-- what they are made of, not in how they are stored, so one table holds both
-- and `level` says which. The old schema had `cassettes` and `final_plasmids`
-- with near-identical columns under different names.
CREATE TABLE IF NOT EXISTS assemblies (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    level TEXT NOT NULL,                      -- '1' a unit, '2' a construct
    sequence TEXT NOT NULL,                   -- what the assembly actually produces
    circular INTEGER NOT NULL DEFAULT 1,
    overhang_5prime TEXT,                     -- what the NEXT level releases from it
    overhang_3prime TEXT,
    backbone_id TEXT,
    made_of TEXT NOT NULL,                    -- JSON list of the record ids that went in, in order
    lab_source TEXT NOT NULL,
    contributor TEXT NOT NULL,
    features TEXT,                            -- composed by annotation.compose(), never inherited whole
    description TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS assemblies_by_level ON assemblies (level);

-- Why a record reads the way it does: who changed it, when, and what the module
-- refused or rewrote. The old tool had no such table, so a part that had been
-- repaired looked exactly like one that had always been right.
CREATE TABLE IF NOT EXISTS record_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    record_id TEXT NOT NULL,
    note TEXT NOT NULL,
    author TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS notes_by_record ON record_notes (kind, record_id);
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


@contextmanager
def writable():
    """
    The library, open for writing — only once this module owns its data.

    While the rebuild runs beside the tool that owns the library, writing to it
    is the one thing that could do real harm, so it is refused outright rather
    than guarded by care. `MOCLO_ONE_DATABASE=1` is the switch that says the
    data has been migrated and this module is now the owner; until it is set,
    every write path raises ReadOnly and says why.

    The schema is brought up to date on each open. It is all `IF NOT EXISTS`,
    so this is how a column is added: edit SCHEMA, deploy. The old tool needed
    a models/migrate_*.py per column.
    """
    if not one_database():
        raise ReadOnly(
            'This module reads the live library read-only while the original tool owns '
            'it. Writing is enabled by MOCLO_ONE_DATABASE=1, once the data has been '
            'migrated to this module.')
    target = path(MAIN)
    conn = sqlite3.connect(target, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


class Missing(Exception):
    """The database is not mounted here."""


class ReadOnly(Exception):
    """A write was asked for while this module is still a read-only preview."""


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
