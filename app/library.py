"""
Who sees which library record — the one source of the rule.

A part, backbone or construct belongs to the labs of whoever added it, and is
seen by:

  * its chair group: every lab in a chair group with one of those labs. A lab
    in no chair group keeps its records to itself;
  * the chair groups that group shares its library with (read-only);
  * everyone, when it is a reference record: a published kit rather than a
    lab's own work (the built-in MoClo toolkit, the Plant MoClo kit, whatever an
    administrator marks);
  * administrators, always.

The teaching demo's chair group is kept to itself: demo accounts see the demo's
records and the kits MoClo ships with, never a real lab's library.

This is the rule the old tool carried in services/library_access.py — and that
the Sequence Editor carries a SECOND copy of, in moclo_bridge.py, under a
comment asking whoever reads it to keep the two in step. That is the kind of
duplication a rebuild exists to remove: the editor should read `visible_ids()`
through this module's API (/moclo2/api/visible) rather than reimplement the
rule against the same database.

Labs and chair groups are the suite's (suite.db, read-only, via people.py).
The two marks are MoClo's own, in moclo.db:

    library_reference (kind, record_id)       records everyone sees
    library_shares    (from_group, to_group)  from_group's library is seen by to_group
"""

from typing import Dict, Iterable, Optional, Set

from app import db, people

KINDS = ('part', 'backbone', 'plasmid')
SYSTEM = 'system'
NOT_YOURS = 'This belongs to a lab outside your chair group'


class Viewer:
    """
    What one person sees. Build one per request and ask it about each record: it
    reads the suite, the shares and the reference marks once.
    """

    def __init__(self, person: Optional[people.Person]):
        self.person = person
        self.username = getattr(person, 'username', None)
        self.everything = bool(getattr(person, 'is_admin', False)) or not _labs_known()
        self.demo = bool(person and person.in_demo)
        self._reference: Dict[str, Set[str]] = {}
        self._usernames: Optional[Dict[str, str]] = None
        self.labs: Set[str] = set() if self.everything else self._visible_labs()

    def _visible_labs(self) -> Set[str]:
        own_ids = self.person.lab_ids if self.person else set()
        seen = people.chair_group_labs(own_ids) | own_ids
        if not self.demo:
            seen |= _shared_with(_groups(own_ids))
        return {(people.lab_name(lab_id) or '').casefold() for lab_id in seen} - {''}

    def owner_username(self, who: Optional[str]) -> Optional[str]:
        """
        A record's owner as a username. Parts record a contributor's name,
        backbones and constructs an account id — the rebuilt schema records a
        username in both, so this translation goes away with the old tables.
        """
        if not who:
            return None
        if self._usernames is None:
            self._usernames = {r['id']: r['username'] for r in db.query('SELECT id, username FROM users')}
        return self._usernames.get(who, who)

    def is_reference(self, kind: str, record_id: str, owner: Optional[str]) -> bool:
        if self.owner_username(owner) == SYSTEM:
            return True
        if kind not in self._reference:
            self._reference[kind] = reference_ids(kind)
        return record_id in self._reference[kind]

    def sees(self, kind: str, record_id: str, owner: Optional[str]) -> bool:
        if self.everything:
            return True
        username = self.owner_username(owner)
        if username and username == self.username:
            return True
        if self.is_reference(kind, record_id, owner):
            return True
        return bool(self.labs & _labs_of(username))

    def why(self, kind: str, record_id: str, owner: Optional[str]) -> str:
        """Why this person sees it — shown on the record, so the rule is visible."""
        if self.everything:
            return 'administrator' if getattr(self.person, 'is_admin', False) else 'no labs set up'
        username = self.owner_username(owner)
        if username and username == self.username:
            return 'yours'
        if self.is_reference(kind, record_id, owner):
            return 'reference kit'
        if self.labs & _labs_of(username):
            return 'your chair group'
        return 'not yours'

    def filter(self, kind: str, records: Iterable[dict]) -> list:
        return [r for r in records if self.sees(kind, r.get('id'), r.get('owner'))]


def current() -> Viewer:
    return Viewer(people.current())


# ---------------------------------------------------------------------------

def _labs_known() -> bool:
    """Inside a suite with labs: the chair-group rule applies. Outside, everyone sees everything."""
    return bool(people.labs())


def _labs_of(username: Optional[str]) -> Set[str]:
    member = people.membership(username or '') or {}
    return {(m['lab'] or '').casefold() for m in member.get('labs', []) if m.get('lab')}


def _chair_groups() -> Dict[str, Optional[str]]:
    """lab id -> its chair group id, from the suite (none in a suite from before them)."""
    rows = people._read(people.suite_path(), 'SELECT id, chair_group_id FROM labs')
    return {str(r['id']): (str(r['chair_group_id']) if r['chair_group_id'] else None) for r in rows}


def _groups(lab_ids: Iterable[str]) -> Set[str]:
    wanted = {str(i) for i in lab_ids if i}
    group_of = _chair_groups()
    return {group_of[lab] for lab in wanted if group_of.get(lab)}


def _shared_with(groups: Set[str]) -> Set[str]:
    """The lab ids of the chair groups that share their library with these groups."""
    if not groups:
        return set()
    marks = ','.join('?' * len(groups))
    sharing = {str(r['from_group']) for r in
               db.query(f'SELECT from_group FROM library_shares WHERE to_group IN ({marks})', tuple(groups))}
    if not sharing:
        return set()
    return {lab for lab, group in _chair_groups().items() if group and group in sharing}


def reference_ids(kind: str) -> Set[str]:
    return {r['record_id'] for r in
            db.query('SELECT record_id FROM library_reference WHERE kind = ?', (kind,))}


def shares() -> list:
    return [dict(r) for r in db.query('SELECT from_group, to_group FROM library_shares')]
