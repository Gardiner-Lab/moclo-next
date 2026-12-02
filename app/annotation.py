"""
What an assembled plasmid is annotated with.

The rule, in the lab's words: **the inserts plus the existing backbone, minus
what was removed.** An annotation describes sequence that is there. If the
cloning cut the backbone's lacZ out and put a transcription unit in its place,
the construct has no lacZ — and must not say it has.

The old tool got this wrong in three ways at once, and the damage is on real
records (11 constructs in this library carry 565 features, 130 of which run
past the end of their own sequence and 298 of which repeat a label):

  1. `_adjust_feature_position` SHIFTED the backbone's features by the length
     the insert added, but never dropped the ones lying inside the region the
     enzyme removed. lacZ survived its own excision.
  2. every part dragged in its SOURCE PLASMID's features — SmR, ori, pMB1,
     primer sites — offset by the part's position in the cassette, so a
     three-part unit carried three copies of its donors' backbones.
  3. nothing was clipped to the final sequence, de-duplicated, or
     case-normalised.

All three come from the same missing idea: a feature does not move, it either
*survives* into the new sequence or it does not. So there is one primitive
here — `surviving()`, which takes a source's features and the span of that
source which is kept, and returns the features that lie in it, remapped to
where that span now sits. Everything else is built from it.

The part-level half of the fix lives in the schema: a part keeps its source
plasmid's annotation for download, sizes and test digests, and separately the
annotation inside its own fragment. Assembly reads only the second. That is
what stops (2) from ever coming back.
"""

from typing import Dict, Iterable, List, Optional

from app import grammar

# Feature types normalised to one spelling: the old data holds 'Misc._feature',
# 'MIsc._Feature' and 'misc_feature' for the same thing (MoClo 1.24.2 matched
# types case- and punctuation-insensitively for this reason).
def normalise_type(kind: Optional[str]) -> str:
    cleaned = (kind or 'misc_feature').strip().replace(' ', '_').replace('.', '').lower()
    return cleaned or 'misc_feature'


def label_of(feature: dict) -> str:
    qualifiers = feature.get('qualifiers') or {}
    return str(feature.get('label') or feature.get('name') or qualifiers.get('label') or '').strip()


def surviving(features: Iterable[dict], keep_from: int, keep_to: int, place_at: int,
              strand: int = 1, source: Optional[str] = None) -> List[dict]:
    """
    The features of one source that survive into a new sequence.

    `keep_from`..`keep_to` is the span of the source that is kept (half-open, in
    the source's own coordinates); `place_at` is where that span starts in the
    new sequence. A feature survives only if it lies WHOLLY inside the kept
    span: a promoter half cut away is not a promoter, and clipping it to the cut
    would be a quiet lie about where it ends.

    `strand` -1 means the span goes in reversed, so the features are flipped.
    """
    kept = []
    width = keep_to - keep_from
    for feature in features:
        start, end = feature.get('start'), feature.get('end')
        if start is None or end is None:
            continue
        start, end = int(start), int(end)
        if end < start:
            start, end = end, start
        if start < keep_from or end > keep_to:
            continue                                   # removed, or only partly kept
        if strand >= 0:
            new_start = place_at + (start - keep_from)
            new_end = place_at + (end - keep_from)
            new_strand = int(feature.get('strand') or 1)
        else:
            new_start = place_at + (keep_to - end)
            new_end = place_at + (keep_to - start)
            new_strand = -int(feature.get('strand') or 1)
        kept.append({'type': normalise_type(feature.get('type')),
                     'label': label_of(feature),
                     'start': new_start, 'end': new_end, 'strand': new_strand,
                     'source': source or feature.get('source') or ''})
    return kept


def tidy(features: List[dict], length: int) -> List[dict]:
    """
    What may be written: inside the sequence, each feature once, in order.

    A feature outside the sequence is dropped rather than clipped — it is
    evidence of a composition bug, and keeping a shortened version of it hides
    the bug instead of showing it.
    """
    seen = set()
    kept = []
    for feature in sorted(features, key=lambda f: (f['start'], f['end'], f['label'])):
        if feature['start'] < 0 or feature['end'] > length or feature['end'] <= feature['start']:
            continue
        key = (feature['label'].casefold(), feature['type'], feature['start'], feature['end'],
               feature['strand'])
        if key in seen:
            continue
        seen.add(key)
        kept.append(feature)
    return kept


