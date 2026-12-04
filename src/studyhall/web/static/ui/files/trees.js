import { html, Icon, memo, useMemo } from '../lib.js';
import { NOTE, tally, plural, colourOf, there, match, waiting, firstDest } from './model.js';

const SelBox = () => html`<span class="selbox" aria-hidden="true"></span>`;
const Chev = ({ on }) => html`<span class="chev" data-nosel="" onClick=${on}><${Icon} name="chev" /></span>`;

const groupIds = (g) => (g.ids || (g.ids = [g.id, ...g.kids.filter((k) => !k.file).flatMap(groupIds)]));
const openSig = (ids, open) => ids.map((i) => (open.has(i) ? 1 : 0)).join('');
const LeftGroup = memo(function LeftGroup({ g, p, open }) {
  const on = open.has(g.id) || !!p.q, t = tally(g.files);
  const todo = [['new', 'new'], ['update', 'updated'], ['missing', 'deleted here']].filter(([k]) => t[k]).map(([k, w]) => t[k] + ' ' + w).join(' · ');
  return html`<li class=${'dir' + (on ? ' open' : '')} role="treeitem" aria-expanded=${String(on)} data-gscope="" data-open=${g.id} data-pane="l">
    <div class="frow dir lg" draggable="true" data-group="" data-sel=${g.id} data-gid=${g.id}>
      <${SelBox} /><${Chev} on=${p.toggle} /><span class="fic"><${Icon} name="folder" /></span><span class="name">${g.title}</span>${g.sub ? html`<span class="faint sm">${g.sub}</span>` : null}
      <span class="fmeta">${todo || g.files.length + ' ✓'}</span>
    </div>
    <ul role="group">${!on ? null : g.kids.map((k) => (k.file ? html`<${LeftFile} key=${k.file.key} k=${k} p=${p} />` : html`<${LeftGroup} key=${k.id} g=${k} p=${p} open=${open} sig=${openSig(groupIds(k), open)} />`))}</ul>
  </li>`;
}, (a, b) => a.g === b.g && a.p === b.p && a.sig === b.sig);

const LeftFile = memo(function LeftFile({ k, p }) {
  const f = k.file, isNew = f.status === 'new', to = k.to;
  const tip = [f.activity, isNew ? `Will be saved in ${to}` + (f.chosen ? ' (your choice)' : ' (suggested)') : f.rel, App.Files.LABEL[f.status]].filter(Boolean).join('\n');
  return html`<li class=${'file st-' + f.status} role="treeitem">
    <div class=${'frow lf st-' + f.status + (isNew ? ' c' + colourOf(p.dest, f.folder) : '')} draggable="true" data-sel=${f.key} title=${tip}>
      <${SelBox} /><span class="chev ph"></span><span class=${'fic s-' + f.status}><${Icon} name="file" /></span><span class="name">${f.name}</span>
      ${NOTE[f.status] ? html`<span class=${'stt s-' + f.status} title=${f.unpacked ? 'Unpacked in ' + f.unpacked : undefined}>${NOTE[f.status]}</span>` : null}
      ${isNew ? html`<span class="to">${'→ ' + to}</span>` : null}
      <span class="fmeta">${f.size && !there(f) ? fmtSize(f.size) : ''}</span>
      <span class="acts"><button title="Look inside without saving it (p)" onClick=${(e) => { e.stopPropagation(); p.preview(f); }}>Preview</button></span>
    </div>
  </li>`;
}, (a, b) => a.k === b.k && a.p === b.p);

export const LeftTree = memo(function LeftTree({ model, open, q, show, dest, toggle, preview, showAll, treeRef }) {
  const p = useMemo(() => ({ q, dest, toggle, preview }), [q, dest, toggle, preview]);
  return html`<ul class="tree" role="tree" aria-multiselectable="true" aria-label="Moodle files" ref=${treeRef}>
    ${model.top.map((g) => html`<${LeftGroup} key=${g.id} g=${g} p=${p} open=${open} sig=${openSig(groupIds(g), open)} />`)}
    ${model.top.length ? null : html`<li class="empty"><b>${q ? 'Nothing matches' : 'Nothing here'}</b>${show !== 'all' && !q ? [html`<span>No Moodle file is in this state. </span>`, html`<button onClick=${showAll}>Show all Moodle files</button>`] : null}</li>`}
  </ul>`;
});

