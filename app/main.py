"""
MoClo Library, rebuilt to the shape the rest of Trellis Tools settled on.

A flat app: main.py wires it up, api.py answers JSON, db.py owns the one
database, people.py is the suite's shared identity file, and the rest is one
module per thing the lab actually has — library.py (who sees what), grammar.py
(the MoClo rules), records.py (parts, backbones, units, constructs),
diagram.py (the one drawing that is MoClo's own).

It runs beside the tool it replaces and reads the live library READ-ONLY, so it
can be clicked through against real data without being able to damage any.
Writing, uploading and assembling are deliberately not here yet; the About page
says exactly what is and is not.
"""

import os

from flask import Flask, redirect, render_template, request

APP_VERSION = '0.1.0'
DISPLAY_NAME = 'MoClo Library (rebuild)'

# The tabs this tool would add to the suite's dashboard.
MANIFEST = {
    'tool': DISPLAY_NAME,
    'tabs': [
        {'id': 'moclo-next-library', 'title': 'MoClo library (rebuild)', 'icon': '🧬', 'glyph': 'moclo',
         'section': 'me', 'src': '/moclo2/?embed=1'},
    ],
}


class PrefixMiddleware:
    """Mount the app under URL_PREFIX, as the suite's proxy passes the full path."""

    def __init__(self, wsgi_app, prefix: str):
        self.wsgi_app = wsgi_app
        self.prefix = '/' + prefix.strip('/')

    def __call__(self, environ, start_response):
        path = environ.get('PATH_INFO', '')
        if path == self.prefix or path.startswith(self.prefix + '/'):
            environ['SCRIPT_NAME'] = environ.get('SCRIPT_NAME', '') + self.prefix
            environ['PATH_INFO'] = path[len(self.prefix):] or '/'
        return self.wsgi_app(environ, start_response)


def create_app() -> Flask:
    from app import db, diagram, library, people, plasmids, records, sources
    from app.api import api

    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024
    app.register_blueprint(api, url_prefix='/api')
    # The module's own table, for the plasmid a part came out of. The old
    # `parts` table is never altered: the tool the lab uses reads it.
    plasmids.initialize()

    def links() -> dict:
        return {
            'suite_home': os.environ.get('SUITE_HOME_URL', '/'),
            'editor': os.environ.get('EDITOR_URL', '/editor').rstrip('/'),
            'notebook': os.environ.get('NOTEBOOK_URL', '/notebook').rstrip('/'),
            'stocks': os.environ.get('STOCKS_URL', '/stocks').rstrip('/'),
            'old': os.environ.get('MOCLO_URL', '/').rstrip('/') or '/',
            'logout': os.environ.get('SUITE_LOGOUT_URL', '/account/logout'),
        }

    def signed_in():
        person = people.current()
        if person is None:
            login = os.environ.get('SUITE_LOGIN_URL', '/account/login')
            return None, redirect(f'{login}?next={request.script_root}{request.full_path}')
        return person, None

    @app.route('/')
    def library_page():
        person, bounce = signed_in()
        if bounce:
            return bounce
        viewer = library.Viewer(person)
        kinds = tuple(k for k in request.args.getlist('kind') if k in records.KINDS) or records.KINDS
        found = records.all_records(viewer, kinds=kinds, query=request.args.get('q', '').strip(),
                                    mine_only=request.args.get('mine') == '1',
                                    lab_only=request.args.get('lab') == '1')
        return render_template('library.html', version=APP_VERSION, name=DISPLAY_NAME, person=person,
                               links=links(), records=found, kinds=kinds, all_kinds=records.KINDS,
                               listed=records.listed_as(kinds),
                               query=request.args.get('q', ''), mine=request.args.get('mine') == '1',
                               lab=request.args.get('lab') == '1', grammar_levels=_levels(),
                               embed=request.args.get('embed') == '1')

    @app.route('/<kind>/<record_id>')
    def record_page(kind, record_id):
        if kind not in records.KINDS:
            return redirect(f'{request.script_root}/')
        person, bounce = signed_in()
        if bounce:
            return bounce
        viewer = library.Viewer(person)
        record = records.one(viewer, kind, record_id)
        if record is None:
            return render_template('missing.html', version=APP_VERSION, name=DISPLAY_NAME, person=person,
                                   links=links(), reason=library.NOT_YOURS), 404
        drawing = diagram.part(record) if kind == 'part' else diagram.chain(record['made_of'])
        plasmid = plasmids.of(record_id) if kind == 'part' else None
        return render_template('record.html', version=APP_VERSION, name=DISPLAY_NAME, person=person,
                               links=links(), record=record, drawing=drawing,
                               plasmid=plasmid,
                               digest=plasmids.digest(record_id) if plasmid else None,
                               may_change=bool(person and (person.is_admin
                                                           or person.oversees(record.get('owner')))),
                               editor_plasmids=sources.editor_plasmids(viewer, limit=50)
                               if kind == 'part' else [],
                               sites=diagram.sites(record['sequence'],
                                                   circular=kind in ('backbone', 'construct')),
                               joins=records.compatible(viewer, record) if kind == 'part' else None,
                               built_into=records.built_from(viewer, record_id) if kind == 'part' else [],
                               embed=request.args.get('embed') == '1')

    @app.route('/annotation')
    def annotation_page():
        person, bounce = signed_in()
        if bounce:
            return bounce
        found = records.annotation_audit(library.Viewer(person))
        totals = {'features': sum(r['features'] for r in found),
                  'past_end': sum(r['past_end'] for r in found),
                  'repeated': sum(r['repeated'] for r in found)}
        return render_template('annotation.html', version=APP_VERSION, name=DISPLAY_NAME, person=person,
                               links=links(), records=found, totals=totals,
                               embed=request.args.get('embed') == '1')

    @app.route('/check')
    def check_page():
        person, bounce = signed_in()
        if bounce:
            return bounce
        return render_template('check.html', version=APP_VERSION, name=DISPLAY_NAME, person=person,
                               links=links(), embed=request.args.get('embed') == '1')

    @app.route('/about')
    def about_page():
        person = people.current()
        return render_template('about.html', version=APP_VERSION, name=DISPLAY_NAME, person=person,
                               links=links(), health=db.health(), levels=_levels(),
                               part_types=_part_types(), embed=request.args.get('embed') == '1')

    @app.route('/suite-manifest.json')
    def suite_manifest():
        return MANIFEST

    @app.route('/health')
    def health():
        from app import db as database
        return {'status': 'healthy', 'version': APP_VERSION, 'reads': database.health()}

    prefix = os.environ.get('URL_PREFIX', '').strip('/')
    if prefix:
        app.wsgi_app = PrefixMiddleware(app.wsgi_app, prefix)
    return app


def _levels():
    from app import grammar
    return [{'level': level, **info} for level, info in grammar.LEVELS.items()]


def _part_types():
    from app import grammar
    return [{'type': name, **info} for name, info in grammar.PART_TYPES.items()]


app = create_app() if os.environ.get('MOCLO_NEXT_NO_APP') != '1' else None

if __name__ == '__main__':
    create_app().run(host='0.0.0.0', port=int(os.environ.get('PORT', 5011)), debug=True)
