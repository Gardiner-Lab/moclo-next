"""
The linear diagram: a part, or what a unit is made of, drawn as the overhangs
that join it.

This is the drawing MoClo should keep. It is the tool's own idiom — the thing
no other module in the suite draws, and what the notebook embeds in a day's
page. The circular plasmid map is a different matter: the Sequence Editor
already draws maps, reads features and writes SnapGene files, so the rebuilt
module hands a finished construct to the editor instead of carrying 1,780 lines
of its own drawing code (visualization.py + circular_map.py + plasmid_map.py).

Inline SVG, no server-side image library: it scales, it prints, it copies into
the notebook, and it needs neither Pillow nor cairosvg in the image.
"""

from typing import List

from app import grammar

HEIGHT = 64
PAD = 8


def _escape(text: str) -> str:
    return (text or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def part(record: dict, width: int = 620) -> str:
    """One part: its body, with its overhangs standing out at either end."""
    return chain([record], width=width)


def chain(records: List[dict], width: int = 620) -> str:
    """
    Several records end to end, in assembly order, with each junction's overhang
    named between them. A junction that does not match is drawn broken, because
    a diagram that quietly joins mismatched overhangs is worse than none.
    """
    if not records:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{HEIGHT}" role="img"></svg>'
    lengths = [max(record.get('length') or 1, 1) for record in records]
    total = sum(lengths)
    usable = width - 2 * PAD
    pieces = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{HEIGHT}" '
              f'viewBox="0 0 {width} {HEIGHT}" role="img" class="tt-diagram">']
    x = PAD
    for i, record in enumerate(records):
        run = max(usable * lengths[i] / total, 26)
        colour = record.get('colour') or '#6f665c'
        name = _escape(record.get('name') or '')
        pieces.append(
            f'<rect x="{x:.1f}" y="18" width="{run:.1f}" height="26" rx="4" fill="{colour}" '
            f'fill-opacity="0.16" stroke="{colour}" stroke-width="1.5"/>')
        if run > 54:
            pieces.append(
                f'<text x="{x + run / 2:.1f}" y="35" text-anchor="middle" font-size="11" '
                f'fill="#2b2620" clip-path="inset(0)">{name[:int(run / 6.4)]}</text>')
        pieces.append(f'<title>{name} · {record.get("type_label") or ""} · {record.get("length") or 0} bp</title>')
        five = grammar.clean(record.get('overhang_5prime'))
        three = grammar.clean(record.get('overhang_3prime'))
        if i == 0 and five:
            pieces.append(_overhang(x, five, 'end'))
        if three:
            joined = i + 1 < len(records) and grammar.joins(record, records[i + 1])
            pieces.append(_overhang(x + run, three, 'join' if joined else
                                    ('end' if i + 1 == len(records) else 'broken')))
        x += run
    pieces.append('</svg>')
    return ''.join(pieces)


def _overhang(x: float, overhang: str, state: str) -> str:
    colour = {'join': '#2b8040', 'end': '#8b5a2b', 'broken': '#b42318'}[state]
    dash = ' stroke-dasharray="3 2"' if state == 'broken' else ''
    mark = f'<line x1="{x:.1f}" y1="12" x2="{x:.1f}" y2="50" stroke="{colour}" stroke-width="1.5"{dash}/>'
    text = (f'<text x="{x:.1f}" y="59" text-anchor="middle" font-size="9.5" font-family="ui-monospace, monospace" '
            f'fill="{colour}">{_escape(overhang)}</text>')
    return mark + text


def sites(sequence: str, width: int = 620, circular: bool = False) -> str:
    """Where the Type IIS sites are in a sequence — the picture behind "more than one pair"."""
    seq = grammar.clean(sequence)
    if not seq:
        return ''
    usable = width - 2 * PAD
    pieces = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="46" '
              f'viewBox="0 0 {width} 46" role="img" class="tt-diagram">',
              f'<line x1="{PAD}" y1="26" x2="{width - PAD}" y2="26" stroke="#d8d1c4" stroke-width="3"/>']
    colours = {'BsaI': '#2b8040', 'BpiI': '#3d6a96', 'BsmBI': '#7a4a8f'}
    for enzyme, colour in colours.items():
        for site in grammar.sites(seq, enzyme, circular=circular):
            x = PAD + usable * site['at'] / len(seq)
            up = site['strand'] == '+'
            pieces.append(f'<line x1="{x:.1f}" y1="{14 if up else 26}" x2="{x:.1f}" y2="{26 if up else 38}" '
                          f'stroke="{colour}" stroke-width="2"/>')
            pieces.append(f'<title>{enzyme} {site["strand"]} at {site["at"]} → {site["overhang"]}</title>')
    pieces.append(f'<text x="{PAD}" y="10" font-size="9.5" fill="#6f665c">{len(seq)} bp'
                  f'{" · circular" if circular else ""}</text></svg>')
    return ''.join(pieces)
