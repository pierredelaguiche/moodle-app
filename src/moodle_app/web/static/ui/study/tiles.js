import { html, Icon, useStore, useRef, useLayoutEffect } from '../lib.js';

function Body({ i, d, mode }) {
  const box = useRef(null);
  useLayoutEffect(() => App.Study.body(i, d, mode, box.current), [i, d, mode, d.rev]);
  return html`<div class=${'edbody' + (mode === 'both' ? ' split' : '')} ref=${box}></div>`;
}

function Tabs({ i, s, rel }) {
  const S = App.Study;
  const wheel = (e) => { const t = e.currentTarget; if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { t.scrollLeft += e.deltaY; e.preventDefault(); } };
  return html`<div class="sec-tabs" role="tablist" aria-label=${S.get().SEC[i]} onWheel=${wheel}>${s.tabs.map((t) => {
    const td = S.docs.get(t);
    return html`<div key=${t} class=${'sec-tab' + (t === rel ? ' on' : '')} role="tab" aria-selected=${String(t === rel)} draggable="true" data-rel=${t} title=${td.rel + '\nDrag onto another section to move it · right-click for more'}
      onClick=${() => S.pickTab(i, t)} onDragStart=${(e) => S.startDrag(e, t)} onContextMenu=${(e) => S.arrangeMenu(e, t, i)}>
      <span class="dot" title="Unsaved" hidden=${!td.dirty}></span><span class="name">${td.name}</span>
      <button class="ghost x" aria-label=${'Close ' + td.name} title="Close" onClick=${(e) => { e.stopPropagation(); S.closeTab(i, t); }}>×</button>
    </div>`;
  })}</div>`;
}

const MODES = [['preview', 'Read', 'eye'], ['edit', 'Edit', 'edit'], ['both', 'Both', 'columns']];
function Tile({ i, grow, focus }) {
  const S = App.Study, st = S.get(), s = st.secs[i], rel = s.tabs[s.on], d = S.docs.get(rel), mode = S.modeOf(d);
  const pick = (e, k, n) => { const alone = mode === k && [...e.currentTarget.parentElement.children].every((b) => b === e.currentTarget || !b.offsetWidth); S.setMode(d, i, alone ? MODES[(n + 1) % MODES.length][0] : k); };
  return html`<article class=${'tile' + (i === focus ? ' focus' : '')} data-i=${i} aria-label=${st.SEC[i] + ': ' + d.name} style=${{ 'flex-grow': grow }} onFocusIn=${() => S.setFocus(i)} onMouseDown=${() => S.setFocus(i)}>
    <header class="edtab" title=${st.SEC[i]}>
      <${Tabs} i=${i} s=${s} rel=${rel} />
      <div class="sec-tools">
        <span class="stt s-update" hidden=${!d.conflict}>Changed on disk</span>
        <button hidden=${!d.conflict} onClick=${() => S.reload(d)}>Reload</button>
        ${d.kind === 'text' && d.lang === 'markdown' ? html`<div class="seg sm" role="group" aria-label=${'View of ' + d.name}>${MODES.map(([k, l, ic], n) => html`<button aria-label=${l} title=${l} aria-pressed=${String(mode === k)} onClick=${(e) => pick(e, k, n)}><${Icon} name=${ic} /><span class="l">${l}</span></button>`)}</div>` : null}
        ${d.editable ? html`<button class="ghost" hidden=${!d.dirty} title="Back to the saved text" onClick=${() => S.revert(d)}>Revert</button>` : null}
        ${d.editable ? html`<button class="primary save" aria-label="Save" title="Save (Ctrl/Cmd S)" disabled=${!d.dirty} onClick=${() => S.save(d)}><${Icon} name="save" /><span class="l">Save</span></button>` : null}
        ${d.kind === 'text' && d.rel.toLowerCase().endsWith('.tex') ? html`<button class="ghost" title=${d.dirty ? 'Save before compiling' : 'Compile with local pdflatex; output stays temporary'} disabled=${d.dirty} onClick=${safe(() => S.compileLatex(d))}>Compile PDF</button>` : null}
        ${d.url ? html`<button class="ghost newtab" title="Open in a browser tab" onClick=${() => window.open(d.url, '_blank', 'noopener')}>New tab</button>` : null}
        <button class="ghost icon arr" aria-label=${'Arrange ' + d.name} title="Move to another section" onClick=${(e) => S.arrangeMenu(e, rel, i)}><${Icon} name="more" /></button>
      </div>
    </header>
    <${Body} key=${rel} i=${i} d=${d} mode=${mode} />
  </article>`;
}

function Split({ kind, ri }) {
  const sd = App.Study.splitDown(kind, ri);
  return html`<div class=${'st-split ' + kind} role="separator" aria-orientation=${kind === 'v' ? 'vertical' : 'horizontal'} title="Drag to resize. Double-click: equal halves." onDblClick=${sd.dbl} onPointerDown=${sd.down}></div>`;
}

function Grid() {
  useStore('study.tiles');
  const S = App.Study, st = S.get(), secs = st.secs, n = S.used(), grid = useRef(null);
  useLayoutEffect(() => {
    $$('.sec-tab.on', grid.current).forEach((t) => { const strip = t.parentElement; if (t.offsetLeft < strip.scrollLeft || t.offsetLeft + t.offsetWidth > strip.scrollLeft + strip.clientWidth) strip.scrollLeft = t.offsetLeft - 8; });
    S.afterDraw();
  });
  const rows = [[0, 1], [2, 3]].map((ids) => ids.filter((i) => secs[i].tabs.length)), both = rows[0].length && rows[1].length;
  const row = (ids, ri) => (ids.length ? html`<div class="st-row" key=${'r' + ri} style=${{ 'flex-grow': both ? (ri ? 100 - st.split.row : st.split.row) : 1 }}>
    ${ids.map((i, k) => [k ? html`<${Split} key=${'s' + ri} kind="v" ri=${ri} />` : null, html`<${Tile} key=${'t' + i} i=${i} focus=${st.focus} grow=${ids.length === 2 ? (k ? 100 - st.split['c' + ri] : st.split['c' + ri]) : 1} />`])}
  </div>` : null);
  return html`<div class="st-tiles" aria-label="Open files, in four sections" data-n=${n} ref=${grid}>
    ${n ? [row(rows[0], 0), rows[0].length && rows[1].length ? html`<${Split} key="h" kind="h" />` : null, row(rows[1], 1)]
      : html`<div class="empty st-empty"><b>Nothing open</b><p>Pick a file on the left, or drag one onto a section. Alt-click opens it in a new section.</p><button onClick=${() => S.newFile()}>Create a new file</button></div>`}
    <div class="st-drop" aria-hidden="true">${st.SEC.map((name, i) => { const z = S.zone(i); return html`<div class="zone" data-zone=${i} onDragOver=${z.over} onDragLeave=${z.leave} onDrop=${z.drop}><b>${name}</b><span>${secs[i].tabs.length ? `${secs[i].tabs.length} open here` : 'empty'}</span></div>`; })}</div>
  </div>`;
}

export function StudyMain() {
  useStore('study.tiles');
  const S = App.Study, on = S.get().aiOpen;
  return html`
    <div class="st-bar"><h1>Study</h1><span class="sp"></span><button class="chip" id="aitoggle" title="Show or hide the assistant" aria-pressed=${String(on)} onClick=${S.toggleAi}>Assistant</button></div>
    <${Grid} />
    <div class="edbar"></div>`;
}
