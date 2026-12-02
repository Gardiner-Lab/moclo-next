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
"""

from flask import Blueprint, jsonify, request

from app import db, diagram, grammar, library, records

api = Blueprint('api', __name__)


@api.before_request
def _need_signing_in():
    if library.current().person is None and not db.one_database():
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
    Would this part be accepted? The write-time rules, asked without writing —
    paste a sequence and two overhangs and see what the module would say.
    """
    asked = request.get_json(silent=True) or {}
    record = {'sequence': asked.get('sequence', ''),
              'overhang_5prime': asked.get('overhang_5prime', ''),
              'overhang_3prime': asked.get('overhang_3prime', ''),
              'part_type': asked.get('part_type'), 'level': asked.get('level')}
    released = {}
    for enzyme in grammar.ENZYMES:
        fragment = grammar.released_fragment(record['sequence'], enzyme)
        if fragment:
            released[enzyme] = {'length': len(fragment['sequence']),
                                'overhang_5prime': fragment['overhang_5prime'],
                                'overhang_3prime': fragment['overhang_3prime']}
    return jsonify({'problems': grammar.problems(record),
                    'sites': grammar.site_counts(record['sequence']),
                    'released': released})
