/* Check a part: the write-time rules asked of /api/check, without writing. */
(function () {
    const form = document.getElementById('check');
    const result = document.getElementById('result');
    const base = window.location.pathname.replace(/\/check$/, '');

    form.addEventListener('submit', async function (event) {
        event.preventDefault();
        const data = Object.fromEntries(new FormData(form).entries());
        result.hidden = false;
        result.innerHTML = '<p class="muted">Checking…</p>';
        let answer;
        try {
            const response = await fetch(base + '/api/check', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            answer = await response.json();
        } catch (error) {
            result.innerHTML = '<p class="muted">The check could not be made (' + error + ').</p>';
            return;
        }
        result.innerHTML = render(answer);
    });

    function escape(text) {
        const box = document.createElement('span');
        box.textContent = text == null ? '' : String(text);
        return box.innerHTML;
    }

    function render(answer) {
        const parts = [];
        const onPlasmid = answer.judged_as && answer.judged_as !== 'part';
        const about = onPlasmid
            ? 'the ' + escape(answer.judged_length) + ' bp ' + escape(answer.judged_as) +
              ' releases, <span class="mono">' + escape(answer.judged_overhangs[0]) + ' → ' +
              escape(answer.judged_overhangs[1]) + '</span>'
            : 'the sequence as given';
        if (answer.problems && answer.problems.length) {
            parts.push('<h2>It would be refused</h2><p class="note">Judged on ' + about + '.</p><ul>' +
                answer.problems.map(p => '<li>' + escape(p) + '</li>').join('') + '</ul>');
        } else {
            parts.push('<h2>It would be accepted</h2><p class="muted">Every write-time rule passes, ' +
                'judged on ' + about + '.</p>');
        }
        const sites = answer.sites || {};
        parts.push('<h2>Type IIS sites</h2><ul class="inline">' +
            Object.keys(sites).map(k => '<li><strong>' + escape(k) + '</strong> ' + escape(sites[k]) + '</li>').join('') +
            '</ul>');
        const released = answer.released || {};
        const names = Object.keys(released);
        if (names.length) {
            parts.push('<h2>What each enzyme releases</h2><table class="plain">' +
                names.map(function (name) {
                    const r = released[name];
                    return '<tr><td><strong>' + escape(name) + '</strong></td><td>' + escape(r.length) +
                        ' bp · <span class="mono">' + escape(r.overhang_5prime) + ' → ' +
                        escape(r.overhang_3prime) + '</span></td></tr>';
                }).join('') + '</table>' +
                '<p class="note">A part is this fragment — not the plasmid it came out of.</p>');
        } else {
            parts.push('<p class="note">No enzyme here releases a fragment: there is no pair of sites ' +
                'pointing at each other.</p>');
        }
        return parts.join('');
    }
})();
