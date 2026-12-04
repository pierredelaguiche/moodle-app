'use strict';

(function () {
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const STATE = { ok: ['check', 'ok'], warn: ['warn', 'warn'], todo: ['warn', 'todo'], off: ['plug', 'off'] };
  App.pages.settings = {
    title: 'Settings',
    async mount(el, arg) {
      const host = h('div', { class: 'page set-page' }, h('div', { class: 'empty', text: 'Loading…' }));
      el.append(host);
      let data, conn, addons = null, edits = {}, medits = {}, section = arg || 'Setup', voices = null, searchText = '', preset = null;
      const sources = new Map();
      let orgHost = null;
      const bar = h('div', { class: 'set-save', hidden: true });
      const unsaved = () => Object.keys(edits).length + Object.keys(medits).length + [...sources.values()].reduce((n, s) => n + s.count(), 0);
      const barText = h('span', { class: 'muted', role: 'status' });
      bar.append(barText, h('span', { class: 'sp' }), h('button', { text: 'Discard', onclick: () => discardAll() }),
        h('button', { class: 'primary', text: 'Save changes', onclick: safe(async (e) => { const b = e.currentTarget; b.disabled = true; try { await saveAll(); } finally { b.disabled = false; } }) }));
      const refreshBar = () => {
        const n = unsaved();
        bar.hidden = !n;
        barText.textContent = `${n} unsaved change${n === 1 ? '' : 's'}`;
      };
      App.drafts = { set: (id, source) => { sources.set(id, source); refreshBar(); }, drop: (id) => { sources.delete(id); refreshBar(); }, changed: () => refreshBar() };
      async function saveAll() {
        const changes = { ...edits, ...medits };
        let restart = [];
        if (Object.keys(changes).length) {
          const r = await api('/api/settings', { changes });
          data = r; edits = {}; medits = {}; restart = r.restart;
        }
        for (const s of [...sources.values()]) if (s.count()) await s.save();
        sources.clear(); orgHost = null;
        conn = await api('/api/connections');
        toast(restart.length ? 'Saved. Restart the app for: ' + restart.map((k) => data.fields.find((f) => f.key === k).label).join(', ') : 'Saved');
        draw();
      }
      function discardAll() { edits = {}; medits = {}; [...sources.values()].forEach((s) => s.discard()); sources.clear(); orgHost = null; draw(); }
      const pick = async (s) => {
        if (s === section) return;
        if ([...sources.values()].some((x) => x.count()) && !(await dialog({ title: 'Leave this section?', text: 'Unsaved organization changes will be lost. Other unsaved settings are kept.', ok: 'Leave', danger: true }))) return;
        sources.clear(); orgHost = null; section = s; history.replaceState(null, '', '#/settings/' + encodeURIComponent(s)); draw();
      };
      const read = (f, inp) => f.kind === 'bool' ? inp.checked : f.kind === 'list' ? inp.value.split(/[\n,]/).map((x) => x.trim()).filter(Boolean)
        : (f.kind === 'int' || f.kind === 'float') && inp.value !== '' && !isNaN(+inp.value) ? +inp.value : inp.value;
      const reloadConn = async () => { conn = await api('/api/connections'); draw(); };
      const copy = async (text) => { try { await navigator.clipboard.writeText(text); toast('Copied', { ms: 1500 }); } catch (e) { toast('Could not copy: select the address and copy it by hand', { err: true }); } };
      const HOME_MOUNT = "printf 'services:\\n  app:\\n    volumes:\\n      - ${HOME}:/host\\n' > compose.override.yaml && docker compose up -d";
      function actions(c) {
        if (c.id === 'moodle') return [
          !c.site ? h('button', { class: 'primary', text: 'Choose your university…', onclick: () => go('welcome', 'uni') })
            : h('button', { class: c.state === 'todo' || c.signed_out ? 'primary' : '', text: c.state === 'todo' ? 'Sign in…' : 'Sign in again…', title: 'Opens the Moodle sign-in page', onclick: () => signIn() }),
          h('button', { text: 'Check Moodle now', disabled: c.state === 'todo', onclick: async () => { await checkMoodle(); reloadConn(); } }),
          h('button', { text: 'Courses…', disabled: c.state === 'todo', title: 'Which courses are followed; add more', onclick: () => pick('Setup') })];
        if (c.id === 'folder') {
          const homeBtn = c.docker && !c.home ? h('button', { class: c.state === 'todo' ? 'primary' : '', text: 'Let Docker see your home folder…', title: 'Docker only sees the folder set by STUDY_DIR in .env', onclick: safe(async () => {
            if (await dialog({ title: 'Let Docker see your home folder', text: 'Run this in the studyhall folder on your computer, then reload this page. The app still only writes inside the study folder you choose.', path: HOME_MOUNT, ok: 'Copy command' })) copy(HOME_MOUNT);
          }) }) : null;
          if (c.docker && !c.home) return [homeBtn];
          return [h('button', { class: c.state === 'todo' ? 'primary' : '', text: c.state === 'todo' ? 'Choose the folder…' : 'Change…', onclick: () => pick('Setup') })];
        }
        if (c.id === 'model') {
          const key = c.api_key
            ? h('button', { class: 'danger', text: 'Remove API key', onclick: safe(async () => { if (await dialog({ title: 'Remove the API key?', text: 'The key file is deleted from the data folder. The signed-in claude command is used instead, if there is one.', ok: 'Remove', danger: true })) { await api('/api/setup/key', { key: '' }); toast('Key removed'); reloadConn(); } }) })
            : h('button', { text: 'Add API key…', onclick: safe(async () => { const f = await dialog({ title: 'Anthropic API key', text: 'Stored in a private file in the data folder (owner-only), never in the repository or the config file.', fields: [{ name: 'key', label: 'Key', type: 'password' }], ok: 'Save key' }); if (f && f.key.trim()) { await api('/api/setup/key', { key: f.key.trim() }); toast('Key saved'); reloadConn(); } }) });
          const tok = c.claude_oauth
            ? h('button', { class: 'danger', text: 'Remove Claude token', onclick: safe(async () => { if (await dialog({ title: 'Remove the Claude token?', text: 'The token file is deleted from the data folder. A token set in .env stays.', ok: 'Remove', danger: true })) { await api('/api/setup/claude-token', { token: '' }); toast('Token removed'); reloadConn(); } }) })
            : h('button', { text: 'Claude token…', title: 'For Docker: no browser to sign in with. Run `claude setup-token` on your computer and paste the result.', onclick: safe(async () => { const f = await dialog({ title: 'Claude token', text: 'From `claude setup-token` on your computer. Stored in a private file in the data folder, never in the config file.', fields: [{ name: 'token', label: 'Token', type: 'password' }], ok: 'Save token' }); if (f && f.token.trim()) { await api('/api/setup/claude-token', { token: f.token.trim() }); toast('Token saved'); reloadConn(); } }) });
          const test = h('button', { text: 'Test Claude Code', disabled: !c.claude_login, title: 'One tiny call (no course text) with the signed-in command or the token; shows the real error if it fails',
            onclick: safe(async (e) => { const b = e.currentTarget; b.disabled = true; try { await api('/api/setup/claude-test', {}, { 'X-Page': 'settings' }); toast('Claude Code works'); } finally { b.disabled = false; } }) });
          return [key, tok, test, h('button', { text: 'More options', title: 'Plan limit, chat engine and notes folder', onclick: () => pick('AI and audio') })];
        }
        if (c.id === 'voice') return [
          c.state === 'off' ? h('button', { class: 'primary', text: 'Install a voice…', title: 'Settings › Add-ons: the Kokoro voice', onclick: () => pick('Add-ons') }) : null,
          h('button', { text: 'Test voice', title: 'Speaks one sentence and measures how fast this computer makes audio. Nothing is saved to your folder.',
            onclick: safe(async (e) => { const b = e.currentTarget; b.disabled = true; try { const r = await api('/api/ai/tts/check', {}, { 'X-Page': 'settings' }); toast(`Works: ${r.voice}, ${r.audio_seconds}s of audio made in ${r.took_seconds}s`); await reloadConn(); } finally { b.disabled = false; } }) }),
          h('button', { text: 'Voice options', title: 'Engine, voice, speed, language, length', onclick: () => pick('AI and audio') })];
        if (c.id === 'calendar') { const url = location.origin + c.path; return [h('button', { text: 'Copy feed address', onclick: () => copy(url) }), h('a', { class: 'btnlink', href: c.path, download: 'deadlines.ics', text: 'Download .ics' }), h('button', { text: 'Open Calendar', onclick: () => go('calendar') })]; }
        return [];
      }


      function modelTable(c) {
        const dirty = () => Object.keys(medits).length > 0;
        const tests = [];
        const mark = () => { tests.forEach((t) => { t.disabled = dirty(); t.title = dirty() ? 'Save your changes first' : 'One tiny call to this model. No course text is sent.'; }); refreshBar(); };
        const rows = c.tasks.map((r) => {
          const val = (k) => (r.scope + '.' + k in medits ? medits[r.scope + '.' + k] : r[k]);
          const set = (k, v) => { if (same(v, r[k])) delete medits[r.scope + '.' + k]; else medits[r.scope + '.' + k] = v; mark(); };
          const text = (k, label, placeholder) => h('input', { type: 'text', value: val(k), placeholder, spellcheck: 'false', 'aria-label': `${r.label}: ${label}`, oninput: (e) => set(k, e.target.value.trim()) });
          const kind = val('provider'), own = kind === 'openai_compat' || kind === 'cli';
          const tri = (k, label, title) => h('select', { 'aria-label': `${r.label}: ${label}`, title, onchange: (e) => set(k, e.target.value) },
            [['', `${label}: server default`], ['on', `${label}: on`], ['off', `${label}: off`]].map(([v, t]) => h('option', { value: v, text: t, selected: v === val(k) })));
          const prov = h('select', { 'aria-label': r.label + ': provider', onchange: (e) => { const v = e.target.value; set('provider', v); if (v !== 'cli') set('command', ''); if (v !== 'openai_compat') set('base_url', ''); if (v !== 'cli' && v !== 'openai_compat') set('local', false); if (r.task && !v) set('model', ''); draw(); } },
            data.fields.find((f) => f.key === r.scope + '.provider').options.map(([v, t]) => h('option', { value: v, text: t, selected: v === kind })));
          const test = h('button', { text: 'Test', disabled: dirty(), title: 'One tiny call to this model. No course text is sent.' });
          test.onclick = async () => { test.disabled = true; try { const x = await api('/api/ai/check', { task: r.task }, { 'X-Page': 'settings' }); toast('Works: ' + modelLine(x.target)); } catch (e) { toast(e.message, { err: true }); } test.disabled = false; };
          tests.push(test);
          return h('div', { class: 'mrow', dataset: { task: r.task || 'default' } }, h('span', { class: 'mlabel', text: r.label }), prov,
            text('model', 'model', kind === 'cli' ? 'Model (optional)' : r.task && !kind ? 'Default model' : 'Model'), test,
            own ? h('div', { class: 'mextra' }, kind === 'cli' ? text('command', 'command', 'opencode run {prompt}') : text('base_url', 'server address', 'http://localhost:11434/v1'),
              h('label', { class: 'row', title: 'Tick when it runs on this computer: confirms then say the text stays here. localhost addresses count without it.' },
                h('input', { type: 'checkbox', checked: !!val('local'), 'aria-label': r.label + ': runs on this computer', onchange: (e) => set('local', e.target.checked) }), 'On this computer'),
              h('label', { class: 'row', title: 'Seconds before a call is given up; empty uses the default' }, 'Time limit', h('input', { type: 'number', min: '10', max: '7200', step: '10', value: val('timeout'), placeholder: 'default',
                'aria-label': `${r.label}: time limit (seconds)`, oninput: (e) => set('timeout', e.target.value === '' ? '' : +e.target.value) }), 's'),
              kind === 'openai_compat' ? tri('thinking', 'Thinking', 'Reasoning models: let the server think first, or force it off') : null,
              kind === 'openai_compat' ? tri('cap_output', 'Answer cap', 'Limit answer length; off for servers that reject a cap') : null) : null,
            !r.task || r.provider || r.model || r.target.error ? h('div', { class: 'conn-line mstatus' + (r.target.error ? ' err' : ''), text: r.target.error || modelLine(r.target) }) : null);
        });
        return [h('div', { class: 'mtable', role: 'group', 'aria-label': 'A model per task' }, rows)];
      }
      function connections() {
        const notes = {
          model: (c) => [c.claude_login ? 'Claude command found on this computer.' : 'Claude command not found.', c.api_key ? 'An API key is stored.' : 'No API key stored.', c.claude_oauth ? 'A Claude token is set.' : ''].filter(Boolean).join(' '),
          calendar: () => 'Apple Calendar: subscribe under “On My Mac” or import the .ics file (iCloud cannot reach this computer).',
        };
        return [h('p', { class: 'muted', text: 'Only Moodle and the study folder are needed; the model and the calendar feed are optional.' }),
          conn.items.map((c) => { const [ic, cls] = STATE[c.state] || STATE.off; return h('section', { class: 'card conn s-' + cls, dataset: { id: c.id } },
            h('div', { class: 'conn-ic' }, icon(ic)),
            h('div', { class: 'conn-main' },
              h('div', { class: 'conn-head' }, h('h2', { text: c.name }), h('span', { class: 'conn-role', text: c.role }), h('span', { class: 'sp' }), h('span', { class: 'conn-state', text: c.summary })),
              c.tasks ? h('div', { class: 'conn-line', text: 'AI model choices are in AI and audio settings.' }) : c.detail.map((d) => h('div', { class: 'conn-line', text: d })), notes[c.id] ? h('div', { class: 'conn-line faint', text: notes[c.id](c) }) : null,
              h('div', { class: 'row conn-acts' }, actions(c)))); }),
          h('div', { class: 'conn-line', title: conn.home, text: `Data folder: ${conn.home}` })];
      }


      let courses = null;
      const loadCourses = async () => { courses = await api('/api/courses'); draw(); };
      const addCourse = safe(async (c) => {
        const f = await dialog({ title: c ? 'Follow ' + c.name : 'Add a course', text: c ? 'The course gets its own folder in the study folder. Its files then show up on the Files page.' : 'Paste the course address (…/course/view.php?id=123) or its number. Any course Moodle lets you open works.',
          fields: [...(c ? [] : [{ name: 'ref', label: 'Course address or number' }]), { name: 'folder', label: c ? 'Folder (Y1/Name puts it in a year folder)' : 'Folder (empty: the course name; Y1/Name puts it in a year folder)', value: c ? c.suggest : '' }], ok: 'Follow' });
        if (!f || (!c && !f.ref.trim())) return;
        const r = await api('/api/courses/add', { ref: c ? String(c.id) : f.ref.trim(), folder: f.folder.trim() });
        toast(`Following ${r.name || 'course ' + r.id} in “${r.folder}”. Checking Moodle…`); Jobs.follow('Checking Moodle…', true); await loadCourses();
      });
      const dropCourse = safe(async (c) => {
        if (!(await dialog({ title: 'Stop following ' + c.name + '?', text: 'Its folder and files stay where they are. New files are no longer looked for.', ok: 'Stop following', danger: true }))) return;
        await api('/api/courses/remove', { id: c.id }); toast('No longer following ' + c.name); await loadCourses();
      });
      const followAll = safe(async (list) => {
        const lines = list.slice(0, 14).map((c) => `${c.suggest || c.name}`); if (list.length > 14) lines.push(`… and ${list.length - 14} more`);
        if (!(await dialog({ title: `Follow ${list.length} course${list.length > 1 ? 's' : ''}?`, text: 'Each gets the folder below. Nothing is downloaded: their files appear on the Files page as new.', path: lines.join('\n'), ok: 'Follow all' }))) return;
        const r = await api('/api/courses/add-all', {});
        toast(`Following ${r.added.length} more` + (r.failed.length ? `. ${r.failed.length} could not be added: ${r.failed[0].name}: ${r.failed[0].error}` : '. Checking Moodle…'), r.failed.length ? { err: true } : {}); Jobs.follow(); await loadCourses();
      });
      function coursesView() {
        if (!courses) { loadCourses().catch((e) => toast(e.message, { err: true })); return [h('div', { class: 'empty', text: 'Loading…' })]; }
        const on = courses.courses.filter((c) => c.tracked), off = courses.courses.filter((c) => !c.tracked);
        const row = (c) => h('div', { class: 'row crs', dataset: { id: c.id } }, h('div', { class: 'grow' }, h('div', { class: 'crs-name', text: c.name }),
          h('div', { class: 'conn-line', text: c.tracked ? `Folder: ${c.folder}` + (c.added ? ' · added by you' : ' · matched by its module code') : 'Not followed: no folder in your study folder starts with its module code' })),
          c.tracked ? (c.added ? h('button', { text: 'Stop following', onclick: () => dropCourse(c) }) : null) : h('button', { class: 'primary', text: 'Follow…', onclick: () => addCourse(c) }));
        return [h('p', { class: 'muted', text: 'A course is followed when a folder starts with its module code (CSCI.323 …).', title: courses.years ? 'A course you follow is offered a folder in its year (level digit of its code, else its start date).' : 'To sort by year, make folders named Y1, Y2, Y3: courses are then offered a folder in their year.' }),
          h('div', { class: 'row conn-acts' }, h('button', { class: 'primary', id: 'addcourse', text: 'Add a course by address…', disabled: !courses.connected, onclick: () => addCourse(null) }), off.length ? h('button', { id: 'followall', text: courses.years ? `Follow all ${off.length} in their year folders` : `Follow all ${off.length}`, disabled: !courses.connected, onclick: () => followAll(off) }) : null, h('button', { text: 'Refresh the list', disabled: !courses.connected, onclick: async () => { await checkMoodle(); loadCourses(); } })),
          h('section', { class: 'card set-card' }, h('h2', { text: `Followed (${on.length})` }), on.length ? on.map(row) : h('div', { class: 'muted', text: 'None yet.' })),
          h('section', { class: 'card set-card' }, h('h2', { text: `Other courses on Moodle (${off.length})` }), off.length ? off.map(row) : h('div', { class: 'muted', text: 'Every course Moodle lists for you is followed.' }))];
      }


      function field(f, inputs) {
        let inp, extra = null;
        const value = Object.hasOwn(edits, f.key) ? edits[f.key] : f.value;
        if (f.key === 'tts.voice' && voices && voices.voices.length) {
          inp = h('select', {}, voices.voices.map((g) => h('optgroup', { label: `${g.lang} · ${g.accent}` }, g.voices.map((v) => h('option', { value: v, text: v, selected: v === value })))));
          if (!voices.voices.some((g) => g.voices.includes(value))) inp.prepend(h('option', { value, text: value, selected: true }));
          inp.addEventListener('change', () => { const g = voices.voices.find((x) => x.voices.includes(inp.value)); const l = inputs['tts.lang']; if (g && g.code && l && l.value !== g.code) { l.value = g.code; l.dispatchEvent(new Event('input')); } });
        } else if (f.kind === 'choice') inp = h('select', {}, f.options.map(([v, t]) => h('option', { value: v, text: t, selected: v === (value || '') })));
        else if (f.kind === 'tribool') inp = h('select', {}, [['', 'Default'], ['on', 'On'], ['off', 'Off']].map(([v, t]) => h('option', { value: v, text: t, selected: v === (value || '') })));
        else if (f.kind === 'bool') inp = h('input', { type: 'checkbox', checked: !!value });
        else if (f.kind === 'list') inp = h('textarea', { rows: 2, placeholder: f.placeholder || '', value: (value || []).join('\n') });
        else inp = h('input', { type: f.kind === 'int' || f.kind === 'float' ? 'number' : 'text', value: value ?? '', placeholder: f.placeholder || '', spellcheck: 'false', step: f.kind === 'float' ? '0.05' : '1', min: f.min ?? undefined, max: f.max ?? undefined });
        inp.setAttribute('aria-label', f.label); inputs[f.key] = inp;
        if (f.key === 'tts.voice') extra = h('button', { text: 'Preview', title: 'One sentence with this voice and speed; nothing is saved',
          onclick: safe(async (e) => { e.preventDefault(); const b = e.currentTarget; b.disabled = true; try { const r = await api('/api/ai/tts/check', { preview: true, voice: inp.value, speed: +(inputs['tts.speed'] || {}).value || undefined, lang: (inputs['tts.lang'] || {}).value }, { 'X-Page': 'settings' }); await playClip(r.audio, r.fmt); } finally { b.disabled = false; } }) });
        const side = extra || (f.kind === 'path' ? h('button', { text: 'Browse…', onclick: safe(async (e) => { e.preventDefault(); const p = await pickFolder({ title: f.label, start: inp.value }); if (p) { inp.value = p; inp.dispatchEvent(new Event('input')); } }) }) : null);
        const blank = f.kind === 'list' ? [] : f.kind === 'bool' ? false : '';
        inp.addEventListener(f.kind === 'choice' || f.kind === 'tribool' ? 'change' : 'input', () => { const v = read(f, inp); if (same(v, f.value ?? blank)) delete edits[f.key]; else edits[f.key] = v; refreshBar(); });
        return h('label', { class: 'set-row' }, h('span', { class: 'set-label' }, f.label, f.restart ? h('span', { class: 'stt', title: 'Takes effect the next time the app starts', text: 'restart' }) : null),
          side ? h('div', { class: 'row set-path' }, inp, side) : inp, f.help ? h('span', { class: 'muted set-help', text: f.help }) : null);
      }

      function options(groups, query = '') {
        const needle = query.trim().toLowerCase();
        const visible = data.fields.filter((f) => groups.includes(f.group) && !f.table &&
          (!needle || `${f.group} ${f.card || ''} ${f.label} ${f.help || ''} ${f.key}`.toLowerCase().includes(needle)));
        if (groups.includes('AI and audio') && section === 'AI and audio' && !voices) { voices = { voices: [] }; api('/api/ai/audio/state', {}).then((v) => { voices = v; draw(); }).catch(() => {}); }
        const tableHits = needle ? data.fields.filter((f) => f.table && `${f.label} ${f.help || ''} ${f.key}`.toLowerCase().includes(needle)) : [];
        const models = tableHits.length ? h('p', { class: 'muted set-none' }, `Matches a per-task model option (${[...new Set(tableHits.map((f) => f.label.split(": ").pop()))].join(', ')}), shown once a task uses a server or command. `,
          h('a', { href: '#', text: 'Open AI models', onclick: (e) => { e.preventDefault(); searchText = ''; section = 'AI and audio'; draw(); requestAnimationFrame(() => { const m = $('#set-models', host); if (m) m.scrollIntoView(); }); } })) : null;
        if (!visible.length) return needle ? [models || h('p', { class: 'muted set-none', role: 'status', text: `No setting matches “${query.trim()}”.` })] : [];
        const inputs = {};
        return [models, ...[...new Set(visible.map((f) => f.group))].map((group) => {
          const mine = visible.filter((f) => f.group === group);
          const cards = [...new Set(mine.map((f) => f.card || group))];
          return h('div', { id: 'set-' + group, class: 'set-group', dataset: { group } }, cards.map((card) => {
            const fs = mine.filter((f) => (f.card || group) === card), basic = fs.filter((f) => !f.advanced), adv = fs.filter((f) => f.advanced);
            const open = !!needle || adv.some((f) => Object.hasOwn(edits, f.key));
            return h('section', { class: 'card set-card', dataset: { group } }, h('h2', { text: needle && card !== group ? `${group} · ${card}` : card }),
              basic.map((f) => field(f, inputs)),
              adv.length ? h('details', { class: 'set-adv', open }, h('summary', { text: `Advanced (${adv.length})` }), adv.map((f) => field(f, inputs))) : null);
          }));
        })];
      }
      const choice = (label, value, list, onchange, help) => h('label', { class: 'set-row' }, h('span', { class: 'set-label', text: label }),
        h('select', { 'aria-label': label, onchange: (e) => onchange(e.target.value) }, list.map(([v, txt]) => h('option', { value: v, text: txt, selected: v === value }))),
        help ? h('span', { class: 'muted set-help', text: help }) : null);
      const copyLine = (label, value) => h('div', { class: 'set-copy' }, h('span', { class: 'set-label', text: label }), h('code', { text: value, title: value }),
        h('button', { text: 'Copy', onclick: safe(async () => { await navigator.clipboard.writeText(value); toast(label + ' copied'); }) }));
      function colours() {
        const cap = (k) => k[0].toUpperCase() + k.slice(1), cur = pref('accent'), wash = pref('wash');
        const mark = () => { const a = pref('accent'); sw.querySelectorAll('[role=radio]').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.k === (isHex(a) ? 'custom' : a)))); };
        const pick = (v) => { setPref('accent', v); mark(); };
        const custom = h('input', { type: 'color', 'aria-label': 'Custom colour', value: isHex(cur) ? cur : '#2c55d6', oninput: (e) => pick(e.target.value) });
        const sw = h('div', { class: 'swatches', role: 'radiogroup', 'aria-label': 'Accent colour' },
          ACCENTS.map(([k, c]) => h('button', { type: 'button', class: 'swatch', role: 'radio', 'aria-label': cap(k), title: cap(k), dataset: { k }, style: { '--c': c }, onclick: () => pick(k) })),
          h('label', { class: 'swatch custom', role: 'radio', title: 'Custom colour', dataset: { k: 'custom' } }, custom));
        mark();
        const out = h('span', { class: 'num muted', text: pref('tint') + '%' });
        const tint = h('input', { type: 'range', min: 0, max: 100, step: 5, value: pref('tint'), 'aria-label': 'Tint', oninput: (e) => { setPref('tint', e.target.value); out.textContent = e.target.value + '%'; } });
        const on = h('input', { type: 'checkbox', 'aria-label': 'Gradient', checked: isHex(wash), onchange: (e) => setPref('wash', e.target.checked ? second.value : '') });
        const second = h('input', { type: 'color', 'aria-label': 'Gradient colour', value: isHex(wash) ? wash : '#8a4fd6', oninput: (e) => { on.checked = true; setPref('wash', e.target.value); } });
        return [h('div', { class: 'set-row' }, h('span', { class: 'set-label', text: 'Accent colour' }), sw, h('span', { class: 'muted set-help', text: 'Pick one or set your own.' })),
          h('label', { class: 'set-row' }, h('span', { class: 'set-label', text: 'Tint' }), h('span', { class: 'set-tint' }, tint, out),
            h('span', { class: 'muted set-help', text: 'Carries the accent into backgrounds, lines and text.' })),
          h('div', { class: 'set-row' }, h('span', { class: 'set-label', text: 'Gradient' }), h('span', { class: 'set-tint' }, on, second),
            h('span', { class: 'muted set-help', text: 'Blends a second colour across the window.' })),
          h('div', { class: 'set-row' }, h('span'), h('span', {}, h('button', { text: 'Reset colours', onclick: () => { ['accent', 'tint', 'wash'].forEach((k) => setPref(k, PREFS[k][1])); render(); } })))];
      }
      function appView() {
        const collapsed = $('#app').classList.contains('collapsed');
        const pages = [['', 'Dashboard'], ['files', 'Files'], ['tracker', 'Tracker'], ['calendar', 'Calendar'], ['deadlines', 'Deadlines'], ['edit', 'Study'], ['chat', 'Chat']];
        return [h('section', { class: 'card set-card' }, h('h2', { text: 'Appearance' }),
          choice('Theme', getTheme(), [['system', 'Follow the system'], ['light', 'Light'], ['dark', 'Dark']], (v) => setTheme(v), 'These apply at once and are kept in this browser.'),
          ...colours(),
          choice('Text size', pref('size'), [['small', 'Small'], ['normal', 'Normal'], ['large', 'Large']], (v) => setPref('size', v)),
          choice('Animations', pref('motion'), [['system', 'Follow the system'], ['reduce', 'Off']], (v) => setPref('motion', v)),
          choice('Menu', collapsed ? 'c' : 'o', [['o', 'Icons and names'], ['c', 'Icons only']], (v) => { if ((v === 'c') !== $('#app').classList.contains('collapsed')) toggleSide(); }, 'The [ key switches it too.'),
          choice('Start page', pref('start'), pages, (v) => setPref('start', v), 'Opens when the app starts without a page in the address.')),
          ...options(['Startup']),
          h('section', { class: 'card set-card' }, h('h2', { text: 'About' }),
            h('div', { class: 'conn-line', text: `Studyhall ${data.version}` }),
            copyLine('Settings file', data.config_path), copyLine('Data folder', data.home),
            h('div', { class: 'conn-line muted', text: 'Keys and tokens are stored separately, never in the settings file.' }),
            h('div', { class: 'row conn-acts' }, h('button', { text: 'Activity', onclick: () => go('history') }), h('button', { text: 'Help and shortcuts', onclick: () => help('keys') }),
              h('button', { text: 'Show the welcome guide', onclick: () => { try { localStorage.removeItem('guide.seen'); } catch (e) {} help('start'); } }),
              h('button', { class: 'danger', text: 'Stop Studyhall', onclick: stopApp })))];
      }

      function presetsCard() {
        const show = (f, v) => f.kind === 'choice' ? ((f.options.find((o) => o[0] === v) || [v, v])[1]) : f.kind === 'bool' ? (v ? 'on' : 'off') : String(v ?? '');
        const p = data.presets.find((x) => x.name === preset);
        const diff = p ? Object.entries(p.changes).map(([k, v]) => { const f = data.fields.find((x) => x.key === k); const now = Object.hasOwn(edits, k) ? edits[k] : f.value; return { f, v, now }; }).filter((d) => !same(d.v, d.now)) : [];
        const use = () => { diff.forEach(({ f, v }) => { if (same(v, f.value)) delete edits[f.key]; else edits[f.key] = v; }); preset = null; draw(); };
        return h('section', { class: 'card set-card' }, h('h2', { text: 'Presets' }), h('p', { class: 'muted', text: 'Change several settings at once. You see each change before saving.' }),
          h('div', { class: 'row conn-acts' }, data.presets.map((x) => h('button', { text: x.name, title: x.help, 'aria-pressed': String(x.name === preset), onclick: () => { preset = x.name === preset ? null : x.name; draw(); } }))),
          p ? h('div', { class: 'set-preset' }, h('p', { class: 'muted', text: p.help }),
            diff.length ? h('ul', { class: 'set-diff' }, diff.map(({ f, v, now }) => h('li', {}, h('b', { text: f.label + ': ' }), `${show(f, now)} → ${show(f, v)}`))) : h('p', { class: 'muted', text: 'Your settings already match.' }),
            diff.length ? h('div', { class: 'row' }, h('button', { class: 'primary', text: 'Add to unsaved changes', onclick: use }), h('button', { text: 'Cancel', onclick: () => { preset = null; draw(); } })) : null) : null);
      }

      const mb = (n) => n >= 2 ** 30 ? (n / 2 ** 30).toFixed(1) + ' GB' : Math.max(1, Math.round(n / 2 ** 20)) + ' MB';
      const loadAddons = async () => { try { addons = await api('/api/addons'); } catch (e) { addons = { error: e.message }; } draw(); };
      const addonCard = (id, name, role, ok, state, lines, buttons) => h('section', { class: 'card conn s-' + (ok ? 'ok' : 'off'), dataset: { addon: id } },
        h('div', { class: 'conn-ic' }, icon(ok ? 'check' : 'download')),
        h('div', { class: 'conn-main' },
          h('div', { class: 'conn-head' }, h('h2', { text: name }), h('span', { class: 'conn-role', text: role }), h('span', { class: 'sp' }), h('span', { class: 'conn-state', text: state })),
          lines.filter(Boolean).map((t) => h('div', { class: 'conn-line', text: t })),
          h('div', { class: 'row conn-acts' }, buttons.filter(Boolean))));
      const install = (id, title, text) => safe(async (e) => {
        const b = e.currentTarget;
        if (!(await dialog({ title, text, ok: 'Install' }))) return;
        b.disabled = true;
        try { await Jobs.run(api('/api/addons/install', { id })); } finally { b.disabled = false; await loadAddons(); reloadConn(); }
        if (addons[id] && addons[id].installed) toast('Installed');
      });
      function addonsView() {
        if (!addons) { loadAddons(); return [h('div', { class: 'empty', text: 'Looking for add-ons…' })]; }
        if (addons.error) return [h('div', { class: 'empty' }, h('b', { text: 'Add-ons could not load' }), addons.error)];
        const a = addons, c = a.claude, k = a.kokoro;
        const out = [h('p', { class: 'muted', text: 'Optional parts the app can install and run for you. Each one can be removed again.' })];
        if (a.docker) out.push(h('p', { class: 'muted', text: 'In Docker, use the voice container and a Claude token instead (see Setup).' }));
        out.push(addonCard('claude', 'Claude Code', 'AI notes and chat with your Claude plan', c.installed, c.installed ? 'Installed' : 'Not installed',
          [c.installed ? `${c.path} · ${mb(c.size)}` : `Anthropic's official installer · about ${mb(c.estimate)}`, 'Needs a paid Claude plan (Pro or Max) or an Anthropic API key. ' + (c.installed ? 'Sign in once, or add a key under Setup.' : 'Free accounts cannot use it.')],
          [c.installed ? null : h('button', { class: 'primary', text: 'Install…', disabled: a.docker, onclick: install('claude', 'Install Claude Code?', `Runs the official installer from ${c.source}. It adds the claude command to your home folder (about ${mb(c.estimate)}). Needs a paid plan or API key.`) }),
            c.installed ? h('button', { text: 'Sign in…', title: a.mac ? 'Opens Terminal with claude; sign in there' : 'Run claude once in a terminal and sign in', onclick: safe(async () => { const r = await api('/api/addons/claude-sign-in', {}); toast(r.opened ? 'Sign in in the Terminal window, then press Test' : 'Run this in a terminal: ' + r.command, { ms: 8000 }); }) }) : null,
            c.installed ? h('button', { text: 'Test', title: 'One tiny call (no course text)', onclick: safe(async (e) => { const b = e.currentTarget; b.disabled = true; try { await api('/api/setup/claude-test', {}, { 'X-Page': 'settings' }); toast('Claude Code works'); } finally { b.disabled = false; } }) }) : null,
            c.installed ? null : h('a', { class: 'btnlink', href: 'https://docs.anthropic.com/en/docs/claude-code/setup', target: '_blank', rel: 'noopener', text: 'About Claude Code' })]));
        out.push(addonCard('kokoro', 'Kokoro voice', 'Audio guides, made on this computer', k.installed, k.installed ? (k.running ? 'Running' : 'Installed') : 'Not installed',
          [k.installed ? `${k.folder} · ${mb(k.size)}` : `Python 3.12, Kokoro and its voice model · about ${mb(k.estimate)}`, k.installed ? 'Starts by itself when audio is made and stops when the app quits.' : ''],
          [k.installed ? null : h('button', { class: 'primary', text: 'Install…', disabled: a.docker, onclick: install('kokoro', 'Install the Kokoro voice?', `Downloads uv (astral.sh), Python ${'3.12'}, Kokoro from PyPI and its voice model from Hugging Face into ${k.folder}. About ${mb(k.estimate)}.`) }),
            k.installed ? h('button', { text: k.running ? 'Stop' : 'Start', onclick: safe(async () => { addons = await api('/api/addons/voice', { on: !k.running }); draw(); reloadConn(); }) }) : null,
            k.installed ? h('button', { text: 'Test voice', title: 'Speaks one sentence. Nothing is saved to your folder.', onclick: safe(async (e) => { const b = e.currentTarget; b.disabled = true; try { const r = await api('/api/ai/tts/check', {}, { 'X-Page': 'settings' }); toast(`Works: ${r.voice}, ${r.audio_seconds}s of audio made in ${r.took_seconds}s`); } finally { b.disabled = false; await loadAddons(); } }) }) : null,
            k.installed ? h('button', { class: 'danger', text: 'Remove…', onclick: safe(async () => { if (await dialog({ title: 'Remove the Kokoro voice?', text: `Deletes its folder (${mb(k.size)}). Audio guides you made stay.`, ok: 'Remove', danger: true })) { addons = await api('/api/addons/remove', { id: 'kokoro' }); toast('Kokoro removed'); draw(); reloadConn(); } }) }) : null]));
        const use = (s, m) => safe(async () => {
          await api('/api/settings', { changes: { 'llm.provider': 'openai_compat', 'llm.base_url': s.base_url, 'llm.model': m, 'llm.local': true } });
          data = await api('/api/settings'); toast(`AI notes now use ${m} on ${s.name}`); reloadConn();
        });
        const running = a.local.filter((s) => s.running), found = a.local.filter((s) => s.installed);
        const rows = a.local.map((s) => h('div', { class: 'la-row', dataset: { platform: s.name } },
          h('b', { text: s.name }),
          h('span', { class: 'la-state ' + (s.running ? 'ok' : 'muted'), text: s.running ? (s.models.length ? 'Running: ' + s.models.slice(0, 4).join(', ') + (s.models.length > 4 ? '…' : '') : 'Running, no model yet') : s.installed ? 'Installed, not running' : 'Not installed' }),
          h('span', { class: 'sp' }),
          s.running && s.models.length ? h('button', { text: 'Use ' + s.models[0], title: 'Sets the default AI model (AI and audio › AI models)', onclick: use(s, s.models[0]) }) : null,
          s.installed ? null : h('a', { class: 'btnlink', href: s.link, target: '_blank', rel: 'noopener', text: 'Get ' + s.name })));
        out.push(h('section', { class: 'card conn s-' + (running.length ? 'ok' : 'off'), dataset: { addon: 'local' } },
          h('div', { class: 'conn-ic' }, icon(running.length ? 'check' : 'download')),
          h('div', { class: 'conn-main' },
            h('div', { class: 'conn-head' }, h('h2', { text: 'Local AI' }), h('span', { class: 'conn-role', text: 'A model on this computer for notes and chat' }), h('span', { class: 'sp' }),
              h('span', { class: 'conn-state', text: running.length ? 'Running: ' + running.map((s) => s.name).join(', ') : found.length ? 'Installed, not running' : 'Not installed' })),
            h('div', { class: 'conn-line', text: 'Free apps; the text never leaves this computer. Start one, then press Look again.' }),
            h('div', { class: 'la-rows' }, rows))));
        out.push(h('div', { class: 'row' }, h('button', { text: 'Look again', onclick: () => { addons = null; draw(); } })));
        return out;
      }

      function setupView() {
        return [h('div', { class: 'row conn-acts' }, h('button', { class: 'primary', text: 'Guided setup…', onclick: () => go('welcome') })),
          h('h2', { text: 'Connections' }), ...connections(),
          h('h2', { id: 'set-courses', text: 'Courses' }), ...coursesView(),
          ...options(['Setup']), presetsCard()];
      }

      function aiAudioView() {
        const model = conn.items.find((item) => item.id === 'model');
        return [...options(['AI and audio']),
          model ? h('section', { class: 'card set-card', id: 'set-models' }, h('h2', { text: 'AI models' }), ...modelTable(model)) : null];
      }

      function draw(focusSearch = false) {
        const groups = ['Setup', 'Organization', 'Sync and files', 'AI and audio', 'Startup'];
        const menu = [['Setup', 'Setup', 'plug'], ['Organization', 'Organization', 'folder'],
          ['Sync and files', 'Sync and files', 'files'], ['AI and audio', 'AI and audio', 'ai'], ['Add-ons', 'Add-ons', 'download'], ['App', 'App', 'settings']];
        if (['appearance', 'about', 'Startup'].includes(section)) section = 'App';
        if (!menu.some((m) => m[0] === section)) section = 'Setup';
        const title = menu.find((m) => m[0] === section)[1];
        const todo = conn.items.filter((c) => c.state === 'todo' || c.state === 'warn').length;
        const finder = h('input', { class: 'set-search-input', type: 'search', value: searchText, placeholder: 'Search settings…',
          'aria-label': 'Search settings', oninput: (event) => { searchText = event.target.value; draw(true); } });
        const body = searchText.trim()
          ? options(groups, searchText)
          : section === 'Setup' ? setupView()
            : section === 'Organization' ? [...options(['Organization']), orgHost || (orgHost = App.organizationSettings())]
              : section === 'AI and audio' ? aiAudioView()
                : section === 'Add-ons' ? addonsView()
                : section === 'App' ? appView() : options([section]);
        clear(host).append(h('div', { class: 'phead' }, h('h1', { text: 'Settings' }), h('span', { class: 'sub', text: title })),
          h('div', { class: 'set-grid' },
            h('nav', { class: 'set-nav', 'aria-label': 'Settings sections' }, menu.map(([k, t, ic]) => h('button', { class: 'navitem', 'aria-current': k === section ? 'page' : null, dataset: { k }, onclick: () => pick(k) }, icon(ic), h('span', { class: 't', text: t })))),
            h('div', { class: 'set-body' }, finder, body, bar)));
        refreshBar();
        if (todo) { const setupNav = $('.set-nav .navitem[data-k="Setup"]', host); if (setupNav) setupNav.append(h('span', { class: 'pill hot', text: todo })); }
        if (focusSearch) requestAnimationFrame(() => { finder.focus(); finder.setSelectionRange(searchText.length, searchText.length); });
      }
      try { [data, conn] = await Promise.all([api('/api/settings'), api('/api/connections')]); draw(); } catch (e) { clear(host).append(h('div', { class: 'empty' }, h('b', { text: 'Settings could not load' }), e.message)); }
      return () => {};
    },
  };
})();
