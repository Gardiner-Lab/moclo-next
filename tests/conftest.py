import os
import sqlite3

import pytest

os.environ['MOCLO_NEXT_NO_APP'] = '1'


def _make(path, sql):
    conn = sqlite3.connect(path)
    conn.executescript(sql)
    conn.commit()
    conn.close()


# A part's sequence begins with its 5' overhang and ends with its 3': the invariant.
def part_sequence(five, three, body='ATGAAACCCGGGTTT'):
    return f'{five}{body}{three}'


@pytest.fixture()
def app(tmp_path, monkeypatch):
    """
    The module over a small library.

    Labs: Plant Lab (1) and Moss Lab (2) share chair group 10; Other Lab (3) is in
    chair group 20 and shares its library with nobody. ann is in Plant Lab, moz in
    Moss Lab, cat in Other Lab, root is an administrator.
    """
    moclo = tmp_path / 'moclo.db'
    parts = tmp_path / 'parts.db'
    suite = tmp_path / 'suite.db'
    _make(moclo, f"""
        CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT UNIQUE, is_admin INTEGER DEFAULT 0);
        INSERT INTO users VALUES ('1', 'ann', 0), ('2', 'moz', 0), ('3', 'cat', 0), ('4', 'root', 1),
                                 ('5', 'system', 0);
        CREATE TABLE library_reference (kind TEXT, record_id TEXT);
        INSERT INTO library_reference VALUES ('part', 'kit-part');
        CREATE TABLE library_shares (from_group TEXT, to_group TEXT);
        CREATE TABLE parts (id TEXT PRIMARY KEY, name TEXT, part_type TEXT, sequence TEXT,
            overhang_5prime TEXT, overhang_3prime TEXT, lab_source TEXT, contributor TEXT,
            upload_date TEXT, description TEXT, level TEXT, features TEXT);
        CREATE TABLE backbones (id TEXT PRIMARY KEY, name TEXT, owner_id TEXT, sequence TEXT,
            created_at TEXT, level TEXT, lab_source TEXT, overhang_5prime TEXT, overhang_3prime TEXT);
        INSERT INTO backbones VALUES ('bb-1', 'pAGM4673', '1', 'AAAA', '2026-01-01', '2', 'Plant Lab',
                                      'GGAG', 'CGCT');
        CREATE TABLE cassettes (id TEXT PRIMARY KEY, name TEXT, owner_id TEXT, part_ids TEXT,
            assembled_sequence TEXT, level TEXT, created_at TEXT);
        INSERT INTO cassettes VALUES ('unit-1', 'pNOS::GFP', '1', '["ann-promoter","ann-coding"]',
                                      '{part_sequence('GGAG', 'CGCT')}', '1', '2026-02-01');
        CREATE TABLE final_plasmids (id TEXT PRIMARY KEY, name TEXT, owner_id TEXT, backbone_id TEXT,
            cassette_ids TEXT, assembled_sequence TEXT, created_at TEXT);
        INSERT INTO final_plasmids VALUES ('con-1', 'Two-gene construct', '1', 'bb-1', '["unit-1"]',
                                           'AAAA', '2026-03-01');
        """)
    _make(parts, f"""
        CREATE TABLE parts (id TEXT PRIMARY KEY, name TEXT, part_type TEXT, sequence TEXT,
            overhang_5prime TEXT, overhang_3prime TEXT, lab_source TEXT, contributor TEXT,
            upload_date TEXT, description TEXT, level TEXT, features TEXT);
        INSERT INTO parts VALUES
          ('ann-promoter', 'pNOS', 'NonCodingPromoter', '{part_sequence('GGAG', 'AATG')}',
           'GGAG', 'AATG', 'Plant Lab', 'ann', '2026-01-02', '', '0', NULL),
          ('ann-coding', 'GFP', 'Coding', '{part_sequence('AATG', 'GCTT')}',
           'AATG', 'GCTT', 'Plant Lab', 'ann', '2026-01-03', '', '0', NULL),
          ('moz-term', 'tNOS', 'NonCodingTerminator', '{part_sequence('GCTT', 'CGCT')}',
           'GCTT', 'CGCT', 'Moss Lab', 'moz', '2026-01-04', '', '0', NULL),
          ('cat-secret', 'Other lab promoter', 'NonCodingPromoter', '{part_sequence('GGAG', 'AATG')}',
           'GGAG', 'AATG', 'Other Lab', 'cat', '2026-01-05', '', '0', NULL),
          ('kit-part', 'Plant kit linker', 'NonCodingOther', '{part_sequence('CGCT', 'GTCA')}',
           'CGCT', 'GTCA', 'Plant MoClo (Addgene #1000000044)', 'cat', '2026-01-06', '', '0', NULL),
          ('sys-part', 'Toolkit part', 'NonCodingOther', '{part_sequence('GTCA', 'GGAG')}',
           'GTCA', 'GGAG', 'MoClo toolkit', 'system', '2026-01-07', '', '0', NULL);
        """)
    _make(suite, """
        CREATE TABLE labs (id INTEGER PRIMARY KEY, name TEXT, chair_group_id INTEGER);
        CREATE TABLE chair_groups (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE lab_members (username TEXT, lab_id INTEGER, role TEXT, lab_admin INTEGER DEFAULT 0,
                                  joined_at TEXT);
        CREATE TABLE archived (username TEXT PRIMARY KEY, archived_at TEXT);
        CREATE TABLE display_names (username TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO chair_groups VALUES (10, 'Plant Sciences'), (20, 'Elsewhere');
        INSERT INTO labs VALUES (1, 'Plant Lab', 10), (2, 'Moss Lab', 10), (3, 'Other Lab', 20);
        INSERT INTO lab_members VALUES ('ann', 1, 'lab_lead', 1, '2026-01-01'),
                                       ('moz', 2, 'member', 0, '2026-01-01'),
                                       ('cat', 3, 'lab_lead', 1, '2026-01-01');
        INSERT INTO display_names VALUES ('ann', 'Ann Example');
        """)
    monkeypatch.setenv('NEXT_DATABASE_PATH', str(tmp_path / 'next.db'))
    monkeypatch.setenv('EDITOR_DATABASE_PATH', str(tmp_path / 'plasmid_editor.db'))
    monkeypatch.setenv('MOCLO_DATABASE_PATH', str(moclo))
    monkeypatch.setenv('PARTS_DATABASE_PATH', str(parts))
    monkeypatch.setenv('SUITE_DATABASE_PATH', str(suite))
    monkeypatch.delenv('URL_PREFIX', raising=False)
    from app.main import create_app
    flask_app = create_app()
    flask_app.config['TESTING'] = True
    return flask_app


@pytest.fixture()
def client(app):
    c = app.test_client()

    def as_user(username):
        c.environ_base['HTTP_X_SUITE_USER'] = username
        return c
    c.as_user = as_user
    return c
