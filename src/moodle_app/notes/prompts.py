"""Prompts for `create-notes`. Each has a version (bump it when the text changes: it invalidates 'up to date' checks).

Override any of them without touching code: put a file named <prompt name>.md in the folder given by config
`notes.prompts_dir`. The file replaces the instructions; the placeholders {{module}} {{title}} {{week}} {{source}}
{{part}} {{text}} are filled in. An override is versioned by its content hash.
"""
import hashlib
import re
from pathlib import Path

SYSTEM = (
    "You write study material for a university student from the course text you are given. "
    "Use only the supplied text; do not add facts that are not in it. If something is unclear, cut off or looks like an "
    "image-only slide, say so briefly instead of guessing. Cite slide/page numbers as (p.N) using the <!-- p.N --> markers. "
    "Be concise and exact: definitions, formulas, algorithms and worked examples matter more than prose. "
    "Write maths as LaTeX between dollar signs: $x^2$ inline, $$ ... $$ on its own lines for display. Never put maths in backticks. "
    "Reply with the finished Markdown only: no reasoning, no drafts, no commentary about these instructions."
)

DEFAULTS = {
    "lecture_notes": (3, """Make lecture notes from the lecture material below. It is everything for one week, or one lecture
when the week is not known. If it contains lines of the form "=== File: <name> ===", each starts a new file; if it has none, it is one file.

Module: {{module}}
Notes for: {{title}}  (week {{week}}; files: {{source}}) {{part}}

Format (Markdown, no preamble):
# <{{title}}>: <the week's topic in a few words>
## Overview  (3-5 lines: what this week covers, how the lectures connect, what it builds on)
## Key concepts  (each as **term**: definition, with (p.N) and, when there are several files, the file it comes from)
## Details  (one ### section per lecture/file, in order: methods, algorithms, formulas in LaTeX $...$, worked examples)
## Likely exam points  (bullet list of what a student must be able to do or state after this week)
## Gaps / unclear  (only if the text was incomplete or image-only)

Lecture material:
{{text}}"""),

    "workshop_summary": (3, """Summarise the workshop material below for a student who is about to attempt it. It is everything for
one week, or one sheet when the week is not known. If it contains lines of the form "=== File: <name> ===", each starts a new file; if it has none, it is one file.

Module: {{module}}
Summary for: {{title}}  (week {{week}}; files: {{source}}) {{part}}

Format (Markdown, no preamble):
# <{{title}}>: <the week's topic in a few words>
## Goal  (2-3 lines: what this week's workshops practise)
## Questions  (one ### section per sheet/file; numbered, one line each: what is asked, and the concept from the course it exercises)
## What you need first  (definitions or methods to revise; cite (p.N))
## Approach hints  (how to start each question; hints only, do NOT give full solutions)

Workshop material:
{{text}}"""),

    "workshop_code": (1, """Turn the workshop sheet below into a Python file the student fills in.

Module: {{module}}
Workshop: {{title}}  (week {{week}}) {{part}}

Rules:
- Output ONLY the contents of one .py file, no Markdown fences, no explanation.
- Start with a module docstring: module, workshop title, how to run it.
- For each question: a comment block with the question text copied faithfully (including its number and marks if given),
  then a stub to fill in: a function with a docstring and `# TODO` and `raise NotImplementedError` (or `pass`), or for
  written answers a variable such as `answer_3 = ""  # TODO`.
- Include any data or setup code the sheet provides. Do not solve the questions.
- If the sheet has no programming, still keep one stub per question so answers can be typed under the comments.
- Finish with `if __name__ == "__main__":` that calls each stub inside try/except NotImplementedError and prints what is still to do.

Workshop text:
{{text}}"""),

    "coursework_notes": (1, """Make notes on the coursework document below, for the student who has to do it.

Module: {{module}}
Document: {{title}} {{part}}

Format (Markdown, no preamble):
# <coursework title>
## What is asked  (the task in a few lines, in your own words)
## Deliverables  (what to hand in, in which format, where)
## Deadlines  (every date and time the text gives, with what happens then)
## Marking  (weights, criteria, penalties, if stated)
## Requirements checklist  (checkbox list: "- [ ] ...", one per concrete requirement)
## Unclear or missing  (anything the document leaves open)

Finish with exactly one last line, a machine-readable list of the dates above (an empty list if there are none):
<!-- deadlines: [{"title": "<what is due>", "due": "YYYY-MM-DD", "time": "HH:MM"}] -->
Use "time": "" when no time is given. Only dates the text states; never guess a year the text does not give.

Document text:
{{text}}"""),

    "category_notes": (1, """Write ONE set of notes for the whole term from the material below. It is in week order, each week under a
"### Week N" heading (a part without a week is headed by its file name).

Module: {{module}}
Notes for: {{title}} {{part}}

Format (Markdown, no preamble):
# {{module}}: {{title}}
## The term at a glance  (a short map: the topics in order and how they build on each other)
## Week by week  (one "### Week N: <topic>" section per week, in order: key concepts as **term**: definition, methods,
   formulas in LaTeX $...$, worked examples; keep the (p.N) citations)
## Definitions and formulas  (one consolidated list, grouped by topic, each with its week)
## Likely exam points  (what a student must be able to do or state by the end of the term)
## Gaps / unclear  (only if the text was incomplete or image-only)

Keep every week that appears below, with its number. Material:
{{text}}"""),

    "category_notes_merge": (1, """Below are partial term notes, each written from different weeks of the same module. Merge them into ONE set of
notes with the same structure (the term at a glance, week by week, definitions and formulas, likely exam points, gaps).
Keep the week order and every week, remove duplicates, lose nothing that is only in one part.

Module: {{module}}
Notes for: {{title}}

Partial notes:
{{text}}"""),

    "audio_script": (1, """Rewrite the text below as a spoken script, to be read aloud by a text-to-speech voice while the student follows it on screen.
It is a read-along that explains MORE than the page: where the page only lists, say what each item means.

Module: {{module}}
Script for: {{title}} {{part}}
Language of the script: {{language}}. Aim for about {{chars}} characters for this part.

Rules (this text is spoken, so nothing may need to be seen):
- MATHS: write every formula, symbol, unit, subscript, superscript and Greek letter as it is spoken, then explain it in one plain sentence.
  "$x^2 + 2x$" becomes "x squared plus two x"; "$10^{-3}$" becomes "ten to the minus three"; "$\\alpha_i$" becomes "alpha sub i".
  Say each step of a derivation in words. Never output LaTeX, dollar signs, backticks or symbols such as =, +, ^, _ or Greek characters.
- Expand abbreviations the first time. Describe tables and code in words (what they show or do); never read them out character by character.
- Keep the section headings of the text as short spoken signposts on their own line, written as plain words ("Section: Key concepts").
- Plain paragraphs only: no bullets, no numbering, no Markdown, no page markers like (p.N).
- Use only the supplied text; add explanations, not new facts.
{{closing}}

Text:
{{text}}"""),

    "study_guide": (1, """Condense the notes below into one study guide for the module.

Module: {{module}} {{part}}

Format (Markdown, no preamble):
# {{module}}: study guide
## How the course fits together  (a short map: topics in order and how they depend on each other)
## Week by week  (per week: 3-6 bullets with the ideas that must be known)
## Definitions and formulas  (one consolidated list, grouped by topic)
## Workshop skills  (what the workshops practised, per week)
## Common mistakes and exam focus  (only what the notes support)
## Revision checklist  (checkbox list: "- [ ] I can ...")

Keep the week labels from the notes. Notes:
{{text}}"""),

    "study_guide_merge": (1, """Below are partial study guides, each written from a different part of the same module. Merge them into ONE study guide
with the same structure (map, week by week, definitions and formulas, workshop skills, mistakes and exam focus, revision
checklist). Remove duplicates, keep the week order, lose nothing that is only in one part.

Module: {{module}}

Partial guides:
{{text}}"""),
}


def get(name, prompts_dir=None):
    """Return (version, template) for a prompt, honouring a user override file."""
    version, tpl = DEFAULTS[name]
    if prompts_dir:
        f = Path(prompts_dir).expanduser() / f"{name}.md"
        if f.is_file():
            tpl = f.read_text(encoding="utf-8")
            return f"custom-{hashlib.sha256(tpl.encode()).hexdigest()[:8]}", tpl
    return f"{name}_v{version}", tpl


def render(tpl, **values):
    """Single pass, so placeholder-looking text inside course material is never substituted."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values.get(m.group(1), m.group(0))), tpl)
