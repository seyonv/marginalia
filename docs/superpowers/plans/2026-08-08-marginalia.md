# Marginalia Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a Claude Code skill that renders a spec or plan as an annotated, beautiful page with live margin threads, replacing the "please review this and tell me if you want changes" terminal message.

**Architecture:** A stdlib-only Python HTTP server owns all review state and is the single writer. The browser page and Claude both speak HTTP to it; Claude waits on a five-minute long-poll so a twenty-minute review costs about seven tool calls. Python splits markdown into sections and merges Claude's `annotations.json`; the browser renders section bodies with a vendored `marked.js`.

**Tech Stack:** Python 3.10 stdlib (`http.server`, `threading`, `json`, `unittest`). Node 25 built-in test runner for the one pure-JS module. Vendored `marked.js`. No pip installs, no npm installs, no CDN at runtime.

## Global Constraints

- **No runtime dependencies.** Python stdlib only; every asset vendored into the repo. A user who runs `npx skills add seyonv/marginalia` installs nothing else.
- **No network at runtime.** The page must work fully offline. No CDN links, no webfonts fetched — system font stacks only.
- **The server is the only writer.** Neither the page nor Claude ever writes `review.json` directly.
- **Never block the work.** Any failure in this skill — port busy, no browser, malformed annotations — degrades to the plain terminal message. A review tool that can stop a spec from shipping is worse than no review tool.
- **Open decisions must be true.** Zero decisions renders no block. Never pad the block to look useful.
- **State lives outside the user's repo**, at `~/.claude/marginalia/<project>/<slug>/`.
- Palette, type registers, and layout dimensions exactly as specified in §3 of `docs/superpowers/specs/2026-08-08-marginalia-design.md`.
- Tests are stdlib `unittest`, matching `padawan-no-more`. Runnable as `python3 -m unittest discover tests`.
- Commit after every task. Never mention Claude or AI in commit messages.

---

## File Structure

| File                     | Responsibility                                                   |
| ------------------------ | ---------------------------------------------------------------- |
| `scripts/doc.py`         | Split markdown into sections. Slugs. Nothing else.               |
| `scripts/annotations.py` | Load + validate `annotations.json`, merge onto sections.         |
| `scripts/build_page.py`  | Compose doc + annotations + template into `index.html`.          |
| `scripts/state.py`       | Pure in-memory review model and event log. No HTTP.              |
| `scripts/serve.py`       | HTTP routes, long-poll, port fallback, `review.json` mirroring.  |
| `scripts/marginalia.py`  | CLI entry point that wires the above and opens the browser.      |
| `assets/template.html`   | The design: CSS, markup shell, all page JS.                      |
| `assets/anchor.js`       | Pure quote-anchoring functions. Node-testable, inlined at build. |
| `assets/marked.min.js`   | Vendored markdown renderer.                                      |
| `SKILL.md`               | Triggers, mute, and Claude's side of the loop.                   |
| `README.md`              | Published landing page with screenshots.                         |

Split by responsibility, not layer. `doc.py` knows markdown and nothing about
reviews; `state.py` knows reviews and nothing about HTTP; `serve.py` knows HTTP
and nothing about markdown. Each is testable alone.

---

### Task 1: Section splitting

**Files:**

- Create: `scripts/doc.py`
- Test: `tests/test_doc.py`

**Interfaces:**

- Produces: `split_sections(md: str) -> list[Section]` where
  `Section = {"slug": str, "number": str｜None, "title": str, "body": str}`.
  Also `slugify(title: str) -> str`. Task 2 and Task 3 consume both.

The one genuinely tricky case: a fenced code block containing a line starting
with `##` must not split the document. Track fence state while scanning.

- [ ] **Step 1: Write the failing tests**

````python
# tests/test_doc.py
import unittest, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from doc import split_sections, slugify


class TestSlugify(unittest.TestCase):
    def test_numbered_heading(self):
        self.assertEqual(slugify("4. The pipeline"), "4-the-pipeline")

    def test_strips_inline_markdown(self):
        self.assertEqual(slugify("The `FixtureComposer` seam"),
                         "the-fixturecomposer-seam")

    def test_collapses_punctuation(self):
        self.assertEqual(slugify("What you see — all three at once"),
                         "what-you-see-all-three-at-once")

    def test_dedupes_nothing_by_itself(self):
        self.assertEqual(slugify("Phase 1 — everything"), "phase-1-everything")


class TestSplit(unittest.TestCase):
    def test_splits_on_h2_only(self):
        md = "# Title\n\nlede\n\n## 1. One\n\nalpha\n\n### 1.1 Sub\n\nbeta\n\n## 2. Two\n\ngamma\n"
        secs = split_sections(md)
        self.assertEqual([s["slug"] for s in secs], ["1-one", "2-two"])
        self.assertIn("### 1.1 Sub", secs[0]["body"])
        self.assertIn("beta", secs[0]["body"])

    def test_preamble_is_not_a_section(self):
        md = "# Title\n\nlede text\n\n## 1. One\n\nalpha\n"
        secs = split_sections(md)
        self.assertEqual(len(secs), 1)

    def test_hash_inside_fence_does_not_split(self):
        md = "## 1. One\n\n```bash\n## not a heading\necho hi\n```\n\nstill one\n\n## 2. Two\n\nb\n"
        secs = split_sections(md)
        self.assertEqual([s["slug"] for s in secs], ["1-one", "2-two"])
        self.assertIn("## not a heading", secs[0]["body"])
        self.assertIn("still one", secs[0]["body"])

    def test_tilde_fence_also_respected(self):
        md = "## 1. One\n\n~~~\n## nope\n~~~\n\n## 2. Two\n\nb\n"
        self.assertEqual([s["slug"] for s in split_sections(md)], ["1-one", "2-two"])

    def test_duplicate_titles_get_unique_slugs(self):
        md = "## Notes\n\na\n\n## Notes\n\nb\n"
        self.assertEqual([s["slug"] for s in split_sections(md)], ["notes", "notes-2"])

    def test_number_is_extracted(self):
        secs = split_sections("## 4. The pipeline\n\nx\n")
        self.assertEqual(secs[0]["number"], "4")
        self.assertEqual(secs[0]["title"], "The pipeline")

    def test_unnumbered_heading(self):
        secs = split_sections("## Overview\n\nx\n")
        self.assertIsNone(secs[0]["number"])
        self.assertEqual(secs[0]["title"], "Overview")

    def test_empty_document(self):
        self.assertEqual(split_sections(""), [])


if __name__ == "__main__":
    unittest.main()
````

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m unittest tests.test_doc -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'doc'`

- [ ] **Step 3: Implement**

````python
# scripts/doc.py
"""Split a markdown spec into H2 sections. Knows markdown; knows nothing about reviews."""
import re

FENCE = re.compile(r"^\s{0,3}(```|~~~)")
H2 = re.compile(r"^##\s+(.+?)\s*$")
NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.\s*(.+)$")


def slugify(title):
    t = re.sub(r"`([^`]*)`", r"\1", title)
    t = re.sub(r"\*\*?([^*]*)\*\*?", r"\1", t)
    t = t.lower()
    t = re.sub(r"[^a-z0-9]+", "-", t)
    return t.strip("-")


