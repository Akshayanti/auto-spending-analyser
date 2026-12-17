const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const post = (url, body) => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });

// Buttons that take a moment say so, and cannot be pressed twice.
$$('[data-busy]').forEach(button => button.form.addEventListener('submit', () => {
  button.textContent = button.dataset.busy; button.disabled = true;
}));
document.addEventListener('click', event => {
  if (event.target.matches('[data-remove]')) event.target.closest('.category, .account, tr').remove();
});

// Adding statements
const drop = $('#drop');
if (drop) {
  const input = $('input', drop);
  const send = () => { if (input.files.length) { $('label', drop).hidden = true; $('.busy', drop).hidden = false; drop.submit(); } };
  input.addEventListener('change', send);
  // The whole window accepts files, so a near miss does not open the PDF instead.
  addEventListener('dragover', event => { event.preventDefault(); drop.classList.add('over'); });
  addEventListener('dragleave', event => { if (!event.relatedTarget) drop.classList.remove('over'); });
  addEventListener('drop', event => { event.preventDefault(); drop.classList.remove('over'); input.files = event.dataTransfer.files; send(); });
  setInterval(async () => {
    if (document.hidden || !$('.busy', drop).hidden) return;
    try { if ((await (await fetch('/news')).json()).waiting) location.reload(); } catch { /* the app was closed */ }
  }, 4000);
}

// Folder picker
const picker = $('#folders');
if (picker) {
  let target, here;
  const open = async path => {
    const data = await (await fetch('/folders?path=' + encodeURIComponent(path || ''))).json();
    here = data.path; $('[data-here]', picker).textContent = here;
    const items = data.folders.map(f => [f.name, f.path]);
    if (data.parent !== data.path) items.unshift(['↑ Up one folder', data.parent]);
    $('[data-list]', picker).replaceChildren(...items.map(([name, path]) => {
      const button = document.createElement('button');
      button.type = 'button'; button.textContent = name; button.onclick = () => open(path); return button;
    }));
  };
  $$('[data-pick]').forEach(button => button.onclick = async () => { target = button.dataset.pick; await open(); picker.showModal(); });
  $('[data-cancel]', picker).onclick = () => picker.close();
  $('[data-use]', picker).onclick = () => {
    const custom = $('[data-custom]');
    if (target === 'watch' && custom) { custom.value = here; custom.checked = true; $('[data-custom-label]').textContent = here; }
    else $(target === 'watch' ? '[name=watch_folder]' : '[name=data_folder]').value = here;
    picker.close();
  };
}

// Changing categories
const table = $('#transactions');
if (table) {
  const dialog = $('#apply'), newField = $('[data-new]', dialog), newName = $('#new-name');
  let row, select;
  const filter = () => {
    const text = $('#search').value.toLowerCase(), other = $('#only-other').checked;
    let shown = 0;
    $$('tbody tr', table).forEach(r => {
      r.hidden = !r.cells[1].textContent.toLowerCase().includes(text) || (other && r.dataset.category !== 'Other');
      shown += !r.hidden;
    });
    $('#nothing').hidden = shown > 0;
  };
  $('#search').oninput = filter; $('#only-other').onchange = filter;
  table.addEventListener('change', event => {
    select = event.target; row = select.closest('tr');
    newField.hidden = select.value !== '+'; newName.required = !newField.hidden; newName.value = '';
    const same = $$('tbody tr', table).filter(r => r.dataset.payee === row.dataset.payee).length;
    $('[data-question]', dialog).textContent = `Use this for everything from “${row.dataset.payee}”${same > 1 ? ` (${same} this month)` : ''}, or only this transaction?`;
    dialog.returnValue = ''; dialog.showModal();
  });
  dialog.addEventListener('close', async () => {
    const category = select.value === '+' ? newName.value.trim() : select.value;
    // Escape closes the dialog without a value, so only these two mean yes.
    if (!['one', 'always'].includes(dialog.returnValue) || !category) { select.value = row.dataset.category; return; }
    const response = await post(table.dataset.url, { id: row.dataset.id, category, always: dialog.returnValue === 'always' }).catch(() => null);
    if (response && response.ok) location.reload();
    else { select.value = row.dataset.category; alert('That could not be saved. Is the app still running?'); }
  });
}

// Categories and accounts
const categories = $('#categories');
if (categories) {
  $('[data-add]').onclick = () => { $('[data-categories]').append($('template', categories).content.cloneNode(true)); $$('.category input').at(-1).focus(); };
  categories.onsubmit = () => {
    categories.elements.data.value = JSON.stringify({
      categories: $$('.category', categories).map(c => ({ was: c.dataset.was, name: $('input', c).value, keywords: $('textarea', c).value })),
      payees: $$('tr[data-payee]', categories).map(r => ({ payee: r.dataset.payee, category: $('select', r).value })),
    });
  };
}
const addAccount = $('[data-add-account]');
if (addAccount) addAccount.onclick = () => $('[data-accounts]').append(addAccount.previousElementSibling.content.cloneNode(true));

// Connecting GitHub
const connect = $('[data-github]');
if (connect) connect.onclick = async () => {
  const status = $('[data-github-status]');
  const say = (...nodes) => status.replaceChildren(...nodes);
  connect.disabled = true; say('One moment…');
  const start = await (await post('/github/start')).json();
  if (start.error) { say(start.error); connect.disabled = false; return; }
  if (start.code) {
    const code = Object.assign(document.createElement('div'), { className: 'code', textContent: start.code });
    const link = Object.assign(document.createElement('a'), { href: start.url, target: '_blank', rel: 'noopener', className: 'button', textContent: 'Open GitHub' });
    say('Open GitHub, sign in, and type this code:', code, link);
  } else say('Saving your data…');
  const check = async () => {
    const result = await (await post('/github/finish')).json();
    if (result.waiting) setTimeout(check, 4000);
    else if (result.error) { say(result.error); connect.disabled = false; }
    else location.reload();
  };
  check();
};
