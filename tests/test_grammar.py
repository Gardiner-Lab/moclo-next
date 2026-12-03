"""
The grammar's rules, tested where they are: one file instead of three services.

These are the cases the suite learned the hard way, kept as tests so a rebuild
cannot lose them again.
"""

from app import grammar

BSA = 'GGTCTC'
BSA_RC = 'GAGACC'


def site(overhang, body, tail_overhang):
    """A fragment flanked by BsaI sites pointing inwards, as a part is carried in a plasmid."""
    return f'AAAA{BSA}A{overhang}{body}{tail_overhang}T{BSA_RC}AAAA'


def test_released_fragment_is_the_part_not_the_plasmid():
    plasmid = site('GGAG', 'ATGAAACCCGGG', 'CGCT')
    released = grammar.released_fragment(plasmid, 'BsaI')
    assert released['overhang_5prime'] == 'GGAG'
    assert released['overhang_3prime'] == 'CGCT'
    assert released['sequence'] == 'GGAGATGAAACCCGGGCGCT'
    assert len(released['sequence']) < len(plasmid)


def test_a_part_must_hold_its_own_overhangs():
    good = {'sequence': 'GGAGATGAAACGCT', 'overhang_5prime': 'GGAG', 'overhang_3prime': 'CGCT',
            'part_type': 'Coding'}
    assert grammar.problems(good) == []
    # The bug suite 2.74.0 repaired: the whole plasmid stored as the part.
    bad = dict(good, sequence=site('GGAG', 'ATGAAAC', 'CGCT'))
    assert any('does not start with GGAG' in p for p in grammar.problems(bad))


def test_guide_module_overhangs_are_the_arrays_not_the_oligos():
    """MoClo 1.25.1: a guide module declared the guide oligo's overhangs (TGCA/AAAC)."""
    module = {'sequence': 'GGAGTTTTAGAGCTAGAAATAGCAAGCGCT', 'overhang_5prime': 'TGCA',
              'overhang_3prime': 'AAAC', 'part_type': 'NonCodingOther'}
    assert grammar.problems(module), 'overhangs that are not on the sequence must be refused'


def test_level_1_is_checked_for_bpii_only():
    unit = {'sequence': 'GGAG' + 'A' * 40 + 'CGCT', 'overhang_5prime': 'GGAG',
            'overhang_3prime': 'CGCT', 'part_type': 'ExpressionCassette'}
    assert grammar.problems(unit) == []
    with_bsai = dict(unit, sequence='GGAG' + 'A' * 10 + BSA + 'A' * 24 + 'CGCT')
    assert grammar.problems(with_bsai) == [], 'a BsaI site is what releases a Level 1 unit'
    with_bpii = dict(unit, sequence='GGAG' + 'A' * 10 + 'GAAGAC' + 'A' * 24 + 'CGCT')
    assert any('BpiI' in p for p in grammar.problems(with_bpii))


def test_level_0_refuses_an_internal_bsai_site():
    part = {'sequence': 'GGAG' + 'A' * 8 + BSA + 'A' * 8 + 'CGCT', 'overhang_5prime': 'GGAG',
            'overhang_3prime': 'CGCT', 'part_type': 'Coding'}
    assert any('BsaI' in p for p in grammar.problems(part))


def test_sites_are_found_on_both_strands():
    counts = grammar.site_counts(f'AAA{BSA}AAA{BSA_RC}AAA')
    assert counts['BsaI'] == 2
    assert counts['BpiI'] == 0


def test_a_chain_is_found_by_following_overhangs():
    promoter = {'name': 'p', 'overhang_5prime': 'GGAG', 'overhang_3prime': 'AATG'}
    coding = {'name': 'c', 'overhang_5prime': 'AATG', 'overhang_3prime': 'GCTT'}
    terminator = {'name': 't', 'overhang_5prime': 'GCTT', 'overhang_3prime': 'CGCT'}
    assert grammar.order([terminator, promoter, coding]) == [promoter, coding, terminator]


def test_a_broken_chain_is_not_guessed_at():
    promoter = {'name': 'p', 'overhang_5prime': 'GGAG', 'overhang_3prime': 'AATG'}
    terminator = {'name': 't', 'overhang_5prime': 'GCTT', 'overhang_3prime': 'CGCT'}
    assert grammar.order([promoter, terminator]) is None
    assert grammar.gaps([promoter, terminator])


def test_a_backbone_takes_an_insert_on_matching_overhangs():
    backbone = {'overhang_5prime': 'GGAG', 'overhang_3prime': 'CGCT'}
    assert grammar.accepts(backbone, {'overhang_5prime': 'GGAG', 'overhang_3prime': 'CGCT'})
    assert not grammar.accepts(backbone, {'overhang_5prime': 'TGCC', 'overhang_3prime': 'GGGA'})


def test_level_follows_the_part_type_when_not_stated():
    assert grammar.level_of('ExpressionCassette') == '1'
    assert grammar.level_of('Coding') == '0'
    assert grammar.level_of('Coding', 'Level 2') == '2'


def test_a_backbones_level_is_what_it_accepts_read_from_its_own_sites():
    """
    Every backbone in the real library has a NULL `level` column, so trusting it
    labelled the Level 2 acceptors "Level 0". An acceptor is named for what it
    receives: BsaI sites take a Level 1 unit, BpiI sites take Level 2.
    """
    l1 = 'AAAA' + BSA + 'A' + 'GGAG' + 'TTTT' + 'CGCT' + 'T' + BSA_RC + 'AAAA'
    assert grammar.acceptor_level(l1) == '1'
    bpi, bpi_rc = 'GAAGAC', 'GTCTTC'
    l2 = 'AAAA' + bpi + 'AA' + 'TGCC' + 'TTTT' + 'GGGA' + 'TT' + bpi_rc + 'AAAA'
    assert grammar.acceptor_level(l2) == '2'
    assert grammar.acceptor_level('ACGT' * 20) is None, 'no sites, no claim about the level'


def test_an_acceptors_scars_are_read_the_right_way_round():
    """
    An acceptor's geometry mirrors a part's: the reverse site comes first, so
    released_fragment() wraps the origin and returns the retained backbone with
    its ends swapped — CGCT..GGAG where the insert must present GGAG..CGCT.
    grammar.slot() reads the scars that lie outside the two motifs instead.
    """
    acceptor = ('TTACGGCATG' + 'GGAG' + 'A' + BSA_RC + 'TGACTTGACT'
                + BSA + 'A' + 'CGCT' + 'ATGCCGTATT')
    found = grammar.slot(acceptor)
    assert found['overhang_5prime'] == 'GGAG'
    assert found['overhang_3prime'] == 'CGCT'
    assert found['enzyme'] == 'BsaI'
    # The window holds both recognition motifs and neither scar.
    window = acceptor[found['excise_start']:found['excise_end']]
    assert BSA in window and BSA_RC in window
    assert acceptor[:found['excise_start']].endswith('GGAG')
    assert acceptor[found['excise_end']:].startswith('CGCT')
    # The mirror-image reading, kept here so the difference stays visible.
    released = grammar.released_fragment(acceptor, 'BsaI', circular=True)
    assert (released['overhang_5prime'], released['overhang_3prime']) == ('CGCT', 'GGAG')


def test_a_sequence_with_no_slot_has_none():
    assert grammar.slot('ACGT' * 30) is None
