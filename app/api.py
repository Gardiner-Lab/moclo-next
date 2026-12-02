"""
The module's JSON, in one file.

The old tool had app/api/ with eight blueprints and 5,936 lines across them,
most of it page plumbing rather than an interface anyone calls. What is worth
having an API for is the library itself — so another module can ask, instead of
reading MoClo's database and reimplementing its rules (which the Sequence
Editor does today, in moclo_bridge.py).

    GET /api/records                 the library this person sees
    GET /api/records/<kind>/<id>     one record, what it is made of, what it joins
    GET /api/visible                 the ids this person may see, per kind
    GET /api/grammar                 enzymes, levels and part types, as data

    POST   /api/parts/<id>/plasmid        attach the plasmid the part came out of
    DELETE /api/parts/<id>/plasmid        take it off again
    GET    /api/parts/<id>/plasmid.gb     the PLASMID as GenBank, part marked in it
    GET    /api/parts/<id>/digest         what a test digest of the plasmid would give
"""

from flask import Blueprint, Response, jsonify, request

from app import diagram, files, grammar, library, people, plasmids, records, sources

api = Blueprint('api', __name__)


@api.before_request
def _need_signing_in():
    """The suite's proxy says who is signed in; nothing here answers without that."""
    if people.current() is None:
        return jsonify({'error': 'Not signed in'}), 401


@api.get('/records')
def record_list():
    viewer = library.current()
    kinds = tuple(k for k in request.args.getlist('kind') if k in records.KINDS) or records.KINDS
    found = records.all_records(viewer, kinds=kinds, query=request.args.get('q', '').strip(),
                               mine_only=request.args.get('mine') == '1',
                               lab_only=request.args.get('lab') == '1')
    return jsonify({'records': found, 'count': len(found)})


@api.get('/records/<kind>/<record_id>')
def record_one(kind, record_id):
    if kind not in records.KINDS:
        return jsonify({'error': 'No such kind of record'}), 404
    viewer = library.current()
    record = records.one(viewer, kind, record_id)
    if record is None:
        return jsonify({'error': library.NOT_YOURS}), 404
    record['diagram'] = diagram.part(record) if kind == 'part' else diagram.chain(record['made_of'])
    if kind == 'part':
        record['joins'] = records.compatible(viewer, record)
        record['built_into'] = records.built_from(viewer, record_id)
    return jsonify(record)


@api.get('/visible')
def visible():
    """
    Which records this person may see, per kind — the rule itself, offered as an
    answer so no other module has to carry a copy of it.
    """
    viewer = library.current()
    found = {}
    for kind in records.KINDS:
        found[kind] = [r['id'] for r in records.all_records(viewer, kinds=(kind,))]
    return jsonify({'visible': found, 'as': viewer.username, 'everything': viewer.everything})


@api.get('/grammar')
def grammar_table():
    return jsonify({'enzymes': grammar.ENZYMES, 'levels': grammar.LEVELS,
                    'part_types': grammar.PART_TYPES, 'overhang_length': grammar.OVERHANG_LENGTH})


@api.post('/check')
def check():
    """
    Would this part be accepted? The write-time rules, asked without writing.

    Two different questions arrive here and they must not be answered the same way:

      * a PART, when its overhangs are given — judge the sequence as it stands;
      * a PLASMID, when they are not — the page invites one ("or a whole plasmid to
        see what is released"), so judge the fragment the enzyme would release, not
        the plasmid. Judging the plasmid called its flanking sites "internal sites
        that the next assembly would cut to pieces", which is backwards: those sites
        are what releases the part, and they are gone once it is released.
    """
    asked = request.get_json(silent=True) or {}
    sequence = asked.get('sequence', '')
    five = (asked.get('overhang_5prime') or '').strip()
    three = (asked.get('overhang_3prime') or '').strip()

    released = {}
    for enzyme in grammar.ENZYMES:
        fragment = grammar.released_fragment(sequence, enzyme)
        if fragment:
            released[enzyme] = {'length': len(fragment['sequence']),
                                'overhang_5prime': fragment['overhang_5prime'],
                                'overhang_3prime': fragment['overhang_3prime']}

    judged_as = 'part'
    judged = {'sequence': sequence, 'overhang_5prime': five, 'overhang_3prime': three,
              'part_type': asked.get('part_type'), 'level': asked.get('level')}
    if not (five or three) and released:
        # The enzyme that releases the LARGEST fragment is the cloning enzyme here: a
        # plasmid cut by two enzymes releases a part with one and a sliver with the other.
        enzyme = max(released, key=lambda name: released[name]['length'])
        fragment = grammar.released_fragment(sequence, enzyme)
        judged_as = enzyme
        judged = {'sequence': fragment['sequence'],
                  'overhang_5prime': fragment['overhang_5prime'],
                  'overhang_3prime': fragment['overhang_3prime'],
                  'part_type': asked.get('part_type'), 'level': asked.get('level')}

    return jsonify({'problems': grammar.problems(judged),
                    'sites': grammar.site_counts(sequence),
                    'judged_as': judged_as,
                    'judged_length': len(grammar.clean(judged['sequence'])),
                    'judged_overhangs': [judged['overhang_5prime'], judged['overhang_3prime']],
                    'released': released})


# ---------------------------------------------------------------------------
# The plasmid a part came out of
# ---------------------------------------------------------------------------

