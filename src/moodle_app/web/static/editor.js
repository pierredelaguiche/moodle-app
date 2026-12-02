'use strict';

(function () {
  const F = App.Files, docs = App.S.docs, MAX_TABS = 8, SEC = ['Top left', 'Top right', 'Bottom left', 'Bottom right'];
  const studyApi = (path, body) => api(path, body, { 'X-Page': 'study' });
  let shut = null, host = null, saving = false, focus = 0, mod = '', tree = null, fq = '', refs = [], dragRel = null;
  let noteQuery = '', noteCourse = '*', noteSearch = null, noteSearchError = '';
  let secs = SEC.map(() => ({ tabs: [], on: 0 })), split = { row: 50, c0: 50, c1: 50 };
  let replaceBtns = [];
  let chat = [], pins = [], useOpen = true, aiOpen = true, busy = false, aiTarget = null, about = null, quickKey = null;
  const ls = (k, v) => { try { if (v === undefined) return localStorage.getItem('study.' + k); localStorage.setItem('study.' + k, v); } catch (e) {} return null; };

  function math(tex, display) {
    const box = h(display ? 'div' : 'span', { class: display ? 'math-block' : 'math' });
    try { if (!window.katex) throw new Error('no katex'); window.katex.render(tex, box, { displayMode: display, throwOnError: false, trust: false, output: 'htmlAndMathml' }); }
    catch (e) { box.textContent = (display ? '$$' : '$') + tex + (display ? '$$' : '$'); box.classList.add('math-raw'); }
    return box;
  }
  const stripDollars = (t) => { t = t.trim(); return t.length > 1 && t[0] === '$' && t[t.length - 1] === '$' ? t.slice(1, -1).trim() : t; };
  function inline(text) {
    const out = []; const re = /(\$`[^`\n]+`\$)|(\$\$[^\n]+?\$\$)|(`[^`]+`)|(\*\*[^*]+\*\*)|(__[^_]+__)|(\*[^*\s][^*]*\*)|(\b_[^_\s][^_]*_\b)|(\[[^\]]+\]\(https?:\/\/[^)\s]+\))|((?<!\\)\$(?=\S)[^$\n]*?[^\s$\\]\$(?!\d))/g; let last = 0, m;
    while ((m = re.exec(text))) {
      if (m.index > last) out.push(text.slice(last, m.index)); const t = m[0];
      if (m[1]) out.push(math(stripDollars(t.slice(2, -2)), false)); else if (m[2]) out.push(math(t.slice(2, -2).trim(), true));
      else if (m[3]) { const c = t.slice(1, -1), mm = /^\$([^$]+)\$$/.exec(c.trim()); out.push(mm ? math(mm[1].trim(), false) : h('code', { text: c })); }
      else if (m[4] || m[5]) out.push(h('strong', {}, inline(t.slice(2, -2)))); else if (m[6] || m[7]) out.push(h('em', {}, inline(t.slice(1, -1))));
      else if (m[8]) { const mm = /^\[([^\]]+)\]\((.+)\)$/.exec(t); out.push(h('a', { href: mm[2], target: '_blank', rel: 'noopener noreferrer', text: mm[1] })); } else out.push(math(t.slice(1, -1).trim(), false));
      last = m.index + t.length;
    }
    if (last < text.length) out.push(text.slice(last)); return out;
  }
  function markdown(src) {
    const root = h('div'), lines = src.replace(/\r\n/g, '\n').split('\n'); let i = 0;
    while (i < lines.length) {
      const ln = lines[i];
      if (/^```(math|latex|tex)\s*$/i.test(ln)) { const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++; root.append(math(buf.join('\n'), true)); continue; }
      if (/^```/.test(ln)) { const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++; root.append(h('pre', {}, h('code', { text: buf.join('\n') }))); continue; }
      if (/^\s*\$\$/.test(ln)) {
        const one = /^\s*\$\$(.+?)\$\$\s*$/.exec(ln);
        if (one) { root.append(math(one[1].trim(), true)); i++; continue; }
        const first = ln.replace(/^\s*\$\$/, ''), buf = [first]; let j = i + 1, closed = false;
        while (j < lines.length && j - i < 200) { const e = lines[j]; if (/\$\$\s*$/.test(e)) { buf.push(e.replace(/\$\$\s*$/, '')); closed = true; break; } buf.push(e); j++; }
        if (closed) { root.append(math(buf.join('\n').trim(), true)); i = j + 1; continue; }
      }
      let m;
      if ((m = /^(#{1,6})\s+(.*)$/.exec(ln))) { root.append(h('h' + m[1].length, {}, inline(m[2]))); i++; continue; }
      if (/^\s*([-*_])\1\1+\s*$/.test(ln)) { root.append(h('hr')); i++; continue; }
      if (/^>\s?/.test(ln)) { const buf = []; while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, '')); root.append(h('blockquote', {}, inline(buf.join(' ')))); continue; }
      if (/^\s*\|.*\|\s*$/.test(ln) && i + 1 < lines.length && /^\s*\|?[\s:|-]+\|?\s*$/.test(lines[i + 1]) && lines[i + 1].includes('-')) {
        const cells = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim()); const head = cells(ln); i += 2; const body = [];
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) body.push(cells(lines[i++]));
        root.append(h('table', {}, h('thead', {}, h('tr', {}, head.map((c) => h('th', {}, inline(c))))), h('tbody', {}, body.map((r) => h('tr', {}, r.map((c) => h('td', {}, inline(c)))))))); continue;
      }
      if (/^\s*([-*+]|\d+[.)])\s+/.test(ln)) {
        const ordered = /^\s*\d/.test(ln), list = h(ordered ? 'ol' : 'ul'); const stack = [{ ind: (/^\s*/.exec(ln)[0].length), el: list }];
        while (i < lines.length && /^\s*([-*+]|\d+[.)])\s+/.test(lines[i])) {
          const mm = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/.exec(lines[i]), ind = mm[1].length; let txt = mm[3];
          while (stack.length > 1 && ind < stack[stack.length - 1].ind) stack.pop();
          if (ind > stack[stack.length - 1].ind) { const sub = h(/\d/.test(mm[2]) ? 'ol' : 'ul'); const parent = stack[stack.length - 1].el.lastElementChild; (parent || stack[stack.length - 1].el).append(sub); stack.push({ ind, el: sub }); }
          const task = /^\[( |x|X)\]\s+(.*)$/.exec(txt); const li = h('li', {}); if (task) { li.append(h('input', { type: 'checkbox', disabled: true, checked: task[1] !== ' ' }), ' '); txt = task[2]; } li.append(inline(txt)); stack[stack.length - 1].el.append(li); i++;
        }
        root.append(list); continue;
      }
      if (!ln.trim()) { i++; continue; }
      const buf = []; while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|```|\s*\$\$|>|\s*([-*+]|\d+[.)])\s)/.test(lines[i])) buf.push(lines[i++]); root.append(h('p', {}, inline(buf.join(' '))));
    }
    return root;
  }

  async function openDoc(rel) {
    if (docs.has(rel)) return docs.get(rel);
    const r = await api('/api/file?rel=' + encodeURIComponent(rel));
    const d = { rel: r.rel, name: r.name, kind: r.kind, text: r.text || '', orig: r.text || '', sha: r.sha, eol: r.eol || 'lf', lang: r.lang, dirty: false, editable: r.editable, note: r.note, mode: null, wrap: r.lang === 'markdown', savedAt: null, url: null, conflict: false };
    if (r.kind === 'pdf' || r.kind === 'image' || r.kind === 'audio') { const resp = await fetch('/api/raw?rel=' + encodeURIComponent(rel), { headers: { 'X-Token': TOKEN } }); if (!resp.ok) throw new Error('Could not load the preview'); d.url = URL.createObjectURL(await resp.blob()); }
    docs.set(rel, d); return d;
  }
  const openRels = () => secs.flatMap((s) => s.tabs);
  const shownRel = (i) => secs[i].tabs[secs[i].on] || null;
  const shown = () => secs.map((s, i) => shownRel(i)).filter(Boolean);
  const used = () => secs.filter((s) => s.tabs.length).length;
  const cur = () => docs.get(shownRel(focus)) || null;
  const keep = () => { try { sessionStorage.setItem('study.secs', JSON.stringify({ secs, focus, split })); } catch (e) {} };
  const setUrl = () => history.replaceState(null, '', '#/edit' + (shownRel(focus) ? '/' + encodeURIComponent(shownRel(focus)) : ''));
  function dropDoc(rel) { const d = docs.get(rel); if (d && !openRels().includes(rel)) { if (d.url) URL.revokeObjectURL(d.url); docs.delete(rel); } }
  function tidy() {
    secs.forEach((s) => { s.tabs = s.tabs.filter((t) => docs.has(t)); s.on = Math.max(0, Math.min(s.on, s.tabs.length - 1)); });
    if (!secs[focus].tabs.length) { const i = secs.findIndex((s) => s.tabs.length); focus = i < 0 ? 0 : i; }
  }
  async function closeTab(si, rel, quiet) {
    const d = docs.get(rel), s = secs[si]; if (!s.tabs.includes(rel)) return false;
    if (d && d.dirty && !(await dialog({ title: 'Discard unsaved changes?', text: d.rel, ok: 'Discard', danger: true }))) return false;
    const at = s.tabs.indexOf(rel); if (at < 0) return false;
    s.tabs.splice(at, 1); if (s.on >= at && s.on > 0) s.on--;
    dropDoc(rel); if (!quiet) { tidy(); keep(); setUrl(); draw(); }
    return true;
  }
  async function show(rel, side, at) {
    let d; try { d = await openDoc(rel); } catch (e) { toast(e.message, { err: true }); return; }
    const where = secs.findIndex((s) => s.tabs.includes(d.rel));
    let si = at;
    if (si === undefined) {
      if (side && openRels().some((t) => t !== d.rel)) {
        if (where >= 0 && secs[where].tabs.length === 1) si = where;
        else { si = secs.findIndex((s) => !s.tabs.length); if (si < 0) { si = where >= 0 ? where : focus; toast('All four sections are in use: it is a tab here. Drag it to rearrange.', { ms: 3000 }); } }
      } else si = where >= 0 ? where : focus;
    }
    const s = secs[si];
    if (!s.tabs.includes(d.rel) && s.tabs.length >= MAX_TABS) { toast(`A section holds at most ${MAX_TABS} files: close one first`, { err: true }); dropDoc(d.rel); return; }
    if (where >= 0 && where !== si) { const o = secs[where], k = o.tabs.indexOf(d.rel); o.tabs.splice(k, 1); if (o.on >= k && o.on > 0) o.on--; }
    if (!s.tabs.includes(d.rel)) s.tabs.push(d.rel);
    s.on = s.tabs.indexOf(d.rel); focus = si;
    const m = modOf(d.rel); if (m && m !== mod) { mod = m; ls('mod', mod); }
    keep(); setUrl(); draw();
  }
  function startDrag(e, rel) { dragRel = rel; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', F.base(rel)); setTimeout(() => { if (host && dragRel) host.classList.add('arranging'); }, 0); }
  function endDrag() { dragRel = null; if (host) { host.classList.remove('arranging'); $$('.st-drop .zone.over', host).forEach((z) => z.classList.remove('over')); } }
  function dropZones() {
    return h('div', { class: 'st-drop', 'aria-hidden': 'true' }, SEC.map((name, i) => {
      const z = h('div', { class: 'zone', dataset: { zone: i } }, h('b', { text: name }), h('span', { text: secs[i].tabs.length ? `${secs[i].tabs.length} open here` : 'empty' }));
      z.addEventListener('dragover', (e) => { if (!dragRel) return; e.preventDefault(); e.dataTransfer.dropEffect = 'move'; z.classList.add('over'); });
      z.addEventListener('dragleave', () => z.classList.remove('over'));
      z.addEventListener('drop', (e) => { e.preventDefault(); const rel = dragRel; endDrag(); if (rel) show(rel, false, i); });
      return z;
    }));
  }
  function arrangeMenu(e, rel, si) {
    e.preventDefault(); e.stopPropagation();
    const here = si !== undefined && si >= 0, s = here ? secs[si] : null, r = e.currentTarget.getBoundingClientRect(), x = e.clientX || r.left, y = e.clientY || r.bottom;
    const d = here ? docs.get(rel) : null, own = [];
    if (d && d.kind === 'text' && d.lang === 'markdown') own.push(...[['preview', 'Read'], ['edit', 'Edit'], ['both', 'Both']].map(([k, l]) => ({ label: 'View: ' + l, disabled: modeOf(d) === k, fn: () => { d.mode = k; focus = si; draw(); } })));
    if (d && d.editable && d.dirty) own.push({ label: 'Revert to the saved text', fn: () => revert(d) });
    if (d && d.url) own.push({ label: 'Open in a browser tab', fn: () => window.open(d.url, '_blank', 'noopener') });
    if (own.length) own.push('sep');
    ctxMenu(x, y, [...own, ...SEC.map((name, i) => ({ label: (here ? 'Move to ' : 'Open in ') + name.toLowerCase(), disabled: here && i === si, fn: () => show(rel, false, i) })),
      ...(here ? ['sep', { label: 'Close', fn: () => closeTab(si, rel) },
        { label: 'Close the others here', disabled: s.tabs.length < 2, fn: async () => { for (const t of s.tabs.filter((t) => t !== rel)) if (!(await closeTab(si, t, true))) break; tidy(); keep(); setUrl(); draw(); } }] : [])]);
  }
  const PANE = { l: { v: 'st-l', def: 236, min: 170, max: 520 }, r: { v: 'st-r', def: 340, min: 260, max: 760 } };
  function paneWidth(k, px) {
    const p = PANE[k], w = Math.round(Math.max(p.min, Math.min(p.max, px)));
    if (host) host.style.setProperty('--' + p.v, w + 'px');
    return w;
  }
  function paneGrip(k) {
    const p = PANE[k], el = h('div', { class: 'st-grip ' + k, role: 'separator', 'aria-orientation': 'vertical', tabindex: '0', 'aria-label': k === 'l' ? 'Width of the file list' : 'Width of the assistant', title: 'Drag to resize. Double-click: default width. Arrow keys: 16px.' });
    const cur = () => parseInt(getComputedStyle(host).getPropertyValue('--' + p.v), 10) || p.def;
    el.addEventListener('dblclick', () => { ls(p.v, String(paneWidth(k, p.def))); });
    el.addEventListener('keydown', (e) => { const d = { ArrowLeft: -16, ArrowRight: 16 }[e.key]; if (!d) return; e.preventDefault(); ls(p.v, String(paneWidth(k, cur() + (k === 'l' ? d : -d)))); });
    el.addEventListener('pointerdown', (e) => {
      if (e.button) return; e.preventDefault(); el.setPointerCapture(e.pointerId); host.classList.add('resizing'); el.classList.add('on');
      const x0 = e.clientX, w0 = cur();
      const move = (ev) => paneWidth(k, w0 + (k === 'l' ? ev.clientX - x0 : x0 - ev.clientX));
      const up = () => { el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); el.classList.remove('on'); if (host) { host.classList.remove('resizing'); ls(p.v, String(cur())); } };
      el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
    });
    return el;
  }
  function splitter(kind, ri) {
    const key = kind === 'v' ? 'c' + ri : 'row';
    const el = h('div', { class: 'st-split ' + kind, role: 'separator', 'aria-orientation': kind === 'v' ? 'vertical' : 'horizontal', title: 'Drag to resize. Double-click: equal halves.' });
    el.addEventListener('dblclick', () => { split[key] = 50; keep(); draw(); });
    el.addEventListener('pointerdown', (e) => {
      e.preventDefault(); el.setPointerCapture(e.pointerId); host.classList.add('resizing');
      const box = (kind === 'v' ? el.parentElement : $('.st-tiles', host)).getBoundingClientRect(), a = el.previousElementSibling, b = el.nextElementSibling;
      const move = (ev) => { const part = kind === 'v' ? (ev.clientX - box.left) / box.width : (ev.clientY - box.top) / box.height, v = Math.round(Math.max(18, Math.min(82, part * 100))); split[key] = v; a.style.flexGrow = v; b.style.flexGrow = 100 - v; };
      const up = () => { el.removeEventListener('pointermove', move); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); if (host) host.classList.remove('resizing'); keep(); };
      el.addEventListener('pointermove', move); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
    });
    return el;
  }
  const save = safe(async (d, force) => {
    if (saving || !d || !d.editable) return; saving = true;
    try {
      const r = await api('/api/file/save', { rel: d.rel, text: d.text, sha: d.sha, eol: d.eol, force: !!force });
      d.sha = r.sha; d.orig = d.text; d.dirty = false; d.conflict = false; d.savedAt = new Date(); toast(r.changed ? 'Saved' : 'No changes to save', { ms: 1500 });
    } catch (e) {
      if (e.status === 409) { saving = false; const ok = await dialog({ title: 'This file changed on disk', text: 'Saved elsewhere after you opened it. Overwrite keeps yours and backs up the other; reloading drops your edits.', ok: 'Overwrite', cancel: 'Keep editing' }); if (ok) { await save(d, true); } return; }
      throw e;
    } finally { saving = false; }
    chrome();
  });
  async function compileLatex(d) {
    if (d.dirty) return toast('Save this .tex file before compiling it.', { err: true });
    const response = await fetch('/api/latex/compile', {
      method: 'POST',
      headers: { 'X-Token': TOKEN, 'Content-Type': 'application/json' },
      body: JSON.stringify({ rel: d.rel }),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.error || response.statusText);
    }
    const url = URL.createObjectURL(await response.blob());
    const dlg = h('dialog', { class: 'latex-dialog' },
      h('header', {}, h('b', { text: 'Compiled PDF: ' + d.name }), h('span', { class: 'sp' }),
        h('button', { class: 'ghost', text: 'Close', onclick: () => dlg.close() })),
      h('iframe', { src: url, title: 'Compiled PDF for ' + d.name }));
    dlg.addEventListener('close', () => { URL.revokeObjectURL(url); dlg.remove(); });
    document.body.append(dlg); dlg.showModal();
  }
  const revert = (d) => { d.text = d.orig; d.dirty = false; draw(); refreshReplace(); };
  async function reload(d) { const r = await api('/api/file?rel=' + encodeURIComponent(d.rel)); d.text = d.orig = r.text || ''; d.sha = r.sha; d.eol = r.eol; d.dirty = false; d.conflict = false; draw(); refreshReplace(); }
  async function checkDisk() {
    if (saving) return; let redraw = false;
    for (const rel of openRels()) {
      const d = docs.get(rel); if (!d || d.kind !== 'text') continue;
      try { const r = await api('/api/file?rel=' + encodeURIComponent(d.rel)); if (r.sha && r.sha !== d.sha) { if (!d.dirty) { d.text = d.orig = r.text; d.sha = r.sha; d.eol = r.eol; redraw = true; } else d.conflict = true; } } catch (e) {}
    }
    if (redraw) { toast('Reloaded: a file changed on disk', { ms: 2500 }); draw(); } else chrome();
  }

  const YEAR = /^(y|yr|year)[\s_-]*0*\d{1,2}$/i;
  const modules = () => (tree ? tree.root.kids.filter((k) => k.type === 'dir' && !k.virtual).flatMap((k) => (YEAR.test(k.name) ? k.kids.filter((x) => x.type === 'dir' && !x.virtual).map((x) => x.rel) : [k.name])) : []);
  const modOf = (rel) => modules().filter((m) => rel.startsWith(m + '/')).sort((a, b) => b.length - a.length)[0] || '';
  const inMod = (rel) => { const m = modOf(rel); return m ? rel.slice(m.length + 1) : rel; };
  const dirIn = (rel) => inMod(rel).split('/').slice(0, -1).join('/');
  function moduleFiles() {
    let m = tree ? tree.root : null; for (const part of (mod ? mod.split('/') : ['\u0000'])) m = m && m.kids.find((k) => k.type === 'dir' && k.name === part); const out = [];
    (function w(n) { if (n.type === 'file') { if (!['new', 'ignored', 'missing', 'archived'].includes(n.status) && F.inEditor(n.name)) out.push(n); } else n.kids.forEach(w); })(m || { type: 'dir', kids: [] });
    return out;
  }
  function drawSide() {
    const side = $('.st-side', host); if (!side) return;
    if (!shut) { try { shut = new Set(JSON.parse(ls('shut') || '[]')); } catch (e) { shut = new Set(); } }
    const files = moduleFiles().filter((f) => !fq || f.rel.toLowerCase().includes(fq)), groups = new Map();
    files.forEach((f) => { const g = dirIn(f.rel); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(f); });
    const dirs = new Set(['']);
    groups.forEach((_, g) => { const p = g.split('/'); for (let i = 1; i <= p.length; i++) dirs.add(p.slice(0, i).join('/')); });
    dirs.delete('');
    const inside = (d, top) => d === top || d.startsWith(top + '/'), key = (d) => mod + '\0' + d;
    const count = (d) => files.filter((f) => inside(dirIn(f.rel), d)).length;
    const hidden = (d) => !fq && [...shut].some((k) => k.startsWith(mod + '\0') && d.startsWith(k.slice(mod.length + 1) + '/'));
    const flip = (d, alt) => {
      const all = [...dirs].filter((x) => inside(x, d));
      if (shut.has(key(d))) { shut.delete(key(d)); if (alt) all.forEach((x) => shut.delete(key(x))); }
      else all.forEach((x) => shut.add(key(x)));
      ls('shut', JSON.stringify([...shut])); drawSide();
    };
    const fileRow = (f, depth) => h('div', { class: 'st-file' + (openRels().includes(f.rel) ? ' open' : ''), role: 'listitem', style: { 'padding-left': 6 + (depth + 1) * 14 + 'px' }, draggable: 'true', title: f.rel + '\nClick: open as a tab · Alt-click: in a section of its own · Drag: onto the section you want', dataset: { rel: f.rel },
      onclick: (e) => show(f.rel, e.altKey || e.metaKey || e.ctrlKey), ondragstart: (e) => startDrag(e, f.rel), oncontextmenu: (e) => arrangeMenu(e, f.rel) },
      h('span', { class: 'fic s-' + (F.ext(f.name) === 'pdf' ? 'update' : f.status === 'generated' ? 'new' : 'local') }, icon('file')), h('span', { class: 'name', text: f.name }),
      h('button', { class: 'ghost st-own', title: 'Open in a section of its own', 'aria-label': 'Open ' + f.name + ' beside', text: '⧉', onclick: (e) => { e.stopPropagation(); show(f.rel, true); } }));
    const list = h('div', { class: 'st-files', role: 'list', 'aria-label': 'Files of ' + mod });
    const rootFiles = groups.get('') || [];
    if (rootFiles.length) {
      const k = key(''), closed = !fq && shut.has(k);
      list.append(h('button', { class: 'st-folder ghost', 'aria-expanded': String(!closed), title: closed ? 'Show the files' : 'Hide the files', onclick: () => { closed ? shut.delete(k) : shut.add(k); ls('shut', JSON.stringify([...shut])); drawSide(); } },
        h('span', { class: 'st-caret', text: closed ? '▸' : '▾' }), 'Module folder', closed ? h('span', { class: 'muted', text: ` (${rootFiles.length})` }) : null), closed ? [] : rootFiles.map((f) => fileRow(f, 0)));
    }
    [...dirs].sort(pathCmp).filter((d) => !hidden(d)).forEach((d) => {
      const closed = !fq && shut.has(key(d)), depth = d.split('/').length - 1, own = groups.get(d) || [];
      list.append(h('button', { class: 'st-folder ghost', style: { 'padding-left': 6 + depth * 14 + 'px' }, 'aria-expanded': String(!closed), title: (closed ? 'Show' : 'Hide') + ' this folder and what is in it (Alt-click when showing: open every level below too)', onclick: (e) => flip(d, e.altKey) },
        h('span', { class: 'st-caret', text: closed ? '▸' : '▾' }), d.split('/').pop(), closed ? h('span', { class: 'muted', text: ` (${count(d)})` }) : null), closed ? [] : own.map((f) => fileRow(f, depth)));
    });
    if (!files.length) list.append(h('div', { class: 'muted st-none', text: !modules().length ? 'No module folder yet. Set the study folder under Settings.' : fq ? 'Nothing matches.' : 'No notes, PDFs or text files in this module yet.' }));
    const pick = h('select', { 'aria-label': 'Module', onchange: (e) => { mod = e.target.value; ls('mod', mod); fq = ''; drawSide(); quickMenu(); } }, modules().map((m) => h('option', { value: m, text: m, selected: m === mod })));
    const search = h('input', { type: 'search', placeholder: 'Filter files', 'aria-label': 'Filter files', value: fq, oninput: (e) => { fq = e.target.value.trim().toLowerCase(); const pos = e.target.selectionStart; drawSide(); const i = $('.st-side input[aria-label="Filter files"]', host); if (i) { i.focus(); i.setSelectionRange(pos, pos); } } });
    const courseOpts = [['*', 'All courses'], ...modules().map((m) => [m, m])];
    const course = h('select', { 'aria-label': 'Search course', onchange: (e) => { noteCourse = e.target.value; } },
      courseOpts.map(([v, label]) => h('option', { value: v, text: label, selected: v === noteCourse })));
    const query = h('input', { type: 'search', placeholder: 'Search note contents', 'aria-label': 'Search note contents', value: noteQuery,
      oninput: (e) => { noteQuery = e.target.value; } });
    const results = h('div', { class: 'st-note-results', 'aria-live': 'polite' });
    const paintResults = () => {
      clear(results);
      if (noteSearchError) return results.append(h('p', { class: 'err', text: noteSearchError }));
      if (!noteSearch) return;
      if (!noteSearch.total) return results.append(h('p', { class: 'muted', text: 'No matching notes.' }));
      results.append(h('p', { class: 'muted', text: `${noteSearch.total} match${noteSearch.total === 1 ? '' : 'es'}${noteSearch.truncated ? ' (first 100 shown)' : ''}` }));
      noteSearch.results.forEach((result) => results.append(h('button', { class: 'st-note-result', title: result.rel, onclick: () => show(result.rel, false) },
        h('b', { text: result.name }), h('span', { class: 'muted', text: result.module }), h('span', { class: 'st-note-snippet', text: result.snippet }))));
    };
    paintResults();
    const searchNotes = async (e) => {
      e.preventDefault();
      noteSearch = null; noteSearchError = '';
      try {
        noteSearch = await api('/api/notes/search?q=' + encodeURIComponent(noteQuery) + '&module=' + encodeURIComponent(noteCourse));
      } catch (error) { noteSearchError = error.message; }
      paintResults();
    };
    const noteForm = h('form', { class: 'st-note-search', onsubmit: safe(searchNotes) }, query, course, h('button', { text: 'Search notes' }), results);
    clear(side).append(paneGrip('l'), h('div', { class: 'st-pick' }, pick, h('button', { class: 'primary', id: 'newfile', text: 'New file', title: 'Create a note or another text file in this module', disabled: !mod, onclick: () => newFile() })), search, noteForm, list);
  }

  const modeOf = (d) => (d.lang !== 'markdown' ? 'edit' : d.mode || (used() === 1 ? 'both' : d.text.trim() ? 'preview' : 'edit'));
  function chrome() {
    if (!host) return;
    refs.forEach((r, i) => {
      const d = docs.get(shownRel(i)); if (!d || !r) return;
      r.el.classList.toggle('focus', i === focus); r.dots.forEach((dot, rel) => { const x = docs.get(rel); dot.hidden = !(x && x.dirty); });
      if (r.save) r.save.disabled = !d.dirty; if (r.rev) r.rev.hidden = !d.dirty; if (r.compile) r.compile.disabled = d.dirty; r.warn.hidden = !d.conflict; r.rel.hidden = !d.conflict;
    });
    status(); ctxLine(); quickMenu();
  }
  function status() {
    const el = host && $('.edbar', host); if (!el) return; const d = cur(); clear(el); if (!d) return;
    if (d.kind !== 'text') { el.append(h('span', { text: d.kind === 'pdf' ? 'PDF' : d.kind === 'image' ? 'Image' : d.kind === 'audio' ? 'Audio' : 'Read only' }), h('span', { text: d.rel })); return; }
    const ta = refs[focus] && refs[focus].ta; let ln = 1, col = 1; if (ta) { const p = ta.selectionStart, before = d.text.slice(0, p); ln = before.split('\n').length; col = p - before.lastIndexOf('\n'); }
    const words = (d.text.match(/\S+/g) || []).length;
    el.append(h('span', { text: d.rel.split('/').join(' › ') }), ta ? h('span', { text: `Ln ${ln}, Col ${col}` }) : null, h('span', { text: `${words} words` }), h('span', { class: 'sp' }), h('span', { text: d.dirty ? 'Unsaved changes' : d.savedAt ? 'Saved ' + d.savedAt.toLocaleTimeString() : 'Up to date' }));
  }
  function setFocus(i) { if (i === focus || !secs[i].tabs.length) return; focus = i; keep(); setUrl(); chrome(); }
  function section(i) {
    const s = secs[i], rel = s.tabs[s.on], d = docs.get(rel), r = { ta: null, prev: null, dots: new Map() }; refs[i] = r;
    const mode = modeOf(d), body = h('div', { class: 'edbody' + (mode === 'both' ? ' split' : '') });
    r.warn = h('span', { class: 'stt s-update', text: 'Changed on disk', hidden: !d.conflict }); r.rel = h('button', { text: 'Reload', hidden: !d.conflict, onclick: () => reload(d) });
    r.rev = d.editable ? h('button', { class: 'ghost', text: 'Revert', hidden: !d.dirty, title: 'Back to the saved text', onclick: () => revert(d) }) : null;
    r.save = d.editable ? h('button', { class: 'primary save', 'aria-label': 'Save', title: 'Save (Ctrl/Cmd S)', disabled: !d.dirty, onclick: () => save(d) }, icon('save'), h('span', { class: 'l', text: 'Save' })) : null;
    r.compile = d.kind === 'text' && d.rel.toLowerCase().endsWith('.tex')
      ? h('button', { class: 'ghost', text: 'Compile PDF', title: d.dirty ? 'Save before compiling' : 'Compile with local pdflatex; output stays temporary', disabled: d.dirty, onclick: safe(() => compileLatex(d)) })
      : null;
    const modes = d.kind === 'text' && d.lang === 'markdown' ? h('div', { class: 'seg sm', role: 'group', 'aria-label': 'View of ' + d.name }, [['preview', 'Read', 'eye'], ['edit', 'Edit', 'edit'], ['both', 'Both', 'columns']].map(([k, l, ic], n, all) => h('button', { 'aria-label': l, title: l, 'aria-pressed': String(mode === k),
      onclick: (e) => {
        const alone = mode === k && [...e.currentTarget.parentElement.children].every((b) => b === e.currentTarget || !b.offsetWidth);
        d.mode = alone ? all[(n + 1) % all.length][0] : k; focus = i; draw();
      } }, icon(ic), h('span', { class: 'l', text: l })))) : null;
    const tabs = h('div', { class: 'sec-tabs', role: 'tablist', 'aria-label': SEC[i] }, s.tabs.map((t) => {
      const td = docs.get(t), dot = h('span', { class: 'dot', title: 'Unsaved', hidden: !td.dirty }); r.dots.set(t, dot);
      return h('div', { class: 'sec-tab' + (t === rel ? ' on' : ''), role: 'tab', 'aria-selected': String(t === rel), draggable: 'true', title: td.rel + '\nDrag onto another section to move it · right-click for more', dataset: { rel: t },
        onclick: () => { if (t !== rel || focus !== i) { s.on = s.tabs.indexOf(t); focus = i; keep(); setUrl(); draw(); } }, ondragstart: (e) => startDrag(e, t), oncontextmenu: (e) => arrangeMenu(e, t, i) },
        dot, h('span', { class: 'name', text: td.name }), h('button', { class: 'ghost x', 'aria-label': 'Close ' + td.name, title: 'Close', text: '×', onclick: (e) => { e.stopPropagation(); closeTab(i, t); } }));
    }));
    tabs.addEventListener('wheel', (e) => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { tabs.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
    r.tab = h('header', { class: 'edtab', title: SEC[i] }, tabs, h('div', { class: 'sec-tools' }, r.warn, r.rel, modes, r.rev, r.save, r.compile,
      d.url ? h('button', { class: 'ghost newtab', text: 'New tab', title: 'Open in a browser tab', onclick: () => window.open(d.url, '_blank', 'noopener') }) : null,
      h('button', { class: 'ghost icon arr', 'aria-label': 'Arrange ' + d.name, title: 'Move to another section', onclick: (e) => arrangeMenu(e, rel, i) }, icon('more'))));
    if (d.kind === 'pdf') body.append(h('iframe', { src: d.url, title: d.name }));
    else if (d.kind === 'image') body.append(h('img', { src: d.url, alt: d.name }));
    else if (d.kind === 'audio') body.append(h('audio', { src: d.url, controls: true, title: d.name, style: { margin: 'auto', width: 'min(32rem, 90%)' } }));
    else if (d.kind !== 'text') body.append(h('div', { class: 'empty', style: { margin: 'auto' } }, h('b', { text: 'This file cannot be shown here' }), d.note || (d.kind === 'toolarge' ? 'It is larger than 2 MB.' : 'Only text files, PDFs, images and audio open here.')));
    else {
      if (mode !== 'preview') {
        const ta = r.ta = h('textarea', { spellcheck: 'false', 'aria-label': 'Editing ' + d.name, wrap: d.wrap ? 'soft' : 'off', style: { 'white-space': d.wrap ? 'pre-wrap' : 'pre' } }); ta.value = d.text;
        ta.addEventListener('input', () => { d.text = ta.value; refreshReplace(); const was = d.dirty; d.dirty = d.text !== d.orig; if (was !== d.dirty) chrome(); else status(); if (r.prev) renderPrev(d, r); });
        ta.addEventListener('keyup', status); ta.addEventListener('click', status); ta.addEventListener('keydown', (e) => onKey(e, d, ta));
        ta.addEventListener('blur', () => { d.pos = ta.selectionStart; d.end = ta.selectionEnd; d.scroll = ta.scrollTop; });
        body.append(ta);
        if (d.pos) { ta.selectionStart = ta.selectionEnd = d.pos; ta.scrollTop = d.scroll || 0; }
      }
      if (mode !== 'edit') {
        r.prev = h('div', { class: 'md', 'aria-label': 'Preview of ' + d.name }); body.append(r.prev); clear(r.prev).append(markdown(d.text));
        if (r.ta) { let lock = false; r.ta.addEventListener('scroll', () => { if (lock) return; lock = true; r.prev.scrollTop = (r.ta.scrollTop / Math.max(1, r.ta.scrollHeight - r.ta.clientHeight)) * (r.prev.scrollHeight - r.prev.clientHeight); requestAnimationFrame(() => lock = false); }); }
      }
    }
    r.el = h('article', { class: 'tile' + (i === focus ? ' focus' : ''), dataset: { i }, 'aria-label': SEC[i] + ': ' + d.name }, r.tab, body);
    r.el.addEventListener('focusin', () => setFocus(i)); r.el.addEventListener('mousedown', () => setFocus(i));
    return r.el;
  }
  function draw() {
    if (!host) return; refs = []; tidy();
    const grid = clear($('.st-tiles', host)), n = used(); grid.dataset.n = n;
    if (!n) grid.append(h('div', { class: 'empty st-empty' }, h('b', { text: 'Nothing open' }), h('p', { text: 'Pick a file on the left, or drag one onto a section. Alt-click opens it in a new section.' }), h('button', { text: 'Create a new file', onclick: () => newFile() })));
    else {
      const rows = [[0, 1], [2, 3]].map((ids) => ids.filter((i) => secs[i].tabs.length));
      const els = rows.map((ids, ri) => {
        if (!ids.length) return null;
        const row = h('div', { class: 'st-row', style: { 'flex-grow': rows[0].length && rows[1].length ? (ri ? 100 - split.row : split.row) : 1 } });
        ids.forEach((i, k) => { if (k) row.append(splitter('v', ri)); const el = section(i); el.style.flexGrow = ids.length === 2 ? (k ? 100 - split['c' + ri] : split['c' + ri]) : 1; row.append(el); });
        return row;
      });
      if (els[0]) grid.append(els[0]); if (els[0] && els[1]) grid.append(splitter('h')); if (els[1]) grid.append(els[1]);
    }
    grid.append(dropZones());
    $$('.sec-tab.on', grid).forEach((t) => { const strip = t.parentElement; if (t.offsetLeft < strip.scrollLeft || t.offsetLeft + t.offsetWidth > strip.scrollLeft + strip.clientWidth) strip.scrollLeft = t.offsetLeft - 8; });
    drawSide(); chrome();
    const ta = refs[focus] && refs[focus].ta; if (ta && !document.querySelector('dialog[open]') && !(document.activeElement && document.activeElement.closest('.st-ai, .st-side'))) ta.focus({ preventScroll: true });
  }
  const pts = new WeakMap(); function renderPrev(d, r) { clearTimeout(pts.get(r)); pts.set(r, setTimeout(() => { if (r.prev) clear(r.prev).append(markdown(d.text)); }, 120)); }
  function onKey(e, d, ta) {
    const k = e.key; if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === 's') { e.preventDefault(); save(d); return; }
    d.pos = ta.selectionStart; d.scroll = ta.scrollTop;
    const edit = (start, end, text, selS, selE) => { ta.focus(); ta.setSelectionRange(start, end); if (!document.execCommand || !document.execCommand('insertText', false, text)) { ta.setRangeText(text, start, end, 'end'); ta.dispatchEvent(new Event('input')); } if (selS !== undefined) ta.setSelectionRange(selS, selE); };
    if (k === 'Tab') {
      e.preventDefault(); const s = ta.selectionStart, en = ta.selectionEnd, v = ta.value;
      if (s === en && !e.shiftKey) return edit(s, en, '    ');
      const ls_ = v.lastIndexOf('\n', s - 1) + 1, block = v.slice(ls_, en), lines = block.split('\n');
      const nb = lines.map((l) => e.shiftKey ? l.replace(/^( {1,4}|\t)/, '') : '    ' + l).join('\n'); edit(ls_, en, nb, ls_, ls_ + nb.length);
    } else if (k === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.isComposing) {
      const s = ta.selectionStart, v = ta.value, ls_ = v.lastIndexOf('\n', s - 1) + 1, line = v.slice(ls_, s), ind = /^\s*/.exec(line)[0]; let extra = '';
      const li = /^(\s*)([-*+]|\d+\.)\s(\[[ x]\]\s)?/.exec(line);
      if (d.lang === 'markdown' && li) { if (line.trim() === li[0].trim()) { e.preventDefault(); return edit(ls_, s, '', ls_, ls_); } e.preventDefault(); const mark = /\d/.test(li[2]) ? (parseInt(li[2], 10) + 1) + '.' : li[2]; return edit(s, ta.selectionEnd, '\n' + li[1] + mark + ' ' + (li[3] ? '[ ] ' : '')); }
      if (/[:{(\[]\s*$/.test(line)) extra = '    '; if (ind || extra) { e.preventDefault(); edit(s, ta.selectionEnd, '\n' + ind + extra); }
    }
  }

  const KINDS = [['md', 'Note (Markdown)', (t) => `# ${t}\n\n`], ['txt', 'Plain text', () => ''], ['py', 'Python', (t) => `"""${t}"""\n\n\ndef main():\n    pass\n\n\nif __name__ == "__main__":\n    main()\n`], ['tex', 'LaTeX', (t) => `\\documentclass{article}\n\\title{${t}}\n\\begin{document}\n\\maketitle\n\n\\end{document}\n`]];
  function newFile(preset) {
    return new Promise((resolve) => {
      if (!mod) { toast('Pick a module first', { err: true }); return resolve(null); }
      const dirs = new Set(['Notes']); moduleFiles().forEach((f) => { const g = dirIn(f.rel); if (g) dirs.add(g); });
      const c = cur(), here = c && c.rel.startsWith(mod + '/') ? dirIn(c.rel) : '';
      const name = h('input', { type: 'text', id: 'nf-name', value: (preset && preset.name) || '', placeholder: 'Week 3 summary' });
      const kind = h('select', { id: 'nf-kind' }, KINDS.map(([k, l]) => h('option', { value: k, text: `${l} (.${k})` })));
      const dir = h('select', { id: 'nf-dir' }, [...dirs].sort(pathCmp).map((x) => h('option', { value: x, text: x, selected: x === (here || 'Notes') })), h('option', { value: '', text: 'Module folder' }));
      const dlg = h('dialog', { class: 'creator' }, h('h3', { text: preset ? 'Save as a new note' : 'New file' }), h('p', { text: 'In ' + mod + '. The folder is created if it does not exist yet.' }),
        h('label', { for: 'nf-name', text: 'Name' }), name, h('label', { for: 'nf-kind', text: 'Type' }), kind, h('label', { for: 'nf-dir', text: 'Folder' }), dir,
        h('div', { class: 'btns' }, h('button', { text: 'Cancel', onclick: () => dlg.close('no') }), h('button', { class: 'primary', text: 'Create', onclick: () => dlg.close('yes') })));
      dlg.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); dlg.close('yes'); } });
      dlg.addEventListener('close', safe(async () => {
        const ok = dlg.returnValue === 'yes', title = name.value.trim().replace(/\.(md|txt|py|tex)$/i, ''); dlg.remove();
        if (!ok) return resolve(null); if (!title) { toast('Give the file a name', { err: true }); return resolve(null); }
        const k = KINDS.find((x) => x[0] === kind.value), rel = [mod, dir.value, title + '.' + k[0]].filter(Boolean).join('/');
        const r = await api('/api/file/new', { rel, text: preset && preset.text !== undefined ? preset.text : k[2](title) });
        tree = await api('/api/tree'); App.S.tree = tree; await show(r.rel, !!preset); resolve(r.rel);
      }));
      document.body.append(dlg); dlg.showModal(); name.focus();
    });
  }

  const openCtx = () => (useOpen ? shown().map((t) => docs.get(t)).filter((d) => d && (d.kind === 'text' || d.kind === 'pdf')) : []);
  function ctxLine() {
    const box = host && $('.st-ctx', host); if (!box) return;
    const open = openCtx();
    clear(box).append(
      h('label', { class: 'ctx-open', title: 'Sends the text of the files on screen (saved or not) with each message. Tabs behind them are not sent.' }, h('input', { type: 'checkbox', checked: useOpen, onchange: (e) => { useOpen = e.target.checked; ctxLine(); } }), h('span', { text: `On screen (${shown().length})` })),
      open.map((d) => h('span', { class: 'chip ctx auto', title: d.rel, text: d.name })),
      pins.map((p, i) => h('span', { class: 'chip ctx', title: p.rel || (p.module ? 'Every note in ' + p.module + '/Notes' : p.text.slice(0, 400)) }, h('span', { text: p.label }), h('button', { class: 'ghost', 'aria-label': 'Remove ' + p.label, text: '×', onclick: () => { pins.splice(i, 1); ctxLine(); } }))),
      !open.length && !pins.length ? h('span', { class: 'faint', text: 'No context: the assistant only sees your message.' }) : null);
  }
  function addSelection() {
    const r = refs[focus], d = cur(); let text = '';
    if (r && r.ta && r.ta.selectionEnd > r.ta.selectionStart) text = r.ta.value.slice(r.ta.selectionStart, r.ta.selectionEnd);
    else if (d && d.kind === 'text' && d.end > d.pos) text = d.text.slice(d.pos, d.end);
    else text = String(window.getSelection ? window.getSelection() : '').trim();
    if (!text.trim()) return toast('Select some text in a section first', { err: true });
    pins.push({ label: `Selection${d ? ' from ' + d.name : ''} (${text.trim().split(/\s+/).length} words)`, text }); ctxLine();
  }
  async function addText() {
    const f = await dialog({ title: 'Give the assistant some text', text: 'An exercise, a paragraph, an error message… Sent with your next messages until you remove it.', fields: [{ name: 'text', label: 'Text', type: 'textarea' }], ok: 'Add' });
    if (f && f.text.trim()) { pins.push({ label: `Pasted text (${f.text.trim().split(/\s+/).length} words)`, text: f.text }); ctxLine(); }
  }
  function addFile() {
    const files = moduleFiles().filter((f) => (F.TEXT.has(F.ext(f.name)) || F.ext(f.name) === 'pdf') && !pins.some((p) => p.rel === f.rel)); if (!files.length) return toast('No more files to add in this module', { err: true });
    const pick = h('select', { id: 'cf-file', size: Math.min(10, Math.max(4, files.length)) }, files.map((f) => h('option', { value: f.rel, text: inMod(f.rel).split('/').join(' / ') })));
    const dlg = h('dialog', {}, h('h3', { text: 'Add a file to the context' }), h('p', { text: 'Its text is sent with your messages. PDFs are read once and the text is reused.' }), h('label', { for: 'cf-file', text: 'File in ' + mod }), pick,
      h('div', { class: 'btns' }, h('button', { text: 'Cancel', onclick: () => dlg.close('no') }), h('button', { class: 'primary', text: 'Add', onclick: () => dlg.close('yes') })));
    pick.addEventListener('dblclick', () => dlg.close('yes'));
    dlg.addEventListener('close', () => { const rel = dlg.returnValue === 'yes' ? pick.value : ''; dlg.remove(); if (rel) { pins.push({ label: F.base(rel), rel }); ctxLine(); } });
    document.body.append(dlg); dlg.showModal(); pick.focus();
  }
  function insert(text, replace) {
    const d = cur(); if (!d || d.kind !== 'text' || !d.editable) return toast('Click into a text tile first', { err: true });
    if (replace) d.text = text; else { const at = typeof d.pos === 'number' ? Math.min(d.pos, d.text.length) : d.text.length; d.text = d.text.slice(0, at) + (at && d.text[at - 1] !== '\n' ? '\n' : '') + text + '\n' + d.text.slice(at); }
    d.dirty = d.text !== d.orig; if (d.lang === 'markdown' && modeOf(d) === 'preview') d.mode = 'both'; draw(); refreshReplace();
    toast(replace ? `Replaced the text of ${d.name}. Not saved yet: Revert undoes it.` : `Inserted into ${d.name}. Not saved yet.`, { ms: 4500 });
  }
  function diffText(before, after) {
    const oldLines = before.split('\n'), newLines = after.split('\n');
    let prefix = 0, suffix = 0;
    while (prefix < oldLines.length && prefix < newLines.length && oldLines[prefix] === newLines[prefix]) prefix++;
    while (suffix < oldLines.length - prefix && suffix < newLines.length - prefix && oldLines[oldLines.length - 1 - suffix] === newLines[newLines.length - 1 - suffix]) suffix++;
    const start = Math.max(0, prefix - 3), oldEnd = oldLines.length - suffix, newEnd = newLines.length - suffix;
    const out = [`@@ -${start + 1},${oldEnd - prefix} +${start + 1},${newEnd - prefix} @@`];
    oldLines.slice(start, prefix).forEach((line) => out.push(' ' + line));
    oldLines.slice(prefix, oldEnd).forEach((line) => out.push('-' + line));
    newLines.slice(prefix, newEnd).forEach((line) => out.push('+' + line));
    oldLines.slice(oldEnd, oldEnd + 3).forEach((line) => out.push(' ' + line));
    return out.join('\n');
  }
  function replaceWithDiff(message) {
    const source = message.source, d = source && docs.get(source.rel);
    if (!d || !d.editable) return toast('Reopen the source file before applying this proposal.', { err: true });
    if (d.text !== source.text) return toast('The source changed after this answer was generated. Send it again before applying edits.', { err: true });
    const dlg = h('dialog', { class: 'st-diff' },
      h('h3', { text: 'Review proposed changes' }),
      h('p', { class: 'muted', text: source.rel }),
      h('pre', { class: 'st-diff-text', text: diffText(source.text, message.text) }),
      h('div', { class: 'btns' },
        h('button', { text: 'Cancel', onclick: () => dlg.close('no') }),
        h('button', { class: 'primary', text: 'Apply changes', onclick: safe(async () => {
          const current = await api('/api/file?rel=' + encodeURIComponent(source.rel));
          if (current.sha !== source.sha || d.text !== source.text) {
            dlg.close('no');
            return toast('The source changed after this proposal was generated. Reload or reopen it, then ask the assistant again.', { err: true });
          }
          d.text = message.text;
          d.dirty = d.text !== d.orig;
          if (d.lang === 'markdown' && modeOf(d) === 'preview') d.mode = 'both';
          dlg.close('yes');
          draw(); refreshReplace();
          toast(`Applied proposed changes to ${d.name}. Not saved yet.`, { ms: 4500 });
        }) })));
    dlg.addEventListener('close', () => dlg.remove());
    document.body.append(dlg); dlg.showModal();
  }
  const replaceable = (m) => { const d = m.source && docs.get(m.source.rel); return !!(d && d.editable && d.text === m.source.text); };
  function refreshReplace() { replaceBtns.forEach(([b, m]) => { b.disabled = !replaceable(m); }); }
  function drawThread() {
    const box = host && $('.st-thread', host); if (!box) return;
    clear(box); replaceBtns = [];
    if (!chat.length) box.append(h('div', { class: 'muted st-hello' }, h('b', { text: 'Ask about what is open' }), 'Tidy notes, get an explanation, hints or a quiz. Answers can be inserted into the file or saved as a note.'));
    chat.forEach((m) => {
      if (m.role === 'user') return box.append(h('div', { class: 'msg me' }, h('div', { class: 'mtext', text: m.text }), m.ctx && m.ctx.length ? h('div', { class: 'mctx', text: 'with ' + m.ctx.join(', ') }) : null));
      const d = cur(), can = !!(d && d.kind === 'text' && d.editable), sourceDoc = m.source && docs.get(m.source.rel);
      const canReplace = replaceable(m), body = h('div', { class: 'md' }, markdown(m.text));
      const rep = h('button', { class: 'ghost', text: 'Replace file', disabled: !canReplace, title: sourceDoc ? 'Review a diff and confirm before replacing ' + sourceDoc.name + '; the source must be unchanged since this answer' : 'Open the source file, unchanged since this answer, to replace it', onclick: () => replaceWithDiff(m) });
      if (m.source) replaceBtns.push([rep, m]);
      box.append(h('div', { class: 'msg ai' + (m.err ? ' err' : '') }, body, m.err ? null : h('div', { class: 'macts' },
        h('button', { class: 'ghost', text: 'Copy', onclick: async () => { try { await navigator.clipboard.writeText(m.text); toast('Copied', { ms: 1500 }); } catch (e) { toast('Could not copy', { err: true }); } } }),
        h('button', { class: 'ghost', text: 'Insert', disabled: !can, title: can ? 'Insert at the cursor of ' + d.name : 'Click into a text tile first', onclick: () => insert(m.text, false) }),
        rep,
        h('button', { class: 'ghost', text: 'Save as note', title: 'Create a new note with this answer', onclick: () => newFile({ text: m.text.endsWith('\n') ? m.text : m.text + '\n' }) }),
        m.info ? h('span', { class: 'faint minfo', text: m.info }) : null)));
    });
    if (busy) box.append(h('div', { class: 'msg ai wait' }, h('span', { class: 'spin' }), ' Thinking…'));
    box.scrollTop = box.scrollHeight;
  }
  const send = async (text) => {
    text = (text || '').trim(); if (!text || busy) return;
    aiTarget = await api('/api/ai/target', { task: 'chat' });
    showTarget();
    if (!(await confirmSend(aiTarget))) return;
    const open = openCtx(), snippets = [], rels = [], target = cur();
    const source = target && target.kind === 'text' && target.editable && open.includes(target)
      ? { rel: target.rel, sha: target.sha, text: target.text }
      : null;
    open.forEach((d) => { if (d.kind === 'text') snippets.push({ label: 'FILE: ' + d.name + (d.dirty ? ' (with unsaved edits)' : ''), text: d.text }); else rels.push(d.rel); });
    const modules = pins.filter((p) => p.module).map((p) => p.module);
    pins.forEach((p) => { if (p.rel) { if (!open.some((d) => d.rel === p.rel)) rels.push(p.rel); } else if (!p.module) snippets.push({ label: p.label, text: p.text }); });
    const messages = [...chat.filter((m) => !m.err).map((m) => ({ role: m.role, text: m.text })), { role: 'user', text }];
    chat.push({ role: 'user', text, ctx: [...open.map((d) => d.name), ...pins.map((p) => p.label)] }); busy = true; drawThread();
    const box = $('.st-ask textarea', host); if (box) box.value = '';
    try {
      const r = await studyApi('/api/ai/chat', { messages, rels, snippets, modules });
      chat.push({ role: 'assistant', text: r.answer, source, info: `${r.in_tokens.toLocaleString()} in · ${r.out_tokens.toLocaleString()} out` + (r.truncated ? ' · context was cut to fit' : '') });
    } catch (e) { chat.push({ role: 'assistant', err: true, text: e.message + (/key|login|claude|provider|model/i.test(e.message) ? '\n\nConnect a model under Settings › Connections.' : '') }); }
    busy = false; drawThread();
  };
  const showTarget = () => { const to = host && $('.st-to', host); if (to && aiTarget) to.textContent = modelLine(aiTarget); };
  async function quickJob(body, label) {
    let plan = await studyApi('/api/ai/plan', { ...body, rels: [] });
    if (plan.error) throw new Error(plan.error);
    if (plan.limit_problem) throw new Error(plan.limit_problem);
    if (!plan.jobs.some((j) => j.runs) && !body.force) {
      if (!(await dialog({ title: `Rewrite ${label.toLowerCase()}?`, text: 'Nothing new to write: it is up to date or edited by you. A rewrite keeps the old text as .bak.', ok: 'Rewrite…' }))) return;
      body = { ...body, force: true };
      plan = await studyApi('/api/ai/plan', { ...body, rels: [] });
      if (plan.error) throw new Error(plan.error);
    }
    const jobs = plan.jobs.filter((j) => j.runs);
    if (!jobs.length) return toast(`${label}: nothing to write (no source yet).`);
    const tin = jobs.reduce((a, j) => a + j.in_tokens, 0), tout = jobs.reduce((a, j) => a + j.out_tokens, 0);
    const outs = jobs.map((j) => j.out.split('/').pop());
    const ok = await dialog({ title: label + '?', text: `Model: ${plan.targets.map(modelLine).join('; ')}. About ${tin.toLocaleString()} tokens in, up to ${tout.toLocaleString()} out.`,
      path: 'Writes ' + outs.slice(0, 3).join(', ') + (outs.length > 3 ? ` and ${outs.length - 3} more` : ''), ok: 'Create' });
    if (!ok) return;
    await Jobs.run(studyApi('/api/ai/notes', { ...body, rels: [], select: jobs.map((j) => ({ module: j.module, key: j.key })) }));
    tree = App.S.tree = await api('/api/tree'); drawSide();
    const first = body.module + '/' + jobs[0].out;
    if (moduleFiles().some((f) => f.rel === first)) await show(first, true);
  }
  async function quickAudio(rel) {
    const r = await audioGuide(rel, { headers: { 'X-Page': 'study' }, paths: { plan: '/api/ai/audio/plan', script: '/api/ai/audio/script', speak: '/api/ai/audio/speak' } });
    if (!r) return;
    tree = App.S.tree = await api('/api/tree'); drawSide();
    if (r.audio_rel && moduleFiles().some((f) => f.rel === r.audio_rel)) await show(r.audio_rel, true);
    else if (r.script_rel && moduleFiles().some((f) => f.rel === r.script_rel)) await show(r.script_rel, true);
  }
  async function quickMenu() {
    const box = host && $('.st-menu', host); if (!box) return;
    const rel = shownRel(focus), key = (rel || '') + '\0' + mod;
    if (key === quickKey) return;
    quickKey = key;
    about = { module: mod, week: null, category: null };
    if (rel) { try { about = await api('/api/ai/week?rel=' + encodeURIComponent(rel)); } catch (e) {} if (quickKey !== key) return; }
    const m = about.module || mod; if (!m) return void clear(box);
    const cat = about.category === 'summaries' ? ['summaries', 'Workshops'] : ['lectures', 'Lectures'];
    const run = (label, body) => h('button', { class: 'chip', text: label, title: 'Shows the plan and the model first; nothing is sent before you confirm', onclick: safe(() => quickJob({ module: m, ...body }, label)) });
    const link = new URLSearchParams({ module: m, make: 'notes', group: 'week', ...(about.week ? { week: about.week } : {}), kinds: 'lectures,summaries' });
    clear(box).append(
      about.week ? run(`Notes for week ${about.week}`, { what: 'lectures,summaries', group: 'week', week: about.week }) : null,
      run(`${cat[1]}, all weeks`, { what: cat[0], group: 'term' }),
      run('Study guide', { what: 'course', group: 'week' }),
      rel && /\.(md|markdown|txt|tex|pdf)$/i.test(rel) ? h('button', { class: 'chip', text: 'Audio guide for this note', title: 'A spoken script, then speech. Shows the plan, the model and where the text goes first', onclick: safe(() => quickAudio(rel)) }) : null,
      h('button', { class: 'chip', text: '+ Module notes', title: 'Every note of this module as context (cut to fit)', disabled: pins.some((p) => p.module === m),
        onclick: (e) => { e.currentTarget.disabled = true; pins.push({ module: m, label: 'Notes of ' + m.split('/').pop().split(' ')[0] }); quickKey = null; ctxLine(); quickMenu(); } }),
      h('button', { class: 'chip ghost', text: 'Open in AI tab ›', title: 'The Create panel, filled in for this module and week', onclick: () => go('ai', 'create?' + link) }));
  }
  function drawAi() {
    const el = host && $('.st-ai', host); if (!el) return;
    host.classList.toggle('noai', !aiOpen); $('#aitoggle', host).setAttribute('aria-pressed', String(aiOpen));
    if (!aiOpen) return void clear(el);
    const box = h('textarea', { rows: 3, placeholder: 'Ask about the open files…  (Ctrl/Cmd Enter sends)', 'aria-label': 'Message to the assistant' });
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send(box.value); } });
    const quick = [['Tidy', 'Tidy the open notes: fix structure, headings and wording, keep every fact. Return the complete revised Markdown.'], ['Explain', 'Explain the main ideas of the attached material simply, with one small example each.'], ['Quiz me', 'Ask me five short questions on the attached material, one at a time. Wait for my answer before the next.'], ['Hints', 'Help me with the attached exercise: give hints step by step, not the full solution.']];
    clear(el).append(paneGrip('r'),
      h('header', {}, h('h2', { text: 'Assistant' }), h('span', { class: 'faint st-to', text: aiTarget ? modelLine(aiTarget) : '' }), h('span', { class: 'sp' }), h('button', { class: 'ghost', text: 'Clear', title: 'Start a new conversation', onclick: () => { chat = []; drawThread(); } })),
      h('div', { class: 'st-menu', role: 'group', 'aria-label': 'Make for what is open' }),
      h('div', { class: 'st-ctx', 'aria-label': 'Context sent with each message' }),
      h('div', { class: 'st-add' }, h('button', { text: '+ File', title: 'Add a file of this module', onclick: addFile }), h('button', { text: '+ Selection', title: 'Add the text selected in the focused tile', onclick: addSelection }), h('button', { text: '+ Text', title: 'Paste text for the assistant to read', onclick: addText })),
      h('div', { class: 'st-thread', 'aria-live': 'polite' }),
      h('div', { class: 'st-quick' }, quick.map(([l, t]) => h('button', { class: 'chip', text: l, title: t, onclick: () => send(t) }))),
      h('div', { class: 'st-ask' }, box, h('button', { class: 'primary', text: 'Send', onclick: () => send(box.value) })));
    quickKey = null; ctxLine(); drawThread(); quickMenu();
    if (!aiTarget) api('/api/ai/target', { task: 'chat' }).then((t) => { aiTarget = t; showTarget(); }).catch(() => {});
  }

  App.pages.edit = { title: 'Study', async mount(el, arg) {
    host = h('div', { class: 'study' },
      h('aside', { class: 'st-side', 'aria-label': 'Module files' }),
      h('section', { class: 'st-main' },
        h('div', { class: 'st-bar' }, h('h1', { text: 'Study' }), h('span', { class: 'sp' }),
          h('button', { class: 'chip', id: 'aitoggle', text: 'Assistant', title: 'Show or hide the assistant', 'aria-pressed': String(aiOpen), onclick: () => { aiOpen = !aiOpen; ls('ai', aiOpen ? '1' : '0'); drawAi(); } })),
        h('div', { class: 'st-tiles', 'aria-label': 'Open files, in four sections' }), h('div', { class: 'edbar' })),
      h('aside', { class: 'st-ai', 'aria-label': 'Assistant' }));
    el.append(host);
    paneWidth('l', +ls(PANE.l.v) || PANE.l.def); paneWidth('r', +ls(PANE.r.v) || PANE.r.def);
    aiOpen = ls('ai') !== '0';
    try { tree = App.S.tree = await api('/api/tree'); } catch (e) { tree = App.S.tree; }
    const rel = arg ? decodeURIComponent(arg) : null;
    if (!openRels().length) {
      try {
        const s = JSON.parse(sessionStorage.getItem('study.secs') || 'null');
        if (s && Array.isArray(s.secs)) {
          for (let i = 0; i < SEC.length; i++) for (const t of ((s.secs[i] || {}).tabs || []).slice(0, MAX_TABS)) { try { await openDoc(t); if (!openRels().includes(t)) secs[i].tabs.push(t); } catch (e) {} }
          secs.forEach((x, i) => { x.on = (s.secs[i] || {}).on || 0; }); focus = Math.max(0, Math.min(3, s.focus || 0)); if (s.split) split = { ...split, ...s.split };
        }
      } catch (e) {}
    }
    host.addEventListener('dragend', endDrag);
    const ms = modules(); mod = (rel && modOf(rel)) || (ms.includes(mod) ? mod : null) || (ms.includes(ls('mod')) ? ls('mod') : null) || ms[0] || '';
    drawAi();
    if (rel && !['study'].includes(rel)) await show(rel, false); else draw();
    if (rel && !docs.has(rel)) history.replaceState(null, '', '#/edit');
    const onFocus = () => { if (document.visibilityState === 'visible') checkDisk(); }; document.addEventListener('visibilitychange', onFocus); addEventListener('focus', onFocus);
    const onSave = (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's' && host && !e.target.closest('textarea')) { const d = cur(); if (d && d.editable) { e.preventDefault(); save(d); } } };
    addEventListener('keydown', onSave);
    return () => { refs.forEach((r, i) => { const d = docs.get(shownRel(i)); if (d && r && r.ta) { d.pos = r.ta.selectionStart; d.scroll = r.ta.scrollTop; } }); host = null; refs = []; document.removeEventListener('visibilitychange', onFocus); removeEventListener('focus', onFocus); removeEventListener('keydown', onSave); };
  } };
  App.pages.study = App.pages.edit;
  App.markdown = markdown;
})();
