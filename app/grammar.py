"""
The MoClo grammar: one table of the rules, in one place.

The old tool spread these rules over three services — validation.py (518
lines), compatibility.py (331) and backbone_compatibility.py (429) — which each
knew a little about enzymes, levels and overhangs and disagreed at the edges.
Every rule the cloning actually turns on lives here instead, as data where it
can be data:

    ENZYMES      recognition sequence, and how far past it the 4 bp overhang is
    LEVELS       which enzyme cuts a level out, and which must NOT appear inside it
    PART_TYPES   what a part is for, and which level it belongs to

The one invariant everything else rests on, learned the hard way (MoClo 1.25.1,
suite 2.74.0): **a part is the fragment its enzyme releases, overhangs
included** — not the plasmid it was carried in. So a part's sequence starts
with its 5' overhang and ends with its 3' overhang, and `holds_its_overhangs`
is checked on every write rather than at upload time only. That is what found
the Guide Designer's L0 modules declaring the guide oligo's overhangs instead of
the array's fusion sites.
"""

from typing import Dict, List, Optional, Tuple

OVERHANG_LENGTH = 4

# Recognition sequence, and the nucleotides between it and the overhang on the top strand.
ENZYMES: Dict[str, dict] = {
    'BsaI':  {'site': 'GGTCTC', 'spacer': 1, 'also': ()},
    'BsmBI': {'site': 'CGTCTC', 'spacer': 1, 'also': ('Esp3I',)},
    'BpiI':  {'site': 'GAAGAC', 'spacer': 2, 'also': ('BbsI',)},
}

# A level is cut out by `enzyme`; `forbids` are the sites that must not appear
# inside it, or the next reaction up cuts the part to pieces. A Level 1 unit is
# checked for BpiI only: BsaI sites are what release it, so its own flanks have
# them by construction.
LEVELS: Dict[str, dict] = {
    '0': {'enzyme': 'BpiI',  'forbids': ('BsaI',),  'name': 'Level 0 — a part'},
    '1': {'enzyme': 'BsaI',  'forbids': ('BpiI',),  'name': 'Level 1 — a transcription unit'},
    '2': {'enzyme': 'BpiI',  'forbids': ('BsaI',),  'name': 'Level 2 — a multigene construct'},
    'M': {'enzyme': 'BsmBI', 'forbids': (),         'name': 'Level M'},
}

PART_TYPES: Dict[str, dict] = {
    'NonCodingPromoter':   {'level': '0', 'label': 'Promoter',    'colour': '#6b7a1e'},
    'Coding':              {'level': '0', 'label': 'Coding',      'colour': '#2a7480'},
    'NonCodingTerminator': {'level': '0', 'label': 'Terminator',  'colour': '#b42318'},
    'NonCodingIntron':     {'level': '0', 'label': 'Intron',      'colour': '#93680e'},
    'NonCodingOther':      {'level': '0', 'label': 'Other',       'colour': '#6f665c'},
    'ExpressionCassette':  {'level': '1', 'label': 'Transcription unit', 'colour': '#7a4a8f'},
}

_COMPLEMENT = str.maketrans('ACGTacgtNn', 'TGCAtgcaNn')


def reverse_complement(sequence: str) -> str:
    return (sequence or '').translate(_COMPLEMENT)[::-1]


def clean(sequence: str) -> str:
    """A sequence as the rules see it: letters only, upper case."""
    return ''.join(c for c in (sequence or '') if c.isalpha()).upper()


def is_dna(sequence: str) -> bool:
    return bool(sequence) and set(clean(sequence)) <= set('ACGTN')


def is_overhang(overhang: str) -> bool:
    return len(clean(overhang)) == OVERHANG_LENGTH and is_dna(overhang)


def label(part_type: Optional[str]) -> str:
    return PART_TYPES.get(part_type or '', {}).get('label') or (part_type or 'Part')


def colour(part_type: Optional[str]) -> str:
    return PART_TYPES.get(part_type or '', {}).get('colour', '#6f665c')


def level_of(part_type: Optional[str], stored: Optional[str] = None) -> str:
    """The level a record is at: what it says, else what its type implies."""
    said = (stored or '').strip().upper().replace('LEVEL', '').strip()
    if said in LEVELS:
        return said
    return PART_TYPES.get(part_type or '', {}).get('level', '0')


def enzyme_for(level: str) -> Optional[str]:
    return LEVELS.get(level, {}).get('enzyme')


def level_for_enzyme(enzyme: Optional[str]) -> Optional[str]:
    """The level an enzyme cuts out: BsaI a Level 1 unit, BpiI a Level 0 part or Level 2."""
    return next((level for level, info in LEVELS.items() if info['enzyme'] == enzyme), None)


