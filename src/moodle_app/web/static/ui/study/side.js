import { html, Icon, useStore } from '../lib.js';

const F = App.Files;

function FileRow({ f, depth, open }) {
  const S = App.Study;
  return html`<div class=${'st-file' + (open ? ' open' : '')} role="listitem" style=${{ 'padding-left': 6 + (depth + 1) * 14 + 'px' }} draggable="true" data-rel=${f.rel}
    title=${f.rel + '\nClick: open as a tab · Alt-click: in a section of its own · Drag: onto the section you want'}
    onClick=${(e) => S.show(f.rel, e.altKey || e.metaKey || e.ctrlKey)} onDragStart=${(e) => S.startDrag(e, f.rel)} onContextMenu=${(e) => S.arrangeMenu(e, f.rel)}>
    <span class=${'fic s-' + (F.ext(f.name) === 'pdf' ? 'update' : f.status === 'generated' ? 'new' : 'local')}><${Icon} name="file" /></span><span class="name">${f.name}</span>
    <button class="ghost st-own" title="Open in a section of its own" aria-label=${'Open ' + f.name + ' beside'} onClick=${(e) => { e.stopPropagation(); S.show(f.rel, true); }}>⧉</button>
  </div>`;
}

function Folder({ label, closed, depth, count, title, on }) {
  return html`<button class="st-folder ghost" style=${depth === null ? undefined : { 'padding-left': 6 + depth * 14 + 'px' }} aria-expanded=${String(!closed)} title=${title} onClick=${on}>
    <span class="st-caret">${closed ? '▸' : '▾'}</span>${label}${closed ? html`<span class="muted">${` (${count})`}</span>` : null}
  </button>`;
}

function NoteSearch({ st, ms }) {
  const S = App.Study, r = st.noteSearch;
  return html`<form class="st-note-search" onSubmit=${(e) => { e.preventDefault(); safe(S.searchNotes)(); }}>
    <input type="search" placeholder="Search note contents" aria-label="Search note contents" value=${st.noteQuery} onInput=${(e) => S.setNoteQuery(e.target.value)} />
    <select aria-label="Search course" onChange=${(e) => S.setNoteCourse(e.target.value)}>${[['*', 'All courses'], ...ms.map((m) => [m, m])].map(([v, l]) => html`<option value=${v} selected=${v === st.noteCourse}>${l}</option>`)}</select>
    <button>Search notes</button>
    <div class="st-note-results" aria-live="polite">${st.noteSearchError ? html`<p class="err">${st.noteSearchError}</p>` : !r ? null : !r.total ? html`<p class="muted">No matching notes.</p>` : [
      html`<p class="muted">${`${r.total} match${r.total === 1 ? '' : 'es'}${r.truncated ? ' (first 100 shown)' : ''}`}</p>`,
      ...r.results.map((x) => html`<button class="st-note-result" title=${x.rel} onClick=${() => S.show(x.rel, false)}><b>${x.name}</b><span class="muted">${x.module}</span><span class="st-note-snippet">${x.snippet}</span></button>`)]}
    </div>
  </form>`;
}

export function StudySide() {
  useStore('study.side');
  const S = App.Study, st = S.get(), mod = st.mod, fq = st.fq, shut = S.shutSet(), ms = S.modules(), open = new Set(S.openRels()), g = S.grip('l');
  const files = S.moduleFiles().filter((f) => !fq || f.rel.toLowerCase().includes(fq)), groups = new Map();
  files.forEach((f) => { const k = S.dirIn(f.rel); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(f); });
  const dirs = new Set(['']);
  groups.forEach((_, k) => { const p = k.split('/'); for (let i = 1; i <= p.length; i++) dirs.add(p.slice(0, i).join('/')); });
  dirs.delete('');
  const inside = (d, top) => d === top || d.startsWith(top + '/'), key = (d) => mod + '\0' + d;
  const count = (d) => files.filter((f) => inside(S.dirIn(f.rel), d)).length;
  const hidden = (d) => !fq && [...shut].some((k) => k.startsWith(mod + '\0') && d.startsWith(k.slice(mod.length + 1) + '/'));
  const flip = (d, alt) => {
    const all = [...dirs].filter((x) => inside(x, d));
    if (shut.has(key(d))) { shut.delete(key(d)); if (alt) all.forEach((x) => shut.delete(key(x))); }
    else all.forEach((x) => shut.add(key(x)));
    S.saveShut();
  };
  const list = [], rootFiles = groups.get('') || [];
  if (rootFiles.length) {
    const k = key(''), closed = !fq && shut.has(k);
    list.push(html`<${Folder} key="/" label="Module folder" closed=${closed} depth=${null} count=${rootFiles.length} title=${closed ? 'Show the files' : 'Hide the files'} on=${() => { closed ? shut.delete(k) : shut.add(k); S.saveShut(); }} />`);
    if (!closed) rootFiles.forEach((f) => list.push(html`<${FileRow} key=${f.rel} f=${f} depth=${0} open=${open.has(f.rel)} />`));
  }
  [...dirs].sort(pathCmp).filter((d) => !hidden(d)).forEach((d) => {
    const closed = !fq && shut.has(key(d)), depth = d.split('/').length - 1;
    list.push(html`<${Folder} key=${'/' + d} label=${d.split('/').pop()} closed=${closed} depth=${depth} count=${count(d)} title=${(closed ? 'Show' : 'Hide') + ' this folder and what is in it (Alt-click when showing: open every level below too)'} on=${(e) => flip(d, e.altKey)} />`);
    if (!closed) (groups.get(d) || []).forEach((f) => list.push(html`<${FileRow} key=${f.rel} f=${f} depth=${depth} open=${open.has(f.rel)} />`));
  });
  return html`
    <div ...${g.attrs} onDblClick=${g.dbl} onKeyDown=${g.key} onPointerDown=${g.down}></div>
    <div class="st-pick">
      <select aria-label="Module" onChange=${(e) => S.setMod(e.target.value)}>${ms.map((m) => html`<option value=${m} selected=${m === mod}>${m}</option>`)}</select>
      <button class="primary" id="newfile" title="Create a note or another text file in this module" disabled=${!mod} onClick=${() => S.newFile()}>New file</button>
    </div>
    <input type="search" placeholder="Filter files" aria-label="Filter files" value=${fq} onInput=${(e) => S.setFq(e.target.value.trim().toLowerCase())} />
    <${NoteSearch} st=${st} ms=${ms} />
    <div class="st-files" role="list" aria-label=${'Files of ' + mod}>
      ${list}
      ${files.length ? null : html`<div class="muted st-none">${!ms.length ? 'No module folder yet. Set the study folder under Settings.' : fq ? 'Nothing matches.' : 'No notes, PDFs or text files in this module yet.'}</div>`}
    </div>`;
}
