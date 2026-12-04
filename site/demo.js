(() => {
  const $ = (id) => document.getElementById(id);
  const stage = $('stage'), L = $('paneL'), R = $('paneR'), svg = $('arrows'), toast = $('toast'), title = $('wintitle');
  const sec = (t) => ({ t, k: 'sec' });
  const dir = (t, d, x = {}) => ({ t, k: 'dir', d, ...x });
  const file = (t, d, x = {}) => ({ t, k: 'file', d, ...x });

  const moodle = (picked, saved) => [
    sec('Week 1 · Introduction'),
    file('Lecture 1 – Intro.pdf', 0, { tag: ['here', 'ok'], cb: 1 }),
    file('Lab 1 sheet.pdf', 0, { id: 'm1', tag: saved ? ['here', 'ok'] : ['new'], cb: 1, sel: picked }),
    sec('Week 2 · Sorting'),
    file('Lecture 2 – Sorting.pdf', 0, { id: 'm2', tag: saved ? ['here', 'ok'] : ['new'], cb: 1, sel: picked }),
    file('Lab 2 sheet.pdf', 0, { id: 'm3', tag: saved ? ['here', 'ok'] : ['new'], cb: 1, sel: picked }),
    sec('Assessment'),
    file('Coursework brief.pdf', 0, { id: 'm4', tag: saved ? ['here', 'ok'] : ['due in 12 days', 'warn'], cb: 1, sel: picked }),
  ];
  const mine = (saved, fresh) => [
    dir('CSCI.101 Algorithms', 0),
    ...(saved ? [dir('Coursework', 1), file('Coursework brief.pdf', 2, { id: 'r4', fresh })] : []),
    dir('Lectures', 1), file('Lecture 1 – Intro.pdf', 2),
    ...(saved ? [file('Lecture 2 – Sorting.pdf', 2, { id: 'r2', fresh })] : []),
    ...(saved ? [dir('Workshops', 1), file('Lab 1 sheet.pdf', 2, { id: 'r1', fresh }), file('Lab 2 sheet.pdf', 2, { id: 'r3', fresh })] : []),
    file('my notes.md', 1, { id: 'o2' }),
    dir('random stuff', 1), file('week2 lab answers.pdf', 2, { id: 'o1' }),
  ];
  const after = (plan) => [
    dir('CSCI.101 Algorithms', 0),
    dir('Coursework', 1), file('Coursework brief.pdf', 2),
    dir('Lectures', 1), file('Lecture 1 – Intro.pdf', 2), file('Lecture 2 – Sorting.pdf', 2),
    dir('Notes', 1, plan ? { tag: ['new folder'] } : {}), file('My notes.md', 2, plan ? { id: 'a2', mv: 1, tag: ['moved + renamed'] } : {}),
    dir('Workshops', 1), file('Lab 1 sheet.pdf', 2), file('Lab 2 sheet.pdf', 2),
    dir('Week 02', 2, plan ? { tag: ['new folder'] } : {}), file('week2 lab answers.pdf', 3, plan ? { id: 'a1', mv: 1, tag: ['Week 2'] } : {}),
    ...(plan ? [dir('random stuff', 1, { gone: 1, tag: ['emptied, removed', 'hot'] })] : []),
  ];

  const STEPS = [
    { title: 'Files · Download', l: ['Moodle', moodle(false, false)], r: ['Your folders', mine(false)] },
    { title: 'Files · Download', l: ['Moodle', moodle(true, false)], r: ['Your folders', mine(false)], toast: '4 selected  ·  Download' },
    { title: 'Files · Download', l: ['Moodle', moodle(false, true)], r: ['Your folders', mine(true, true)], arrows: [['m1', 'r1'], ['m2', 'r2'], ['m3', 'r3'], ['m4', 'r4']], toast: 'Saved 4 files' },
    { title: 'Files · Organize', l: ['Your folders now', mine(true)], r: ['After organizing', after(true)], arrows: [['o1', 'a1'], ['o2', 'a2']], toast: 'Plan: 2 moves, 1 rename, 1 folder removed  ·  Apply 4 changes' },
    { title: 'Files · Organize', l: ['Your folders', after(false)], r: ['After organizing', [{ t: 'Already organized.', k: 'sec' }]], toast: 'Applied 4 changes  ·  Undo' },
    { title: 'Deadlines', l: ['Your folders', after(false)], r: ['After organizing', []] },
  ];

  const row = (x) => {
    const el = document.createElement('div');
    el.className = 'row ' + x.k + (x.sel ? ' sel' : '') + (x.fresh ? ' new' : '') + (x.mv ? ' mv' : '') + (x.gone ? ' gone' : '');
    if (x.id) el.dataset.id = x.id;
    if (x.k !== 'sec') el.style.paddingLeft = 8 + (x.d || 0) * 16 + 'px';
    if (x.cb) { const c = document.createElement('span'); c.className = 'cb'; el.append(c); }
    if (x.k !== 'sec') { const i = document.createElement('span'); i.className = 'ic'; el.append(i); }
    const n = document.createElement('span'); n.className = 'nm'; n.textContent = x.t; el.append(n);
    if (x.tag) { const t = document.createElement('span'); t.className = 'tag ' + (x.tag[1] || ''); t.textContent = x.tag[0]; el.append(t); }
    return el;
  };
  const fill = (pane, [head, rows]) => {
    const h = document.createElement('h4'); h.textContent = head;
    pane.replaceChildren(h, ...rows.map(row));
  };
  const draw = (pairs) => {
    while (svg.firstChild) svg.firstChild.remove();
    if (!pairs) return;
    const box = svg.getBoundingClientRect(), ns = 'http://www.w3.org/2000/svg';
    for (const [a, b] of pairs) {
      const s = L.querySelector(`[data-id="${a}"] .nm`), e = R.querySelector(`[data-id="${b}"] .ic`);
      if (!s || !e) continue;
      const r1 = s.getBoundingClientRect(), r2 = e.getBoundingClientRect();
      const x1 = Math.min(r1.right, L.getBoundingClientRect().right - 6) - box.left + 4, y1 = r1.top + r1.height / 2 - box.top;
      const x2 = r2.left - box.left - 6, y2 = r2.top + r2.height / 2 - box.top, m = (x1 + x2) / 2;
      const p = document.createElementNS(ns, 'path'); p.setAttribute('d', `M${x1},${y1} C${m},${y1} ${m},${y2} ${x2},${y2}`);
      const c = document.createElementNS(ns, 'circle'); c.setAttribute('cx', x2); c.setAttribute('cy', y2); c.setAttribute('r', 3);
      svg.append(p, c);
    }
  };

  const DL = [['Lab report', 'Overdue · yesterday', 'hot'], ['Coursework 1', 'in 2 days, 23:59', ''], ['Quiz A', 'closes in 6 days', ''],
    ['Project plan', 'in 12 days', ''], ['Lab 1 sheet', 'submitted', 'done']];
  $('deadlines').replaceChildren(...DL.map(([t, w, c]) => {
    const d = document.createElement('div'); d.className = 'dl ' + c;
    const dot = document.createElement('span'); dot.className = 'dot';
    const tt = document.createElement('span'); tt.className = 't'; tt.textContent = t;
    const ww = document.createElement('span'); ww.className = 'when'; ww.textContent = w;
    d.append(dot, tt, ww); return d;
  }));

  let cur = -1;
  const show = (i) => {
    if (i === cur) return; cur = i;
    const s = STEPS[i];
    stage.dataset.step = i; title.textContent = s.title;
    fill(L, s.l); fill(R, s.r);
    toast.classList.toggle('on', !!s.toast); if (s.toast) toast.textContent = s.toast;
    requestAnimationFrame(() => draw(s.arrows));
    document.querySelectorAll('.step').forEach((el) => el.classList.toggle('on', +el.dataset.step === i));
  };
  show(0);
  const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) show(+e.target.dataset.step); }), { rootMargin: '-45% 0px -45% 0px' });
  document.querySelectorAll('.step').forEach((el) => io.observe(el));
  addEventListener('resize', () => draw(STEPS[cur].arrows));
})();
