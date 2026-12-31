{
const failed = document.getElementById('failed'), cv = document.getElementById('cv');
document.body.addEventListener('htmx:beforeRequest', () => { failed.hidden = true });
for (const failure of ['htmx:responseError', 'htmx:sendError'])
    document.body.addEventListener(failure, event => {
        failed.textContent = event.detail.pathInfo?.requestPath.endsWith('/tailor')
            ? 'That did not work. Check that the AI model is running, then try again.'
            : 'That was not saved. Try again.';
        failed.hidden = false;
    });

if (cv) {
    const save = (action, values = {}) =>
        htmx.ajax('POST', `${cv.dataset.url}?action=${action}`, { source: cv, target: cv, swap: 'innerHTML', values });
    let typing = null, swapping = false;

    cv.addEventListener('click', event => {
        const button = event.target.closest('button');
        if (!button) return;
        const line = button.closest('[data-line]');
        if ('compare' in button.dataset) {
            const own = line.querySelector('.own');
            own.hidden = !own.hidden;
            button.setAttribute('aria-expanded', !own.hidden);
        } else if (button.dataset.do === 'reset') {
            if (confirm('Undo every change you made to this CV? Stars stay.')) save('reset');
        } else if (button.dataset.do) {
            const text = line.querySelector('[data-key]');
            save(button.dataset.do, { line: line.dataset.line, old: text?.dataset.old ?? '', text: button.dataset.text ?? '' });
        }
    });
    document.body.addEventListener('htmx:confirm', event => {
        const changed = cv.querySelector('[data-do=reset]');
        if (changed && event.detail.path.endsWith('/tailor')
            && !confirm('Write a new CV? The one you changed stays under Lines, stars and versions.')) event.preventDefault();
    });
    cv.addEventListener('change', event => {
        if ('project' in event.target.dataset)
            save('projects', { text: JSON.stringify([...cv.querySelectorAll('[data-project]')].map(s => s.value)) });
    });
    cv.addEventListener('focusout', event => {
        const { key, old } = event.target.dataset, text = event.target.textContent.trim();
        if (swapping || !key || text === old) return;
        save(key === 'summary' ? 'summary' : 'text', { line: key, old, text });
    });
    cv.addEventListener('keydown', event => {
        if (!event.target.dataset.key || event.isComposing) return;
        if (event.key === 'Escape') event.target.textContent = event.target.dataset.old;
        if (event.key === 'Escape' || event.key === 'Enter') { event.preventDefault(); event.target.blur() }
    });

    // Saving one line redraws the CV. Keep the cursor in the line being typed in.
    cv.addEventListener('htmx:beforeSwap', () => {
        const at = document.activeElement;
        typing = cv.contains(at) && at.dataset.key
            ? { key: at.dataset.key, text: at.textContent, offset: getSelection().focusOffset } : null;
        swapping = true;
    });
    cv.addEventListener('htmx:afterSwap', () => {
        swapping = false;
        const line = typing && [...cv.querySelectorAll('[data-key]')].find(x => x.dataset.key === typing.key);
        if (!line) return;
        line.textContent = typing.text;
        line.focus();
        if (line.firstChild) getSelection().collapse(line.firstChild, Math.min(typing.offset, line.firstChild.length));
    });
}
}