def split_sections(md):
    lines = md.splitlines()
    sections, cur, fence = [], None, None
    for line in lines:
        m = FENCE.match(line)
        if m:
            tok = m.group(1)
            fence = None if fence == tok else (fence or tok)
        if fence is None:
            h = H2.match(line)
            if h:
                raw = h.group(1)
                n = NUMBERED.match(raw)
                number, title = (n.group(1), n.group(2)) if n else (None, raw)
                cur = {"slug": slugify(raw), "number": number,
                       "title": title, "body": ""}
                sections.append(cur)
                continue
        if cur is not None:
            cur["body"] += line + "\n"

    seen = {}
    for s in sections:
        base = s["slug"] or "section"
        seen[base] = seen.get(base, 0) + 1
        if seen[base] > 1:
            s["slug"] = f"{base}-{seen[base]}"
        else:
            s["slug"] = base
        s["body"] = s["body"].strip("\n")
    return sections
````

- [ ] **Step 4: Run to verify it passes**

Run: `python3 -m unittest tests.test_doc -v`
Expected: PASS, 10 tests

- [ ] **Step 5: Commit**

```bash
git add scripts/doc.py tests/test_doc.py
git commit -m "Split specs into H2 sections, fence-aware"
```

---

### Task 2: Annotation loading and merge

**Files:**

- Create: `scripts/annotations.py`
- Test: `tests/test_annotations.py`

**Interfaces:**

- Consumes: `doc.split_sections` from Task 1.
- Produces: `merge(sections, ann) -> Doc` where
  `Doc = {"lede": str, "sections": [{...Section, "summary": str｜None}], "decisions": [Decision]}`
  and `Decision = {"id","question","recommendation","anchor"}`.
  Also `load(path) -> dict` returning `{}` on any read/parse failure.
  Task 4 (`build_page`) consumes `merge`.

Two constraints from the spec are load-bearing here and both are tested: a
missing section summary must degrade to `None` rather than raise, and an empty
`decisions` list must stay empty rather than being padded.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_annotations.py
import json, tempfile, pathlib, unittest, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from doc import split_sections
from annotations import merge, load

MD = "# T\n\n## 1. One\n\na\n\n## 2. Two\n\nb\n"


class TestMerge(unittest.TestCase):
    def test_summaries_attach_by_slug(self):
        d = merge(split_sections(MD),
                  {"lede": "L", "sections": {"1-one": "S1", "2-two": "S2"}})
        self.assertEqual([s["summary"] for s in d["sections"]], ["S1", "S2"])
        self.assertEqual(d["lede"], "L")

    def test_missing_summary_is_none_not_an_error(self):
        d = merge(split_sections(MD), {"sections": {"1-one": "S1"}})
        self.assertEqual([s["summary"] for s in d["sections"]], ["S1", None])

    def test_unknown_slug_is_ignored(self):
        d = merge(split_sections(MD), {"sections": {"nope": "X"}})
        self.assertEqual([s["summary"] for s in d["sections"]], [None, None])

    def test_no_annotations_at_all_still_builds(self):
        d = merge(split_sections(MD), {})
        self.assertEqual(d["lede"], "")
        self.assertEqual(d["decisions"], [])
        self.assertEqual(len(d["sections"]), 2)

    def test_decisions_pass_through_with_ids(self):
        d = merge(split_sections(MD), {"decisions": [
            {"question": "Q?", "recommendation": "R", "anchor": "1-one"}]})
        self.assertEqual(d["decisions"][0]["id"], "d1")
        self.assertEqual(d["decisions"][0]["anchor"], "1-one")

    def test_decision_with_bad_anchor_is_kept_but_unanchored(self):
        d = merge(split_sections(MD), {"decisions": [
            {"question": "Q?", "recommendation": "R", "anchor": "ghost"}]})
        self.assertIsNone(d["decisions"][0]["anchor"])

    def test_decision_without_question_is_dropped(self):
        d = merge(split_sections(MD), {"decisions": [{"recommendation": "R"}]})
        self.assertEqual(d["decisions"], [])

    def test_empty_decisions_are_never_padded(self):
        self.assertEqual(merge(split_sections(MD), {"decisions": []})["decisions"], [])


class TestLoad(unittest.TestCase):
    def test_missing_file_returns_empty(self):
        self.assertEqual(load("/nonexistent/annotations.json"), {})

    def test_malformed_json_returns_empty(self):
        p = pathlib.Path(tempfile.mkdtemp()) / "a.json"
        p.write_text("{not json")
        self.assertEqual(load(str(p)), {})

    def test_valid_file_loads(self):
        p = pathlib.Path(tempfile.mkdtemp()) / "a.json"
        p.write_text(json.dumps({"lede": "x"}))
        self.assertEqual(load(str(p))["lede"], "x")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m unittest tests.test_annotations -v`
Expected: FAIL — `No module named 'annotations'`

- [ ] **Step 3: Implement**

```python
# scripts/annotations.py
"""Load Claude's annotation layer and merge it onto split sections.

Every failure here degrades rather than raises: a review page missing one
summary is useful, and a build that dies over a typo in annotations.json is not.
"""
import json


def load(path):
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def merge(sections, ann):
    summaries = ann.get("sections") or {}
    if not isinstance(summaries, dict):
        summaries = {}
    slugs = {s["slug"] for s in sections}

    out = []
    for s in sections:
        val = summaries.get(s["slug"])
        out.append({**s, "summary": val if isinstance(val, str) and val.strip() else None})

    decisions = []
    for raw in ann.get("decisions") or []:
        if not isinstance(raw, dict):
            continue
        q = (raw.get("question") or "").strip()
        if not q:
            continue
        anchor = raw.get("anchor")
        decisions.append({
            "id": f"d{len(decisions) + 1}",
            "question": q,
            "recommendation": (raw.get("recommendation") or "").strip(),
            "anchor": anchor if anchor in slugs else None,
        })

    lede = ann.get("lede")
    return {"lede": lede.strip() if isinstance(lede, str) else "",
            "sections": out, "decisions": decisions}
```

- [ ] **Step 4: Run to verify it passes**

Run: `python3 -m unittest tests.test_annotations -v`
Expected: PASS, 11 tests

- [ ] **Step 5: Commit**

```bash
git add scripts/annotations.py tests/test_annotations.py
git commit -m "Merge the annotation layer onto sections, degrading on bad input"
```

---

### Task 3: Quote anchoring (pure JS)

**Files:**

- Create: `assets/anchor.js`
- Test: `tests/anchor.test.mjs`

**Interfaces:**

- Produces: `makeAnchor(fullText, start, end) -> {prefix, exact, suffix}` and
  `resolveAnchor(fullText, anchor) -> {start, end} | null`.
  Task 7 (page interactions) consumes both.

Anchoring lives in JS because it operates on rendered text, and it is a separate
file so it can be unit-tested by Node without a browser. `assets/template.html`
inlines it at build time.

Resolution strategy, in order: exact match unique → exact match nearest the
prefix/suffix context → `null`. Returning `null` is a first-class result, not a
failure: it drives the `text changed` badge from spec §5.5.

- [ ] **Step 1: Write the failing tests**

```js
// tests/anchor.test.mjs
import { test } from "node:test";
import assert from "node:assert";
import { makeAnchor, resolveAnchor } from "../assets/anchor.js";

const TEXT =
  "The composer takes a configurable delay and charges zero so the " +
  "queue and the growing state get genuinely exercised rather than skipped.";

