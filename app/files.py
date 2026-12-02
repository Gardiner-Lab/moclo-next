"""
Plasmid files in and out — through `dnakit`, which does the work.

There is no file format code in this module. `dnakit.seqio.read_sequences` reads
GenBank, FASTA and SnapGene (sniffing the format, not trusting the extension),
and `write_genbank` / `write_snapgene` / `write_fasta` write them back. dnakit's
document is `{'name', 'sequence', 'circular', 'features', ...}`, which is the
shape this module wanted anyway.

What this file is for is the two things dnakit should NOT decide: which formats
MoClo accepts, and what a person is told when a file cannot be used. Everything
else here is a few lines of adaptation.

Earlier versions of this module carried a hand-written GenBank writer and a
Biopython reader, and refused .dna with a message, because the suite had two
hand-synchronised copies of the SnapGene reader and a third would have made it
worse. dnakit being its own package deleted all of that — and .dna now simply
works, including writing it, which Biopython cannot do at all.
"""

from typing import Dict, List

GENBANK = ('.gb', '.gbk', '.genbank', '.ape')
SNAPGENE = ('.dna',)
FASTA = ('.fa', '.fasta', '.fna', '.seq', '.txt')
ACCEPTED = GENBANK + SNAPGENE + FASTA
MAX_BYTES = 30 * 1024 * 1024


class Unreadable(Exception):
    """The file could not be used, and this says why in the words a person needs."""


def accepted(filename: str) -> bool:
    return (filename or '').lower().endswith(ACCEPTED)


def read_plasmid(filename: str, data: bytes) -> Dict[str, object]:
    """
    One plasmid from a file. A file holding several sequences is refused rather
    than having one picked for the person: which of them the part came out of is
    not this module's guess to make.
    """
    if not accepted(filename):
        raise Unreadable('The file must be GenBank (.gb, .gbk), SnapGene (.dna) or FASTA')
    if len(data) > MAX_BYTES:
        raise Unreadable(f'The file is larger than {MAX_BYTES // (1024 * 1024)} MB')
    try:
        from dnakit import seqio
    except ImportError as exc:                                  # pragma: no cover
        raise Unreadable('dnakit is not installed in this image') from exc
    try:
        found = seqio.read_sequences(data, filename)
    except Exception as exc:
        raise Unreadable(f'That file could not be read ({exc})') from exc
    if not found:
        raise Unreadable('The file has no sequence in it')
    if len(found) > 1:
        raise Unreadable(f'The file holds {len(found)} sequences. Give the one plasmid this '
                         'part came out of, so which it was is on record')
    document = found[0]
    if not document.get('sequence'):
        raise Unreadable('The file has no sequence in it')
    return {'name': document.get('name') or 'unnamed plasmid',
            'sequence': str(document['sequence']).upper(),
            'circular': bool(document.get('circular')),
            'features': _features(document.get('features') or [])}


def _features(features: List[dict]) -> List[dict]:
    """
    dnakit's features in the shape this module's annotation code uses. Its `name`
    is the label; its id, colour and qualifiers are the editor's business.
    """
    kept = []
    for feature in features:
        if feature.get('start') is None or feature.get('end') is None:
            continue
        kept.append({'type': str(feature.get('type') or 'misc_feature'),
                     'label': str(feature.get('name') or feature.get('label') or ''),
                     'start': int(feature['start']), 'end': int(feature['end']),
                     'strand': int(feature.get('strand') or 1)})
    return kept


def _document(name: str, sequence: str, circular: bool, features: List[dict],
              description: str = '') -> dict:
    """A dnakit document from this module's records."""
    from dnakit import model
    return model.make_document(
        name, ''.join(c for c in (sequence or '') if c.isalpha()).upper(), circular,
        [{'name': f.get('label') or f.get('type') or '', 'type': f.get('type') or 'misc_feature',
          'start': int(f.get('start') or 0), 'end': int(f.get('end') or 0),
          'strand': int(f.get('strand') or 1)} for f in features],
        description)


def genbank(name: str, sequence: str, circular: bool, features: List[dict],
            description: str = '') -> str:
    """
    The plasmid as GenBank: the whole plasmid, annotated — not the fragment.

    A download has to be the plasmid, because what people do with it next is a
    test digest, a sequencing primer or a map, none of which can be done with the
    released fragment plus 15 bp of synthetic flanks, which is what the old tool
    handed out.
    """
    from dnakit import seqio
    return seqio.write_genbank(_document(name, sequence, circular, features, description))


def snapgene(name: str, sequence: str, circular: bool, features: List[dict],
             description: str = '') -> bytes:
    """The plasmid as a SnapGene .dna file, which is what most people here open."""
    from dnakit import seqio
    return seqio.write_snapgene(_document(name, sequence, circular, features, description))


def fasta(name: str, sequence: str) -> str:
    from dnakit import seqio
    return seqio.write_fasta(_document(name, sequence, False, []))
