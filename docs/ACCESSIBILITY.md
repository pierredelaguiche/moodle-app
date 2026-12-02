# Accessibility

The aim is that everything in the app works with a keyboard and a screen reader, at any text size, in light and dark mode.

## What the app does
- Every page has one `h1`; settings and cards use headings in order.
- Every control has a name: a visible label, or `aria-label` where the label would repeat what is on screen.
- Keyboard: Tab reaches every control with a visible focus ring; lists move with the arrow keys and select with Space;
  `/` jumps to the search or filter, `[` collapses the menu, and Help › *Keyboard shortcuts* lists the rest.
- Dialogs are native `<dialog>` elements, so focus stays inside them and Escape closes them.
- Settings › App: text size (small, normal, large), theme (light, dark, system) and an Animations switch that also follows
  the system's *reduce motion*.
- Status is never shown by colour alone: states carry a word (Signed in, Overdue, Update).

## How it is checked
`tests/e2e/test_a11y.py` runs on every page in CI. It fails when a visible control has no accessible name, an image has no
`alt`, an `id` is used twice, the page has no language or no `h1`, the keyboard cannot reach the menu, or a focused element
has no visible focus indicator.

## Known gaps
- Colour contrast is checked by eye in screenshots, not automatically.
- No full test with a screen reader (VoiceOver, NVDA) has been done yet.

Report an accessibility problem as an ordinary issue; it is treated as a bug.