test("round-trips an unmodified document", () => {
  const i = TEXT.indexOf("charges zero");
  const a = makeAnchor(TEXT, i, i + "charges zero".length);
  assert.deepStrictEqual(resolveAnchor(TEXT, a), { start: i, end: i + 12 });
});

test("survives an edit elsewhere in the document", () => {
  const i = TEXT.indexOf("charges zero");
  const a = makeAnchor(TEXT, i, i + 12);
  const edited = "Preamble added. " + TEXT.replace("skipped", "bypassed");
  const r = resolveAnchor(edited, a);
  assert.strictEqual(edited.slice(r.start, r.end), "charges zero");
});

test("returns null when the quoted text is gone", () => {
  const i = TEXT.indexOf("charges zero");
  const a = makeAnchor(TEXT, i, i + 12);
  assert.strictEqual(
    resolveAnchor(TEXT.replace("charges zero", "bills a cent"), a),
    null,
  );
});

test("disambiguates repeated text using context", () => {
  const doc = "alpha TARGET omega ... beta TARGET gamma";
  const second = doc.lastIndexOf("TARGET");
  const a = makeAnchor(doc, second, second + 6);
  assert.deepStrictEqual(resolveAnchor(doc, a), {
    start: second,
    end: second + 6,
  });
});

test("normalises whitespace differences", () => {
  const a = makeAnchor(
    TEXT,
    TEXT.indexOf("configurable delay"),
    TEXT.indexOf("configurable delay") + 18,
  );
  const reflowed = TEXT.replace("configurable delay", "configurable\n  delay");
  assert.notStrictEqual(resolveAnchor(reflowed, a), null);
});

test("handles a selection at the very start", () => {
  const a = makeAnchor(TEXT, 0, 3);
  assert.deepStrictEqual(resolveAnchor(TEXT, a), { start: 0, end: 3 });
});

test("handles a selection at the very end", () => {
  const a = makeAnchor(TEXT, TEXT.length - 8, TEXT.length);
  assert.deepStrictEqual(resolveAnchor(TEXT, a), {
    start: TEXT.length - 8,
    end: TEXT.length,
  });
});

