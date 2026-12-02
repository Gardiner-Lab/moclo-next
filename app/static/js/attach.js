/* Attaching the plasmid a part came out of: the answer is shown here rather than as raw JSON. */
(function () {
    const form = document.getElementById('attach');
    const said = document.getElementById('attach-said');
    if (!form) { return; }

    form.addEventListener('submit', async function (event) {
        event.preventDefault();
        const data = new FormData(form);
        if (!data.get('file') || !data.get('file').name) {
            data.delete('file');
        }
        said.hidden = false;
        said.className = 'note';
        said.textContent = 'Checking that this part is in that plasmid…';
        let response, answer;
        try {
            response = await fetch(form.action, { method: 'POST', body: data });
            answer = await response.json();
        } catch (error) {
            said.className = 'note bad-num';
            said.textContent = 'The attach could not be made (' + error + ').';
            return;
        }
        if (!response.ok) {
            said.className = 'note bad-num';
            said.textContent = answer.error || 'It was refused.';
            return;
        }
        said.className = 'note';
        said.textContent = 'Kept: ' + answer.name + ', ' + answer.length + ' bp, the part at ' +
            answer.at + (answer.releases ? ' and released by ' + answer.enzyme : ' (no enzyme releases it)') +
            '. Reloading…';
        window.location.reload();
    });
})();
