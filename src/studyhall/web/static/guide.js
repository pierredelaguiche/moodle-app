'use strict';

(function () {
  const KEYS = [
    ['Ctrl/Cmd K', 'Jump to a page or file'],
    ['Shift R', 'Check Moodle'],
    ['g then a letter', 'Go to a page (h f i t c d a k s)'],
    ['[', 'Hide or show the menu'],
    ['?', 'This page'],
    ['Shift click · Ctrl/Cmd click', 'Select a range · add one'],
    ['d · i · p', 'Download · ignore · preview'],
    ['F2 · m · n · Delete', 'Rename · move · new folder · delete'],
    ['Right click', 'All actions for the selection'],
    ['Ctrl/Cmd S', 'Save (Study)'],
    ['Ctrl/Cmd Enter', 'Send (Study, Chat)'],
  ];
  const L = (...items) => h('ul', { class: 'gd-list' }, ...items.map((t) => h('li', { text: t })));

  App.pages.help = {
    title: 'Help',
    async mount(el, arg) {
      const host = h('div', { class: 'page gd' }); el.append(host);
      let st = await api('/api/setup');

      async function draw() {
        const signedIn = st.token && st.connected;
        const item = (ok, text) => h('li', { class: ok ? 'ok' : '' }, h('span', { class: 'gd-n', text: ok ? '✓' : '•' }), text);
        clear(host).append(
          h('h1', { text: 'Help' }),
          h('nav', { class: 'gd-toc muted' }, ...[['start', 'Quick start'], ['files', 'Files'], ['study', 'Study'], ['chat', 'Chat'], ['planner', 'Tracker, calendar, deadlines'], ['ai', 'AI notes'], ['keys', 'Keyboard and mouse'], ['trouble', 'If something goes wrong']].map(([id, t]) => h('a', { href: '#/help/' + id, text: t }))),

          h('h2', { id: 'start', text: 'Quick start' }),
          h('section', { class: 'card gd-start' },
            h('ul', { class: 'gd-check' },
              item(st.site, st.site ? 'University: ' + (st.site_name || st.site_url) : 'Choose your university'),
              item(signedIn, signedIn ? 'Signed in to Moodle' : 'Sign in to Moodle'),
              item(st.root_ok, st.root_ok ? 'Study folder: ' + st.dest_root : 'Choose your study folder'),
              item(st.claude_login || st.api_key, st.claude_login || st.api_key ? 'AI notes are on' : 'Optional: AI notes (Settings › Add-ons)')),
            h('div', { class: 'row' }, h('button', { class: st.complete ? '' : 'primary', text: st.complete ? 'Open the setup wizard' : 'Continue setup', onclick: () => go('welcome') }),
              st.connected ? h('button', { text: 'Check Moodle now', onclick: () => checkMoodle() }) : null)),
          L('Press Check Moodle (bottom left), then open Files, tick files and press Download.',
            'Everything stays on your computer. Studyhall only reads from Moodle.'),

          h('h2', { id: 'files', text: 'Files' }),
          L('Left: Moodle files. Right: your folders.',
            'Nothing downloads until you tick it and press Download.',
            'The arrow shows where a file will go. Drag a file onto a folder to change it.',
            'Files you already have, anywhere in the module, are not downloaded again.',
            'Updated files keep the old copy in _old_versions.',
            'Right-click for rename, move, new folder, delete (to the trash), Extract here for .zip.',
            'Organize (top of Files) tidies folders you already have: press Plan all modules (or select some), check the arrows, Apply.',
            'Untick a file to keep it where it is. Undo last organize puts everything back.'),

          h('h2', { id: 'study', text: 'Study' }),
          L('Pick a module, click a file to open it.',
            'Drag files or tabs to split the screen into up to four parts.',
            'The assistant on the right only reads what its context line shows.'),

          h('h2', { id: 'chat', text: 'Chat' }),
          L('Talk to Claude Code inside a module or any folder you add.',
            'It reads files by default. Allowing edits or commands is your choice, per chat.'),

          h('h2', { id: 'planner', text: 'Tracker, calendar, deadlines' }),
          L('Tracker: tick files as reviewed, week by week.',
            'Deadlines and Calendar come from Moodle. Tick done, or hide.'),

          h('h2', { id: 'ai', text: 'AI notes' }),
          L('Needs Claude Code (paid plan or API key) or a local model: Settings › Add-ons.',
            'AI page › Create: notes per week or a study guide. You see a plan and the model first.',
            'Notes go in <module>/Notes. Files you edited are never overwritten.',
            'Check your university\'s rules before sending course material to an online model.'),

          h('h2', { id: 'keys', text: 'Keyboard and mouse' }),
          h('div', { class: 'gd-keys' }, KEYS.map(([k, v]) => h('div', { class: 'row' }, h('kbd', { text: k }), h('span', { class: 'muted', text: v })))),

          h('h2', { id: 'trouble', text: 'If something goes wrong' }),
          L('Moodle says the key expired: Continue setup above and sign in again.',
            'No files: a course folder needs the module code in its name.',
            'AI does not answer: AI page › Check connection.'));
        if (arg) { const t = document.getElementById(arg); if (t) t.scrollIntoView(); }
      }
      draw();
      return () => {};
    },
  };
})();
