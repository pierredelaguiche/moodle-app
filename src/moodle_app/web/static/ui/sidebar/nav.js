import { html, Icon, useStore } from '../lib.js';

const PILLS = {
  files: (b) => [b.new_files + b.updates, 'info', ''],
  deadlines: (b) => [b.overdue || b.due_soon, b.overdue ? 'hot' : 'info', b.overdue ? `${b.overdue} overdue` : `${b.due_soon} due in the next 3 days`],
  announcements: (b) => [b.unread, 'info', ''],
};

function Pill({ k, badges }) {
  const [n, cls, title] = badges ? PILLS[k](badges) : [0, '', ''];
  return html`<span class=${'pill ' + cls} id=${'pill-' + k} hidden=${!n} title=${title}>${n}</span>`;
}

export function Nav() {
  const cur = useStore('route'), badges = useStore('badges');
  return html`<nav id="nav" aria-label="Pages">${NAV.map(([k, t, ic]) => html`
    <a key=${k} class="navitem" href=${'#/' + k} data-nav=${k} title=${t} aria-current=${cur === k ? 'page' : undefined}>
      <${Icon} name=${ic} /><span class="t">${t}</span>${PILLS[k] ? html`<${Pill} k=${k} badges=${badges} />` : null}
    </a>`)}</nav>`;
}
