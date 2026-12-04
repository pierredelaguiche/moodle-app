export const SHOW = [['new', 'New'], ['update', 'Updated'], ['ignored', 'Ignored'], ['missing', 'Deleted here'], ['downloaded', 'Downloaded'], ['all', 'Everything']];
export const NOTE = { extracted: 'Extracted', update: 'Update', ignored: 'Ignored', missing: 'Deleted here', archived: 'Old version', generated: 'Generated' };
export const tally = (fs) => fs.reduce((c, f) => { c[f.status] = (c[f.status] || 0) + 1; return c; }, {});
export const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
export const under = (folder, dir) => dir === '' || folder === dir || folder.startsWith(dir + '/');
export const ancestors = (rel) => { const p = rel.split('/'), out = []; for (let i = 1; i < p.length; i++) out.push(p.slice(0, i).join('/')); return out; };
export const there = (f) => (f.status === 'downloaded' || f.status === 'update') && !!f.rel;

export function destColours(A) {
  const dirs = [...new Set(A.files.filter((f) => f.status === 'new').map((f) => f.folder))].sort();
  return new Map(dirs.map((d, i) => [d, i % 8]));
}
export const colourOf = (dest, folder) => (dest.has(folder) ? dest.get(folder) : 0);

export function defaultOpen(A, T) {
  const l = new Set(), r = new Set();
  A.courses.forEach((c) => l.add('c:' + c.id)); for (let y = 0; y < 10; y++) l.add('y:' + y);
  T.root.kids.forEach((d) => { if (d.type === 'dir') r.add(d.rel); });
  return [l, r];
}

const where = (f, course) => { if (!f.rel) return ''; const b = course.folder || ''; return f.folder === b ? 'module folder' : b && f.folder.startsWith(b + '/') ? f.folder.slice(b.length + 1) : f.folder; };
const yearOf = (c) => { const m = /[A-Z]{3,6}\.?(\d)\d{2}(?!\d)/.exec(((c.short || '') + ' ' + (c.name || '')).toUpperCase()); return m ? +m[1] : 0; };

const courseIn = (focusRel) => (c) => !focusRel || under(c.folder || '', focusRel) || under(focusRel, c.folder || '\u0000');
export function inFocus(A, focusRel) {
  if (!focusRel) return () => true;
  const fc = courseIn(focusRel), byId = new Map(A.courses.map((c) => [c.id, c]));
  return (f) => { const c = byId.get(f.course); return !!c && fc(c) && (under(c.folder || '', focusRel) || under(f.folder || '', focusRel)); };
}

export function leftModel(A, o) {
  const nodes = new Map(), up = new Map(), focusRel = o.focusRel;
  const group = (id, title, sub, files, kids) => { nodes.set(id, { group: true, files }); return { id, title, sub, files, kids }; };
  const fc = courseIn(focusRel), ff = inFocus(A, focusRel);
  const vis = A.files.filter((f) => ff(f) && (o.show === 'all' || f.status === o.show || (o.show === 'downloaded' && f.status === 'extracted')) && (!o.q || (f.name + ' ' + f.sec + ' ' + f.activity).toLowerCase().includes(o.q)));
  const years = [...new Set(A.courses.filter(fc).map(yearOf))].sort((a, b) => (a || 99) - (b || 99)), byYear = years.length > 1, top = [];
  for (const yr of years) {
    const yk = [];
    for (const course of A.courses.filter((c) => fc(c) && yearOf(c) === yr)) {
      const cf = vis.filter((f) => f.course === course.id); if (!cf.length) continue;
      const weeks = [...new Set(cf.map((f) => f.section))].sort((a, b) => a - b);
      const node = group('c:' + course.id, course.name || course.short, '', cf, weeks.map((w) => {
        const wf = cf.filter((f) => f.section === w).sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })), nm = (wf.find((f) => f.sec) || {}).sec || '';
        const [title, sub] = A.group_by === 'week'
          ? [w === 0 ? 'General' : /^week\s*\d+$/i.test(nm) ? nm : 'Week ' + w, w && nm && !/^week\s*\d+$/i.test(nm) ? nm : '']
          : [nm || (w === 0 ? 'General' : 'Section ' + w), ''];
        return group(`w:${course.id}:${w}`, title, sub, wf, wf.map((f) => { nodes.set(f.key, f); up.set(f.key, [`w:${course.id}:${w}`, 'c:' + course.id, ...(byYear ? ['y:' + yr] : [])]); return { file: f, to: where(f, course) }; }));
      }));
      (byYear ? yk : top).push(node);
    }
    if (byYear && yk.length) top.push(group('y:' + yr, yr ? 'Year ' + yr : 'Other courses', '', vis.filter((f) => yearOf(A.courses.find((c) => c.id === f.course) || {}) === yr), yk));
  }
  return { top, nodes, up };
}

export const match = (n, q) => !q || n.name.toLowerCase().includes(q) || (n.type === 'dir' && n.kids.some((k) => match(k, q)));
export const waiting = (n) => (n.type === 'file' ? (n.status === 'new' ? 1 : 0) : n.kids.reduce((s, k) => s + waiting(k), 0));
export const firstDest = (n, dest) => { if (dest.has(n.rel) && n.kids.some((k) => k.type === 'file' && k.status === 'new')) return n.rel; for (const k of n.kids) if (k.type === 'dir') { const d = firstDest(k, dest); if (d !== null) return d; } return null; };

export function rightTop(T, focusRel) {
  if (!focusRel) return T.root;
  let n = T.root; for (const part of focusRel.split('/')) n = n && n.kids.find((k) => k.type === 'dir' && k.name === part);
  return n || null;
}
export function rightNodes(top) {
  const nodes = new Map();
  (function w(n) { if (n.rel !== '') nodes.set('p:' + n.rel, n); if (n.type === 'dir') n.kids.forEach(w); })(top);
  return nodes;
}
