"""
Reading a plasmid file in, and writing one out.

GenBank through Biopython, which the suite already standardises on — writing a
fourth GenBank parser into this repository is exactly the duplication the
rebuild exists to remove.

SnapGene (.dna) is deliberately NOT implemented here. There are already two
copies of that reader in the suite — the Sequence Editor's `dnakit/snapgene.py`
and MoClo's `app/services/snapgene.py`, whose docstring asks whoever reads it to
"keep the two copies identical". A third copy would make it worse. It belongs in
one place both tools import; until that exists, a .dna file is answered with a
message saying to export it as GenBank or add it through the editor.
"""

import io
from typing import Dict, List

GENBANK = ('.gb', '.gbk', '.genbank', '.ape')
SNAPGENE = ('.dna',)
MAX_BYTES = 30 * 1024 * 1024


class Unreadable(Exception):
    """The file could not be read, and this says why in the words a person needs."""


def accepted(filename: str) -> bool:
    return (filename or '').lower().endswith(GENBANK + SNAPGENE)


def read_plasmid(filename: str, data: bytes) -> Dict[str, object]:
    """
    A plasmid from a file: {'name', 'sequence', 'circular', 'features'}.
    Features keep the coordinates the file gives; what survives an assembly is
    decided later, by annotation.py, and never here.
    """
    lower = (filename or '').lower()
    if lower.endswith(SNAPGENE):
        raise Unreadable(
            'SnapGene files are not read here yet. The suite already has two copies of that '
            'reader and this module will not add a third: export the plasmid as GenBank, or add '
            'it in the Sequence Editor and attach it from there.')
    if not lower.endswith(GENBANK):
        raise Unreadable('The file must be GenBank (.gb, .gbk)')
    if len(data) > MAX_BYTES:
        raise Unreadable(f'The file is larger than {MAX_BYTES // (1024 * 1024)} MB')
    try:
        from Bio import SeqIO
    except ImportError as exc:                                  # pragma: no cover
        raise Unreadable('Biopython is not installed in this image') from exc
    try:
        text = data.decode('utf-8', 'replace')
        record = SeqIO.read(io.StringIO(text), 'genbank')
    except Exception as exc:
        raise Unreadable(f'That is not a GenBank file this reader understands ({exc})') from exc
    sequence = str(record.seq).upper()
    if not sequence:
        raise Unreadable('The file has no sequence in it')
    topology = (record.annotations or {}).get('topology', '')
    name = (record.name or '').strip() or (record.id or '').strip() or 'unnamed plasmid'
    return {'name': name, 'sequence': sequence,
            'circular': str(topology).lower() != 'linear',
            'features': _features_of(record)}


def _features_of(record) -> List[dict]:
    found = []
    for feature in record.features:
        if feature.location is None:
            continue
        qualifiers = feature.qualifiers or {}
        label = ''
        for key in ('label', 'gene', 'product', 'note', 'standard_name'):
            if qualifiers.get(key):
                label = str(qualifiers[key][0])
                break
        found.append({'type': str(feature.type or 'misc_feature'), 'label': label,
                      'start': int(feature.location.start), 'end': int(feature.location.end),
                      'strand': int(feature.location.strand or 1)})
    return found


# ---------------------------------------------------------------------------
# Writing a plasmid out
# ---------------------------------------------------------------------------

def genbank(name: str, sequence: str, circular: bool, features: List[dict],
            description: str = '') -> str:
    """
    The plasmid as GenBank: the whole plasmid, annotated, not the fragment.

    A download has to be the plasmid, because what people do with it next is a
    test digest, a sequencing primer or a map — none of which can be done with
    the released fragment plus 15 bp of synthetic flanks, which is what the old
    tool handed out.
    """
    sequence = ''.join(c for c in (sequence or '') if c.isalpha()).upper()
    lines = [f'LOCUS       {_locus(name):<24}{len(sequence):>7} bp    DNA     '
             f'{"circular" if circular else "linear  "} SYN 01-JAN-1980']
    if description:
        lines.append(f'DEFINITION  {description}')
    lines.append(f'ACCESSION   {_locus(name)}')
    lines.append('KEYWORDS    .')
    lines.append('FEATURES             Location/Qualifiers')
    for feature in sorted(features, key=lambda f: (f.get('start') or 0, f.get('end') or 0)):
        start = int(feature.get('start') or 0) + 1                      # GenBank is 1-based
        end = int(feature.get('end') or 0)
        if end < start:
            continue
        span = f'{start}..{end}'
        if int(feature.get('strand') or 1) < 0:
            span = f'complement({span})'
        kind = str(feature.get('type') or 'misc_feature')[:15]
        lines.append(f'     {kind:<16}{span}')
        label = str(feature.get('label') or '').replace('"', "'")
        if label:
            lines.append(f'                     /label="{label}"')
        if feature.get('source'):
            lines.append(f'                     /note="from the {feature["source"]}"')
    lines.append('ORIGIN')
    for block in range(0, len(sequence), 60):
        chunk = sequence[block:block + 60].lower()
        groups = ' '.join(chunk[i:i + 10] for i in range(0, len(chunk), 10))
        lines.append(f'{block + 1:>9} {groups}')
    lines.append('//')
    return '\n'.join(lines) + '\n'


def _locus(name: str) -> str:
    """A LOCUS name: no spaces, which some readers cannot cope with."""
    cleaned = ''.join(c if c.isalnum() or c in '-_' else '_' for c in (name or 'plasmid'))
    return cleaned[:24] or 'plasmid'


def fasta(name: str, sequence: str) -> str:
    sequence = ''.join(c for c in (sequence or '') if c.isalpha()).upper()
    body = '\n'.join(sequence[i:i + 70] for i in range(0, len(sequence), 70))
    return f'>{name}\n{body}\n'