def junctions(places: List[dict]) -> List[dict]:
    """
    The overhang each join was made on, marked where it is. Four bases that say
    which two parts met there: the thing you look for when a construct
    sequences wrong.
    """
    marks = []
    for place in places:
        overhang = grammar.clean(place.get('overhang') or '')
        if not overhang or place.get('at') is None:
            continue
        marks.append({'type': 'misc_feature', 'label': f'{overhang} junction: {place.get("between", "")}'.strip(),
                      'start': int(place['at']), 'end': int(place['at']) + len(overhang),
                      'strand': 1, 'source': 'junction'})
    return marks


def sites(sequence: str, circular: bool = True) -> List[dict]:
    """
    The Type IIS sites the construct still has — what the NEXT level will cut.
    Derived from the sequence every time, never carried over from a source,
    because carrying them over is how a construct came to claim sites it had
    already lost.
    """
    marks = []
    for enzyme in grammar.ENZYMES:
        for site in grammar.sites(sequence, enzyme, circular=circular):
            start = site['at']
            marks.append({'type': 'misc_feature', 'label': f'{enzyme} site',
                          'start': start, 'end': start + len(grammar.ENZYMES[enzyme]['site']),
                          'strand': 1 if site['strand'] == '+' else -1, 'source': 'derived'})
    return marks


def compose(backbone: dict, inserts: List[dict], sequence: str, circular: bool = True) -> List[dict]:
    """
    An assembled plasmid's annotation: the inserts, plus the backbone minus what
    was removed, plus what can be derived from the sequence itself.

    backbone: {'features', 'kept': [(from, to, at)], ...} — the spans of the
        backbone that are still in the construct, and where each one now sits.
        The span the enzyme released is simply absent from `kept`, which is why
        its lacZ cannot come along.
    inserts:  [{'features', 'from', 'to', 'at', 'strand', 'name', 'overhang'}] —
        each insert's own FRAGMENT features (never its source plasmid's), the
        span of the fragment that went in, and where it sits.
    """
    length = len(grammar.clean(sequence))
    found: List[dict] = []
    for keep_from, keep_to, place_at in backbone.get('kept', []):
        found += surviving(backbone.get('features') or [], keep_from, keep_to, place_at,
                           source='backbone')
    places = []
    for insert in inserts:
        found += surviving(insert.get('features') or [], int(insert.get('from', 0)),
                           int(insert.get('to', 0)), int(insert.get('at', 0)),
                           strand=int(insert.get('strand') or 1),
                           source=insert.get('name') or 'insert')
        name = insert.get('name') or 'insert'
        found.append({'type': normalise_type(insert.get('type') or 'misc_feature'), 'label': name,
                      'start': int(insert.get('at', 0)),
                      'end': int(insert.get('at', 0)) + (int(insert.get('to', 0)) - int(insert.get('from', 0))),
                      'strand': int(insert.get('strand') or 1), 'source': 'insert'})
        places.append({'at': insert.get('at'), 'overhang': insert.get('overhang'), 'between': name})
    found += junctions(places)
    found += sites(sequence, circular=circular)
    return tidy(found, length)


def audit(features: Iterable[dict], length: int) -> Dict[str, object]:
    """
    What is wrong with an annotation as it stands — used on the records the old
    tool already wrote, so a library can be checked before it is trusted.
    """
    from collections import Counter
    features = list(features)
    past_end = [f for f in features if (f.get('end') or 0) > length]
    labels = Counter(label_of(f) or normalise_type(f.get('type')) for f in features)
    repeated = {name: n for name, n in labels.items() if n > 1}
    exact = Counter((label_of(f), f.get('start'), f.get('end')) for f in features)
    return {'features': len(features), 'length': length,
            'past_end': len(past_end),
            'past_end_labels': sorted({label_of(f) for f in past_end})[:12],
            'furthest': max((f.get('end') or 0) for f in features) if features else 0,
            'repeated': sum(n - 1 for n in repeated.values()),
            'repeated_labels': sorted(repeated, key=lambda k: -repeated[k])[:12],
            'duplicates': sum(n - 1 for n in exact.values() if n > 1),
            'types': sorted({str(f.get('type')) for f in features})}
