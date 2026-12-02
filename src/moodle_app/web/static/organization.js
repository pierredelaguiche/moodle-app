'use strict';

(function () {
  const LAYOUTS = [
    ['', 'Use global default'], ['auto', 'Automatic'], ['week_only', 'Week only'],
    ['week_category', 'Week, then content type'], ['category_week', 'Content type, then week'],
    ['moodle', 'Moodle structure'], ['flat', 'Flat'], ['existing', 'Keep existing structure'],
  ];
  const LABELS = Object.fromEntries(LAYOUTS.filter(([key]) => key).map(([key, label]) => [key, label]));
  let data, selected = '', previewData = null, undoData = null, allData = null;

  function reviewRows(plan, withCourse) {
    const folders = plan.folders.map((row) => h('tr', { class: 'org-dir' },
      h('td', { class: 'org-kind', text: 'Folder', title: 'Folders follow the folder name style; set it to Keep to skip renaming' }),
      h('td', { text: row.from }), h('td', { text: row.to }),
      h('td', { class: row.collision ? 'hot' : '', text: row.collision ? row.collision_reason + ' Skipped.' : '' })));
    const files = plan.moves.map((move) => {
      const checked = h('input', { type: 'checkbox', checked: !move.collision, 'aria-label': `Move ${move.name}` });
      const target = h('textarea', { rows: 2, title: move.to, 'aria-label': `New path for ${move.name}` });
      target.value = move.to;
      move.checkedInput = checked;
      move.targetInput = target;
      return h('tr', {}, h('td', {}, checked), h('td', { text: move.now || move.from }), h('td', {}, target),
        h('td', { class: move.collision || move.ambiguous ? 'hot' : '', text: move.collision ? move.collision_reason : move.ambiguous ? 'Uncertain match; catch-all used.' : '' }));
    });
    const head = withCourse ? [h('tr', { class: 'org-course' }, h('th', { colspan: '4', text: plan.course }))] : [];
    return [...head, ...folders, ...files];
  }

  function reviewTable(plans, withCourse) {
    return h('div', { class: 'table-wrap' }, h('table', { class: 'org-moves' }, h('thead', {}, h('tr', {},
      h('th', { text: 'Apply' }), h('th', { text: 'Now' }), h('th', { text: 'After (editable for files)' }), h('th', { text: 'Review' }))),
      h('tbody', {}, plans.flatMap((plan) => reviewRows(plan, withCourse)))));
  }

  const planBody = (plan) => ({
    course_id: plan.course_id,
    folders: plan.folders.filter((row) => !row.collision).map((row) => ({ from: row.from, to: row.to })),
    moves: plan.moves.map((move) => ({ from: move.from, to: move.targetInput.value.replace(/[\r\n]+/g, '').trim(), checked: move.checkedInput.checked })),
  });

  const countText = (files, folders) => [files ? `${files} file${files === 1 ? '' : 's'}` : '', folders ? `${folders} folder${folders === 1 ? '' : 's'}` : ''].filter(Boolean).join(' and ');

  function undoButton(host) {
    if (!undoData) return null;
    return h('button', { text: 'Undo last organization', onclick: safe(async () => {
      const result = await api('/api/fs/undo', { moved: undoData.moved, created: undoData.created });
      toast(result.skipped.length ? `Undo restored ${result.restored.length}; ${result.skipped.length} could not be restored` : 'Organization undone',
        result.skipped.length ? { err: true } : {});
      undoData = null;
      await load(host);
    }) });
  }

  function allCard(host) {
    const previewAll = h('button', { dataset: { clean: '1' }, class: allData ? '' : 'primary', text: allData ? 'Refresh preview' : 'Preview all modules', onclick: safe(async () => {
      allData = await api('/api/organization/preview-all', {}); previewData = null; draw(host);
    }) });
    const kids = [h('h2', { text: 'Organize all modules' }),
      h('p', { class: 'muted', text: 'Moves downloaded files into each course’s layout and applies the name styles. Review, then apply once.' })];
    if (allData) {
      const total = countText(allData.files, allData.folders);
      if (!total) kids.push(h('p', { class: 'conn-line', text: 'Every module already matches its layout and name styles.' }));
      else {
        if (allData.conflicts) kids.push(h('p', { class: 'conn-line hot', text: `${allData.conflicts} collision(s): those rows are unchecked or skipped.` }));
        kids.push(reviewTable(allData.plans, true));
      }
      const apply = total ? h('button', { dataset: { clean: '1' }, class: 'primary', text: `Apply: ${total}`, onclick: safe(async () => {
        const result = await api('/api/organization/apply-all', { plans: allData.plans.map(planBody) });
        undoData = result; allData = null;
        toast(`Organized: ${result.moved.length} change${result.moved.length === 1 ? '' : 's'}`);
        await load(host);
      }) }) : null;
      kids.push(h('div', { class: 'row org-actions' }, apply, previewAll, h('button', { text: 'Close', onclick: () => { allData = null; draw(host); } })));
    } else kids.push(h('div', { class: 'row org-actions' }, previewAll, undoButton(host)));
    return h('section', { class: 'card set-card', id: 'org-all' }, ...kids);
  }

  function categoryEditor(categories) {
    let rows = Object.entries(categories).map(([name, words]) => ({ name, words: words.join(', ') }));
    const node = h('div', { class: 'org-list' });
    const capture = () => rows.forEach((row) => {
      if (row.nameInput) row.name = row.nameInput.value;
      if (row.wordsInput) row.words = row.wordsInput.value;
    });
    const paint = () => {
      clear(node);
      rows.forEach((row, i) => {
        const root = row.name === '.';
        const name = root ? h('span', { class: 'org-root', text: 'Module folder', title: 'Files with these keywords stay at the top of the module folder' })
          : h('input', { value: row.name, 'aria-label': 'Category name' });
        const words = h('input', { value: row.words, title: row.words, placeholder: 'Keywords, separated by commas', 'aria-label': `${row.name === '.' ? 'Module folder' : row.name} keywords` });
        const up = h('button', { text: 'Up', title: 'Move category earlier', disabled: i === 0, onclick: () => { capture(); [rows[i - 1], rows[i]] = [rows[i], rows[i - 1]]; paint(); } });
        const down = h('button', { text: 'Down', title: 'Move category later', disabled: i === rows.length - 1, onclick: () => { capture(); [rows[i + 1], rows[i]] = [rows[i], rows[i + 1]]; paint(); } });
        const remove = h('button', { text: 'Remove', disabled: row.name === '.', onclick: () => { capture(); rows.splice(i, 1); paint(); } });
        node.append(h('div', { class: 'row org-row' }, name, words, up, down, remove));
        row.nameInput = root ? null : name;
        row.wordsInput = words;
      });
    };
    paint();
    return {
      node,
      value: () => {
        capture();
        const out = {};
        for (const row of rows) {
          const name = row.name.trim();
          if (!name || Object.keys(out).some((item) => item.toLowerCase() === name.toLowerCase())) throw new Error('Category names must be non-empty and unique.');
          out[name] = row.words.split(',').map((word) => word.trim()).filter(Boolean);
        }
        return out;
      },
      add: () => { capture(); rows.push({ name: 'New category', words: '' }); paint(); },
    };
  }

  function ruleEditor(rules, categories) {
    let rows = rules.map((rule) => ({ ...rule }));
    const node = h('div', { class: 'org-list' });
    const capture = () => rows.forEach((row) => {
      if (!row.sectionInput) return;
      row.section = row.sectionInput.value;
      row.activity_type = row.typeInput.value;
      row.filename = row.filenameInput.value;
      row.category = row.categoryInput.value;
      row.layout = row.layoutInput.value;
    });
    const paint = () => {
      clear(node);
      rows.forEach((row, i) => {
        const section = h('input', { value: row.section || '', placeholder: 'Section contains…', 'aria-label': 'Section contains' });
        const type = h('input', { value: row.activity_type || '', placeholder: 'Moodle activity type…', 'aria-label': 'Activity type' });
        const filename = h('input', { value: row.filename || '', placeholder: 'Filename pattern, e.g. *slides*.pdf', 'aria-label': 'Filename pattern' });
        const category = h('select', { 'aria-label': 'Rule category' },
          [['', 'Keep detected category'], ...Object.keys(categories).map((name) => [name, name])].map(([value, label]) =>
            h('option', { value, text: label, selected: value === (row.category || '') })));
        const layout = h('select', { 'aria-label': 'Rule layout' },
          [['', 'Keep course layout'], ...LAYOUTS.filter(([key]) => key && key !== 'auto' && key !== 'existing')].map(([value, label]) =>
            h('option', { value, text: label, selected: value === (row.layout || '') })));
        const up = h('button', { text: 'Up', title: 'Move rule earlier', disabled: i === 0, onclick: () => { capture(); [rows[i - 1], rows[i]] = [rows[i], rows[i - 1]]; paint(); } });
        const down = h('button', { text: 'Down', title: 'Move rule later', disabled: i === rows.length - 1, onclick: () => { capture(); [rows[i + 1], rows[i]] = [rows[i], rows[i + 1]]; paint(); } });
        const remove = h('button', { text: 'Remove rule', onclick: () => { capture(); rows.splice(i, 1); paint(); } });
        node.append(h('div', { class: 'org-rule' }, section, type, filename, category, layout, h('div', { class: 'row' }, up, down, remove)));
        Object.assign(row, { sectionInput: section, typeInput: type, filenameInput: filename, categoryInput: category, layoutInput: layout });
      });
    };
    paint();
    return {
      node,
      value: () => {
        capture();
        return rows.map((row) => ({
          section: row.section.trim(),
          activity_type: row.activity_type.trim(),
          filename: row.filename.trim(),
          category: row.category,
          layout: row.layout,
        }));
      },
      add: () => { capture(); rows.push({}); paint(); },
    };
  }

  function courseSettings(course) {
    const global = data.global;
    const override = course.override || {};
    return {
      ...global,
      ...override,
      categories: { ...global.categories, ...(override.categories || {}) },
      rules: [...(override.rules || []), ...global.rules],
    };
  }

  async function load(host) {
    try {
      data = await api('/api/organization');
      if (!data.courses.some((course) => String(course.id) === selected)) selected = data.courses.length ? String(data.courses[0].id) : '';
      draw(host);
    } catch (error) {
      clear(host).append(h('div', { class: 'empty' }, h('b', { text: 'Organization settings could not load' }), error.message));
    }
  }

  function draw(host) {
    if (!data) return;
    const globalEditor = categoryEditor(data.global.categories);
    const globalRules = ruleEditor(data.global.rules, data.global.categories);
    const snap = (fn) => { try { return JSON.stringify(fn()); } catch (e) { return 'invalid'; } };
    const globalValue = () => ({ categories: globalEditor.value(), rules: globalRules.value() });
    const sources = [];
    const draft = (id, value, save) => {
      const start = snap(value);
      const s = { count: () => (snap(value) === start ? 0 : 1), save, discard: () => {} };
      sources.push(s);
      if (App.drafts) App.drafts.set(id, s);
    };
    draft('org.global', globalValue, async () => { await api('/api/organization', { value: globalValue() }); previewData = null; allData = null; });
    if (App.drafts) App.drafts.drop('org.course');

    const course = data.courses.find((item) => String(item.id) === selected);
    const parts = [
      allCard(host),
      h('section', { class: 'card set-card' },
        h('h2', { text: 'Categories and keywords' }),
        h('p', { class: 'muted', text: 'First matching category wins. Use plain words; separate alternatives with commas.' }),
        globalEditor.node,
        h('div', { class: 'row org-actions' }, h('button', { text: 'Add category', onclick: () => globalEditor.add() }))),
      h('section', { class: 'card set-card' },
        h('h2', { text: 'Rules' }),
        h('p', { class: 'muted', text: 'Rules run in order. Filename matching uses simple * and ? wildcards, not regular expressions.' }),
        globalRules.node,
        h('div', { class: 'row org-actions' }, h('button', { text: 'Add rule', onclick: () => globalRules.add() }))),
    ];

    if (course) {
      const effective = courseSettings(course);
      const layout = h('select', { 'aria-label': 'Course layout' }, LAYOUTS.map(([key, label]) =>
        h('option', { value: key, text: label, selected: key === (course.override.layout || '') })));
      const weekDetection = h('select', { 'aria-label': 'Course week detection' },
        [['', 'Use global default'], ['automatic', 'Names only'], ['section_index', 'Names and section number'], ['off', 'Do not detect weeks']].map(([key, label]) =>
          h('option', { value: key, text: label, selected: key === (course.override.week_detection || '') })));
      const weekNaming = h('select', { 'aria-label': 'Course week folder naming' },
        [['', 'Use global default'], ['Week NN', 'Week 03'], ['Week N', 'Week 3']].map(([key, label]) =>
          h('option', { value: key, text: label, selected: key === (course.override.week_naming || '') })));
      const fallback = h('input', { value: course.override.fallback || '', placeholder: `Global: ${data.global.fallback}`, 'aria-label': 'Course catch-all folder' });
      const hasCustom = Object.hasOwn(course.override, 'categories') || Object.hasOwn(course.override, 'rules');
      const custom = h('input', { type: 'checkbox', checked: hasCustom, 'aria-label': 'Customize categories and rules for this course' });
      const courseEditor = categoryEditor(effective.categories);
      const courseRules = ruleEditor(course.override.rules || [], effective.categories);
      const customArea = h('div', { hidden: !custom.checked }, h('h3', { text: 'Course categories and rules' }),
        courseEditor.node, h('div', { class: 'row org-actions' }, h('button', { text: 'Add category', onclick: () => courseEditor.add() })),
        courseRules.node, h('div', { class: 'row org-actions' }, h('button', { text: 'Add rule', onclick: () => courseRules.add() })));
      custom.onchange = () => { customArea.hidden = !custom.checked; };
      const courseValue = () => ({
        layout: layout.value || null,
        week_detection: weekDetection.value || null,
        week_naming: weekNaming.value || null,
        fallback: fallback.value.trim() || null,
        categories: custom.checked ? courseEditor.value() : null,
        rules: custom.checked ? courseRules.value() : null,
      });
      draft('org.course', courseValue, async () => { await api('/api/organization', { course_id: course.id, value: courseValue() }); previewData = null; undoData = null; });
      const useSuggestion = h('button', { text: `Use suggestion: ${LABELS[course.suggestion] || course.suggestion}`, disabled: layout.value === course.suggestion,
        title: 'Selects the suggested layout; save to keep it' });
      useSuggestion.onclick = () => { layout.value = course.suggestion; layout.dispatchEvent(new Event('change', { bubbles: true })); useSuggestion.disabled = true; };
      const reset = h('button', { text: 'Use global settings', disabled: !course.has_override, dataset: { clean: '1' } });
      reset.onclick = safe(async () => {
        if (!(await dialog({ title: 'Use global organization settings?', text: 'This removes this course’s overrides. No files are moved.', ok: 'Use global settings' }))) return;
        await api('/api/organization/reset', { course_id: course.id });
        previewData = null;
        toast('Course now uses global settings');
        await load(host);
      });
      const preview = h('button', { text: 'Preview this course', dataset: { clean: '1' } });
      preview.onclick = safe(async () => { previewData = await api('/api/organization/preview', { course_id: course.id }); allData = null; draw(host); });
      const courseControls = h('section', { class: 'card set-card' },
        h('h2', { text: `Course: ${course.name}` }),
        h('div', { class: 'conn-line muted', text: `Suggested from its folders and Moodle sections: ${LABELS[course.suggestion] || course.suggestion}` }),
        h('label', { class: 'set-row' }, h('span', { class: 'set-label', text: 'Layout' }), layout),
        h('label', { class: 'set-row' }, h('span', { class: 'set-label', text: 'Week detection' }), weekDetection),
        h('label', { class: 'set-row' }, h('span', { class: 'set-label', text: 'Week folder names' }), weekNaming),
        h('label', { class: 'set-row' }, h('span', { class: 'set-label', text: 'Catch-all folder' }), fallback),
        h('label', { class: 'row' }, custom, 'Customize categories and rules for this course'),
        customArea,
        h('div', { class: 'row org-actions' }, useSuggestion, reset, preview));
      parts.push(courseControls);

      if (previewData) {
        const total = countText(previewData.moves.length, previewData.folders.length);
        const apply = h('button', { dataset: { clean: '1' }, class: 'primary', text: total ? `Apply: ${total}` : 'Apply', disabled: !total });
        apply.onclick = safe(async () => {
          const result = await api('/api/organization/apply', planBody(previewData));
          undoData = result;
          previewData = null;
          toast(`Organized: ${result.moved.length} change${result.moved.length === 1 ? '' : 's'}`);
          await load(host);
        });
        parts.push(h('section', { class: 'card set-card' },
          h('h2', { text: 'Review proposed changes' }),
          previewData.conflicts ? h('p', { class: 'conn-line hot', text: `${previewData.conflicts} collision(s). Edit the new path or uncheck the row before applying.` }) : null,
          total ? reviewTable([previewData], false) : h('p', { class: 'muted', text: 'Nothing needs to change in this course.' }),
          h('div', { class: 'row org-actions' }, apply, undoButton(host))));
      }

      if (layout.value !== (course.override.layout || '')) layout.onchange = () => { previewData = null; };
      [layout, weekDetection, weekNaming, fallback].forEach((input) => input.addEventListener('change', () => { previewData = null; }));
    } else {
      parts.push(h('section', { class: 'card set-card' }, h('p', { class: 'muted', text: 'Follow a course to tune its organization.' })));
    }

    const coursePicker = h('select', { 'aria-label': 'Course to organize', dataset: { clean: '1' }, onchange: (event) => {
      selected = event.target.value;
      previewData = null;
      undoData = null;
      draw(host);
    } }, data.courses.map((item) => h('option', { value: String(item.id), text: item.name, selected: String(item.id) === selected })));
    clear(host).append(
      h('section', { class: 'card set-card' }, h('h2', { text: 'Per-course organization' }), coursePicker),
      ...parts);
    const guarded = [...host.querySelectorAll('[data-clean]')].map((el) => [el, el.disabled]);
    const sync = () => {
      const dirty = sources.some((s) => s.count());
      guarded.forEach(([el, off]) => { el.disabled = dirty || off; el.title = dirty ? 'Save or discard your changes first' : ''; });
      if (App.drafts) App.drafts.changed();
    };
    ['input', 'change', 'click'].forEach((ev) => host.addEventListener(ev, () => queueMicrotask(sync)));
    sync();
  }

  App.organizationSettings = function () {
    const host = h('div', { class: 'org-settings' }, h('div', { class: 'empty', text: 'Loading organization settings…' }));
    load(host);
    return host;
  };
})();
