"""
The plasmid a part came out of: kept, proved, and what it is then good for.

The point of these tests is that a plasmid is attached on EVIDENCE — the part's
sequence being in it — and never on a matching name, which is all the old
records had.
"""

import io

from app import files, grammar, plasmids

BSA, BSA_RC = 'GGTCTC', 'GAGACC'
FRAGMENT = 'GGAG' + 'ATGAAACCCGGGTTT' + 'AATG'


def plasmid_holding(fragment, filler='TTTTTTTTTT'):
    """A plasmid carrying the fragment between BsaI sites pointing inwards."""
    return f'{filler}{BSA}A{fragment}T{BSA_RC}{filler}CCCCCCCCCCGGGGGGGGGG'


def part(part_id='p1', sequence=FRAGMENT):
    return {'id': part_id, 'name': 'pNOS', 'sequence': sequence, 'length': len(sequence),
            'owner': 'ann'}


def test_a_plasmid_is_kept_only_if_the_part_is_actually_in_it(app):
    whole = plasmid_holding(FRAGMENT)
    kept = plasmids.attach(part(), {'name': 'pICH51277', 'sequence': whole, 'circular': True,
                                    'features': []}, by='ann', source='test')
    assert kept['length'] == len(whole)
    assert kept['at'] == whole.find(FRAGMENT)
    assert kept['releases'] and kept['enzyme'] == 'BsaI'


def test_the_wrong_plasmid_is_refused_with_the_reason(app):
    """A matching name is not evidence; the sequence is."""
    try:
        plasmids.attach(part(), {'name': 'pICH51277', 'sequence': 'ACGT' * 200, 'circular': True,
                                 'features': []}, by='ann', source='test')
    except plasmids.Refused as exc:
        assert 'does not occur in this plasmid' in str(exc)
    else:
        raise AssertionError('the wrong plasmid must be refused')


def test_a_plasmid_holding_the_part_twice_is_refused(app):
    whole = plasmid_holding(FRAGMENT) + plasmid_holding(FRAGMENT)
    try:
        plasmids.attach(part(), {'name': 'two copies', 'sequence': whole, 'circular': False,
                                 'features': []}, by='ann', source='test')
    except plasmids.Refused as exc:
        assert 'occurs 2 times' in str(exc)
    else:
        raise AssertionError('two copies means the source is unknowable')


def test_the_part_is_found_on_the_reverse_strand_too(app):
    whole = 'TTTT' + grammar.reverse_complement(FRAGMENT) + 'AAAA' * 20
    kept = plasmids.attach(part(), {'name': 'reversed', 'sequence': whole, 'circular': True,
                                    'features': []}, by='ann', source='test')
    assert kept['strand'] == -1


def test_a_plasmid_that_holds_but_does_not_release_the_part_is_kept_and_says_so(app):
    """
    A part made by PCR is still in its plasmid, but no digest will give it. The
    record says that rather than implying a digest that will not work.
    """
    whole = 'TTTT' + FRAGMENT + 'AAAA' * 20
    kept = plasmids.attach(part(), {'name': 'no sites', 'sequence': whole, 'circular': True,
                                    'features': []}, by='ann', source='test')
    assert kept['releases'] is False and kept['enzyme'] is None


def test_the_plasmid_keeps_its_own_annotation(app):
    whole = plasmid_holding(FRAGMENT)
    features = [{'type': 'CDS', 'label': 'SmR', 'start': 5, 'end': 30, 'strand': 1},
                {'type': 'CDS', 'label': 'off the end', 'start': 10, 'end': len(whole) + 500}]
    plasmids.attach(part(), {'name': 'pICH51277', 'sequence': whole, 'circular': True,
                             'features': features}, by='ann', source='test')
    kept = plasmids.of('p1')
    labels = [f['label'] for f in kept['features']]
    assert 'SmR' in labels
    assert 'off the end' not in labels, 'nothing outside the sequence'


def test_the_size_shown_is_the_plasmids(app, client):
    """
    The lab's requirement: sizes are the plasmid's, so a digest can be judged.
    The fragment's length stays beside it, because assembly is about that.
    """
    whole = plasmid_holding(FRAGMENT)
    records = client.as_user('ann').get('/api/records?kind=part').get_json()['records']
    one = next(r for r in records if r['visible_because'] == 'yours')
    plasmids.attach({'id': one['id'], 'name': one['name'], 'sequence': _sequence_of(client, one['id']),
                     'length': one['length'], 'owner': one['owner']},
                    {'name': 'pBIG', 'sequence': _around(_sequence_of(client, one['id'])),
                     'circular': True, 'features': []}, by='ann', source='test')
    again = next(r for r in client.as_user('ann').get('/api/records?kind=part').get_json()['records']
                 if r['id'] == one['id'])
    assert again['size_is_plasmid'] is True
    assert again['plasmid_length'] > again['fragment_length']
    assert again['size'] == again['plasmid_length']


def _sequence_of(client, part_id):
    return client.as_user('ann').get(f'/api/records/part/{part_id}').get_json()['sequence']