test("empty selection yields null anchor", () => {
  assert.strictEqual(makeAnchor(TEXT, 5, 5), null);
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `node --test "tests/*.test.mjs"`
Expected: FAIL — cannot resolve `../assets/anchor.js`

- [ ] **Step 3: Implement**

```js
// assets/anchor.js
// Quote-based anchoring. Character offsets shatter the moment a spec is
// revised; prefix/exact/suffix survives, and returns null honestly when the
// quoted text is genuinely gone.
const CTX = 32;
const norm = (s) => s.replace(/\s+/g, " ");

export function makeAnchor(text, start, end) {
  if (!(end > start)) return null;
  return {
    prefix: norm(text.slice(Math.max(0, start - CTX), start)),
    exact: norm(text.slice(start, end)),
    suffix: norm(text.slice(end, Math.min(text.length, end + CTX))),
  };
}

export function resolveAnchor(text, anchor) {
  if (!anchor || !anchor.exact) return null;
  // Map normalised offsets back to raw offsets so whitespace reflow is tolerated.
  const raw = [];
  let flat = "";
  let prevSpace = false;
  for (let i = 0; i < text.length; i++) {
    const isSpace = /\s/.test(text[i]);
    if (isSpace) {
      if (prevSpace) continue;
      flat += " ";
    } else {
      flat += text[i];
    }
    raw.push(i);
    prevSpace = isSpace;
  }

  const hits = [];
  for (
    let i = flat.indexOf(anchor.exact);
    i !== -1;
    i = flat.indexOf(anchor.exact, i + 1)
  )
    hits.push(i);
  if (hits.length === 0) return null;

  let best = hits[0];
  if (hits.length > 1) {
    let bestScore = -1;
    for (const h of hits) {
      const pre = flat.slice(Math.max(0, h - CTX), h);
      const suf = flat.slice(
        h + anchor.exact.length,
        h + anchor.exact.length + CTX,
      );
      const score =
        overlap(pre, anchor.prefix || "") + overlap(suf, anchor.suffix || "");
      if (score > bestScore) {
        bestScore = score;
        best = h;
      }
    }
  }
  const startRaw = raw[best];
  const endRaw = raw[best + anchor.exact.length - 1] + 1;
  return { start: startRaw, end: endRaw };
}

function overlap(a, b) {
  let n = 0;
  while (
    n < a.length &&
    n < b.length &&
    a[a.length - 1 - n] === b[b.length - 1 - n]
  )
    n++;
  let m = 0;
  while (m < a.length && m < b.length && a[m] === b[m]) m++;
  return Math.max(n, m);
}
```

- [ ] **Step 4: Run to verify it passes**

Run: `node --test "tests/*.test.mjs"`
Expected: PASS, 8 tests

- [ ] **Step 5: Commit**

```bash
git add assets/anchor.js tests/anchor.test.mjs
git commit -m "Add quote-based anchoring that survives revision"
```

---

### Task 4: Review state machine

**Files:**

- Create: `scripts/state.py`
- Test: `tests/test_state.py`

**Interfaces:**

- Produces: class `Review` with `add_comment(section, quote, anchor, body) -> thread_id`,
  `add_reply(thread, body, changing) -> None`, `set_chip(thread, chip) -> None`
  (`chip` ∈ `"change" | "keep"`), `answer_decision(did, chip, note) -> None`
  (`chip` ∈ `"yes" | "no" | "discuss"`), `set_section_verdict(slug, v)`,
  `submit(verdict) -> None` (`verdict` ∈ `"approve" | "approve_notes" | "changes"`),
  `events_since(n) -> (cursor, list)`, `snapshot() -> dict`, `tally() -> dict`,
  and property `closed: bool`. Task 5 wraps this in HTTP.

Pure and synchronous — no HTTP, no threads, no files. Every rule from spec §4
is enforced and tested here, which is why Task 5 can stay thin.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_state.py
import unittest, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from state import Review

DOC = {"lede": "L", "sections": [{"slug": "1-one", "title": "One", "number": "1",
                                  "body": "a", "summary": "S"}],
       "decisions": [{"id": "d1", "question": "Q?", "recommendation": "R", "anchor": "1-one"}]}


def fresh():
    return Review(doc=DOC, title="T", path="/tmp/spec.md", slug="spec")


class TestThreads(unittest.TestCase):
    def test_comment_creates_thread_and_event(self):
        r = fresh()
        tid = r.add_comment("1-one", "quoted", {"exact": "quoted"}, "why?")
        cursor, evs = r.events_since(0)
        self.assertEqual(cursor, 1)
        self.assertEqual(evs[0]["type"], "comment")
        self.assertEqual(evs[0]["thread"], tid)
        self.assertEqual(evs[0]["body"], "why?")

    def test_reply_appears_in_thread_but_is_not_an_event_for_claude(self):
        r = fresh()
        tid = r.add_comment("1-one", "q", {}, "why?")
        r.add_reply(tid, "because X", changing=False)
        _, evs = r.events_since(0)
        self.assertEqual([e["type"] for e in evs], ["comment"])
        self.assertEqual(len(r.snapshot()["threads"][0]["messages"]), 2)

    def test_user_chip_is_what_gets_recorded_not_the_reply(self):
        r = fresh()
        tid = r.add_comment("1-one", "q", {}, "why?")
        r.add_reply(tid, "I'll change it", changing=True)
        self.assertEqual(r.tally()["changes"], 0)
        r.set_chip(tid, "keep")
        self.assertEqual(r.tally()["changes"], 0)
        r.set_chip(tid, "change")
        self.assertEqual(r.tally()["changes"], 1)

    def test_chip_resolves_the_thread(self):
        r = fresh()
        tid = r.add_comment("1-one", "q", {}, "why?")
        r.set_chip(tid, "keep")
        self.assertTrue(r.snapshot()["threads"][0]["resolved"])

    def test_followup_comment_reopens_the_thread(self):
        r = fresh()
        tid = r.add_comment("1-one", "q", {}, "why?")
        r.set_chip(tid, "keep")
        r.add_comment_to(tid, "actually, no")
        self.assertFalse(r.snapshot()["threads"][0]["resolved"])

    def test_unknown_thread_is_ignored_not_fatal(self):
        r = fresh()
        r.add_reply("nope", "x", changing=False)
        r.set_chip("nope", "keep")
        self.assertEqual(r.snapshot()["threads"], [])


class TestDecisions(unittest.TestCase):
    def test_yes_answers_the_decision(self):
        r = fresh()
        r.answer_decision("d1", "yes", "")
        self.assertEqual(r.tally()["decisions_answered"], 1)

    def test_no_records_the_note_as_a_change(self):
        r = fresh()
        r.answer_decision("d1", "no", "default to automatic")
        self.assertEqual(r.tally()["changes"], 1)
        self.assertEqual(r.snapshot()["decisions"][0]["note"], "default to automatic")

    def test_discuss_opens_a_thread_and_emits_an_event(self):
        r = fresh()
        r.answer_decision("d1", "discuss", "")
        _, evs = r.events_since(0)
        self.assertEqual(evs[0]["type"], "decision_discuss")
        self.assertEqual(len(r.snapshot()["threads"]), 1)

    def test_discuss_does_not_count_as_answered(self):
        r = fresh()
        r.answer_decision("d1", "discuss", "")
        self.assertEqual(r.tally()["decisions_answered"], 0)

    def test_answer_is_changeable(self):
        r = fresh()
        r.answer_decision("d1", "yes", "")
        r.answer_decision("d1", "no", "nope")
        self.assertEqual(r.snapshot()["decisions"][0]["chip"], "no")
        self.assertEqual(r.tally()["decisions_answered"], 1)


class TestSubmit(unittest.TestCase):
    def test_submit_emits_event_and_closes(self):
        r = fresh()
        r.submit("approve")
        _, evs = r.events_since(0)
        self.assertEqual(evs[-1]["type"], "submit")
        self.assertEqual(evs[-1]["verdict"], "approve")
        self.assertTrue(r.closed)

    def test_mutations_after_submit_are_refused(self):
        r = fresh()
        r.submit("approve")
        r.add_comment("1-one", "q", {}, "late")
        self.assertEqual(r.snapshot()["threads"], [])

    def test_invalid_verdict_is_refused(self):
        r = fresh()
        with self.assertRaises(ValueError):
            r.submit("maybe")
        self.assertFalse(r.closed)

    def test_close_from_terminal_marks_state(self):
        r = fresh()
        r.close("terminal")
        self.assertTrue(r.closed)
        self.assertEqual(r.snapshot()["status"], "closed_terminal")


class TestEventCursor(unittest.TestCase):
    def test_since_returns_only_new_events(self):
        r = fresh()
        r.add_comment("1-one", "q", {}, "one")
        cursor, _ = r.events_since(0)
        r.add_comment("1-one", "q", {}, "two")
        c2, evs = r.events_since(cursor)
        self.assertEqual([e["body"] for e in evs], ["two"])
        self.assertEqual(c2, 2)

    def test_seq_is_monotonic(self):
        r = fresh()
        for i in range(3):
            r.add_comment("1-one", "q", {}, str(i))
        _, evs = r.events_since(0)
        self.assertEqual([e["seq"] for e in evs], [1, 2, 3])


class TestTally(unittest.TestCase):
    def test_tally_shape(self):
        r = fresh()
        t = r.tally()
        self.assertEqual(set(t), {"comments", "changes", "decisions_answered",
                                  "decisions_total"})
        self.assertEqual(t["decisions_total"], 1)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m unittest tests.test_state -v`
Expected: FAIL — `No module named 'state'`

- [ ] **Step 3: Implement**

Write `scripts/state.py` satisfying the tests above. Required behaviours, all
pinned by a test:

- `_events` is an append-only list; each entry carries `seq` starting at 1.
- Only `comment`, `decision_discuss`, and `submit` are events Claude sees.
  Claude's own replies are not events — otherwise Claude wakes itself in a loop.
- `set_chip` sets `resolved = True`; `add_comment_to` sets it back to `False`.
- `tally()["changes"]` counts threads chipped `change` plus decisions chipped `no`.
- Any mutation while `closed` is a silent no-op. `submit` validates its verdict
  and raises `ValueError` on anything else.
- `snapshot()` returns `{"status", "title", "path", "doc", "threads",
"decisions", "section_verdicts", "tally"}` and is what both `/state` and
  `review.json` serialise.

- [ ] **Step 4: Run to verify it passes**

Run: `python3 -m unittest tests.test_state -v`
Expected: PASS, 18 tests

- [ ] **Step 5: Commit**

```bash
git add scripts/state.py tests/test_state.py
git commit -m "Add the review state machine and event log"
```

---

### Task 5: HTTP server with long-polling

**Files:**

- Create: `scripts/serve.py`
- Test: `tests/test_serve.py`

**Interfaces:**

- Consumes: `state.Review` from Task 4.
- Produces: `start(review, state_dir, port=7654) -> Server` with attributes
  `.port`, `.url`, and methods `.stop()`, `.wait_closed(timeout)`.
  Task 6 (`marginalia.py`) consumes `start`.

Routes:

| Method | Path              | Caller | Effect                                       |
| ------ | ----------------- | ------ | -------------------------------------------- |
| `GET`  | `/`               | page   | serves `index.html`                          |
| `GET`  | `/state?v=N`      | page   | long-poll; returns snapshot when version > N |
| `POST` | `/comment`        | page   | `{section, quote, anchor, body}` → thread id |
| `POST` | `/thread`         | page   | `{thread, body}` follow-up                   |
| `POST` | `/decision`       | page   | `{id, chip, note}`                           |
| `POST` | `/verdict`        | page   | `{section, verdict}`                         |
| `POST` | `/submit`         | page   | `{verdict}`                                  |
| `GET`  | `/events?since=N` | Claude | long-poll up to 300s                         |
| `POST` | `/reply`          | Claude | `{thread, body, changing}`                   |
| `POST` | `/close`          | Claude | ends the session                             |

Both long-polls block on a single `threading.Condition` and wake on any state
change. This is the mechanism that makes a twenty-minute review cost seven tool
calls, so its timeout behaviour is tested explicitly.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_serve.py
import json, socket, threading, time, unittest, urllib.request, urllib.error
import sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from state import Review
import serve as serve_mod

DOC = {"lede": "L", "sections": [{"slug": "1-one", "title": "One", "number": "1",
                                  "body": "a", "summary": "S"}], "decisions": []}


def post(url, obj):
    req = urllib.request.Request(url, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read() or b"{}")


def get(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


class ServerCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        (pathlib.Path(self.dir) / "index.html").write_text("<h1>page</h1>")
        self.review = Review(doc=DOC, title="T", path="/tmp/s.md", slug="s")
        self.srv = serve_mod.start(self.review, self.dir, port=0)
        self.base = self.srv.url

    def tearDown(self):
        self.srv.stop()


class TestRoutes(ServerCase):
    def test_root_serves_index(self):
        with urllib.request.urlopen(self.base + "/") as r:
            self.assertIn(b"page", r.read())

    def test_comment_creates_thread(self):
        out = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {}, "body": "why?"})
        self.assertIn("thread", out)
        self.assertEqual(len(self.review.snapshot()["threads"]), 1)

    def test_reply_lands_in_thread(self):
        tid = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {}, "body": "why?"})["thread"]
        post(self.base + "/reply", {"thread": tid, "body": "because", "changing": True})
        msgs = self.review.snapshot()["threads"][0]["messages"]
        self.assertEqual(msgs[-1]["author"], "claude")

    def test_submit_closes_review(self):
        post(self.base + "/submit", {"verdict": "approve"})
        self.assertTrue(self.review.closed)

    def test_malformed_json_returns_400_not_a_crash(self):
        req = urllib.request.Request(self.base + "/comment", data=b"{oops",
                                     method="POST")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 400)

    def test_unknown_route_404s(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(self.base + "/nope", timeout=5)
        self.assertEqual(cm.exception.code, 404)


class TestLongPoll(ServerCase):
    def test_events_returns_immediately_when_already_pending(self):
        post(self.base + "/comment",
             {"section": "1-one", "quote": "a", "anchor": {}, "body": "why?"})
        t0 = time.time()
        out = get(self.base + "/events?since=0")
        self.assertLess(time.time() - t0, 1.0)
        self.assertEqual(out["events"][0]["body"], "why?")

    def test_events_blocks_then_wakes_on_new_comment(self):
        got = {}

        def poll():
            got["out"] = get(self.base + "/events?since=0", timeout=10)

        t = threading.Thread(target=poll)
        t.start()
        time.sleep(0.3)
        self.assertFalse(got)
        post(self.base + "/comment",
             {"section": "1-one", "quote": "a", "anchor": {}, "body": "late"})
        t.join(timeout=5)
        self.assertEqual(got["out"]["events"][0]["body"], "late")

    def test_events_times_out_empty(self):
        out = get(self.base + "/events?since=0&max=1", timeout=6)
        self.assertEqual(out["events"], [])
        self.assertEqual(out["cursor"], 0)

    def test_state_poll_wakes_on_reply(self):
        tid = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {}, "body": "q"})["thread"]
        v = get(self.base + "/state?v=0")["version"]
        got = {}

        def poll():
            got["out"] = get(self.base + f"/state?v={v}", timeout=10)

        t = threading.Thread(target=poll)
        t.start()
        time.sleep(0.3)
        post(self.base + "/reply", {"thread": tid, "body": "because", "changing": False})
        t.join(timeout=5)
        self.assertGreater(got["out"]["version"], v)


class TestPersistence(ServerCase):
    def test_review_json_mirrored_on_mutation(self):
        post(self.base + "/comment",
             {"section": "1-one", "quote": "a", "anchor": {}, "body": "why?"})
        time.sleep(0.2)
        data = json.loads((pathlib.Path(self.dir) / "review.json").read_text())
        self.assertEqual(len(data["threads"]), 1)


class TestPortFallback(unittest.TestCase):
    def test_falls_forward_when_port_is_busy(self):
        blocker = socket.socket()
        blocker.bind(("127.0.0.1", 0))
        busy = blocker.getsockname()[1]
        blocker.listen(1)
        d = tempfile.mkdtemp()
        (pathlib.Path(d) / "index.html").write_text("x")
        srv = serve_mod.start(Review(doc=DOC, title="T", path="p", slug="s"), d, port=busy)
        try:
            self.assertNotEqual(srv.port, busy)
        finally:
            srv.stop()
            blocker.close()

    def test_gives_up_after_the_scan_window(self):
        d = tempfile.mkdtemp()
        (pathlib.Path(d) / "index.html").write_text("x")
        with self.assertRaises(OSError):
            serve_mod.start(Review(doc=DOC, title="T", path="p", slug="s"), d,
                            port=1, scan=0)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m unittest tests.test_serve -v`
Expected: FAIL — `No module named 'serve'`

- [ ] **Step 3: Implement**

Write `scripts/serve.py` using `http.server.ThreadingHTTPServer`. Required
behaviours, all pinned by a test:

- `start(review, state_dir, port=7654, scan=20)` tries `port`, `port+1`, …
  `port+scan`; raises `OSError` if none bind. `port=0` binds an ephemeral port
  (used by tests). Returns an object with `.port`, `.url`, `.stop()`,
  `.wait_closed(timeout)`.
- A single `threading.Condition` guards a monotonic `version` integer. Every
  mutating route increments it and calls `notify_all()`.
- `GET /events?since=N` waits on the condition until `review.events_since(N)`
  is non-empty or `max` seconds elapse (default 300, overridable by query param
  so tests do not take five minutes). Returns `{"cursor": int, "events": [...]}`.
- `GET /state?v=N` waits until `version > N`, then returns
  `{"version": int, **review.snapshot()}`.
- Every mutating route writes `review.json` into `state_dir` after mutating,
  via a write-to-temp-then-`os.replace` so a crash cannot leave a half file.
- Bad JSON body → `400`. Unknown path → `404`. Never a traceback to the client
  and never a crashed server: wrap each handler body in try/except and return
  `500` with a JSON error.
- Silence the default `BaseHTTPRequestHandler` request logging — it would spam
  the user's terminal underneath Claude's own output.

- [ ] **Step 4: Run to verify it passes**

Run: `python3 -m unittest tests.test_serve -v`
Expected: PASS, 13 tests

- [ ] **Step 5: Commit**

```bash
git add scripts/serve.py tests/test_serve.py
git commit -m "Add HTTP server with long-polling for page and author"
```

---

### Task 6: Vendor marked.js and build the page

**Files:**

- Create: `scripts/build_page.py`, `assets/marked.min.js`
- Create: `assets/template.html` (shell only — the design lands in Task 7)
- Test: `tests/test_build_page.py`

**Interfaces:**

- Consumes: `doc.split_sections`, `annotations.load/merge`, `assets/anchor.js`.
- Produces: `build(md_path, ann_path, out_path, title=None) -> str` returning
  the written HTML. Task 8 (`marginalia.py`) consumes it.

The template carries three placeholder tokens which `build` replaces:
`/*MARKED*/`, `/*ANCHOR*/`, and `/*DATA*/`. Everything the page needs is
inlined — no CDN, no fetch at load, works from `file://` if the server dies.

- [ ] **Step 1: Vendor marked.js**

```bash
curl -sL https://cdn.jsdelivr.net/npm/marked@15.0.7/marked.min.js -o assets/marked.min.js
test -s assets/marked.min.js && head -c 80 assets/marked.min.js
```

Expected: a non-empty minified file. If the network is unavailable, stop and
report — do not hand-roll a markdown parser as a substitute.

- [ ] **Step 2: Write the failing tests**

````python
# tests/test_build_page.py
import json, pathlib, tempfile, unittest, sys, re
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from build_page import build

MD = """# The source in two registers

Intro paragraph.

## 1. The fidelity contract

Panels never invent facts.

## 2. The provider seam

| Impl | Role |
| --- | --- |
| `FixtureComposer` | Phase 1 default |

```swift
let x = 1
````

"""

ANN = {"lede": "Three things are risky.",
"sections": {"1-the-fidelity-contract": "Facts only."},
"decisions": [{"question": "Default to ask?", "recommendation": "Yes",
"anchor": "1-the-fidelity-contract"}]}

def build_tmp(md=MD, ann=ANN):
d = pathlib.Path(tempfile.mkdtemp())
(d / "spec.md").write_text(md)
(d / "annotations.json").write_text(json.dumps(ann))
out = d / "index.html"
build(str(d / "spec.md"), str(d / "annotations.json"), str(out))
return out.read_text()

class TestBuild(unittest.TestCase):
def test_no_placeholder_tokens_remain(self):
html = build_tmp()
for tok in ("/_MARKED_/", "/_ANCHOR_/", "/_DATA_/"):
self.assertNotIn(tok, html)

    def test_marked_is_inlined_not_linked(self):
        html = build_tmp()
        self.assertNotIn("cdn.jsdelivr", html)
        self.assertNotIn("<script src=", html)

    def test_no_external_requests_of_any_kind(self):
        html = build_tmp()
        self.assertNotRegex(html, r'(src|href)\s*=\s*["\']https?://')

    def test_data_payload_is_valid_json(self):
        html = build_tmp()
        m = re.search(r"window\.MARGINALIA\s*=\s*(\{.*?\});", html, re.S)
        data = json.loads(m.group(1))
        self.assertEqual(data["lede"], "Three things are risky.")
        self.assertEqual(len(data["sections"]), 2)
        self.assertEqual(data["decisions"][0]["id"], "d1")

    def test_section_bodies_survive_as_raw_markdown(self):
        html = build_tmp()
        m = re.search(r"window\.MARGINALIA\s*=\s*(\{.*?\});", html, re.S)
        body = json.loads(m.group(1))["sections"][1]["body"]
        self.assertIn("| Impl | Role |", body)
        self.assertIn("```swift", body)

    def test_title_comes_from_h1(self):
        html = build_tmp()
        m = re.search(r"window\.MARGINALIA\s*=\s*(\{.*?\});", html, re.S)
        self.assertEqual(json.loads(m.group(1))["title"],
                         "The source in two registers")

    def test_builds_with_no_annotations_file(self):
        d = pathlib.Path(tempfile.mkdtemp())
        (d / "spec.md").write_text(MD)
        out = d / "index.html"
        build(str(d / "spec.md"), str(d / "missing.json"), str(out))
        html = out.read_text()
        m = re.search(r"window\.MARGINALIA\s*=\s*(\{.*?\});", html, re.S)
        self.assertEqual(json.loads(m.group(1))["decisions"], [])

    def test_closing_script_tag_in_markdown_is_escaped(self):
        html = build_tmp(md=MD + "\n## 3. Danger\n\nA `</script>` in prose.\n")
        self.assertNotIn("</script> in prose", html)
        self.assertIn("<\\/script>", html)

if **name** == "**main**":
unittest.main()

````

The last test matters more than it looks: a spec that contains `</script>` in a
code block would otherwise terminate the data island and blank the page. Escape
`<` as `<` when serialising.

- [ ] **Step 3: Write the template shell**

Create `assets/template.html` with the three tokens and nothing else of
substance yet:

```html
<meta charset="utf-8" />
<title>Marginalia</title>
<style>/* Task 7 */</style>
<div id="app"></div>
<script>/*MARKED*/</script>
<script type="module">/*ANCHOR*/</script>
<script>window.MARGINALIA = /*DATA*/;</script>
<script type="module">/* Task 7 */</script>
````

- [ ] **Step 4: Run to verify tests fail**

Run: `python3 -m unittest tests.test_build_page -v`
Expected: FAIL — `No module named 'build_page'`

- [ ] **Step 5: Implement the builder**

```python
# scripts/build_page.py
"""Compose spec + annotations + template into a single self-contained page."""
import json, pathlib, re, sys

import doc as doc_mod
import annotations as ann_mod

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "assets"
H1 = re.compile(r"^#\s+(.+?)\s*$", re.M)


def _json_island(obj):
    # `<` is escaped so a `</script>` inside the spec cannot close the island.
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


def build(md_path, ann_path, out_path, title=None):
    md = pathlib.Path(md_path).read_text()
    sections = doc_mod.split_sections(md)
    data = ann_mod.merge(sections, ann_mod.load(ann_path))

    m = H1.search(md)
    data["title"] = title or (m.group(1) if m else pathlib.Path(md_path).stem)
    data["path"] = str(md_path)

    tpl = (ASSETS / "template.html").read_text()
    anchor_js = (ASSETS / "anchor.js").read_text().replace("export ", "")
    html = (tpl
            .replace("/*MARKED*/", (ASSETS / "marked.min.js").read_text())
            .replace("/*ANCHOR*/", anchor_js)
            .replace("/*DATA*/", _json_island(data)))
    pathlib.Path(out_path).write_text(html)
    return html


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2], sys.argv[3])
```

Note `anchor.js` has its `export ` keywords stripped so the same source file is
both a Node ES module for Task 3's tests and an inline classic script here.

- [ ] **Step 6: Run to verify it passes**

Run: `python3 -m unittest tests.test_build_page -v`
Expected: PASS, 8 tests

- [ ] **Step 7: Commit**

```bash
git add scripts/build_page.py assets/template.html assets/marked.min.js tests/test_build_page.py
git commit -m "Compose the page from spec, annotations, and vendored renderer"
```

---

### Task 7: The design — CSS and page interactions

**Files:**

- Modify: `assets/template.html` (the whole thing)
- Test: manual via `/browse`, plus Task 6's tests must keep passing

**Interfaces:**

- Consumes: `window.MARGINALIA`, `makeAnchor`/`resolveAnchor`, `marked`.
- Produces: no module exports; this is the leaf.

This is the task the project is for. Everything in spec §3 is normative. Build
it in this order so the page is reviewable at every step.

- [ ] **Step 1: Palette, type registers, and layout skeleton**

Copy the `:root` custom properties verbatim from spec §3.1. Type registers from
§3.2 — serif body at 17px/1.7 is a deliberate departure from `padawan-no-more`
and must not be "corrected" to sans. Grid from §3.3:
`240px | minmax(0,68ch) | 300px`, `max-width: 1400px`, gap 48px. Under 1200px
collapse to one column with threads inline and the rail as a top bar.

Reference `../padawan-no-more/assets/template.html` for the eyebrow rule,
hairline gradients, and card shadow — match them exactly. Do not copy the
`@font-face` block; there is no webfont here.

- [ ] **Step 2: Render the document**

Loop `window.MARGINALIA.sections`; per section emit the mono eyebrow
(`── N ── TITLE ──`), the serif summary strip in `--well` when `summary` is
non-null and nothing at all when it is null, then `marked.parse(body)`.
Style tables, fenced code on `--code`, and blockquotes. Verify against the real
spec, which uses all three heavily.

- [ ] **Step 3: The rail**

Sticky, 240px: title, decision badge, section list. Scroll-spy via
`IntersectionObserver`; dots fill hollow → half → solid as sections are passed.
Connection dot at the bottom bound to poll success.

- [ ] **Step 4: Open Decisions block**

Under the lede, before section 1. Cards from `decisions`; render nothing when
the array is empty. Chips `Yes, ship it` / `No —` / `Discuss`. `No —` reveals a
one-line input; `Discuss` opens a thread. Answering collapses the card to one
line and decrements the badge. `POST /decision` on every change.

- [ ] **Step 5: Selection commenting**

`selectionchange` → if the range is inside a section body, position a coral pill
at the selection. Click or `c` opens a margin thread with the quote above a
focused textarea. Build the anchor with `makeAnchor` over the section's
`textContent`. `⌘↵` posts to `/comment`. Paint a coral underline over the
resolved range.

- [ ] **Step 6: Margin threads**

Absolutely positioned in the margin column, top-aligned to their anchor, pushed
down to avoid collisions. Hairline connector to the underlined span. Claude's
replies carry `Change it` / `Fine as is` chips wired to `/thread` and the chip
endpoint. Resolved threads collapse to a check. Anchors that fail to resolve
render a `text changed` badge — the honest `null` from Task 3.

- [ ] **Step 7: Verdict bar and live channel**

Sticky bottom bar with the live tally from `snapshot().tally`. `Approve` coral
and primary; `Request changes` quiet until `changes > 0`. Long-poll `/state?v=N`
in a loop, re-render on version bump, show `thinking…` shimmer on a thread
awaiting a reply. On submit, render the end state and stop polling. Keyboard:
`j`/`k`, `c`, `⌘↵`, `a`. Wrap all motion in
`@media (prefers-reduced-motion: no-preference)`.

- [ ] **Step 8: Verify build tests still pass**

Run: `python3 -m unittest tests.test_build_page -v`
Expected: PASS, 8 tests (especially the no-external-requests test)

- [ ] **Step 9: Commit**

```bash
git add assets/template.html
git commit -m "Build the review page: layout, threads, decisions, live channel"
```

---

### Task 8: CLI entry point

**Files:**

- Create: `scripts/marginalia.py`
- Test: `tests/test_cli.py`

**Interfaces:**

- Consumes: everything above.
- Produces: `python3 scripts/marginalia.py open <spec.md> [--annotations f.json] [--no-browser]`
  printing a JSON line `{"url","port","state_dir"}` on stdout. `SKILL.md` consumes this.

`state_dir` is `~/.claude/marginalia/<project-slug>/<spec-slug>/`, where
`project-slug` derives from the spec's git root or parent directory. Starting a
review while another is live shuts the previous one down first, via a
`current.json` pointer file in `~/.claude/marginalia/`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_cli.py
import json, pathlib, subprocess, sys, tempfile, unittest, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "marginalia.py"


def run_open(md, home):
    return json.loads(subprocess.run(
        [sys.executable, str(CLI), "open", str(md), "--no-browser", "--print-and-exit"],
        capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
        check=True).stdout.strip().splitlines()[-1])


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp())
        self.proj = pathlib.Path(tempfile.mkdtemp())
        self.md = self.proj / "2026-08-08-thing-design.md"
        self.md.write_text("# Thing\n\nlede\n\n## 1. One\n\na\n")

    def test_state_dir_is_outside_the_project(self):
        out = run_open(self.md, self.home)
        self.assertNotIn(str(self.proj), out["state_dir"])
        self.assertIn(".claude/marginalia", out["state_dir"])

    def test_index_html_is_written(self):
        out = run_open(self.md, self.home)
        self.assertTrue((pathlib.Path(out["state_dir"]) / "index.html").exists())

    def test_url_matches_port(self):
        out = run_open(self.md, self.home)
        self.assertTrue(out["url"].endswith(str(out["port"])))

    def test_missing_spec_exits_nonzero_with_a_message(self):
        r = subprocess.run([sys.executable, str(CLI), "open", "/nope.md",
                            "--no-browser", "--print-and-exit"],
                           capture_output=True, text=True,
                           env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not found", (r.stderr + r.stdout).lower())


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run to verify it fails**

Run: `python3 -m unittest tests.test_cli -v`
Expected: FAIL — CLI does not exist

- [ ] **Step 3: Implement**

`argparse` with one subcommand `open`. Resolve `state_dir`, call
`build_page.build`, call `serve.start`, write `current.json`, open the browser
with `webbrowser.open` unless `--no-browser`, print the JSON line. With
`--print-and-exit` (tests only) stop the server and exit after printing;
otherwise `wait_closed()` until the review ends.

- [ ] **Step 4: Run to verify it passes**

Run: `python3 -m unittest tests.test_cli -v`
Expected: PASS, 4 tests

- [ ] **Step 5: Full suite green**

Run: `python3 -m unittest discover -s tests -v && node --test "tests/*.test.mjs"`
Expected: all Python tests pass, all 8 Node tests pass

- [ ] **Step 6: Commit**

```bash
git add scripts/marginalia.py tests/test_cli.py
git commit -m "Add the CLI entry point and per-project state directories"
```

---

### Task 9: SKILL.md

**Files:**

- Create: `SKILL.md`

**Interfaces:**

- Consumes: the CLI from Task 8.
- Produces: the skill contract Claude follows.

Frontmatter `description` is what makes the skill fire automatically, so it must
name the trigger moments explicitly. Model it on `padawan-no-more`'s.

- [ ] **Step 1: Write the frontmatter and triggers**

```markdown
---
name: marginalia
description: Use when about to ask the user to review a spec, design doc, or implementation plan — including the superpowers:brainstorming spec-review gate, superpowers:writing-plans output, and before calling ExitPlanMode. Also use when the user asks to review a markdown document in a page, or says "open this for review", "let me mark this up", "review in the margin". Do NOT use when the user has said "skip reviews", "auto-approve everything", or "don't stop for me" this session.
---
```

- [ ] **Step 2: Write the workflow**

Document, in order: generate `annotations.json` per spec §5.6 (lede, per-section
summaries, honest decisions — and the rule that zero real decisions means an
empty array, never padding); run the CLI; print the three-line terminal message
from spec §4.1 including the mute line every time; then enter the wait loop:

```bash
curl -s --max-time 300 "$URL/events?since=$CURSOR"
```

For each `comment` or `decision_discuss` event, read the quoted span in context
and `POST /reply` with `changing` set honestly. Re-poll. Four consecutive empty
polls ends the loop with the idle-timeout message from spec §4.11. On `submit`,
branch on the three verdicts from spec §4.9.

- [ ] **Step 3: Write the failure and mute sections**

Any failure — port scan exhausted, no browser, build error — falls back to the
plain terminal message and proceeds. Muting is session-scoped natural language;
record it and stop opening pages until told otherwise.

- [ ] **Step 4: Commit**

```bash
git add SKILL.md
git commit -m "Add the skill contract: triggers, wait loop, mute, fallback"
```

---

### Task 10: End-to-end against a real spec, with screenshots

**Files:**

- Create: `docs/screenshots/*.png`
- Modify: none

Use the real 334-line spec, because synthetic fixtures will not exercise the
tables, Swift fences, and nine-section rail that this page exists to render.

- [ ] **Step 1: Build against the real spec**

```bash
SPEC=~/Desktop/repos/delightful_note_experience/docs/superpowers/specs/2026-08-07-the-source-in-two-registers-design.md
python3 scripts/marginalia.py open "$SPEC" --no-browser
```

- [ ] **Step 2: Drive it with `/browse`**

Per the user's global instruction, use the gstack `/browse` skill — never the
Chrome MCP tools. Verify each of: the rail lists nine sections; summaries render
under each `##`; the §3 Swift fence and the §3/§4.2 tables render correctly;
selecting text raises the pill; a comment creates a margin thread; `/reply`
makes the reply appear live; chips resolve the thread; the tally updates;
`Approve` produces the end state.

- [ ] **Step 3: Fix what the real document breaks**

Expect problems here — long table cells overflowing 68ch, the `⌘⌥3` glyphs,
nested lists. Fix them in `assets/template.html` and re-verify.

- [ ] **Step 4: Capture screenshots**

Capture at 1440px wide into `docs/screenshots/`: `hero.png` (title, lede,
decisions block), `thread.png` (a live margin thread mid-conversation),
`rail.png` (skim path with the rail), `verdict.png` (the verdict bar with a
non-zero tally). These are the README's centrepiece, so compose them with real
content from the real spec — never lorem.

- [ ] **Step 5: Commit**

```bash
git add docs/screenshots
git commit -m "Verify against a real 334-line spec and capture screenshots"
```

---

### Task 11: README and publish

**Files:**

- Create: `README.md`
- Modify: `.claude-plugin/plugin.json` (version to `1.0.0`)

- [ ] **Step 1: Write the README**

Structure mirroring `padawan-no-more`: centred title block, one-line install
`npx skills add seyonv/marginalia`, then a cold open that shows the _problem_ —
the actual terminal message from spec §1 — immediately followed by `hero.png`.
Then "What it does, exactly", the two paths (skim in a minute / argue for
twenty), the live-reply loop with `thread.png`, how to mute it, how it works
(the long-poll economics from spec §5.3 — this is the interesting engineering
and worth a diagram), and Requirements: Python 3.10+, no dependencies.

Screenshots inline at full width. No AI mentions anywhere.

- [ ] **Step 2: Verify the install path works**

```bash
ln -sfn ~/Desktop/repos/marginalia ~/.claude/skills/marginalia
ls -l ~/.claude/skills/marginalia
```

- [ ] **Step 3: Full suite green one last time**

Run: `python3 -m unittest discover -s tests -v && node --test "tests/*.test.mjs"`
Expected: everything passes

- [ ] **Step 4: Commit and push**

```bash
git add README.md .claude-plugin/plugin.json
git commit -m "Add README and mark 1.0.0"
gh repo create seyonv/marginalia --public --source=. --remote=origin --push
```

---

## Self-Review

**Spec coverage.** §1 problem → Task 11 README cold open. §2 annotate-don't-render
→ Tasks 2, 7.4. §3.1–3.2 palette and type → Task 7.1. §3.3 anatomy → Task 7.1.
§3.4 four components → Tasks 7.2, 7.4, 7.5, 7.6, 7.7. §3.5 aliveness details →
Tasks 7.3, 7.7. §4.1–4.4 trigger, build, open → Tasks 8, 9. §4.5–4.8 skim, deep,
reply, decisions → Tasks 7.4–7.6, verified in Task 10.2. §4.9 three exits →
Tasks 4, 9. §4.11 edge cases → Task 4 (submit/close), Task 5 (port fallback,
persistence), Task 9 (terminal answer, idle timeout, fallback). §5.1 layout →
File Structure. §5.2 single writer → Task 5. §5.3 long-poll economics → Task 5.
§5.4 rendering split → Task 6. §5.5 anchoring → Task 3. §5.6 build contract →
Task 2. §5.7 event shape → Tasks 4, 5. §6 triggers and mute → Task 9. §7 testing
→ every task. §8 publishing → Task 11.

Two gaps found and closed: **§4.10 round two** had no task — the change strip is
genuinely a second feature and is deferred to v1.1 rather than smuggled in, now
recorded below. And **§3.3's sub-1200px collapse** was unassigned; it is now
explicit in Task 7.1.

**Placeholder scan.** No TBDs. Task 4 Step 3 and Task 5 Step 3 describe
behaviour in prose rather than shipping full implementations — deliberate, since
both are pinned by exhaustive tests written first, and both would run to 200+
lines. Every behaviour listed there maps to a named test.

**Type consistency.** `split_sections` → `merge` → `build` chain checked:
`Section` keys (`slug`, `number`, `title`, `body`) are consistent across Tasks 1,
2, 6. `Review` method names in Task 4's interface block match every call site in
Task 5's tests. `makeAnchor`/`resolveAnchor` match between Task 3 and Task 7.5.
One inconsistency found and fixed: Task 4's tests call `add_comment_to` for
follow-ups, which was missing from the interface block and has been added.

## Round two — the change strip (spec §4.10)

Folded into Tasks 2, 7, and 9 rather than deferred. The architecture makes it
small: it is one more annotation block, rendered where the decisions block goes.

**Task 2 addition.** `annotations.json` gains an optional `changes` array:

```json
{
  "changes": [
    {
      "raised": "Why does the composer charge zero?",
      "action": "Made the delay configurable and left the charge at zero.",
      "actioned": true,
      "anchor": "3-the-provider-seam"
    },
    {
      "raised": "Drop the Batch API from Phase 2.",
      "action": "Kept it — batch is the only thing that gets a 4,000-word article under $0.10.",
      "actioned": false,
      "anchor": "7-phasing"
    }
  ]
}
```

Merge validates it exactly as `decisions` is validated: entries without
`raised` are dropped, unknown anchors become `null`, and an empty or absent
array renders nothing. Add these tests to `tests/test_annotations.py`:

```python
def test_changes_pass_through_with_actioned_flag(self):
    d = merge(split_sections(MD), {"changes": [
        {"raised": "R1", "action": "A1", "actioned": True, "anchor": "1-one"}]})
    self.assertTrue(d["changes"][0]["actioned"])
    self.assertEqual(d["changes"][0]["anchor"], "1-one")

def test_change_without_raised_is_dropped(self):
    self.assertEqual(merge(split_sections(MD),
                           {"changes": [{"action": "A"}]})["changes"], [])

def test_actioned_defaults_false_when_absent(self):
    d = merge(split_sections(MD), {"changes": [{"raised": "R", "action": "A"}]})
    self.assertFalse(d["changes"][0]["actioned"])

def test_absent_changes_is_empty_list(self):
    self.assertEqual(merge(split_sections(MD), {})["changes"], [])
```

**Task 7 addition (new step 4b).** When `changes` is non-empty, render the strip
in the decisions block's position and suppress the decisions block — round two
is about what changed, not about re-litigating the original calls. Each row:
the point raised, what was done, and a deep link to the anchor. Actioned rows
carry a `--ok` check; unactioned rows carry a `--warn` dot and read as a
statement of reasoning, not an apology. The rail badge shows `N changes` instead
of `N decisions`.

**Task 9 addition.** On the `changes` verdict, `SKILL.md` directs Claude to
revise the spec, commit, then rebuild with a `changes` array covering **every**
point raised — including the ones it declined, with the reason. Leaving a point
out of the strip is the one failure mode that would make round two useless.

## Deferred to v1.1

- Syntax highlighting, multiple reviewers, review history UI (spec §9).