const RightFile = memo(function RightFile({ n }) {
  const tip = [n.moodle, n.week].filter(Boolean).join(' · ');
  return html`<li class=${'file st-' + n.status} role="treeitem">
    <div class=${'frow rf st-' + n.status} draggable=${n.status === 'missing' ? undefined : 'true'} data-sel=${'p:' + n.rel} data-parent=${App.Files.parent(n.rel)} title=${[n.rel, tip].filter(Boolean).join('\n')}>
      <${SelBox} /><span class="chev ph"></span><span class=${'fic s-' + n.status}><${Icon} name="file" /></span><span class="name">${n.name}</span>
      ${NOTE[n.status] ? html`<span class=${'stt s-' + n.status} title=${n.status === 'missing' ? 'Moodle has it, but it is not in this folder any more' : undefined}>${NOTE[n.status]}</span>` : null}
      ${n.reviewed ? html`<span class="rv" title="Reviewed">✓</span>` : null}
      <span class="fmeta">${n.size ? fmtSize(n.size) : ''}</span>
    </div>
  </li>`;
}, (a, b) => a.n === b.n);
const dirRels = (n) => (n.dirs || (n.dirs = [n.rel, ...n.kids.filter((k) => k.type === 'dir').flatMap(dirRels)]));
const dirSig = (n, open, hl) => dirRels(n).map((r) => (open.has(r) ? 1 : 0) + (hl.has(r) ? 2 : 0)).join('');

function Inc({ n, count, kind, colour, p }) {
  if (!count) return null;
  return html`<button class=${`inc ${kind} c${colourOf(p.dest, colour)}`} data-nosel="" title=${`${plural(count, 'Moodle file')} will be saved ${kind === 'total' ? 'under this folder' : 'in this folder'}. Click to select ${count === 1 ? 'it' : 'them'} on the left.`}
    onClick=${(e) => { e.stopPropagation(); p.incoming(n.rel, kind === 'total'); }}>${'+' + count}</button>`;
}

const RightDir = memo(function RightDir({ n, p, isRoot, open, hl }) {
  if (!match(n, p.q)) return null;
  const locked = p.lock.has(n.rel), w = waiting(n), inc = n.kids.filter((k) => k.type === 'file' && k.status === 'new').length;
  const on = isRoot || n.rel === p.focusRel || open.has(n.rel) || !!p.q, lit = hl.has(n.rel);
  const shown = (k) => k.type === 'dir' || (k.status !== 'new' && k.status !== 'ignored');
  const kids = !on ? [] : n.kids.map((k) => (k.type === 'file' ? (k.status === 'new' || k.status === 'ignored' || !match(k, p.q) ? null : html`<${RightFile} key=${'f' + k.rel} n=${k} />`) : html`<${RightDir} key=${'d' + k.rel} n=${k} p=${p} open=${open} hl=${hl} sig=${dirSig(k, open, hl)} />`)).filter(Boolean);
  return html`<li class=${'dir' + (on ? ' open' : '') + (isRoot ? ' root' : '') + (n.virtual ? ' virtual' : '')} role="treeitem" aria-expanded=${String(on)} data-open=${n.rel} data-pane="r" data-dir=${n.rel}>
    <div class=${'frow dir' + (isRoot ? ' rootrow' : '') + (lit ? ' hl' : '')} draggable=${isRoot || locked ? undefined : 'true'} data-sel=${isRoot ? undefined : 'p:' + n.rel} data-dir=${n.rel} data-parent=${isRoot ? undefined : App.Files.parent(n.rel)} title=${n.rel || 'Your study folder'}>
      ${isRoot ? null : html`<${SelBox} />`}${isRoot ? html`<span class="chev ph"></span>` : html`<${Chev} on=${p.toggle} />`}<span class="fic"><${Icon} name="folder" /></span><span class="name">${isRoot ? 'Study folder' : n.name}</span>
      ${locked ? html`<span class="lockd" title="Module folder: Moodle files are matched to it, so it stays where it is" aria-label="module folder"><${Icon} name="lock" /></span>` : null}
      ${n.virtual && !isRoot ? html`<span class="faint sm">will be created</span>` : null}
      ${isRoot || n.rel === p.focusRel ? null : html`<span class="acts inl focusbtn"><button data-nosel="" title="Show only this folder on this side" onClick=${(e) => { e.stopPropagation(); p.focus(n.rel); }}>Focus</button></span>`}
      <${Inc} n=${n} count=${inc} kind=${w === inc || isRoot ? 'direct solo' : 'direct'} colour=${n.rel} p=${p} />
      ${isRoot || w === inc ? null : html`<${Inc} n=${n} count=${w} kind="total" colour=${firstDest(n, p.dest) || n.rel} p=${p} />`}
      <span class="fmeta">${(on ? kids.length : n.kids.some(shown)) || isRoot || n.virtual ? '' : 'empty'}</span>
    </div>
    <ul role="group">${kids}</ul>
  </li>`;
}, (a, b) => a.n === b.n && a.p === b.p && a.isRoot === b.isRoot && a.sig === b.sig);

