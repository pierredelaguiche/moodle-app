'use strict';
/* Chat: two engines. Claude Code works in a folder you pick, like the chat panel of an editor; Model chat answers from files you add
   as context, with the model of the `chat` task. Projects (module folders, the study folder, folders you add) on the left with their
   conversations; the conversation in the middle; the engine's options above the message box. Every call says it comes from this page (X-Page: chat); the server refuses /api/chat/* from anywhere else. */
(function () {
  const chatApi = (op, body) => api('/api/chat/' + op, body || {}, { 'X-Page': 'chat' });
  const ls = (k, v) => { try { if (v === undefined) return localStorage.getItem('chat.' + k); localStorage.setItem('chat.' + k, v); } catch (e) {} return null; };
  let host = null, st = null, project = '', chats = [], conv = null, timer = null, shownV = -1, draft = '';

  const projOf = (id) => (st && st.projects.find((p) => p.id === id)) || null;
  const ago = (t) => { const s = Date.now() / 1000 - t; return s < 60 ? 'just now' : s < 3600 ? Math.floor(s / 60) + ' min ago' : s < 86400 ? Math.floor(s / 3600) + ' h ago' : fmtDate(t); };

  async function loadList() { chats = (await chatApi('list', { project })).chats; drawSide(); }
  async function openChat(id) {
    stopPoll(); conv = id ? await chatApi('get', { id }) : null; shownV = -1; ls('last.' + project, id || '');
    drawSide(); drawMain(); if (conv && conv.running) poll();
  }
  /** The engine a new conversation in this project starts with: your choice, else the setting; a folder you added needs Claude Code. */
  const engineNow = () => { const p = projOf(project), want = ls('engine') || st.engine; return p && p.kind === 'folder' && st.cli ? 'claude_code' : want === 'claude_code' && !st.cli ? 'model' : want; };
  const engineOf = () => (conv ? conv.engine : engineNow());
  async function newChat() {
    const last = conv || {};
    conv = await chatApi('create', { project, engine: engineNow(), model: last.model || ls('model') || undefined, mode: last.mode || ls('mode') || 'ask', rels: last.engine === 'model' ? last.rels : undefined });
    shownV = -1; ls('last.' + project, conv.id); await loadList(); drawMain();
    const box = $('.ch-ask textarea', host); if (box) box.focus();
  }
  function stopPoll() { clearTimeout(timer); timer = null; }
  function poll() {
    stopPoll();
    timer = setTimeout(async () => {
      if (!host || !conv) return;
      try { const c = await chatApi('get', { id: conv.id }); if (!conv || c.id !== conv.id) return; conv = c; if (c.v !== shownV) drawThread(); if (!c.running) { drawAsk(); loadList(); return; } } catch (e) { /* keep trying */ }
      poll();
    }, 350);
  }

  const send = safe(async () => {
    const box = $('.ch-ask textarea', host); const text = box ? box.value.trim() : ''; if (!text) return;
    if (engineOf() === 'model' && !(await confirmSend(st.target))) return;          // names the model and where the files and the question go
    if (!conv) await newChat();
    conv = await chatApi('send', { id: conv.id, text }); draft = '';
    const b = $('.ch-ask textarea', host); if (b) b.value = '';
    drawThread(true); drawAsk(); loadList(); poll();
  });
  const stop = safe(async () => { if (conv) { await chatApi('stop', { id: conv.id }); } });

  /* ---------- left: projects and their conversations */
  async function addFolder() {
    const path = await pickFolder({ title: 'Add a project folder', ok: 'Add this folder' });      // Claude reads it; edits or commands only if a conversation allows
    if (!path) return;
    const r = { path };
    try {
      const res = await chatApi('folder/add', { path: r.path }); st.projects = res.projects; project = res.added; ls('project', project);
      if (host && !$('.ch-side', host)) clear(host).append(h('aside', { class: 'ch-side', 'aria-label': 'Projects and conversations' }), h('section', { class: 'ch-main' }));
      await loadList(); openChat(null);
    }
    catch (e) { toast(e.message, { err: true }); }
  }
  async function removeFolder(p) {
    if (!(await dialog({ title: 'Remove this project?', text: 'The folder and its files stay where they are; it is only taken off this list. Its conversations stay saved.', path: p.path, ok: 'Remove' }))) return;
    st.projects = (await chatApi('folder/remove', { path: p.path })).projects;
    if (project === p.id) { project = (st.projects[0] || {}).id || ''; ls('project', project); }
    await loadList(); openChat(null);
  }
  async function delChat(c) {
    if (!(await dialog({ title: 'Delete this conversation?', text: c.title || 'New chat', ok: 'Delete', danger: true }))) return;
    await chatApi('delete', { id: c.id }); if (conv && conv.id === c.id) conv = null; await loadList(); drawMain();
  }
  function drawSide() {
    const side = host && $('.ch-side', host); if (!side) return;
    const groups = [['module', 'Modules'], ['root', 'Study folder'], ['folder', 'Your folders']];
    const pick = h('select', { 'aria-label': 'Project', onchange: async (e) => { project = e.target.value; ls('project', project); await loadList(); const last = ls('last.' + project); openChat(chats.some((c) => c.id === last) ? last : null); } },
      groups.map(([k, label]) => { const ps = st.projects.filter((p) => p.kind === k); return ps.length ? h('optgroup', { label }, ps.map((p) => h('option', { value: p.id, text: p.name + (p.missing ? ' (missing)' : ''), selected: p.id === project }))) : null; }));
    const p = projOf(project);
    const list = h('div', { class: 'ch-list', role: 'list', 'aria-label': 'Conversations' },
      chats.length ? chats.map((c) => h('div', { class: 'ch-item' + (conv && conv.id === c.id ? ' on' : ''), role: 'listitem', tabindex: '0', title: c.title,
        onclick: () => openChat(c.id), onkeydown: (e) => { if (e.key === 'Enter') openChat(c.id); }, oncontextmenu: (e) => { e.preventDefault(); ctxMenu(e.clientX, e.clientY, [{ label: 'Delete conversation', danger: true, fn: () => delChat(c) }]); } },
        h('span', { class: 'name', text: c.title || 'New chat' }), c.running ? h('span', { class: 'spin', title: 'Answering' }) : h('span', { class: 'faint when', text: ago(c.updated) }),
        h('button', { class: 'ghost x', 'aria-label': 'Delete ' + (c.title || 'conversation'), title: 'Delete', text: '×', onclick: (e) => { e.stopPropagation(); delChat(c); } })))
        : h('div', { class: 'muted ch-none', text: 'No conversations in this project yet.' }));
    clear(side).append(
      h('div', { class: 'ch-pick' }, pick,
        h('div', { class: 'row' }, h('button', { class: 'ghost', text: '+ Add folder', title: 'Add a folder from anywhere on this computer as a project', onclick: addFolder }), h('span', { class: 'sp' }),
          p && p.kind === 'folder' ? h('button', { class: 'ghost', text: 'Remove', title: 'Take this folder off the list (nothing is deleted)', onclick: () => removeFolder(p) }) : null),
        h('div', { class: 'ch-path', title: p ? p.path : '', text: p ? (p.path.length > 44 ? '…' + p.path.slice(-43) : p.path) : '' })),
      h('label', { class: 'ch-eng muted' }, 'Engine', h('select', { 'aria-label': 'Engine', title: 'Used by the next new chat. Claude Code works in the folder; Model chat answers from files you add.',
        onchange: (e) => { ls('engine', e.target.value); conv = null; drawSide(); drawMain(); } },
        st.engines.map((e) => h('option', { value: e.id, text: e.label, selected: e.id === engineNow(), disabled: e.id === 'claude_code' && !st.cli })))),
      h('button', { class: 'primary', id: 'newchat', text: 'New chat', disabled: !project || (engineNow() === 'claude_code' && !st.cli), onclick: safe(newChat) }), list);
  }

  /* ---------- middle: the conversation */
  function part(p) {
    if (p.type === 'text') { const d = h('div', { class: 'md' }); d.append(App.markdown ? App.markdown(p.text || '') : h('p', { text: p.text })); return d; }
    const det = h('details', { class: 'ch-tool' + (p.error ? ' bad' : '') }, h('summary', {}, h('span', { class: 'tn', text: p.name }), h('span', { class: 'ts', text: p.summary.replace(new RegExp('^' + p.name + ':? ?'), '') }), p.result === undefined ? h('span', { class: 'spin' }) : null));
    if (p.result !== undefined) det.append(h('pre', { text: p.result || '(no output)' }));
    return det;
  }
  function message(m, last) {
    if (m.role === 'user') return h('div', { class: 'msg me', text: m.text });
    const box = h('div', { class: 'msg ai ch-ai' + (m.error && !m.stopped ? ' err' : '') });
    if (m.note) box.append(h('div', { class: 'faint ch-note', text: m.note }));
    (m.parts || []).forEach((p) => box.append(part(p)));
    if (last && conv.running && !(m.parts || []).length) box.append(h('div', { class: 'msg wait' }, h('span', { class: 'spin' }), (conv.engine === 'model' ? 'The model is answering…' : 'Claude is working in ' + ((projOf(conv.project) || {}).name || 'the folder') + '…')));
    if (m.error) box.append(h('div', { class: m.stopped ? 'faint' : 'ch-err', text: m.stopped ? 'Stopped.' : m.error }));
    else if (m.stopped) box.append(h('div', { class: 'faint', text: 'Stopped.' }));
    const bits = [m.model, m.tokens ? `${(m.tokens.in || 0).toLocaleString()} in / ${(m.tokens.out || 0).toLocaleString()} out` : '', typeof m.cost === 'number' && m.cost > 0 ? '$' + m.cost.toFixed(4) : ''].filter(Boolean);
    const txt = (m.parts || []).filter((p) => p.type === 'text').map((p) => p.text).join('\n\n');
    if (!(last && conv.running)) box.append(h('div', { class: 'macts' }, txt ? h('button', { class: 'ghost', text: 'Copy', onclick: () => { navigator.clipboard.writeText(txt).then(() => toast('Copied', { ms: 1200 })); } }) : null, h('span', { class: 'faint minfo', text: bits.join(' · ') })));
    return box;
  }
  function drawThread(force) {
    const th = host && $('.ch-thread', host); if (!th) return;
    const atEnd = force || th.scrollHeight - th.scrollTop - th.clientHeight < 60;
    const open = new Set($$('details[open]', th).map((d) => d.dataset.k));
    clear(th);
    if (!conv || !conv.messages.length) {
      const p = projOf(project);
      th.append(h('div', { class: 'ch-hello' }, h('b', { text: p ? 'Chat about ' + p.name : 'Pick a project' }),
        engineOf() === 'model'
          ? [h('p', { class: 'muted', text: 'Add files as context, then ask. Only those files and your messages go to the model.' }),
             st.suggest_claude && st.cli ? h('p', { class: 'muted' }, 'Use Claude Code? It can work inside your project folders. ', h('button', { class: 'ghost', text: 'Switch', onclick: () => { ls('engine', 'claude_code'); conv = null; drawSide(); drawMain(); } })) : null]
          : [h('p', { class: 'muted', text: 'Claude Code reads this folder to answer. Choose below what else it may do.' }),
             !st.cli ? h('p', { class: 'ch-err', text: 'Claude Code was not found. Run `claude` once in Terminal, set a token in Settings, or use Model chat.' }) : null]));
    } else conv.messages.forEach((m, i) => { const el = message(m, i === conv.messages.length - 1); $$('details', el).forEach((d, j) => { d.dataset.k = i + ':' + j; if (open.has(d.dataset.k)) d.open = true; }); th.append(el); });
    shownV = conv ? conv.v : -1;
    const t = $('.ch-bar h1', host); if (t) t.textContent = conv && conv.title ? conv.title : 'Chat';
    if (atEnd) th.scrollTop = th.scrollHeight;
  }
  function drawAsk() {
    const el = host && $('.ch-ask', host); if (!el) return;
    const running = !!(conv && conv.running), old = $('textarea', el), val = old ? old.value : draft;
    const eng = engineOf(), usable = project && (eng === 'model' || st.cli);
    const box = h('textarea', { rows: 3, placeholder: eng === 'model' ? 'Ask about the files you added…  (Enter sends, Shift+Enter: new line)' : st.cli ? 'Ask Claude about this project…  (Enter sends, Shift+Enter: new line)' : 'Claude Code is not available', 'aria-label': 'Message', disabled: !usable });
    box.value = val; box.addEventListener('input', () => { draft = box.value; });
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!running) send(); } });
    const cur = conv || { model: ls('model') || st.model, mode: ls('mode') || 'ask' };
    const set = safe(async (k, v) => { ls(k, v); if (conv) conv = await chatApi('update', { id: conv.id, [k]: v }); drawAsk(); });
    const models = [...new Set([...st.models, cur.model])];
    const modeSel = h('select', { 'aria-label': 'What Claude may do', disabled: running, onchange: (e) => set('mode', e.target.value), title: 'What Claude may do in the folder. Anything else is refused: a background run cannot ask you.' }, st.modes.map((m) => h('option', { value: m.id, text: m.label, selected: m.id === cur.mode })));
    const modelSel = h('select', { 'aria-label': 'Model', disabled: running, onchange: (e) => set('model', e.target.value) }, models.map((m) => h('option', { value: m, text: m, selected: m === cur.model })));
    const p = projOf(project);
    const n = conv ? conv.rels.length : 0;
    const ctxBtn = h('button', { text: n ? `Context: ${n} file${n === 1 ? '' : 's'}` : 'Add context…', title: 'The files whose text is sent with each message', disabled: running || !conv && !project, onclick: safe(async () => { if (!conv) await newChat(); const r = await pickContext(projOf(conv.project), conv.rels); if (r) { conv = await chatApi('update', { id: conv.id, rels: r }); drawAsk(); } }) });
    clear(el).append(
      eng === 'model'
        ? h('div', { class: 'ch-opts' }, ctxBtn, h('span', { class: 'sp' }), h('span', { class: 'faint ch-where', title: st.target && st.target.to || '', text: 'Answers with ' + modelLine(st.target) }))
        : h('div', { class: 'ch-opts' }, modeSel, modelSel, h('span', { class: 'sp' }), h('span', { class: 'faint ch-where', title: p ? p.path : '', text: p ? 'Runs `claude` in ' + p.name : '' })),
      eng !== 'model' && cur.mode === 'run' ? h('div', { class: 'ch-warn', text: 'Commands run without asking first. Use this only in a folder you have a copy of (git).' }) : null,
      h('div', { class: 'row ch-send' }, box, running ? h('button', { class: 'danger', text: 'Stop', onclick: stop }) : h('button', { class: 'primary', text: 'Send', disabled: !usable, onclick: send })));
    if (document.activeElement === document.body || (old && document.activeElement === old)) box.focus();
  }
  function drawMain() {
    const main = host && $('.ch-main', host); if (!main) return;
    const p = projOf(project);
    clear(main).append(
      h('div', { class: 'ch-bar' }, h('h1', { text: conv && conv.title ? conv.title : 'Chat' }), h('span', { class: 'faint', text: p ? p.name : '' }), conv ? h('span', { class: 'pill', text: (st.engines.find((e) => e.id === conv.engine) || {}).label || '' }) : null, h('span', { class: 'sp' }),
        conv ? h('button', { class: 'ghost', text: 'New chat', onclick: safe(newChat) }) : null),
      h('div', { class: 'ch-thread', 'aria-live': 'polite' }), h('div', { class: 'ch-ask' }));
    drawThread(true); drawAsk();
  }

  /** Model chat: choose the files whose text is sent as context (up to 20). Lists a module's files; for the study folder, pick the module first. */
  async function pickContext(p, current) {
    if (!p || p.kind === 'folder') { toast('Model chat reads files of the study folder. Use Claude Code for a folder you added.', { err: true }); return null; }
    const chosen = new Set(current), mods = p.kind === 'module' ? [p.name] : (await api('/api/ai/state', {})).modules;
    let files = [];
    return new Promise((resolve) => {
      const list = h('div', { class: 'ch-ctx' }), count = h('span', { class: 'muted' });
      const sel = h('select', { 'aria-label': 'Module', hidden: mods.length < 2, onchange: () => load(sel.value) }, mods.map((m) => h('option', { value: m, text: m })));
      const paint = () => { clear(list).append(...files.map((r) => h('label', { class: 'row' }, h('input', { type: 'checkbox', checked: chosen.has(r), onchange: (e) => { e.target.checked ? chosen.add(r) : chosen.delete(r); paint(); } }), r.slice(sel.value.length + 1)))); count.textContent = `${chosen.size} of 20 chosen`; };
      async function load(m) { try { files = (await api('/api/ai/files', { module: m })).files; } catch (e) { files = []; } paint(); }
      const dlg = h('dialog', {}, h('h3', { text: 'Context files' }), h('p', { text: 'Their text is sent to the model with every message.' }), sel, list, count,
        h('div', { class: 'btns' }, h('button', { text: 'Cancel', onclick: () => dlg.close('no') }), h('button', { class: 'primary', text: 'Use these', onclick: () => dlg.close('yes') })));
      dlg.addEventListener('close', () => { const ok = dlg.returnValue === 'yes'; dlg.remove(); resolve(ok ? [...chosen] : null); });
      document.body.append(dlg); dlg.showModal(); load(sel.value);
    });
  }

  App.pages.chat = { title: 'Chat', async mount(el, arg) {
    host = h('div', { class: 'chat' }, h('aside', { class: 'ch-side', 'aria-label': 'Projects and conversations' }), h('section', { class: 'ch-main' }));
    el.append(host); el.style.overflow = 'hidden';
    st = await chatApi('state');
    const want = arg ? decodeURIComponent(arg) : null;
    project = (projOf(ls('project')) || st.projects[0] || {}).id || '';
    if (!st.projects.length) { clear(host).append(h('div', { class: 'empty', style: { margin: 'auto' } }, h('b', { text: 'No project yet' }), 'Set the study folder under Settings, or ', h('button', { text: 'add a folder', onclick: addFolder }))); return () => { host = null; }; }
    await loadList();
    const last = want || ls('last.' + project);
    await openChat(chats.some((c) => c.id === last) ? last : null);
    return () => { stopPoll(); host = null; el.style.overflow = ''; };
  } };
})();