def slot(sequence: str, enzyme: Optional[str] = None) -> Optional[dict]:
    """
    An acceptor's cloning slot: the window digestion cuts out, and the two 4 bp
    scars the backbone keeps.

    An acceptor's geometry is the mirror of a part's. A part sits between two
    sites pointing INWARD at it, so `released_fragment` takes a forward site
    and the reverse site after it. An acceptor carries, per slot, a REVERSE
    site upstream and a FORWARD site downstream, both pointing outward at the
    stuffer between them — so the same search runs off the end, wraps the
    origin and hands back the retained backbone with its ends the wrong way
    round. Asking `released_fragment` what a backbone releases returns
    CGCT..GGAG where the insert must present GGAG..CGCT.

    So the scars are read here instead: they lie OUTSIDE the two recognition
    motifs, and they are what the insert's own overhangs must equal. Returns
    {'enzyme', 'overhang_5prime', 'overhang_3prime', 'excise_start',
    'excise_end'}, where the window is half-open and the product of assembly is

        sequence[:excise_start] + insert_body + sequence[excise_end:]

    with each scar present exactly once.
    """
    seq = clean(sequence)
    for name in ([enzyme] if enzyme else list(ENZYMES)):
        spacer = ENZYMES[name]['spacer']
        length = len(ENZYMES[name]['site'])
        found = sites(seq, name)
        for upstream, downstream in zip(found, found[1:]):
            if upstream['strand'] != '-' or downstream['strand'] != '+':
                continue
            five_at = upstream['at'] - spacer - OVERHANG_LENGTH
            three_at = downstream['at'] + length + spacer
            if five_at < 0 or three_at + OVERHANG_LENGTH > len(seq):
                continue
            five = seq[five_at:five_at + OVERHANG_LENGTH]
            three = seq[three_at:three_at + OVERHANG_LENGTH]
            if len(five) != OVERHANG_LENGTH or len(three) != OVERHANG_LENGTH:
                continue
            return {'enzyme': name, 'overhang_5prime': five, 'overhang_3prime': three,
                    'excise_start': five_at + OVERHANG_LENGTH, 'excise_end': three_at}
    return None


def acceptor_level(sequence: str) -> Optional[str]:
    """
    What level of insert a backbone takes, read from the backbone itself.

    An acceptor is named for what it receives: one whose sites are BsaI accepts Level 1
    transcription units, one whose sites are BpiI accepts Level 2. The old `backbones`
    table has a `level` column and it is NULL for every backbone in this library, so
    taking it at face value labelled every acceptor "Level 0" — including the L2 ones.
    Deriving it from the sequence is both correct and in keeping with the rest: a
    construct's Type IIS sites are re-derived every time too, never carried.
    """
    found = {enzyme for enzyme in ENZYMES if len(sites(sequence, enzyme, circular=True)) >= 2}
    if found == {'BsaI'}:
        return '1'
    if found == {'BpiI'}:
        return '2'
    if found == {'BsmBI'}:
        return 'M'
    return None


# ---------------------------------------------------------------------------
# Sites
# ---------------------------------------------------------------------------

def sites(sequence: str, enzyme: str, circular: bool = False) -> List[dict]:
    """
    Every site of this enzyme, on both strands: {'at', 'strand', 'overhang'}.
    `at` is where the recognition sequence starts; `overhang` is the 4 bp it
    would leave, read on the top strand.
    """
    seq = clean(sequence)
    site = ENZYMES[enzyme]['site']
    spacer = ENZYMES[enzyme]['spacer']
    search = seq + seq[:len(site) + spacer + OVERHANG_LENGTH] if circular and seq else seq
    found = []
    for strand, pattern in (('+', site), ('-', reverse_complement(site))):
        start = 0
        while True:
            at = search.find(pattern, start)
            if at < 0:
                break
            start = at + 1
            if at >= len(seq):
                break
            if strand == '+':
                cut = at + len(site) + spacer
                overhang = search[cut:cut + OVERHANG_LENGTH]
            else:
                cut = at - spacer - OVERHANG_LENGTH
                overhang = search[cut:cut + OVERHANG_LENGTH] if cut >= 0 else ''
            if len(overhang) == OVERHANG_LENGTH:
                found.append({'at': at, 'strand': strand, 'overhang': overhang, 'enzyme': enzyme})
    return sorted(found, key=lambda s: s['at'])


def site_counts(sequence: str, circular: bool = False) -> Dict[str, int]:
    return {name: len(sites(sequence, name, circular)) for name in ENZYMES}


