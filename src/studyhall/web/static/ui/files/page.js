import { html, Icon, useStore, useEvent, useState, useEffect, useLayoutEffect, useRef, useMemo, useReducer } from '../lib.js';
import { SHOW, tally, plural, under, ancestors, there, destColours, defaultOpen, leftModel, inFocus, rightTop, rightNodes } from './model.js';
import { LeftTree, RightTree, stepLevels } from './trees.js';
import { Arrows } from './arrows.js';
import { makeActions } from './actions.js';
import { OrganizePane, OrganizeTools, useOrganize, organizeHint } from './organize.js';

const F = App.Files;
const sget = (k) => { try { return sessionStorage.getItem(k); } catch (e) { return null; } };
const sput = (k, v) => { try { sessionStorage.setItem(k, v); } catch (e) {} };
const lget = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
const lput = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
const loadSet = (k) => { try { const v = lget(k); return v === null ? null : new Set(JSON.parse(v)); } catch (e) { return null; } };
const with_ = (s, ids, on) => { const n = new Set(s); ids.forEach((i) => (on ? n.add(i) : n.delete(i))); return n; };
const getSplit = () => { const v = parseFloat(lget('fsplit')); return v >= 0.2 && v <= 0.8 ? v : 0.5; };
const downloading = (s) => !!s && (s.soon > 0 || s.list.some((j) => j.name === 'download' && Jobs.active(j)));

export function load() {
  return Store.load('files', async () => { const [A, T] = await Promise.all([api('/api/alloc'), api('/api/tree')]); return { A, T }; })
    .then((r) => { if (!r.stale) App.S.tree = r.value.T; return r; }, (e) => { Store.set('files', { error: e.message }); });
}

function Splitter({ host, api, cls = '' }) {
  const set = (v, keep) => {
    const w = host.current.clientWidth - 44, m = w > 0 ? Math.min(0.5, Math.max(0.2, 380 / w)) : 0.2, r = Math.min(1 - m, Math.max(m, v));
    host.current.style.setProperty('--l', r + 'fr'); host.current.style.setProperty('--r', (1 - r) + 'fr');
    host.current.querySelectorAll('.splitter').forEach((sp) => sp.setAttribute('aria-valuenow', String(Math.round(r * 100))));
    if (keep) lput('fsplit', String(r)); api.queue(); return r;
  };
  useLayoutEffect(() => { set(getSplit(), false); }, []);
  const down = (e) => {
    const el = e.currentTarget; if (e.button !== 0) return; e.preventDefault(); el.setPointerCapture(e.pointerId); el.classList.add('on');
    const at = (ev) => { const b = host.current.getBoundingClientRect(); return (ev.clientX - b.left - el.offsetWidth / 2) / (b.width - el.offsetWidth); };
    let last = getSplit();
    const mv = (ev) => { last = set(at(ev), false); };
    const up = () => { el.classList.remove('on'); el.removeEventListener('pointermove', mv); el.removeEventListener('pointerup', up); el.removeEventListener('pointercancel', up); set(last, true); };
    el.addEventListener('pointermove', mv); el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
  };
  const key = (e) => { const d = e.key === 'ArrowLeft' ? -0.05 : e.key === 'ArrowRight' ? 0.05 : 0; if (e.key === 'Home') { e.preventDefault(); set(0.5, true); } else if (d) { e.preventDefault(); set(getSplit() + d, true); } };
  return html`<div class=${'splitter' + cls} role="separator" tabindex="0" aria-orientation="vertical" aria-label="Resize panes" aria-valuemin="20" aria-valuemax="80" aria-valuenow=${String(Math.round(getSplit() * 100))}
    title="Drag to resize; double-click to reset" onDblClick=${() => set(0.5, true)} onKeyDown=${key} onPointerDown=${down}></div>`;
}

const Search = ({ value, label, on }) => html`<div class="search sm"><${Icon} name="search" /><input type="search" data-search="" placeholder="Filter" value=${value} aria-label=${label} onInput=${(e) => on(e.target.value.trim().toLowerCase())} /></div>`;

