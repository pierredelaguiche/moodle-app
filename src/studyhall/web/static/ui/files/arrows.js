import { html, useState, useLayoutEffect, useEffect, useRef } from '../lib.js';
import { under, colourOf } from './model.js';

const ARROW_MAX = 60;
const parent = (rel) => App.Files.parent(rel);
function seen(el) { while (el && el.offsetParent === null) { const li = el.closest('li'), up = li && li.parentElement.closest('li.dir'); el = up ? up.firstElementChild : null; } return el; }

function measure(o, hover, cache) {
  const host = o.refs.host.current, lbody = o.refs.lbody.current, rbody = o.refs.rbody.current; if (!host || !lbody || !rbody || !o.A || !o.lm) return null;
  const hb = host.getBoundingClientRect(), lb = lbody.getBoundingClientRect(), rb = rbody.getBoundingClientRect(), wide = lb.right <= rb.left + 1;
  host.classList.toggle('stacked', !wide);
  if (!wide) return { w: 0, h: 0, lines: [] };
  if (cache.ver !== o.ver) {
    cache.ver = o.ver; cache.elL = new Map(); cache.elR = new Map();
    lbody.querySelectorAll('.frow[data-sel]').forEach((r) => cache.elL.set(r.dataset.sel, r));
    rbody.querySelectorAll('.frow[data-dir]').forEach((r) => cache.elR.set(r.dataset.dir, r));
  }
  const elL = cache.elL, elR = cache.elR;
  const targetRow = (folder) => { for (let rel = folder; ; rel = parent(rel)) { const el = elR.get(rel); if (el && el.offsetParent !== null) return el; if (!rel) return null; } };
  const picked = o.picked, fl = o.flows;
  const inL = (f) => o.lm.nodes.has(f.key), anchor = (f) => { for (const id of [f.key, ...(o.lm.up.get(f.key) || [])]) { const el = seen(elL.get(id)); if (el) return el; } return null; };
  const news = o.A.files.filter((f) => f.status === 'new' && inL(f));
  const here = o.A.files.filter((f) => (f.status === 'downloaded' || f.status === 'update') && f.rel && inL(f) && (picked.has(f.key) || (!!hover && !!hover.one && hover.keys.has(f.key))));
  const strong = (f) => picked.has(f.key) || fl.now.has(f.key) || fl.wait.has(f.key) || (!!hover && (hover.keys ? hover.keys.has(f.key) : under(f.folder, hover.dir)));
  const all = o.mode === 'all' && news.length <= ARROW_MAX, lines = new Map();
  for (const f of [...news, ...here]) {
    const isHere = f.status !== 'new', on = isHere || strong(f); if (!on && !all) continue;
    const a = anchor(f), t = targetRow(f.folder); if (!a || !t) continue;
    const id = (a.dataset.sel || '') + '\n' + (t.dataset.dir || '') + (isHere ? '\nh' : ''), old = lines.get(id);
    if (old) { old.on = old.on || on; old.flow = old.flow || fl.now.has(f.key); old.wait = old.wait || fl.wait.has(f.key); old.mine = old.mine && f.chosen; continue; }
    lines.set(id, { id, a, t, on, flow: fl.now.has(f.key), wait: fl.wait.has(f.key), mine: !!f.chosen, here: isHere, c: colourOf(o.dest, f.folder) });
  }
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v)), out = [];
  for (const ln of lines.values()) {
    const ar = ln.a.getBoundingClientRect(), ic = ln.t.querySelector('.selbox') || ln.t.querySelector('.fic') || ln.t, tr = ic.getBoundingClientRect();
    const ya = ar.top + ar.height / 2, yt = tr.top + tr.height / 2, outA = ya < lb.top + 2 || ya > lb.bottom - 2, outT = yt < rb.top + 2 || yt > rb.bottom - 2;
    if (outA && !ln.on) continue;
    const x1 = lb.right - hb.left + 1, y1 = clamp(ya, lb.top + 8, lb.bottom - 8) - hb.top;
    const x2 = Math.max(tr.left - 6, rb.left + 6) - hb.left, y2 = clamp(yt, rb.top + 8, rb.bottom - 8) - hb.top, k = Math.max(28, (x2 - x1) * 0.5);
    out.push({ id: ln.id, x1, y1, x2, y2, k, outT, cls: (ln.here ? 'ar here' : `ar c${ln.c}`) + (ln.on ? ' on' : '') + (ln.flow ? ' flow' : ln.wait ? ' wait' : '') + (ln.mine ? ' mine' : '') + (outT || outA ? ' off' : '') });
  }
  return { w: hb.width, h: hb.height, lines: out };
}

export function Arrows(props) {
  const [hover, setHover] = useState(null), [geo, setGeo] = useState({ w: 0, h: 0, lines: [] });
  const live = useRef({}), cache = useRef({}).current; live.current = { props, hover };
  const redraw = () => { const r = measure(live.current.props, live.current.hover, cache); if (r) { setGeo(r); props.refs.host.current.dataset.arrows = r.lines.length; } };
  useLayoutEffect(redraw, [props.ver, props.picked, props.flowSig, props.mode, hover]);
  useEffect(() => {
    let raf = 0; const queue = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; redraw(); }); };
    props.api.hover = (hv) => setHover((cur) => ((!hv && !cur) || (hv && cur && hv.id === cur.id) ? cur : hv));
    props.api.queue = queue;
    const host = props.refs.host.current, lbody = props.refs.lbody.current, rbody = props.refs.rbody.current, ro = window.ResizeObserver ? new ResizeObserver(queue) : null;
    if (ro) ro.observe(host);
    lbody.addEventListener('scroll', queue, { passive: true }); rbody.addEventListener('scroll', queue, { passive: true }); addEventListener('resize', queue);
    return () => { if (raf) cancelAnimationFrame(raf); if (ro) ro.disconnect(); lbody.removeEventListener('scroll', queue); rbody.removeEventListener('scroll', queue); removeEventListener('resize', queue); props.api.hover = props.api.queue = () => {}; };
  }, []);
  return html`<svg class="arrows" aria-hidden="true" viewBox=${`0 0 ${geo.w} ${geo.h}`} width=${geo.w || undefined} height=${geo.h || undefined}>
    ${geo.lines.map((l) => html`<g key=${l.id} class=${l.cls}>
      <path class="ln" d=${`M${l.x1} ${l.y1} C${l.x1 + l.k} ${l.y1} ${l.x2 - l.k} ${l.y2} ${l.x2 - 6} ${l.y2}`} />
      <circle class="tail" cx=${l.x1} cy=${l.y1} r="2.5" />
      ${l.outT ? html`<circle class="head" cx=${l.x2 - 3} cy=${l.y2} r="3" />` : html`<path class="head" d=${`M${l.x2 - 8} ${l.y2 - 4.5} L${l.x2} ${l.y2} L${l.x2 - 8} ${l.y2 + 4.5} Z`} />`}
    </g>`)}
  </svg>`;
}
