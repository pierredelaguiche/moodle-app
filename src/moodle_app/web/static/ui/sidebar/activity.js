import { html, Icon, useStore } from '../lib.js';

export function summary(s) {
  const list = s.list, act = list.filter(Jobs.active), run = act.find((x) => x.state === 'running') || act[0], bad = s.unseen && list.find((x) => x.id === s.unseen);
  const last = list.filter((x) => !Jobs.active(x)).sort((a, b) => (b.finished || 0) - (a.finished || 0))[0];
  const wait = act.length - (run ? 1 : 0), ok = !run && !bad && s.flash;
  return {
    cls: 'act ' + (run || s.starting ? 'on' : bad ? 'bad' : ok ? 'ok' : '') + ((run && !run.total) || (!run && s.starting) ? ' sweep' : ''),
    name: run ? run.title : s.starting ? 'Starting…' : bad ? bad.title : 'Nothing running',
    count: run ? String(act.length) : '–',
    line: run ? Jobs.say(run) + (wait ? ` · ${wait} waiting` : '') : s.starting ? '' : bad ? 'failed · open for details' : last ? `Last: ${last.title} · ${Jobs.say(last)}` : 'Nothing has run yet',
    id: (run || bad || last || {}).id || '',
    width: run && run.total ? Math.round(100 * run.done / run.total) + '%' : '0',
  };
}

export function Activity() {
  const s = useStore('jobs') || { list: [], starting: 0 }, v = summary(s);
  return html`<div class="proc" id="proc">
    <button id="activity" class=${v.cls} data-job=${v.id} title="Open Activity: every process and what it printed" onClick=${() => Jobs.openActivity(v.id)}>
      <span class="spin"></span><span class="pn">${v.name}</span><span class="pm">${v.count}</span><span class="chev"><${Icon} name="chev" /></span><span class="t">${v.line}</span><i style=${{ width: v.width }}></i>
    </button>
  </div>`;
}