export function FilesPage() {
  const data = useStore('files'), jobs = useStore('jobs');
  const [show, setShowS] = useState(() => { const k = sget('fshow'); return SHOW.some((s) => s[0] === k) ? k : 'new'; });
  const [mode, setMode] = useState(() => (lget('farrows') === 'picked' ? 'picked' : 'all'));
  const [view, setViewS] = useState(() => (sget('fview') === 'organize' ? 'organize' : 'download'));
  const organizing = view === 'organize';
  function setView(v) {
    const el = host.current; if (el) { el.classList.add('switching'); clearTimeout(el.switchT); el.switchT = setTimeout(() => el.classList.remove('switching'), 600); }
    setViewS(v); sput('fview', v); arrowsApi.hover(null);
  }
  const [focusRel, setFocusS] = useState(() => sget('ffocus') || '');
  const [lq, setLq] = useState(''), [rq, setRq] = useState('');
  const first = () => { const d = Store.get('files'); return d && d.A ? [loadSet('oL') || defaultOpen(d.A, d.T)[0], loadSet('oR') || defaultOpen(d.A, d.T)[1]] : [null, null]; };
  const [openL, setOpenL] = useState(() => first()[0]), [openR, setOpenR] = useState(() => first()[1]);
  const [picked, setPicked] = useState(() => new Set()), [rsel, setRsel] = useState([]);
  const [, bump] = useReducer((x) => x + 1, 0);
  const host = useRef(null), lbody = useRef(null), rbody = useRef(null), ltree = useRef(null), rtree = useRef(null);
  const sel = useRef({ l: null, r: null }), queue = useRef([]), arrowsApi = useRef({ hover: () => {}, queue: () => {} }).current;
  const later = (fn) => { queue.current.push(fn); bump(); };

  const A = data && data.A, T = data && data.T;
  useLayoutEffect(() => { if (A && !openL) { const [l, r] = defaultOpen(A, T); setOpenL(loadSet('oL') || l); setOpenR(loadSet('oR') || r); } }, [A]);
  useEffect(() => { if (openL) lput('oL', JSON.stringify([...openL])); }, [openL]);
  useEffect(() => { if (openR) lput('oR', JSON.stringify([...openR])); }, [openR]);

  const dest = useMemo(() => (A ? destColours(A) : new Map()), [A]);
  const lock = useMemo(() => new Set(A ? A.courses.map((c) => c.folder).filter(Boolean) : []), [A]);
  const lm = useMemo(() => (A ? leftModel(A, { focusRel, show, q: lq }) : null), [A, focusRel, show, lq]);
  const top = useMemo(() => (T ? rightTop(T, focusRel) : null), [T, focusRel]);
  const nodesR = useMemo(() => (top ? rightNodes(top) : new Map()), [top]);
  useEffect(() => { if (T && focusRel && !top) setFocus(''); }, [T, top]);
  useEffect(() => { const id = sget('forg'); if (!A || !id) return; try { sessionStorage.removeItem('forg'); } catch (e) {} const c = A.courses.find((x) => String(x.id) === id && x.folder); if (c) setFocus(c.folder); }, [A]);
  const hlKey = [...new Set([...picked].map((k) => lm && lm.nodes.get(k)).filter((f) => f && !f.group && f.status === 'new').map((f) => f.folder))].sort().join('\n');
  const hl = useMemo(() => new Set(hlKey ? hlKey.split('\n') : []), [hlKey]);

  const onReveal = useEvent((rels) => { const ids = new Set(rels.flatMap(ancestors)); if (ids.size) setOpenR((s) => with_(s, ids, true)); });
  const o = useOrganize({ T, reveal: onReveal, reload: load, active: organizing });
  const cur = useRef({}); cur.current = { A, T, lm, nodesR, lock, sel: sel.current, later, openTo, setOpenL, setOpenR, picked, setPicked, focusRel, planSel: organizing ? (rels) => o.make(rels) : null };
  const act = useMemo(() => makeActions(cur), []);

  function openTo(rel, pane = 'r') { const ids = ancestors(rel); if (!ids.length) return; (pane === 'r' ? setOpenR : setOpenL)((s) => (ids.every((i) => s.has(i)) ? s : with_(s, ids, true))); }
  function toggle(e) {
    e.stopPropagation(); const li = e.currentTarget.closest('li'), pane = li.dataset.pane, id = li.dataset.open, set = pane === 'l' ? openL : openR, on = !set.has(id);
    const ids = [id, ...(e.altKey || !on ? $$('li.dir', li).map((x) => x.dataset.open) : [])];
    (pane === 'l' ? setOpenL : setOpenR)((s) => with_(s, ids, on));
  }
  function setShow(k) { setShowS(k); sput('fshow', k); }
  function setFocus(rel) { setFocusS(rel || ''); sput('ffocus', rel || ''); if (sel.current.r) sel.current.r.clear(); }
  const apply = (side, ch) => { if (ch) (side === 'l' ? setOpenL : setOpenR)((s) => with_(with_(s, ch.open, true), ch.shut, false)); };
  function stepTree(side, dir) { apply(side, stepLevels(side === 'l' ? lbody.current : rbody.current, dir)); }
  function incoming(dir, deep) {
    const ks = A.files.filter((f) => f.status === 'new' && (deep ? under(f.folder, dir) : f.folder === dir)).map((f) => f.key); if (!ks.length) return;
    if (ks.some((k) => !lm.nodes.has(k))) { setLq(''); setShow('all'); }
    later(() => {
      const rowOf = (k) => lbody.current.querySelector(`.frow[data-sel="${CSS.escape(k)}"]`), m = cur.current.lm;
      setOpenL((s) => with_(s, ks.flatMap((k) => (m && m.up.get(k)) || []), true));
      later(() => { sel.current.l.set(ks); const r0 = rowOf(ks[0]); if (r0) r0.scrollIntoView({ block: 'nearest' }); });
    });
  }

  useEffect(() => {
    F.reload = load;
    let last = 0, t = 0;
    const l = (what) => {
      if (what === 'job') { clearTimeout(t); t = 0; last = Date.now(); load(); }
      else if (what === 'progress' && !t) t = setTimeout(() => { t = 0; last = Date.now(); load(); }, Math.max(0, last + 3000 - Date.now()));
    };
    App.listeners.push(l); load();
    const end = () => act.endDrag(); addEventListener('dragend', end, true);
    return () => { clearTimeout(t); F.reload = null; App.listeners = App.listeners.filter((x) => x !== l); removeEventListener('dragend', end, true); act.endDrag(); F.look.close(); act.stopLook(); };
  }, []);
  const lastA = useRef(undefined), cached = useRef(A);
  useEffect(() => {
    const prev = lastA.current; lastA.current = A; if (!prev || !A || prev === A || prev === cached.current) return;
    const was = new Map(prev.files.map((f) => [f.key, f.status]));
    const rels = A.files.filter((f) => f.status === 'downloaded' && f.rel && ['new', 'missing'].includes(was.get(f.key))).map((f) => f.rel);
    if (!rels.length) return;
    rels.slice(0, 12).forEach((r) => openTo(r));
    later(() => {
      const rows = rels.map((r) => rbody.current && rbody.current.querySelector(`.frow[data-sel="${CSS.escape('p:' + r)}"]`)).filter(Boolean); if (!rows.length) return;
      rows.forEach((r) => r.classList.add('arrive')); rows[0].scrollIntoView({ block: 'nearest' });
      setTimeout(() => rows.forEach((r) => r.classList.remove('arrive')), 1800);
    });
  }, [A]);

  const ready = !!(A && openL && openR);
  const ver = useMemo(() => ({}), [lm, top, openL, openR, rq, hl, ready]);
  const onToggle = useEvent(toggle), onIncoming = useEvent(incoming), onFocus = useEvent(setFocus), showAll = useEvent(() => setShow('all'));
  useLayoutEffect(() => {
    if (!ready || sel.current.l) return;
    const S = sel.current;
    const leftIds = () => { const m = cur.current.lm; return m ? [...m.nodes.keys()].filter((k) => !m.nodes.get(k).group) : []; };
    const members = (id) => { const g = cur.current.lm && cur.current.lm.nodes.get(id); return g && g.group ? g.files.map((f) => f.key) : []; };
    S.l = Selectable(ltree.current, { ids: leftIds, members, onChange: (ids) => act.onSel('l', ids), onOpen: (id) => act.openL(id), onContext: (e, ids) => F.menu(e, act.buildL(ids)), scroller: lbody.current, bandOnRows: false, keys: F.keymap(act.buildL) });
    const rkeys = F.keymap(act.buildR); rkeys.Backspace = rkeys.Delete;
    S.r = Selectable(rtree.current, { ids: () => [...cur.current.nodesR.keys()], onChange: (ids) => { act.onSel('r', ids); setRsel(ids.filter((i) => i.startsWith('p:')).map((i) => i.slice(2))); }, onOpen: (id) => act.openR(id), onContext: (e, ids) => F.menu(e, act.buildR(ids)), scroller: rbody.current, bandOnRows: false, keys: rkeys });
    return () => { S.l.destroy(); S.r.destroy(); S.l = S.r = null; SelBar.hide(); };
  }, [ready]);
  const synced = useRef(null);
  useLayoutEffect(() => {
    if (sel.current.l && synced.current !== ver) { synced.current = ver; sel.current.l.sync(); sel.current.r.sync(); }
    const q = queue.current.splice(0); q.forEach((f) => f());
  });
  useEffect(() => { if (!hl.size || !rbody.current) return; const r = rbody.current.querySelector('.frow.hl'); if (r) r.scrollIntoView({ block: 'nearest' }); }, [hl]);

  const flowSig = jobs ? [...jobs.flows.now].sort().join('|') + '#' + [...jobs.flows.wait].sort().join('|') : '';
  const flows = useMemo(() => (jobs ? jobs.flows : { now: new Set(), wait: new Set() }), [flowSig]);

  const inF = useMemo(() => (A ? inFocus(A, focusRel) : null), [A, focusRel]);
  const files = useMemo(() => (A ? A.files.filter(inF) : []), [A, inF]);
  const c = tally(files);
  let nfiles = 0; if (top) (function w(n) { if (n.type === 'file') { if (n.status !== 'new' && n.status !== 'ignored') nfiles++; } else n.kids.forEach(w); })(top);
  const newKeys = files.filter((f) => f.status === 'new').map((f) => f.key);
  const count = (k) => (k === 'all' ? files.length : c[k] || 0);
  const onHover = (e) => {
    const r = e.target.closest && e.target.closest('.frow'); if (!r || !host.current.contains(r)) return arrowsApi.hover(null);
    if (r.classList.contains('lf')) return arrowsApi.hover({ id: 'f:' + r.dataset.sel, one: true, keys: new Set([r.dataset.sel]) });
    if (r.classList.contains('lg')) { const g = lm.nodes.get(r.dataset.sel); return arrowsApi.hover(g ? { id: 'g:' + r.dataset.sel, keys: new Set(g.files.map((f) => f.key)) } : null); }
    if (r.classList.contains('dir') && r.dataset.dir !== undefined && r.dataset.dir !== '') return arrowsApi.hover({ id: 'd:' + r.dataset.dir, dir: r.dataset.dir });
    arrowsApi.hover(null);
  };
  const ghost = (side, d, label, title) => html`<button class="ghost" title=${title} onClick=${() => stepTree(side, d)}>${label}</button>`;
  const rtitle = focusRel ? F.base(focusRel) : 'Your folders';
  return html`<div class="page fpage">
    <div class="phead fhead"><h1>Files</h1>
      <div class="seg fmode" role="group" aria-label="Files mode">${[['download', 'Download', 'Moodle beside your folders'], ['organize', 'Organize', 'Plan and apply a tidy-up of your folders']].map(([k, l, t]) =>
        html`<button aria-pressed=${String(view === k)} title=${t} onClick=${() => setView(k)}>${l}</button>`)}</div>
      <span class="sub">${A && !organizing ? `${plural(nfiles, 'file')} in your folders · ${c.new || 0} new on Moodle` + (c.update ? ` · ${c.update} updated` : '') + (c.missing ? ` · ${c.missing} deleted here` : '') : ''}</span>
      <span class="sp"></span>
      <div class="ptools">${A && organizing ? html`<${OrganizeTools} o=${o} sel=${rsel} focusRel=${focusRel} />` : null}${A && !organizing ? html`
        <select class="opt" id="arrowmode" aria-label="Arrows" title="Which arrows to draw. Downloaded files show theirs only while selected or pointed at." onChange=${(e) => { setMode(e.target.value); lput('farrows', e.target.value); }}>
          ${[['all', 'Arrows: every new file'], ['picked', 'Arrows: selection only']].map(([k, l]) => html`<option value=${k} selected=${mode === k}>${l}</option>`)}
        </select>
        <button disabled=${!newKeys.length} title="Stop offering every new file (see them with Show: Ignored)" onClick=${() => F.act.ignore(newKeys)}>Ignore all new</button>
        <button class="primary" id="dlall" data-n=${String(newKeys.length)} disabled=${!newKeys.length || downloading(jobs)} title="Every new file goes where its arrow points" onClick=${() => F.act.download(newKeys)}>${`Download all new${newKeys.length ? ' (' + newKeys.length + ')' : ''}`}</button>` : null}
      </div>
    </div>
    <div class="fbody"><div class=${'org' + (organizing ? ' organizing' : '')} ref=${host} onMouseOver=${organizing ? null : onHover} onMouseLeave=${() => arrowsApi.hover(null)}>${ready ? html`
      <section class="pane left" inert=${organizing}><header><h2>${focusRel ? 'Moodle · ' + F.base(focusRel) : 'Moodle'}</h2><div class="ptools">
        <select class="show" aria-label="Show Moodle files" title="Which Moodle files to list" onChange=${(e) => setShow(e.target.value)}>${SHOW.map(([k, l]) => html`<option value=${k} selected=${show === k}>${`${l} (${count(k)})`}</option>`)}</select>
        ${ghost('l', 1, 'Expand', 'Open one more level')}${ghost('l', -1, 'Collapse', 'Close the deepest open level')}
        <${Search} value=${lq} label="Filter Moodle files" on=${setLq} />
      </div></header>
        <div class="pbody" ref=${lbody} onDragStart=${act.dragStart('l')}>
          <${LeftTree} model=${lm} open=${openL} q=${lq} show=${show} dest=${dest} toggle=${onToggle} preview=${act.previewL} showAll=${showAll} treeRef=${ltree} />
        </div>
      </section>
      <${Splitter} host=${host} api=${arrowsApi} />
      <${Splitter} host=${host} api=${arrowsApi} cls=" s2" />
      <section class="pane right"><header><h2>${rtitle}</h2><div class="ptools">
        ${focusRel ? html`<button id="unfocus" title=${'Leave ' + focusRel + ' and show the whole study folder again'} onClick=${() => setFocus('')}>Show all folders</button>` : null}
        ${focusRel ? html`<button id="focusup" title="Focus on the folder above" onClick=${() => setFocus(F.parent(focusRel))}>${'↑ ' + (F.parent(focusRel) ? F.base(F.parent(focusRel)) : 'Study folder')}</button>` : null}
        ${ghost('r', 1, 'Expand', 'Open one more level')}${ghost('r', -1, 'Collapse', 'Close the deepest open level')}
        <${Search} value=${rq} label="Filter your folders" on=${setRq} />
      </div></header>
        <div class="pbody" ref=${rbody} onDragStart=${act.dragStart('r')} onDragOver=${act.dragOver} onDrop=${act.drop} onDragLeave=${act.dragLeave} onContextMenu=${act.blankMenu}>
          <${RightTree} top=${top} open=${openR} q=${rq} hl=${hl} lock=${lock} dest=${dest} focusRel=${focusRel} toggle=${onToggle} incoming=${onIncoming} focus=${onFocus} treeRef=${rtree} />
        </div>
      </section>
      <${OrganizePane} o=${o} host=${host} left=${rbody} focusRel=${focusRel} />
      <${Arrows} refs=${{ host, lbody, rbody }} api=${arrowsApi} A=${A} lm=${lm} dest=${dest} picked=${picked} flows=${flows} flowSig=${flowSig} mode=${mode} ver=${ver} />
      <p class="hint">${organizing ? organizeHint(o, focusRel) : 'Arrows show where new files will be saved: dashed is suggested, solid is your choice. Right-click for more.'}</p>` : data && data.error ? html`<div class="empty"><b>Could not read your folders</b>${data.error}</div>` : null}
    </div></div>
  </div>`;
}
