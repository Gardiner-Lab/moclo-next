"""
Writing to the library, and the rules that stand in the way.

The bug this module exists to prevent is a part stored holding a whole plasmid
under the overhangs of the fragment it releases. It got in because the check
lived at upload and the other write paths did not go through upload. So the
tests that matter here are the refusals, and the one that matters most is that
there is no way to write a part without the check.
"""

import os
import sqlite3

import pytest

from app import db, grammar, store

BSA, BSA_RC = 'GGTCTC', 'GAGACC'
BPI, BPI_RC = 'GAAGAC', 'GTCTTC'


def good_part(**over):
    record = {'name': 'pTEST', 'part_type': 'NonCodingPromoter',
              'sequence': 'GGAG' + 'ATGCATGCAT' * 4 + 'AATG',
              'overhang_5prime': 'GGAG', 'overhang_3prime': 'AATG',
              'lab_source': 'Plant Lab'}
    record.update(over)
    return record


def acceptor(oh5='GGAG', oh3='CGCT', enzyme='BsaI'):
    """An acceptor: two sites facing each other with a stuffer between them."""
    site = grammar.ENZYMES[enzyme]['site']
    rc = grammar.reverse_complement(site)
    pad = 'A' * grammar.ENZYMES[enzyme]['spacer']
    return ('TTACGGCATG' + oh5 + pad + rc + 'TGACTTGACTTGACT' + site + pad
            + oh3 + 'ATGCCGTATT')


@pytest.fixture
def owned(tmp_path, monkeypatch):
    """This module owning its data: the state writing is allowed in."""
    target = tmp_path / 'moclo.db'
    sqlite3.connect(str(target)).close()
    monkeypatch.setenv('MOCLO_DATABASE_PATH', str(target))
    monkeypatch.setenv('PARTS_DATABASE_PATH', str(target))
    monkeypatch.setenv('MOCLO_ONE_DATABASE', '1')
    with db.writable():
        pass                                   # brings the schema up
    return target


# --- writing is refused while the old tool owns the library ------------------

def test_a_preview_cannot_write_to_the_live_library(tmp_path, monkeypatch):
    """
    The one thing that could do real harm. It is refused outright rather than
    guarded by care, because this module runs beside the tool that owns the data.
    """
    target = tmp_path / 'moclo.db'
    sqlite3.connect(str(target)).close()
    monkeypatch.setenv('MOCLO_DATABASE_PATH', str(target))
    monkeypatch.delenv('MOCLO_ONE_DATABASE', raising=False)

    with pytest.raises(db.ReadOnly) as refused:
        store.add_part(good_part(), author='ann')
    assert 'read-only' in str(refused.value)
    assert 'MOCLO_ONE_DATABASE' in str(refused.value)


# --- the rule that was lost --------------------------------------------------

def test_a_part_holding_a_whole_plasmid_is_refused(owned):
    """
    MoClo 1.25.1, suite 2.74.0: the bug this module is built around. The
    sequence is the plasmid; the overhangs are the fragment's.
    """
    plasmid = 'AAAA' + BSA + 'A' + 'GGAG' + 'ATGAAACCC' + 'AATG' + 'T' + BSA_RC + 'AAAA'
    with pytest.raises(store.Refused) as refused:
        store.add_part(good_part(sequence=plasmid), author='ann')
    assert any('does not start with GGAG' in r for r in refused.value.reasons)
    assert refused.value.record['name'] == 'pTEST', 'the form can be filled back in'


def test_a_guide_module_declaring_the_oligos_overhangs_is_refused(owned):
    """The Guide Designer's bug: TGCA..AAAC are the oligo's, not the array's."""
    with pytest.raises(store.Refused):
        store.add_part(good_part(part_type='NonCodingOther',
                                 overhang_5prime='TGCA', overhang_3prime='AAAC'),
                       author='ann')


def test_an_internal_site_of_the_next_enzyme_is_refused(owned):
    """A Level 0 part with a BsaI site would be cut to pieces at Level 1."""
    with pytest.raises(store.Refused) as refused:
        store.add_part(good_part(sequence='GGAG' + 'AA' + BSA + 'AA' + 'AATG'),
                       author='ann')
    assert any('BsaI' in r for r in refused.value.reasons)


def test_nothing_is_written_when_a_part_is_refused(owned):
    with pytest.raises(store.Refused):
        store.add_part(good_part(overhang_5prime='TTTT'), author='ann')
    assert db.query('SELECT * FROM parts') == []


