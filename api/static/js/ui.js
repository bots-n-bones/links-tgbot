/* Shared feedback and scope controls for the original HTMX interface. */
function showUIError(message) {
  const box = document.getElementById('ui-error');
  box.textContent = message;
  box.hidden = false;
  box.scrollIntoView({block: 'nearest'});
}
document.body.addEventListener('htmx:responseError', function (event) {
  let message = 'Could not complete the action. Please retry.';
  try { message = JSON.parse(event.detail.xhr.responseText).detail || message; } catch (_) {}
  showUIError(typeof message === 'string' ? message : JSON.stringify(message));
});
document.body.addEventListener('htmx:sendError', function () { showUIError('Connection lost. Please retry.'); });
document.querySelectorAll('.taxonomy-filters').forEach(form => {
  form.addEventListener('submit', () => {
    form.querySelector('[name="tag"]').value = [...form.querySelectorAll('[data-tag-choice]:checked')].map(el => el.value).join(',');
  });
  form.querySelectorAll('select').forEach(select => select.addEventListener('change', () => form.requestSubmit()));
});
document.getElementById('scope-select')?.addEventListener('change', async function () {
  try {
    const response = await fetch('/api/scope', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({scope: this.value})});
    if (!response.ok) throw new Error((await response.json()).detail);
    location.assign(location.pathname.startsWith('/channels') ? '/channels' : location.pathname.startsWith('/posts') ? '/posts' : location.pathname.startsWith('/digest') ? '/digest' : '/links');
  } catch (error) { showUIError(error.message); }
});
document.querySelectorAll('[data-json-form]').forEach(form => form.addEventListener('submit', async event => {
  event.preventDefault();
  const status = form.querySelector('[role="status"]');
  const button = form.querySelector('button');
  const values = Object.fromEntries(new FormData(form));
  for (const key of ['telegram_id', 'chat_id']) if (key in values) values[key] = Number(values[key]);
  button.disabled = true;
  try {
    const response = await fetch(form.dataset.jsonForm, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(values)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the entered data.');
    location.reload();
  } catch (error) { status.textContent = error.message; button.disabled = false; }
}));
// Update processing results without losing edits or opening a second processing queue.
let processingTimer;
let lastMaterialSnapshot;
function refreshProcessing() {
  clearTimeout(processingTimer);
  if (!location.pathname.match(/^\/(links|posts)$/)) return;
  processingTimer = setTimeout(async () => {
    try {
      // Keep checking after idle periods and editor close; Telegram can add posts anytime.
      if (document.hidden || document.querySelector('.edit-form, dialog[open]')) return;
      const response = await fetch('/api/posts', {cache: 'no-store'});
      if (!response.ok) return;
      const posts = await response.json();
      const snapshot = JSON.stringify(posts);
      if (snapshot !== lastMaterialSnapshot) {
        const target = location.pathname === '/links' ? '#links-list' : '#posts-list';
        const page = await fetch(location.href, {cache: 'no-store'});
        if (!page.ok) return;
        const updatedPage = new DOMParser().parseFromString(await page.text(), 'text/html');
        const fragment = updatedPage.querySelector(target);
        if (fragment && !document.querySelector('.edit-form, dialog[open]')) {
          document.querySelector(target)?.replaceWith(fragment);
          htmx.process(fragment);
          const latestSaved = updatedPage.querySelector("#material-last-saved");
          if (latestSaved) document.querySelector("#material-last-saved")?.replaceWith(latestSaved);
          lastMaterialSnapshot = snapshot;
        }
      }
    } catch (_) { /* Retain visible data and retry after temporary connection failures. */ }
    finally { refreshProcessing(); }
  }, 3000);
}
document.body.addEventListener('materialAdded', refreshProcessing);
refreshProcessing();

// Keep editors open while saving; serialize requests so older edits cannot win.
const autosaveEditors = new Map();
function bindAutosaveEditors() {
  for (const [form, state] of autosaveEditors) {
    if (!form.isConnected && !state.dirty && !state.saving) autosaveEditors.delete(form);
  }
  document.querySelectorAll('form[data-autosave]').forEach(form => {
    if (autosaveEditors.has(form)) return;
    const state = {dirty: false, saving: false, timer: null, revision: 0};
    autosaveEditors.set(form, state);
    const status = form.querySelector('[data-save-status]');
    async function save() {
      clearTimeout(state.timer);
      if (state.saving || !state.dirty) return;
      state.saving = true;
      const revision = state.revision;
      status.textContent = 'Saving…';
      try {
        const response = await fetch(form.getAttribute('hx-patch') || form.getAttribute('hx-post'), {
          method: form.hasAttribute('hx-patch') ? 'PATCH' : 'POST',
          body: new FormData(form),
        });
        if (!response.ok || response.redirected) throw new Error('Save failed');
        state.dirty = state.revision !== revision;
        status.textContent = state.dirty ? 'Unsaved changes…' : 'Saved.';
      } catch (_) {
        status.textContent = 'Could not save. Your edits are still here. Press Save to retry.';
      } finally {
        state.saving = false;
        // A newer edit is sent only after the previous request finishes.
        if (state.revision !== revision) state.timer = setTimeout(save, 700);
      }
    }
    function changed() {
      state.dirty = true;
      state.revision++;
      status.textContent = 'Unsaved changes…';
      clearTimeout(state.timer);
      state.timer = setTimeout(save, 700);
    }
    form.addEventListener('input', changed);
    form.addEventListener('change', changed);
    form.addEventListener('submit', event => {
      event.preventDefault();
      event.stopImmediatePropagation();
      save();
    }, true);
    // Close only after all edits have reached the server.
    form.addEventListener('click', event => {
      if (event.target.closest('[hx-get]') && (state.dirty || state.saving)) {
        event.preventDefault();
        event.stopImmediatePropagation();
        save();
      }
    }, true);
  });
}
document.body.addEventListener('htmx:afterSwap', bindAutosaveEditors);
window.addEventListener('beforeunload', event => {
  if ([...autosaveEditors.values()].some(state => state.dirty || state.saving)) {
    event.preventDefault();
    event.returnValue = '';
  }
});
bindAutosaveEditors();