def _around(fragment):
    return 'ACGTACGTAC' + fragment + 'TTGACCATGG' * 4


def test_a_part_with_no_plasmid_says_so_rather_than_claiming_the_fragment(app, client):
    records = client.as_user('ann').get('/api/records?kind=part').get_json()['records']
    one = next(r for r in records if r['visible_because'] == 'yours')
    assert one['size_is_plasmid'] is False
    assert one['plasmid_length'] is None
    assert one['size'] == one['fragment_length']


def test_the_download_is_the_plasmid_with_the_part_marked_in_it(app, client):
    records = client.as_user('ann').get('/api/records?kind=part').get_json()['records']
    one = next(r for r in records if r['visible_because'] == 'yours')
    fragment = _sequence_of(client, one['id'])
    plasmids.attach({'id': one['id'], 'name': one['name'], 'sequence': fragment,
                     'length': one['length'], 'owner': one['owner']},
                    {'name': 'pBIG', 'sequence': _around(fragment), 'circular': True,
                     'features': [{'type': 'CDS', 'label': 'SmR', 'start': 0, 'end': 9}]},
                    by='ann', source='test')
    response = client.as_user('ann').get(f'/api/parts/{one["id"]}/plasmid.gb')
    assert response.status_code == 200
    text = response.data.decode()
    assert 'circular' in text.splitlines()[0]
    assert len(_around(fragment)) == int(text.splitlines()[0].split()[2])
    assert f'{one["name"]} (the part)' in text, 'the part is marked inside the plasmid'
    assert 'SmR' in text, "the plasmid's own annotation comes too"


def test_no_plasmid_means_no_download_rather_than_the_fragment(app, client):
    records = client.as_user('ann').get('/api/records?kind=part').get_json()['records']
    one = next(r for r in records if r['visible_because'] == 'yours')
    response = client.as_user('ann').get(f'/api/parts/{one["id"]}/plasmid.gb')
    assert response.status_code == 404
    assert 'Attach the plasmid' in response.get_json()['error']


def test_a_test_digest_is_answerable_once_the_plasmid_is_there(app, client):
    records = client.as_user('ann').get('/api/records?kind=part').get_json()['records']
    one = next(r for r in records if r['visible_because'] == 'yours')
    fragment = _sequence_of(client, one['id'])
    whole = plasmid_holding(fragment)
    plasmids.attach({'id': one['id'], 'name': one['name'], 'sequence': fragment,
                     'length': one['length'], 'owner': one['owner']},
                    {'name': 'pICH51277', 'sequence': whole, 'circular': True, 'features': []},
                    by='ann', source='test')
    answer = client.as_user('ann').get(f'/api/parts/{one["id"]}/digest').get_json()
    assert answer['length'] == len(whole)
    assert answer['digests']['BsaI']['cuts'] == 2
    assert sum(answer['digests']['BsaI']['fragments']) == len(whole), 'a circular digest accounts for it all'


def test_only_the_parts_own_lab_may_attach(app, client):
    records = client.as_user('moz').get('/api/records?kind=part').get_json()['records']
    someone_elses = next(r for r in records if r['visible_because'] == 'your chair group')
    response = client.as_user('moz').post(f'/api/parts/{someone_elses["id"]}/plasmid',
                                          json={'sequence': 'ACGT' * 50, 'name': 'x'})
    assert response.status_code == 403


def test_a_genbank_file_is_read_with_its_features(app):
    text = files.genbank('pTEST', plasmid_holding(FRAGMENT), True,
                         [{'type': 'CDS', 'label': 'SmR', 'start': 0, 'end': 9, 'strand': 1}])
    read = files.read_plasmid('pTEST.gb', text.encode())
    assert read['circular'] is True
    assert read['sequence'] == plasmid_holding(FRAGMENT)
    assert [f['label'] for f in read['features']] == ['SmR']


def test_snapgene_files_round_trip_through_the_one_shared_reader(app):
    """
    This used to be refused with a message, because the suite had two hand-synchronised
    copies of the SnapGene reader and a third would have made it worse. dnakit being its
    own package means .dna is simply read here — and written, which Biopython cannot do.
    """
    whole = plasmid_holding(FRAGMENT)
    data = files.snapgene('pTEST', whole, True,
                          [{'type': 'CDS', 'label': 'SmR', 'start': 0, 'end': 9, 'strand': 1}])
    read = files.read_plasmid('pTEST.dna', data)
    assert read['sequence'] == whole
    assert read['circular'] is True
    assert 'SmR' in [f['label'] for f in read['features']]


def test_a_file_of_several_sequences_is_refused_rather_than_one_being_picked(app):
    one = files.genbank('pA', plasmid_holding(FRAGMENT), True, [])
    two = files.genbank('pB', plasmid_holding(FRAGMENT), True, [])
    try:
        files.read_plasmid('both.gb', (one + two).encode())
    except files.Unreadable as exc:
        assert 'holds 2 sequences' in str(exc)
    else:
        raise AssertionError('which plasmid the part came from is not ours to guess')
