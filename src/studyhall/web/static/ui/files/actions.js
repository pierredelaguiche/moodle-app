import { plural, there } from './model.js';

const F = App.Files;
const keys = (fs) => fs.map((f) => f.key);

export function makeActions(cur) {
  const C = () => cur.current, S = () => C().sel;
  let crossing = false, lookTimer = null, drag = null, dropEl = null, spring = null;
  const leftFiles = (ids) => { const out = new Map(); ids.forEach((i) => { const n = C().lm && C().lm.nodes.get(i); if (n && !n.group) out.set(n.key, n); }); return [...out.values()]; };
  const rightNodes = (ids) => ids.map((i) => C().nodesR.get(i)).filter(Boolean);
  const movable = (n) => n.status !== 'missing' && !(n.type === 'dir' && C().lock.has(n.rel));
  const parentFor = () => { const ns = rightNodes(S().r ? S().r.ids() : []); if (ns.length === 1) return ns[0].type === 'dir' ? ns[0].rel : F.parent(ns[0].rel); return ''; };
  const rowR = (id) => document.querySelector(`.pane.right .frow[data-sel="${CSS.escape(id)}"]`);
  const liOf = (pane, id) => document.querySelector(`.pane.${pane === 'l' ? 'left' : 'right'} li.dir[data-open="${CSS.escape(id)}"]`);
  const flip = (pane, id) => { const li = liOf(pane, id), chev = li && li.querySelector(':scope > .frow > .chev'); if (chev) chev.click(); };

  function reveal(rel) { C().openTo(rel); C().later(() => { S().r.set(['p:' + rel]); const el = rowR('p:' + rel); if (el) el.scrollIntoView({ block: 'center' }); }); }
  function showMoved(moved) {
    moved.forEach((m) => C().openTo(m.to));
    C().later(() => { const ids = moved.map((m) => 'p:' + m.to).filter((i) => C().nodesR.has(i)); if (!ids.length) return; S().r.set(ids); const el = rowR(ids[0]); if (el) el.scrollIntoView({ block: 'nearest' }); });
  }

  const lookAt = (side, it) => F.look.show(it, { step: (d) => S()[side].step(d), place: placeInto });
  function lookIds(side, ids) {
    if (side === 'l') { const fs = leftFiles(ids); if (fs.length === 1) lookAt('l', { kind: 'moodle', f: fs[0] }); }
    else { const ns = rightNodes(ids); if (ns.length === 1 && ns[0].type === 'file' && ns[0].status !== 'missing') lookAt('r', { kind: 'local', n: ns[0] }); }
  }

  function onSel(side, ids) {
    if (crossing) return;
    const L = S().l, R = S().r;
    if (ids.length) { const other = side === 'l' ? R : L; if (other && other.size()) { crossing = true; other.clear(); crossing = false; } }
    const fs = side === 'l' ? leftFiles(ids) : [];
    fs.filter((f) => f.status === 'new').forEach((f) => C().openTo(f.folder));
    const next = new Set(keys(fs)), was = C().picked;
    if (next.size !== was.size || [...next].some((k) => !was.has(k))) C().setPicked(next);
    if (!ids.length) { if (!(L && L.size()) && !(R && R.size())) SelBar.hide(); return; }
    if (side === 'l') F.bar(`${plural(fs.length, 'Moodle file')} selected`, buildL(ids), () => L.clear());
    else F.bar(`${plural(rightNodes(ids).length, 'item')} selected`, buildR(ids), () => R.clear());
    if (F.look.isOpen()) { clearTimeout(lookTimer); lookTimer = setTimeout(() => lookIds(side, ids), 120); }
  }

  async function placeInto(fs) {
    const ks = keys(fs.filter((f) => ['new', 'ignored', 'missing'].includes(f.status)));
    const dir = await F.pickFolder({ title: `Download ${plural(ks.length, 'file')} to…`, text: 'They are saved in this folder. The choice is remembered for these files.', ok: 'Download here', start: parentFor() });
    if (dir !== null) F.act.place(ks, dir);
  }
  async function changeDest(fs) {
    const ks = keys(fs), dir = await F.pickFolder({ title: `Where should ${plural(ks.length, 'file')} go?`, text: 'Nothing is downloaded yet: the arrow will point to this folder.', ok: 'Use this folder', start: fs.length ? fs[0].folder : '' });
    if (dir !== null) F.act.retarget(ks, dir);
  }
  async function moveOnDisk(fs) {
    const rels = fs.map((f) => f.rel), dir = await F.pickFolder({ title: `Move ${plural(rels.length, 'file')} to…`, ok: 'Move here', start: F.parent(rels[0]) });
    if (dir !== null) { const r = await F.moveTo(rels, dir); if (r && r.moved.length) showMoved(r.moved); }
  }
  function buildL(ids) {
    const fs = leftFiles(ids), on = fs.filter(there);
    return [...F.moodleActions(fs, { place: placeInto, change: changeDest }),
      { label: 'Preview', key: 'p', sep: true, on: fs.length === 1, title: 'Quick look without saving (p)', fn: () => lookIds('l', ids) },
      { label: on.length ? `Move ${on.length} to…` : 'Move to…', on: !!on.length, fn: () => moveOnDisk(on) },
      { label: 'Show in your folders', on: on.length === 1, fn: () => reveal(on[0].rel) }];
  }

  const doNew = async (parent) => { const rel = await F.newFolder(parent); if (rel) reveal(rel); };
  const doNewFile = safe(async (parent) => {
    const f = await dialog({ title: 'New file', text: 'Name it with .md, .txt, .py or .tex. Folders in the path are created if needed.', fields: [{ name: 'rel', label: 'Path', value: (parent ? parent + '/' : '') + 'notes.md' }], ok: 'Create' });
    if (f && f.rel.trim()) { const r = await api('/api/file/new', { rel: f.rel.trim(), text: '' }); go('edit', r.rel); }
  });
  async function doMove(ids) {
    const ns = rightNodes(ids).filter(movable); if (!ns.length) return;
    const dir = await F.pickFolder({ title: `Move ${plural(ns.length, 'item')} to…`, ok: 'Move here', start: F.parent(ns[0].rel), hide: ns.filter((n) => n.type === 'dir').map((n) => n.rel) });
    if (dir === null) return; const r = await F.moveTo(ns.map((n) => n.rel), dir); if (r && r.moved.length) showMoved(r.moved);
  }
  async function doRename(ids) { const ns = rightNodes(ids).filter(movable); if (ns.length !== 1) return; const to = await F.rename(ns[0].rel); if (to) reveal(to); }
  const doDelete = safe(async (ids) => {
    const ns = rightNodes(ids).filter(movable), files = ns.filter((n) => n.type === 'file'), dirs = ns.filter((n) => n.type === 'dir'); if (!ns.length) return;
    const lines = [...files, ...dirs].slice(0, 12).map((n) => n.rel + (n.type === 'dir' ? '/' : '')); if (ns.length > 12) lines.push(`… and ${ns.length - 12} more`);
    const ok = await dialog({ title: `Delete ${plural(ns.length, 'item')}?`, text: (files.length ? 'Files go to the Trash and can be restored. ' : '') + (dirs.length ? 'Folders are removed only if they are empty.' : ''), path: lines.join('\n'), ok: 'Delete', danger: true });
    if (!ok) return; let done = 0; const fail = [];
    for (const n of files) { try { await api('/api/delete', { rel: n.rel }); done++; } catch (e) { fail.push(e.message); } }
    for (const n of dirs) { try { await api('/api/fs/rmdir', { rel: n.rel }); done++; } catch (e) { fail.push(n.name + ': ' + e.message); } }
    S().r.clear(); toast(`${done} deleted` + (fail.length ? `. ${fail.length} not deleted: ${fail[0]}` : ''), fail.length ? { err: true } : {}); await F.changed();
  });
  const doReview = safe(async (ids) => {
    const rv = rightNodes(ids).filter((n) => n.type === 'file' && n.key && n.status !== 'missing'); if (!rv.length) return;
    const on = !rv.every((n) => n.reviewed); await api('/api/reviewed', { keys: rv.map((n) => n.key), on });
    toast(on ? `Marked ${rv.length} as reviewed` : `Unmarked ${rv.length}`, { undo: safe(async () => { await api('/api/reviewed', { keys: rv.map((n) => n.key), on: !on }); await F.changed(); }) }); await F.changed();
  });
  function buildR(ids) {
    const ns = rightNodes(ids), mv = ns.filter(movable), one = ns.length === 1 ? ns[0] : null, isFile = !!one && one.type === 'file' && one.status !== 'missing', isDir = !!one && one.type === 'dir';
    const rv = ns.filter((n) => n.type === 'file' && n.key && n.status !== 'missing'), notable = ns.filter((n) => n.status !== 'missing' && (n.type === 'dir' || /\.(pdf|txt|md)$/i.test(n.name)) && n.rel);
    const plan = C().planSel;
    return [
      ...(plan ? [{ label: `Plan organize (${ns.length})`, cls: 'primary', on: !!ns.length, title: 'Plan a tidy-up of the selected folders and files', fn: () => plan(ns.map((n) => n.rel)) }] : []),
      { label: 'Open', cls: plan ? undefined : 'primary', hint: 'Enter', on: isFile, fn: () => F.openFile(one.rel) },
      { label: 'Open with default program', menuOnly: true, on: isFile, fn: safe(async () => { await api('/api/open', { rel: one.rel }); }) },
      { label: 'Preview', key: 'p', on: isFile, title: 'Quick look (p)', fn: () => lookIds('r', ids) },
      ...(isFile && /\.zip$/i.test(one.name) ? [{ label: 'Extract here', menuOnly: true, on: true, title: 'Unpacks into a folder of the same name next to it; the .zip stays',
        fn: safe(async () => { await Jobs.run(api('/api/files/extract', { rel: one.rel })); await F.changed(); }) }] : []),
      { label: isDir ? 'New folder inside' : 'New folder', key: 'n', sep: true, on: true, menuOnly: true, fn: () => doNew(parentFor()) },
      { label: 'New file here…', menuOnly: true, on: true, fn: () => doNewFile(parentFor()) },
      { label: 'Split by week', menuOnly: true, on: isDir, title: 'Move the files in this folder into one folder per week', fn: () => F.subdivide(one.rel) },
      { label: 'Create notes…', key: 'g', sep: true, menuOnly: true, on: !!notable.length, title: 'Opens the AI page with these files selected (g)', fn: () => go('ai', 'notes:' + notable.map((n) => n.rel).join('|')) },
      { label: (rv.length && rv.every((n) => n.reviewed) ? 'Unmark reviewed' : 'Mark reviewed') + (rv.length ? ' ' + rv.length : ''), key: 'r', menuOnly: true, on: !!rv.length, fn: () => doReview(ids) },
      { label: 'Rename', key: 'F2', sep: true, menuOnly: true, on: !!one && movable(one), fn: () => doRename(ids) },
      { label: mv.length ? `Move ${mv.length} to…` : 'Move to…', key: 'm', menuOnly: true, on: !!mv.length, fn: () => doMove(ids) },
      { label: mv.length ? `Delete ${mv.length}` : 'Delete', key: 'Delete', cls: 'danger', menuOnly: true, on: !!mv.length, title: 'Delete', fn: () => doDelete(ids) },
    ];
  }
  function openL(id) { const n = C().lm.nodes.get(id); if (!n) return; if (n.group) flip('l', id); else if (there(n)) reveal(n.rel); }
  function openR(id) { const n = C().nodesR.get(id); if (!n) return; if (n.type === 'dir') flip('r', n.rel); else if (n.status !== 'missing') F.openFile(n.rel); }
  function blankMenu(e) { if (e.target.closest('[data-sel]')) return; e.preventDefault(); F.menu(e, [{ label: 'New folder', on: true, fn: () => doNew(parentFor()) }, { label: 'New file here…', on: true, fn: () => doNewFile(parentFor()) }]); }

  const begin = (e, d) => {
    drag = d; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', d.label);
    const badge = h('div', { class: 'dragbadge', text: d.label }); document.body.append(badge); e.dataTransfer.setDragImage(badge, -10, -6); setTimeout(() => badge.remove(), 0);
    document.body.classList.add('is-dragging');
  };
  const dragStart = (side) => (e) => {
    const row = e.target.closest && e.target.closest('[data-sel]'); if (!row || row.getAttribute('draggable') !== 'true') { e.preventDefault(); return; }
    const Sel = S()[side]; if (!row.classList.contains('selected')) Sel.pickRow(row);
    const ids = Sel.ids();
    if (side === 'l') { const fs = leftFiles(ids); if (!fs.length) { e.preventDefault(); return; } begin(e, { from: 'moodle', files: fs, label: plural(fs.length, 'file') }); }
    else { const ns = rightNodes(ids).filter((n) => n.status !== 'missing' && !(n.type === 'dir' && C().lock.has(n.rel))); if (!ns.length) { e.preventDefault(); return; } begin(e, { from: 'local', rels: ns.map((n) => n.rel), label: ns.length === 1 ? ns[0].name : plural(ns.length, 'item') }); }
  };
  function target(e) {
    const row = e.target.closest && e.target.closest('.frow'), root = document.querySelector('.pane.right .rootrow'); let rel = '', el = root;
    if (row && row.classList.contains('dir') && row.dataset.dir !== undefined) { rel = row.dataset.dir; el = row; }
    else if (row && row.dataset.parent !== undefined) { rel = row.dataset.parent; el = rel ? rowR('p:' + rel) : root; }
    return { rel, el };
  }
  const canDrop = (rel) => !!drag && (drag.from === 'moodle' || (!drag.rels.some((r) => rel === r || rel.startsWith(r + '/')) && drag.rels.some((r) => F.parent(r) !== rel)));
  function clearDrop() { if (dropEl) dropEl.classList.remove('drop'); dropEl = null; clearTimeout(spring); spring = null; }
  function dragOver(e) {
    if (!drag) return;
    const t = target(e), body = e.currentTarget;
    if (!t.el || !canDrop(t.rel)) { clearDrop(); e.dataTransfer.dropEffect = 'none'; return; }
    e.preventDefault(); e.dataTransfer.dropEffect = 'move';
    if (dropEl !== t.el) {
      clearDrop(); dropEl = t.el; dropEl.classList.add('drop');
      const li = dropEl.closest('li.dir'); if (li && !li.classList.contains('open')) { const el = t.el; spring = setTimeout(() => { if (dropEl === el) flip('r', li.dataset.open); }, 700); }
    }
    const b = body.getBoundingClientRect(); if (e.clientY > b.bottom - 44) body.scrollTop += 16; else if (e.clientY < b.top + 44) body.scrollTop -= 16;
  }
  function dragLeave(e) { if (!e.currentTarget.contains(e.relatedTarget)) clearDrop(); }
  function endDrag() { drag = null; clearDrop(); document.body.classList.remove('is-dragging'); $$('.dragbadge').forEach((x) => x.remove()); }
  async function drop(e) {
    if (!drag) return; const t = target(e); if (!canDrop(t.rel)) return endDrag();
    e.preventDefault(); const d = drag, rel = t.rel; endDrag();
    if (d.from === 'local') { const r = await F.moveTo(d.rels, rel); if (r && r.moved.length) showMoved(r.moved); return; }
    const place = d.files.filter((f) => ['new', 'ignored', 'missing'].includes(f.status)), here = d.files.filter(there);
    if (here.length) { const r = await F.moveTo(here.map((f) => f.rel), rel); if (r && r.moved.length) showMoved(r.moved); }
    if (place.length) F.act.place(keys(place), rel);
  }

  return { onSel, openL, openR, buildL, buildR, blankMenu, dragStart, dragOver, dragLeave, drop, endDrag,
    previewL: (f) => lookAt('l', { kind: 'moodle', f }), stopLook: () => clearTimeout(lookTimer) };
}
