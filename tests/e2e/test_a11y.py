import pytest

pw = pytest.importorskip("playwright.sync_api")
from ui_seed import seed  # noqa: E402

ROUTES = ["", "files", "ai", "tracker", "calendar", "deadlines", "announcements", "edit", "chat", "history",
          "settings/Setup", "settings/Organization", "settings/Sync and files", "settings/AI and audio", "settings/App"]

AUDIT = """() => {
  const visible = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length) && getComputedStyle(el).visibility !== 'hidden';
  const text = (el) => (el.textContent || '').replace(/\\s+/g, ' ').trim();
  const name = (el) => {
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label').trim();
    const by = el.getAttribute('aria-labelledby');
    if (by) return by.split(/\\s+/).map((id) => text(document.getElementById(id) || document.createElement('i'))).join(' ').trim();
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l && text(l)) return text(l); }
    const wrap = el.closest('label');
    if (wrap && text(wrap)) return text(wrap);
    if (['BUTTON', 'A', 'SUMMARY'].includes(el.tagName) || el.getAttribute('role') === 'button') return text(el) || el.getAttribute('title') || '';
    return el.getAttribute('title') || '';
  };
  const bad = [];
  for (const el of document.querySelectorAll('input:not([type=hidden]), select, textarea, button, a[href], summary, [role=button], [tabindex]:not([tabindex="-1"])')) {
    if (!visible(el)) continue;
    if (!name(el)) bad.push(`no name: ${el.outerHTML.slice(0, 120)}`);
  }
  for (const img of document.querySelectorAll('img')) if (visible(img) && !img.hasAttribute('alt')) bad.push(`img without alt: ${img.outerHTML.slice(0, 120)}`);
  const ids = [...document.querySelectorAll('[id]')].map((e) => e.id);
  const dup = ids.filter((id, i) => id && ids.indexOf(id) !== i);
  if (dup.length) bad.push(`duplicate ids: ${[...new Set(dup)].join(', ')}`);
  if (!document.documentElement.lang) bad.push('html has no lang');
  if (![...document.querySelectorAll('h1')].some(visible)) bad.push('no visible h1');
  return bad;
}"""


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:
            pytest.skip(f"Chromium not available: {e}")
        yield b
        b.close()


@pytest.fixture
def ui(browser, tmp_path):
    env = seed(tmp_path)
    ctx = browser.new_context(viewport={"width": 1360, "height": 860})
    ctx.add_init_script("try { localStorage.setItem('guide.seen', '1') } catch (e) {}")
    page = ctx.new_page()
    page.set_default_timeout(8000)
    page.goto(env.url)
    page.wait_for_selector("#nav .navitem")
    env.page = page
    yield env
    ctx.close()
    env.srv.shutdown()
    env.srv.server_close()
    env.conn.close()
    env.mock.stop()


def test_every_page_has_named_controls_alt_text_unique_ids_and_a_heading(ui):
    page, problems = ui.page, {}
    for route in ROUTES:
        page.evaluate("(r) => { location.hash = r; }", "#/" + route)
        page.wait_for_timeout(300)
        try:
            page.wait_for_function("() => [...document.querySelectorAll('h1')].some((e) => e.offsetParent)", timeout=8000)
        except pw.Error:
            pass
        page.wait_for_timeout(300)
        found = page.evaluate(AUDIT)
        if found:
            problems[route or "dashboard"] = found
    assert problems == {}, "\n".join(f"{k}: {v}" for k, l in problems.items() for v in l)


def test_keyboard_reaches_the_menu_and_focus_is_visible(ui):
    page = ui.page
    page.keyboard.press("Tab")
    seen = []
    for _ in range(12):
        info = page.evaluate("""() => { const e = document.activeElement; const s = getComputedStyle(e);
          return { tag: e.tagName, nav: !!e.closest('#nav'), ring: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 || s.boxShadow !== 'none' }; }""")
        seen.append(info)
        page.keyboard.press("Tab")
    assert any(i["nav"] for i in seen)
    assert all(i["ring"] for i in seen if i["tag"] != "BODY")