def _part_for(record_id: str):
    """The part and the viewer, or a refusal: only someone who may see it may act on it."""
    viewer = library.current()
    record = records.one(viewer, 'part', record_id)
    if record is None:
        return None, None, (jsonify({'error': library.NOT_YOURS}), 404)
    return viewer, record, None


def _may_change(viewer, record) -> bool:
    """
    Whose part it is. Attaching a plasmid is a change to the record, so the same
    people who may change it may do this: its contributor, someone who oversees
    them, or an administrator. A reference kit is not edited by whoever can see it.
    """
    person = viewer.person
    if person is None:
        return False
    return bool(person.is_admin or person.oversees(record.get('owner')))


@api.post('/parts/<record_id>/plasmid')
def attach_plasmid(record_id):
    """
    Keep the plasmid this part came out of: a GenBank file, or a sequence from
    the Sequence Editor's library. It is stored only if the part's fragment
    occurs in it exactly once — a matching name proves nothing.
    """
    viewer, record, refusal = _part_for(record_id)
    if refusal:
        return refusal
    if not _may_change(viewer, record):
        return jsonify({'error': 'Only the part’s own lab can attach its plasmid'}), 403
    if not plasmids.writable():
        return jsonify({'error': 'This installation is read-only'}), 503

    uploaded = request.files.get('file')
    if uploaded is not None and uploaded.filename:
        try:
            plasmid = files.read_plasmid(uploaded.filename, uploaded.read())
        except files.Unreadable as exc:
            return jsonify({'error': str(exc)}), 400
        source = f'file: {uploaded.filename}'
    else:
        asked = request.get_json(silent=True) or request.form or {}
        editor_id = (asked.get('editor_id') or '').strip()
        if editor_id:
            plasmid = sources.editor_plasmid(viewer, editor_id)
            if plasmid is None:
                return jsonify({'error': 'That sequence is not in the editor’s library, or is '
                                         'not one you may open'}), 404
            source = f'editor: {editor_id}'
        elif asked.get('sequence'):
            plasmid = {'name': asked.get('name') or 'pasted plasmid',
                       'sequence': asked.get('sequence'),
                       'circular': asked.get('circular', True), 'features': []}
            source = 'pasted'
        else:
            return jsonify({'error': 'Send a GenBank file, an editor_id, or a sequence'}), 400

    try:
        kept = plasmids.attach(record, plasmid, by=viewer.username, source=source)
    except plasmids.Refused as exc:
        # The reason matters more than the refusal: it says what is wrong with
        # the pairing, which is usually that it is the wrong plasmid.
        return jsonify({'error': str(exc)}), 422
    kept['name'] = plasmid['name']
    return jsonify(kept), 201


@api.delete('/parts/<record_id>/plasmid')
def detach_plasmid(record_id):
    viewer, record, refusal = _part_for(record_id)
    if refusal:
        return refusal
    if not _may_change(viewer, record):
        return jsonify({'error': 'Only the part’s own lab can change its plasmid'}), 403
    plasmids.detach(record_id)
    return jsonify({'detached': record_id})


@api.get('/parts/<record_id>/plasmid.gb')
def plasmid_genbank(record_id):
    """
    The PLASMID as GenBank, with the part marked inside it — not the fragment.
    A download is for a test digest, a sequencing primer or a map, none of which
    can be done with the fragment plus synthetic flanks.
    """
    viewer, record, refusal = _part_for(record_id)
    if refusal:
        return refusal
    plasmid = plasmids.of(record_id)
    if plasmid is None:
        return jsonify({'error': 'No plasmid is on record for this part. Attach the plasmid it '
                                 'came out of, and the download becomes the plasmid.'}), 404
    marked = _marked(plasmid, record)
    text = files.genbank(plasmid['name'], plasmid['sequence'], plasmid['circular'], marked,
                         description=f'{plasmid["name"]}, the source plasmid of {record["name"]}')
    return Response(text, mimetype='chemical/seq-na-genbank',
                    headers={'Content-Disposition': f'attachment; filename="{plasmid["name"]}.gb"'})


@api.get('/parts/<record_id>/plasmid.dna')
def plasmid_snapgene(record_id):
    """The plasmid as a SnapGene file — dnakit writes them, which Biopython cannot."""
    viewer, record, refusal = _part_for(record_id)
    if refusal:
        return refusal
    plasmid = plasmids.of(record_id)
    if plasmid is None:
        return jsonify({'error': 'No plasmid is on record for this part'}), 404
    data = files.snapgene(plasmid['name'], plasmid['sequence'], plasmid['circular'],
                          _marked(plasmid, record))
    return Response(data, mimetype='application/octet-stream',
                    headers={'Content-Disposition': f'attachment; filename="{plasmid["name"]}.dna"'})


def _marked(plasmid: dict, record: dict) -> list:
    """The plasmid's features with the part marked inside it."""
    marked = list(plasmid['features'])
    if plasmid['fragment_at'] is not None:
        marked.append({'type': 'misc_feature', 'label': f'{record["name"]} (the part)',
                       'start': plasmid['fragment_at'],
                       'end': plasmid['fragment_at'] + record['length'],
                       'strand': plasmid['fragment_strand'], 'source': 'part'})
    return marked


@api.get('/parts/<record_id>/digest')
def plasmid_digest(record_id):
    """What a test digest of the plasmid would give — impossible without the plasmid."""
    viewer, record, refusal = _part_for(record_id)
    if refusal:
        return refusal
    found = plasmids.digest(record_id)
    if found is None:
        return jsonify({'error': 'No plasmid is on record for this part'}), 404
    return jsonify(found)
