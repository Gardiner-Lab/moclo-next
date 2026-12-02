"""
An assembled plasmid is annotated with the inserts plus the backbone minus what
was removed. These are the failures found on the real library, kept as tests.
"""

from app import annotation


def backbone_with_lacz():
    """
    A 1,000 bp acceptor: lacZ at 100..400 is the stuffer the enzyme releases,
    the resistance marker and origin are outside it and stay.
    """
    return {
        'features': [
            {'type': 'CDS', 'label': 'lacZ', 'start': 100, 'end': 400, 'strand': 1},
            {'type': 'promoter', 'label': 'lac promoter', 'start': 80, 'end': 100, 'strand': 1},
            {'type': 'CDS', 'label': 'SmR', 'start': 500, 'end': 800, 'strand': 1},
            {'type': 'rep_origin', 'label': 'ori', 'start': 820, 'end': 980, 'strand': 1},
        ],
        # 0..100 stays where it is; 400..1000 moves to make room for a 500 bp insert.
        'kept': [(0, 100, 0), (400, 1000, 600)],
    }


def insert_of(length=500, features=None):
    return {'name': 'p35S:tRFP unit', 'features': features or [], 'from': 0, 'to': length,
            'at': 100, 'strand': 1, 'overhang': 'GGAG'}


def labels(found):
    return [f['label'] for f in found]


def test_the_backbones_stuffer_does_not_survive_its_own_excision():
    """The bug the lab reported: lacZ kept on a construct where the insert replaced it."""
    found = annotation.compose(backbone_with_lacz(), [insert_of()], 'A' * 1200)
    assert 'lacZ' not in labels(found)
    assert 'SmR' in labels(found), 'the backbone outside the excised region stays'
    assert 'ori' in labels(found)


def test_sequence_still_there_keeps_its_annotation_even_when_orphaned():
    """
    The rule is about sequence, not about meaning. The lac promoter sits at
    80..100, outside the excised 100..400: the bases are still in the plasmid,
    so the feature stays even though the lacZ it drove has gone. Dropping it
    would make the annotation disagree with the sequence, which is the fault
    being fixed, in the other direction.
    """
    found = annotation.compose(backbone_with_lacz(), [insert_of()], 'A' * 1200)
    promoter = next(f for f in found if f['label'] == 'lac promoter')
    assert (promoter['start'], promoter['end']) == (80, 100)


def test_what_the_backbone_keeps_is_remapped_not_left_behind():
    found = annotation.compose(backbone_with_lacz(), [insert_of()], 'A' * 1200)
    smr = next(f for f in found if f['label'] == 'SmR')
    assert (smr['start'], smr['end']) == (700, 1000), 'kept span 400..1000 placed at 600'


def test_a_feature_only_partly_kept_is_dropped_not_clipped():
    """A promoter half cut away is not a promoter; clipping it would be a quiet lie."""
    backbone = {'features': [{'type': 'promoter', 'label': 'half', 'start': 50, 'end': 150, 'strand': 1}],
                'kept': [(0, 100, 0)]}
    assert annotation.compose(backbone, [], 'A' * 100) == [] or \
        'half' not in labels(annotation.compose(backbone, [], 'A' * 100))


def test_an_insert_brings_only_its_own_features():
    """
    The second real bug: each part dragged in its SOURCE PLASMID's backbone
    (SmR, ori, primer sites), offset by its position. Only what is inside the
    fragment may come.
    """
    fragment_features = [{'type': 'CDS', 'label': 'tRFP', 'start': 10, 'end': 400, 'strand': 1}]
    donor_backbone = [{'type': 'CDS', 'label': 'SmR (donor)', 'start': 900, 'end': 1200, 'strand': 1}]
    insert = insert_of(features=fragment_features + donor_backbone)
    found = annotation.compose(backbone_with_lacz(), [insert], 'A' * 1200)
    assert 'tRFP' in labels(found)
    assert 'SmR (donor)' not in labels(found), "a donor's backbone is not in the fragment"


def test_an_inserts_features_are_placed_where_the_insert_is():
    insert = insert_of(features=[{'type': 'CDS', 'label': 'tRFP', 'start': 10, 'end': 400, 'strand': 1}])
    found = annotation.compose(backbone_with_lacz(), [insert], 'A' * 1200)
    trfp = next(f for f in found if f['label'] == 'tRFP')
    assert (trfp['start'], trfp['end']) == (110, 500), 'fragment 10..400 placed at 100'


def test_a_reversed_insert_has_its_features_flipped():
    insert = dict(insert_of(features=[{'type': 'CDS', 'label': 'tRFP', 'start': 0, 'end': 100,
                                       'strand': 1}]), strand=-1)
    found = annotation.compose(backbone_with_lacz(), [insert], 'A' * 1200)
    trfp = next(f for f in found if f['label'] == 'tRFP')
    assert trfp['strand'] == -1
    assert (trfp['start'], trfp['end']) == (500, 600), 'last 100 bp of a 500 bp insert at 100'


def test_nothing_is_annotated_past_the_end_of_the_sequence():
    """130 features in the real library run past the end of their own construct."""
    backbone = {'features': [{'type': 'CDS', 'label': 'off the end', 'start': 0, 'end': 100,
                              'strand': 1}],
                'kept': [(0, 100, 5000)]}
    assert annotation.compose(backbone, [], 'A' * 200) == []


def test_a_feature_is_not_repeated():
    """298 features in the real library are repeats of a label already present."""
    twice = [{'type': 'CDS', 'label': 'SmR', 'start': 10, 'end': 40, 'strand': 1},
             {'type': 'CDS', 'label': 'SmR', 'start': 10, 'end': 40, 'strand': 1}]
    backbone = {'features': twice, 'kept': [(0, 100, 0)]}
    found = [f for f in annotation.compose(backbone, [], 'A' * 100) if f['label'] == 'SmR']
    assert len(found) == 1


def test_feature_types_are_one_spelling():
    """The old data holds Misc._feature, MIsc._Feature and misc_feature for one thing."""
    assert annotation.normalise_type('Misc._feature') == 'misc_feature'
    assert annotation.normalise_type('MIsc._Feature') == 'misc_feature'
    assert annotation.normalise_type('Promoter') == 'promoter'
    assert annotation.normalise_type(None) == 'misc_feature'


def test_the_junction_overhang_is_marked():
    found = annotation.compose(backbone_with_lacz(), [insert_of()], 'A' * 1200)
    assert any('GGAG junction' in f['label'] for f in found)


def test_remaining_type_iis_sites_are_derived_from_the_sequence():
    """
    Never carried over: a construct claiming sites it has lost is how the old
    tool mis-read its own records.
    """
    sequence = 'A' * 50 + 'GGTCTC' + 'A' * 50
    found = annotation.compose({'features': [], 'kept': []}, [], sequence, circular=False)
    sites = [f for f in found if f['label'] == 'BsaI site']
    assert len(sites) == 1 and sites[0]['start'] == 50


def test_the_audit_names_what_is_wrong_with_an_existing_record():
    stored = [{'type': 'CDS', 'label': 'SmR', 'start': 10, 'end': 40},
              {'type': 'CDS', 'label': 'SmR', 'start': 500, 'end': 530},
              {'type': 'rep_origin', 'label': 'ori', 'start': 900, 'end': 1200}]
    report = annotation.audit(stored, length=100)
    assert report['past_end'] == 2
    assert report['furthest'] == 1200
    assert report['repeated'] == 1
    assert 'SmR' in report['repeated_labels']