def test_a_good_part_is_written_and_reads_back(owned):
    written = store.add_part(good_part(), author='ann')
    rows = db.query('SELECT * FROM parts WHERE id = ?', (written['id'],))
    assert len(rows) == 1
    assert rows[0]['name'] == 'pTEST'
    assert rows[0]['contributor'] == 'ann', 'who wrote it, not who it says it is from'
    assert rows[0]['level'] == '0', 'a promoter is Level 0, taken from its type'


# --- editing is checked the same way -----------------------------------------

def test_an_edit_is_checked_against_the_whole_record_not_the_changed_field(owned):
    """
    Changing only the overhangs leaves a sequence that no longer starts with
    them. A rule can be broken by a change to a field it does not mention.
    """
    written = store.add_part(good_part(), author='ann')
    with pytest.raises(store.Refused) as refused:
        store.update_part(written['id'], {'overhang_5prime': 'TTTT'}, author='ann')
    assert any('TTTT' in r for r in refused.value.reasons)
    assert db.query('SELECT overhang_5prime FROM parts')[0]['overhang_5prime'] == 'GGAG'


def test_an_edit_is_recorded_so_a_changed_part_does_not_look_untouched(owned):
    written = store.add_part(good_part(), author='ann')
    store.update_part(written['id'], {'description': 'from the 2026 prep'}, author='moz')
    history = store.notes('part', written['id'])
    assert history[0]['note'] == 'Edited.'
    assert history[0]['author'] == 'moz'


# --- deleting ----------------------------------------------------------------

def test_a_part_something_is_built_from_cannot_be_deleted(owned):
    """Deleting it leaves the assembly naming an id that is not there."""
    written = store.add_part(good_part(), author='ann')
    with db.writable() as conn:
        conn.execute(
            "INSERT INTO assemblies (id, name, level, sequence, made_of, lab_source, "
            "contributor) VALUES ('u1', 'pTEST::GFP', '1', 'GGAGAATG', ?, 'Plant Lab', 'ann')",
            (f'["{written["id"]}"]',))
    with pytest.raises(store.Refused) as refused:
        store.delete_part(written['id'], author='ann')
    assert 'pTEST::GFP' in refused.value.reasons[0]
    assert db.query('SELECT * FROM parts') != [], 'still there'


def test_an_unused_part_is_deleted(owned):
    written = store.add_part(good_part(), author='ann')
    store.delete_part(written['id'], author='ann')
    assert db.query('SELECT * FROM parts') == []


# --- backbones ---------------------------------------------------------------

def test_a_backbone_keeps_its_whole_sequence_and_reads_its_own_scars(owned):
    """
    An acceptor is the whole circular plasmid: it is not checked for holding
    its overhangs, because it holds its recognition sites, which is what makes
    it an acceptor. The scars it retains are read from the sequence.
    """
    written = store.add_backbone(
        {'name': 'pICH47742', 'sequence': acceptor('GGAG', 'CGCT'), 'lab_source': 'Plant Lab'},
        author='ann')
    assert written['overhang_5prime'] == 'GGAG'
    assert written['overhang_3prime'] == 'CGCT'
    assert written['accepts_level'] == '1', 'BsaI sites take a Level 1 unit'


def test_a_backbone_with_no_slot_is_refused(owned):
    """Nothing is cut out, so an insert has nowhere to go, whatever it is called."""
    with pytest.raises(store.Refused) as refused:
        store.add_backbone({'name': 'not an acceptor', 'sequence': 'ACGT' * 40,
                            'lab_source': 'Plant Lab'}, author='ann')
    assert any('facing each other' in r for r in refused.value.reasons)


def test_a_level_2_acceptor_is_not_labelled_level_0(owned):
    """
    Every backbone in the real library has a NULL `level`, so trusting that
    column called every Level 2 acceptor "Level 0". It is read from the sites.
    """
    written = store.add_backbone(
        {'name': 'pAGM4673', 'sequence': acceptor('TGCC', 'GGGA', enzyme='BpiI'),
         'lab_source': 'Plant Lab'}, author='ann')
    assert written['accepts_level'] == '2'


# --- the door ----------------------------------------------------------------

def test_every_write_goes_through_the_check(owned):
    """
    There is no second way in. The bug got into the old tool because assembly
    and the designer wrote parts without going near the upload validator; here
    the only functions that write a part are the ones that check it first.
    """
    import inspect
    source = inspect.getsource(store)
    writes = source.count('INSERT INTO parts')
    assert writes == 1, 'exactly one place writes a part'
    assert 'grammar.problems' in inspect.getsource(store.add_part)
    assert 'grammar.problems' in inspect.getsource(store.update_part)
