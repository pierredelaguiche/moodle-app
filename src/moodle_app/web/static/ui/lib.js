import { h, render, Component, Fragment, createRef } from '../vendor/preact.js';
import { useState, useEffect, useLayoutEffect, useRef, useMemo, useCallback, useReducer } from '../vendor/hooks.js';
import htm from '../vendor/htm.js';

export const html = htm.bind(h);
export { h, render, Component, Fragment, createRef, useState, useEffect, useLayoutEffect, useRef, useMemo, useCallback, useReducer };

export function useStore(key) {
  const [v, setV] = useState(() => Store.get(key));
  useLayoutEffect(() => { setV(() => Store.get(key)); return Store.subscribe(key, (x) => setV(() => x)); }, [key]);
  return v;
}

export function useEvent(fn) { const r = useRef(fn); r.current = fn; return useRef((...a) => r.current(...a)).current; }

export function memo(C, same) {
  const eq = same || ((a, b) => { for (const k in a) if (a[k] !== b[k]) return false; for (const k in b) if (!(k in a)) return false; return true; });
  class Memo extends Component { shouldComponentUpdate(p) { return !eq(this.props, p); } render(p) { return h(C, p); } }
  return Memo;
}

export const Icon = ({ name }) => html`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d=${ICONS[name] || ''} /></svg>`;

App.preact = { h, render };
App.ui = App.ui || {};