def released_fragment(sequence: str, enzyme: str, circular: bool = True) -> Optional[dict]:
    """
    What this enzyme cuts OUT of the sequence: the fragment between the first
    pair of sites pointing at each other, with its overhangs at both ends.
    Returns {'sequence', 'overhang_5prime', 'overhang_3prime'}, or None when
    there is no such pair.

    This is the one definition of a part, shared by upload, validation and the
    diagrams, and the reason a plasmid stored as a part is a bug rather than a
    matter of taste.
    """
    seq = clean(sequence)
    found = sites(seq, enzyme, circular=circular)
    forward = [s for s in found if s['strand'] == '+']
    reverse = [s for s in found if s['strand'] == '-']
    if not forward or not reverse:
        return None
    spacer = ENZYMES[enzyme]['spacer']
    site_len = len(ENZYMES[enzyme]['site'])
    left = forward[0]
    start = left['at'] + site_len + spacer
    after = [s for s in reverse if s['at'] > left['at']]
    right = after[0] if after else (reverse[0] if circular else None)
    if right is None:
        return None
    end = right['at'] - spacer
    if end > start:
        fragment = seq[start:end]
    elif circular:
        fragment = seq[start:] + seq[:max(end, 0)]
    else:
        return None
    if len(fragment) < 2 * OVERHANG_LENGTH:
        return None
    return {'sequence': fragment,
            'overhang_5prime': fragment[:OVERHANG_LENGTH],
            'overhang_3prime': fragment[-OVERHANG_LENGTH:]}


# ---------------------------------------------------------------------------
# What may be stored, and what may be joined
# ---------------------------------------------------------------------------

def holds_its_overhangs(sequence: str, five: str, three: str) -> bool:
    """A part's sequence begins with its 5' overhang and ends with its 3'."""
    seq, five, three = clean(sequence), clean(five), clean(three)
    return bool(seq) and seq.startswith(five) and seq.endswith(three)


def problems(record: dict) -> List[str]:
    """
    Everything wrong with a part, in the words a person needs. Empty means it may
    be written. This runs on EVERY write in the rebuilt module, not only on
    upload: that is what caught the parts that held a whole plasmid.
    """
    found = []
    sequence = clean(record.get('sequence'))
    five = clean(record.get('overhang_5prime'))
    three = clean(record.get('overhang_3prime'))
    if not is_dna(sequence):
        found.append('The sequence has letters that are not DNA')
    for name, value in (("5'", five), ("3'", three)):
        if not is_overhang(value):
            found.append(f'The {name} overhang is not four bases of DNA')
    if sequence and is_overhang(five) and is_overhang(three) \
            and not holds_its_overhangs(sequence, five, three):
        found.append(f"The sequence does not start with {five} and end with {three}. A part is the "
                     f'fragment its enzyme releases, overhangs included — not the plasmid carrying it')
    level = level_of(record.get('part_type'), record.get('level'))
    for forbidden in LEVELS.get(level, {}).get('forbids', ()):
        n = len(sites(sequence, forbidden))
        if n:
            found.append(f'{n} internal {forbidden} site{"s" if n > 1 else ""}: the next assembly '
                         f'would cut this part to pieces')
    return found


def joins(left: dict, right: dict) -> bool:
    """left's 3' overhang is right's 5': they ligate in that order."""
    return bool(clean(left.get('overhang_3prime'))) \
        and clean(left.get('overhang_3prime')) == clean(right.get('overhang_5prime'))


def order(records: List[dict]) -> Optional[List[dict]]:
    """
    The one order these records assemble in, or None when they do not make a
    single chain. Overhangs are unique in a MoClo reaction, so the chain is
    found by following them rather than by trying permutations.
    """
    if not records:
        return None
    by_five = {}
    for r in records:
        by_five.setdefault(clean(r.get('overhang_5prime')), []).append(r)
    if any(len(v) > 1 for v in by_five.values()):
        return None                                    # two parts start the same way
    threes = {clean(r.get('overhang_3prime')) for r in records}
    starts = [r for r in records if clean(r.get('overhang_5prime')) not in threes]
    if len(starts) != 1:
        return None                                    # no single beginning (or a closed circle)
    chain = [starts[0]]
    while True:
        nxt = by_five.get(clean(chain[-1].get('overhang_3prime')), [])
        if not nxt or nxt[0] in chain:
            break
        chain.append(nxt[0])
    return chain if len(chain) == len(records) else None


def gaps(records: List[dict]) -> List[Tuple[str, str]]:
    """Where a chain breaks: the overhang pairs that do not meet."""
    chain = order(records)
    if chain:
        return []
    broken = []
    threes = {clean(r.get('overhang_3prime')): r for r in records}
    for r in records:
        five = clean(r.get('overhang_5prime'))
        if five not in threes:
            broken.append((five, r.get('name', '')))
    return broken


def accepts(backbone: dict, insert: dict) -> bool:
    """A backbone takes an insert when the overhangs its enzyme leaves match the insert's."""
    five = clean(backbone.get('overhang_5prime'))
    three = clean(backbone.get('overhang_3prime'))
    if not (five and three):
        return False
    return five == clean(insert.get('overhang_5prime')) and three == clean(insert.get('overhang_3prime'))
