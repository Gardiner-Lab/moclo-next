"""
Who sees what, and what the library pages say — the rule from library.py, tested
once, in the module that owns it.
"""


def names(records):
    return {r['name'] for r in records}


def test_a_chair_group_shares_its_library(client):
    """ann (Plant Lab) sees Moss Lab's part: the two labs are in one chair group."""
    answer = client.as_user('ann').get('/api/records?kind=part').get_json()
    assert 'tNOS' in names(answer['records'])
    assert 'pNOS' in names(answer['records'])


def test_another_chair_group_is_not_shared(client):
    answer = client.as_user('ann').get('/api/records?kind=part').get_json()
    assert 'Other lab promoter' not in names(answer['records'])


def test_reference_kits_are_seen_by_everyone(client):
    """A marked kit part, and anything the system account owns, however it was contributed."""
    answer = client.as_user('ann').get('/api/records?kind=part').get_json()
    assert 'Plant kit linker' in names(answer['records'])
    assert 'Toolkit part' in names(answer['records'])


def test_an_administrator_sees_everything(client):
    answer = client.as_user('root').get('/api/records?kind=part').get_json()
    assert 'Other lab promoter' in names(answer['records'])


def test_a_shared_library_reaches_the_other_group(client, app, monkeypatch):
    import sqlite3
    from app import db, people
    conn = sqlite3.connect(db.path(db.MAIN))
    conn.execute("INSERT INTO library_shares VALUES ('20', '10')")
    conn.commit()
    conn.close()
    people.memberships.cache_clear() if hasattr(people.memberships, 'cache_clear') else None
    answer = client.as_user('ann').get('/api/records?kind=part').get_json()
    assert 'Other lab promoter' in names(answer['records']), 'group 20 shares its library with group 10'


def test_why_each_record_is_visible_is_stated(client):
    answer = client.as_user('ann').get('/api/records?kind=part').get_json()
    why = {r['name']: r['visible_because'] for r in answer['records']}
    assert why['pNOS'] == 'yours'
    assert why['tNOS'] == 'your chair group'
    assert why['Plant kit linker'] == 'reference kit'


def test_display_names_are_used(client):
    answer = client.as_user('ann').get('/api/records?kind=part').get_json()
    shown = {r['name']: r['shown_owner'] for r in answer['records']}
    assert shown['pNOS'] == 'Ann Example', 'the suite sets display names; every module should use them'
    assert shown['tNOS'] == 'moz'


def test_one_list_holds_every_kind_of_record(client):
    answer = client.as_user('ann').get('/api/records').get_json()
    kinds = {r['kind'] for r in answer['records']}
    assert kinds == {'part', 'backbone', 'unit', 'construct'}


def test_search_finds_a_part_by_its_overhang(client):
    """An overhang is how people look a part up; searching names alone would miss it."""
    found = names(client.as_user('ann').get('/api/records?kind=part&q=AATG').get_json()['records'])
    assert found == {'pNOS', 'GFP'}, 'pNOS ends AATG, GFP starts AATG, nothing else uses it'


def test_a_unit_says_what_it_is_made_of_in_order(client):
    answer = client.as_user('ann').get('/api/records/unit/unit-1').get_json()
    assert [piece['name'] for piece in answer['made_of']] == ['pNOS', 'GFP']


def test_a_part_knows_what_was_built_from_it(client):
    answer = client.as_user('ann').get('/api/records/part/ann-promoter').get_json()
    built = {(b['kind'], b['name']) for b in answer['built_into']}
    assert ('unit', 'pNOS::GFP') in built
    assert ('construct', 'Two-gene construct') in built


def test_a_part_says_what_it_joins_to(client):
    answer = client.as_user('ann').get('/api/records/part/ann-promoter').get_json()
    assert 'GFP' in {r['name'] for r in answer['joins']['after']}, 'pNOS ends AATG, GFP starts AATG'
    assert 'tNOS' not in {r['name'] for r in answer['joins']['after']}


def test_a_record_outside_the_chair_group_is_refused(client):
    response = client.as_user('ann').get('/api/records/part/cat-secret')
    assert response.status_code == 404
    assert 'outside your chair group' in response.get_json()['error']


def test_the_visible_endpoint_answers_for_other_modules(client):
    """What the Sequence Editor should ask, instead of carrying a second copy of the rule."""
    answer = client.as_user('ann').get('/api/visible').get_json()
    assert 'ann-promoter' in answer['visible']['part']
    assert 'cat-secret' not in answer['visible']['part']


def test_nobody_sees_the_library_without_signing_in(client):
    assert client.get('/api/records').status_code == 401


def test_the_grammar_is_served_as_data(client):
    answer = client.as_user('ann').get('/api/grammar').get_json()
    assert answer['enzymes']['BsaI']['site'] == 'GGTCTC'
    assert answer['levels']['1']['enzyme'] == 'BsaI'
    assert answer['overhang_length'] == 4


def test_check_explains_what_an_enzyme_would_release(client):
    plasmid = 'AAAAGGTCTCAGGAGATGAAACCCCGCTTGAGACCAAAA'
    answer = client.as_user('ann').post('/api/check', json={'sequence': plasmid}).get_json()
    assert answer['released']['BsaI']['overhang_5prime'] == 'GGAG'
    assert answer['released']['BsaI']['overhang_3prime'] == 'CGCT'


def test_the_library_page_lists_records(client):
    page = client.as_user('ann').get('/')
    assert page.status_code == 200
    assert b'pNOS' in page.data
    assert b'Other lab promoter' not in page.data


def test_a_record_page_draws_its_diagram(client):
    page = client.as_user('ann').get('/part/ann-promoter')
    assert page.status_code == 200
    assert b'<svg' in page.data
    assert b'GGAG' in page.data


def test_the_about_page_says_what_it_can_see(client):
    page = client.as_user('ann').get('/about')
    assert page.status_code == 200
    assert b'read-only' in page.data


def test_health_needs_no_sign_in(client):
    answer = client.get('/health').get_json()
    assert answer['status'] == 'healthy'
    assert answer['reads']['counts']['parts'] == 6


def test_a_pasted_plasmid_is_judged_on_what_it_releases_not_on_itself(client):
    """
    The check page invites a whole plasmid. Judging the plasmid as if it were the part
    called its flanking sites "internal sites the next assembly would cut to pieces",
    which is backwards: those sites are what release the part, and they are gone
    afterwards.
    """
    plasmid = 'TTTTTTTTTTGGTCTCAGGAGATGAAACCCGGGTTTAATGTGAGACCTTTTTTTTTT'
    answer = client.as_user('ann').post('/api/check', json={'sequence': plasmid}).get_json()
    assert answer['judged_as'] == 'BsaI'
    assert answer['judged_overhangs'] == ['GGAG', 'AATG']
    assert answer['problems'] == [], 'the released fragment is a good part'
    assert answer['sites']['BsaI'] == 2, 'the plasmid still reports its own sites'


def test_a_part_given_with_its_overhangs_is_judged_as_it_stands(client):
    answer = client.as_user('ann').post('/api/check', json={
        'sequence': 'GGAGATGAAACGCT', 'overhang_5prime': 'GGAG',
        'overhang_3prime': 'CGCT', 'part_type': 'Coding'}).get_json()
    assert answer['judged_as'] == 'part'
    assert answer['problems'] == []


def test_the_count_names_what_is_actually_listed(client):
    from app import records
    assert records.listed_as(('backbone',)) == 'backbones'
    assert records.listed_as(('part', 'unit')) == 'parts and transcription units'
    assert 'in one list' in records.listed_as(records.KINDS)
