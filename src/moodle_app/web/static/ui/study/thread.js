import { html, memo, useStore, useRef, useLayoutEffect } from '../lib.js';

const Markdown = memo(function Markdown({ text }) {
  const box = useRef(null);
  useLayoutEffect(() => { clear(box.current).append(App.markdown(text)); }, [text]);
  return html`<div class="md" ref=${box}></div>`;
});

async function copy(text) { try { await navigator.clipboard.writeText(text); toast('Copied', { ms: 1500 }); } catch (e) { toast('Could not copy', { err: true }); } }

const Answer = memo(function Answer({ m, curName, canReplace, sourceName }) {
  const S = App.Study, can = !!curName;
  return html`<div class=${'msg ai' + (m.err ? ' err' : '')}><${Markdown} text=${m.text} />${m.err ? null : html`<div class="macts">
    <button class="ghost" onClick=${() => copy(m.text)}>Copy</button>
    <button class="ghost" disabled=${!can} title=${can ? 'Insert at the cursor of ' + curName : 'Click into a text tile first'} onClick=${() => S.insert(m.text, false)}>Insert</button>
    <button class="ghost" disabled=${!canReplace} title=${sourceName ? 'Review a diff and confirm before replacing ' + sourceName + '; the source must be unchanged since this answer' : 'Open the source file, unchanged since this answer, to replace it'} onClick=${() => S.replaceWithDiff(m)}>Replace file</button>
    <button class="ghost" title="Create a new note with this answer" onClick=${() => S.newFile({ text: m.text.endsWith('\n') ? m.text : m.text + '\n' })}>Save as note</button>
    ${m.info ? html`<span class="faint minfo">${m.info}</span>` : null}
  </div>`}</div>`;
});

export function StudyThread({ box }) {
  useStore('study.thread');
  const S = App.Study, st = S.get(), d = S.cur(), curName = d && d.kind === 'text' && d.editable ? d.name : '';
  useLayoutEffect(() => { box.scrollTop = box.scrollHeight; }, [st.chat.length, st.busy]);
  return html`
    ${st.chat.length ? null : html`<div class="muted st-hello"><b>Ask about what is open</b>Tidy notes, get an explanation, hints or a quiz. Answers can be inserted into the file or saved as a note.</div>`}
    ${st.chat.map((m, n) => (m.role === 'user'
      ? html`<div key=${n} class="msg me"><div class="mtext">${m.text}</div>${m.ctx && m.ctx.length ? html`<div class="mctx">${'with ' + m.ctx.join(', ')}</div>` : null}</div>`
      : html`<${Answer} key=${n} m=${m} curName=${curName} canReplace=${S.replaceable(m)} sourceName=${(m.source && S.docs.get(m.source.rel) || {}).name || ''} />`))}
    ${st.busy ? html`<div class="msg ai wait"><span class="spin"></span> Thinking…</div>` : null}`;
}