export const RightTree = memo(function RightTree({ top, open, q, hl, lock, dest, focusRel, toggle, incoming, focus, treeRef }) {
  const p = useMemo(() => ({ q, lock, dest, focusRel, toggle, incoming, focus }), [q, lock, dest, focusRel, toggle, incoming, focus]);
  return html`<ul class="tree" role="tree" aria-multiselectable="true" aria-label=${focusRel ? 'Folder ' + focusRel : 'Your study folder'} ref=${treeRef}>
    ${top ? html`<${RightDir} n=${top} p=${p} isRoot=${top.rel === ''} open=${open} hl=${hl} sig=${dirSig(top, open, hl)} />` : null}
  </ul>`;
});

const levelOf = (li) => { let n = 0; for (let p = li.parentElement.closest('li.dir'); p; p = p.parentElement.closest('li.dir')) if (!p.classList.contains('root')) n++; return n; };
const dirsIn = (body) => $$('li.dir:not(.root)', body).filter((li) => li.dataset.open !== undefined).map((li) => ({ id: li.dataset.open, lv: levelOf(li), on: li.classList.contains('open') }));

export function stepLevels(body, dir) {
  const ds = body ? dirsIn(body) : [];
  if (dir > 0) { const shut = ds.filter((d) => !d.on); if (!shut.length) return null; const at = Math.min(...shut.map((d) => d.lv)); return { open: ds.filter((d) => d.lv <= at).map((d) => d.id), shut: [] }; }
  const open = ds.filter((d) => d.on); if (!open.length) return null; const at = Math.max(...open.map((d) => d.lv));
  return { open: [], shut: ds.filter((d) => d.lv >= at).map((d) => d.id) };
}

export function fitLevels(body) {
  if (!body) return null;
  const ds = dirsIn(body), row = [...body.querySelectorAll('.frow')].find((r) => r.offsetHeight), h = row ? row.offsetHeight : 30, room = body.clientHeight - 12;
  const lv = $$('li.dir, li.file', body).map((li) => (li.classList.contains('root') ? -1 : levelOf(li)));
  const deepest = ds.reduce((m, d) => Math.max(m, d.lv + 1), 0);
  let best = 0;
  for (let d = 1; d <= deepest; d++) { if (lv.filter((l) => l <= d).length * h <= room) best = d; else break; }
  return { open: ds.filter((d) => d.lv < best).map((d) => d.id), shut: ds.filter((d) => d.lv >= best).map((d) => d.id) };
}
