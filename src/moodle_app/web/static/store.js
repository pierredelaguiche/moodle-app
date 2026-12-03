'use strict';
const Store = (() => {
  const data = new Map(), subs = new Map(), seq = new Map();
  const get = (k) => data.get(k);
  function set(k, v) { if (data.get(k) === v) return v; data.set(k, v); [...(subs.get(k) || [])].forEach((f) => f(v)); return v; }
  const update = (k, fn) => set(k, fn(get(k)));
  function subscribe(k, f) { if (!subs.has(k)) subs.set(k, new Set()); subs.get(k).add(f); return () => subs.get(k).delete(f); }
  async function load(k, fetch) {
    const n = (seq.get(k) || 0) + 1; seq.set(k, n);
    const v = await fetch();
    if (seq.get(k) !== n) return { stale: true, value: get(k) };
    set(k, v); return { stale: false, value: v };
  }
  return { get, set, update, subscribe, load };
})();
