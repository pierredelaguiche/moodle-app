'use strict';

(function () {
  const STEPS = [['uni', 'University'], ['signin', 'Sign in'], ['folder', 'Study folder'], ['done', 'Ready']];
  const busy = async (btn, fn) => { btn.disabled = true; try { await fn(); } catch (e) { toast(e.message, { err: true }); } finally { btn.disabled = false; } };
  const signedIn = (st) => st.token && st.connected;
  const firstOpen = (st) => (!st.site ? 'uni' : !signedIn(st) ? 'signin' : !st.root_ok ? 'folder' : 'done');

  App.pages.welcome = {
    title: 'Set up Studyhall',
    async mount(el, arg) {
      const host = h('div', { class: 'page ob' }); el.append(host);
      let st = await api('/api/setup');
      const done = (k) => (k === 'uni' ? st.site : k === 'signin' ? signedIn(st) : k === 'folder' ? st.root_ok : false);
      let step = STEPS.some(([k]) => k === arg) && !(arg === 'signin' && signedIn(st)) ? arg : firstOpen(st);
      let timer = null;
      const stopWatch = () => { if (timer) { clearInterval(timer); timer = null; } };
      const move = (k) => { stopWatch(); step = k; history.replaceState(null, '', '#/welcome/' + k); draw(); };

      function watchSignIn() {
        stopWatch();
        timer = setInterval(async () => {
          try { st = await api('/api/setup'); } catch (e) { return; }
          if (signedIn(st)) { toast('Signed in to Moodle'); move(st.root_ok ? 'done' : 'folder'); }
        }, 1500);
      }

      function uniStep() {
        const input = h('input', { type: 'text', class: 'ob-input', value: st.site_name ? st.site_name.replace(/ \(.*\)$/, '') : st.site_url, list: 'ob-unis',
          placeholder: 'University name or Moodle address', 'aria-label': 'University or Moodle address', autocomplete: 'off' });
        const list = h('datalist', { id: 'ob-unis' }, ...(st.universities || []).map((u) => h('option', { value: u.name, text: u.country })));
        const next = h('button', { class: 'primary', text: 'Continue', onclick: () => busy(next, async () => {
          if (!input.value.trim()) throw new Error('Type your university, or paste any page of your Moodle.');
          st = await api('/api/setup/places', { site_url: input.value });
          toast(st.site_note || 'Saved', { ms: 5000 }); move(signedIn(st) ? (st.root_ok ? 'done' : 'folder') : 'signin');
        }) });
        input.addEventListener('keydown', (e) => { if (e.key === 'Enter') next.click(); });
        return [h('h2', { text: 'Which university?' }),
          h('p', { class: 'muted', text: 'Type its name, or paste the address of any page of your Moodle.' }),
          input, list,
          h('p', { class: 'faint ob-tip', text: 'Not in the list? Open your Moodle in a browser and copy the address bar.', title: 'For example https://moodle.uni.edu/my/' }),
          h('div', { class: 'ob-acts' }, next)];
      }

      function signInStep() {
        const pasted = h('textarea', { rows: 2, class: 'ob-input', placeholder: 'moodlemobile://token=…', 'aria-label': 'Address Moodle sent you to' });
        const connect = h('button', { class: 'primary', text: 'Connect', onclick: () => busy(connect, async () => {
          st = await api('/api/setup/token', { pasted: pasted.value });
          toast('Signed in' + (st.user ? ' as ' + st.user : '')); move(st.root_ok ? 'done' : 'folder');
        }) });
        const open = h('button', { class: 'primary big', text: signedIn(st) ? 'Sign in again' : 'Sign in to Moodle', onclick: () => busy(open, async () => {
          const r = await api('/api/setup/begin', {});
          window.open(r.url, '_blank', 'noopener');
          if (st.desktop) watchSignIn(); else { st.pending = true; draw(); }
        }) });
        const inBrowser = h('button', { class: 'ghost', text: 'Use my browser instead', title: 'Your browser can fill in your password from your password manager; you then paste one address back here',
          onclick: () => busy(inBrowser, async () => {
            const r = await api('/api/setup/begin', {});
            window.open(r.url + '#in-browser', '_blank', 'noopener');
            st.pending = true; st.browser = true; draw();
          }) });
        const site = st.site_name || st.site_url;
        const out = [h('h2', { text: 'Sign in to Moodle' }),
          h('p', { class: 'muted', text: (st.desktop ? 'Log in in the window that opens; it closes by itself.' : 'Log in in the tab that opens, then come back here.'), title: site }),
          h('p', { class: 'faint', text: 'Moodle gives Studyhall a read-only key instead of your password. Studyhall never sees your password.' }),
          h('div', { class: 'ob-acts' }, st.desktop ? inBrowser : null, open)];
        if (st.desktop) out.push(h('p', { class: 'faint', text: 'Password manager: use its app autofill (1Password: ⌘\\), copy and paste, or your browser.' }));
        if (!st.desktop || st.browser) {
          out.push(h('div', { class: 'ob-paste' + (st.pending ? '' : ' dim') },
            h('h3', { text: 'Then paste the address Moodle tried to open' }),
            h('p', { class: 'muted' }, 'After you log in, Moodle tries to open an address starting ', h('code', { text: 'moodlemobile://' }), '. Copy it and paste it here.'),
            pasted, h('div', { class: 'ob-acts' }, connect),
            h('details', {}, h('summary', { text: 'I cannot find that address' }),
              h('p', { class: 'muted', text: 'Look for an "Open in app" or "Go" link: right-click it and copy the link address.' }),
              h('p', { class: 'muted', text: 'Or open developer tools › Network, tick Preserve log, log in, and copy the location header of launch.php.' }),
              h('p', { class: 'muted', text: 'The Mac app does this step for you.' }))));
        }
        out.push(h('div', { class: 'ob-acts' }, h('button', { class: 'ghost', text: 'Back', onclick: () => move('uni') })));
        return out;
      }

      function folderStep() {
        const input = h('input', { type: 'text', class: 'ob-input', value: st.dest_root || st.root_suggest || '', placeholder: '/Users/you/Documents/Studyhall', 'aria-label': 'Study folder' });
        const browse = h('button', { text: 'Choose…', onclick: safe(async () => { const p = await pickFolder({ title: 'Study folder', start: input.value }); if (p) input.value = p; }) });
        const create = h('label', { class: 'ob-check' }, h('input', { type: 'checkbox', checked: true }), ' Create this folder if it does not exist');
        const next = h('button', { class: 'primary', text: 'Continue', onclick: () => busy(next, async () => {
          st = await api('/api/setup/places', { dest_root: input.value, create: $('input', create).checked });
          if (!st.root_ok) throw new Error('That folder does not exist. Tick Create, or choose another.');
          move('done');
        }) });
        return [h('h2', { text: 'Where should your files go?' }),
          h('p', { class: 'muted', text: 'It will hold one folder per module. Already keep course files somewhere? Pick that folder.' }),
          h('div', { class: 'ob-row' }, input, browse), create,
          h('div', { class: 'ob-acts' }, h('button', { class: 'ghost', text: 'Back', onclick: () => move('signin') }), next)];
      }

      function doneStep() {
        const check = h('button', { class: 'primary big', text: 'Check Moodle and see my files', onclick: async () => { check.disabled = true; go('files'); await checkMoodle(); } });
        return [h('h2', { text: 'You are set up' }),
          h('p', { class: 'muted', text: 'Studyhall asks Moodle for your courses, files and deadlines. Nothing downloads until you tick files.' }),
          h('div', { class: 'ob-acts' }, check),
          h('div', { class: 'ob-extra' },
            h('h3', { text: 'Optional' }),
            h('ul', {},
              h('li', {}, h('a', { href: '#/settings/Add-ons', text: 'Add-ons' }), ': Claude Code for AI notes (paid Claude plan), a voice for audio guides, or a model on this computer.'),
              h('li', {}, h('a', { href: '#/settings/Organization', text: 'Organization' }), ': how downloads are sorted into folders.'),
              h('li', {}, h('a', { href: '#/help', text: 'Help' }), ': how each page works.')))];
      }

      function draw() {
        const idx = STEPS.findIndex(([k]) => k === step);
        const bar = h('ol', { class: 'ob-steps', 'aria-label': 'Setup steps' }, STEPS.map(([k, t], i) => h('li', {
          class: (k === step ? 'cur' : '') + (done(k) ? ' ok' : ''), 'aria-current': k === step ? 'step' : null,
        }, h('button', { class: 'ob-dot', text: done(k) ? '✓' : String(i + 1), disabled: i > idx && !done(STEPS[i - 1][0]), 'aria-label': t, onclick: () => move(k) }), h('span', { text: t }))));
        const body = step === 'uni' ? uniStep() : step === 'signin' ? signInStep() : step === 'folder' ? folderStep() : doneStep();
        clear(host).append(h('div', { class: 'ob-card' },
          h('div', { class: 'ob-head' }, h('span', { class: 'logo', text: 'S' }), h('div', {}, h('h1', { text: 'Welcome to Studyhall' }), h('p', { class: 'muted', text: 'Your Moodle courses, organized on your own computer.' }))),
          bar, h('section', { class: 'ob-body', dataset: { step } }, ...body),
          step !== 'done' ? h('div', { class: 'ob-skip' }, h('a', { href: '#/', text: 'Skip for now', title: 'Help › Quick start brings you back here', onclick: () => { try { localStorage.setItem('setup.skip', st.home); } catch (e) {} } })) : null));
        const first = $('.ob-input', host); if (first) first.focus();
        if (step === 'signin' && st.desktop && st.pending) watchSignIn();
      }
      draw();
      return () => stopWatch();
    },
  };
}());
