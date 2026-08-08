# Marginalia — reviewing a spec in the margin, not the terminal

A skill that turns "please review this and tell me if you want changes" into a
live, beautiful page you can skim in a minute or argue with for twenty.

## 1. The problem, precisely

When Claude finishes a spec today, the handoff looks like this:

> Spec written and committed to `docs/superpowers/specs/2026-08-07-the-source-in-two-registers-design.md.`
>
> Self-review caught three things a fixture provider would otherwise have hidden, now written into Phase 1 explicitly: the on-add toggle **ships defaulting to "ask"**, `FixtureComposer` takes a **configurable delay and charges zero**, and `⌘⌥3` gets checked against `HotkeyCollision` before it's bound.
>
> Please review it and tell me if you want changes before I write out the implementation plan.

Three things are wrong with it.

**The review is buried in the message, not the document.** The genuinely
useful content above is the middle paragraph — three judgment calls Claude
made that a human might reverse. They arrive as prose, in a terminal, where
they scroll away.

**Reviewing means reading 334 lines of markdown in a pager.** There is no
skim path. To find the part you disagree with, you read all of it.

**Engaging costs a context switch.** Reacting to §4.2 means typing a message
that describes where §4.2 is, because there is no way to point.

Marginalia fixes all three by rendering the spec as an annotated document with
margin threads, and by holding a live channel open so a comment gets answered
in about three seconds.

## 2. The load-bearing decision: annotate, don't just render

A prettier markdown viewer is not worth building. The whole value is in the
**annotation layer** Claude generates at build time:

| Artifact            | What it is                                                                   | Why it earns its place                                                                 |
| ------------------- | ---------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| **Section summary** | One serif line under each `##`                                               | Nine of them tell you the whole spec. This is the skim path.                           |
| **Open decision**   | A judgment call written as a question, with a recommendation and three chips | This _is_ the review. It surfaces the buried paragraph as the first thing on the page. |
| **Honest lede**     | One paragraph in Claude's voice on what is actually risky                    | Sets where to spend attention.                                                         |

**Constraint: open decisions must be true.** If Claude cannot name a real
judgment call, the block does not render. Fabricated uncertainty destroys the
mechanism, because the block's entire value is that its contents are genuine
places the author is unsure. A page that always shows three decisions teaches
the reader to ignore them.

## 3. Visual system

Inherited from `padawan-no-more`, with the Star Wars register removed.

### 3.1 Palette

```
--bg      #faf9f5   paper          --coral   #c96442   accent
--panel   #ffffff   cards          --ink     #141413   text
--well    #f1efe7   summary strips --ink2    #5e5d59   secondary
--line    #e7e4d9   hairlines      --ink3    #9a988f   tertiary
--ok      #3d8b54   --no      #bf4636   --warn    #a87b16
--code    #1f1e1b   code block ground, --code-ink #d6d3c8
```

### 3.2 Three type registers

Each does one job, and the separation is what keeps the page from reading as a
dashboard.

| Register  | Family                               | Used for                                                |
| --------- | ------------------------------------ | ------------------------------------------------------- |
| **Serif** | Iowan Old Style → Palatino → Georgia | H1, section summaries, body prose at 17px/1.7           |
| **Mono**  | ui-monospace → SF Mono → Menlo       | Eyebrows, section numbers, labels, metadata, code       |
| **Sans**  | system                               | Chrome only — buttons, rail, comment boxes, verdict bar |

Serif body is a deliberate departure from `padawan-no-more`, which uses sans.
That page is a dashboard of stat tiles; this one is a document. Long-form prose
skims better in serif, and the choice signals _read me_ rather than _operate me_.

The custom display webfont is dropped entirely. Eyebrows carry the aesthetic:
11px mono, uppercase, `0.28em` tracking, `--ink3`, with a hairline gradient rule.

### 3.3 Anatomy

Three columns, `max-width: 1400px`.

```
 ▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁  ← scroll progress, coral hairline
┌─────────────┬──────────────────────────────┬────────────────┐
│ RAIL 240px  │  DOCUMENT  68ch              │  MARGIN 300px  │
│ sticky      │                              │                │
│ ◆ title     │  SPEC · 08 AUG · project     │                │
│             │  H1 in serif                 │                │
│ ⚑ OPEN      │  honest lede                 │                │
│   DECISIONS │  ┏━━━━━━━━━━━━━━━━━━━━━━━━┓  │                │
│   ┌───────┐ │  ┃ ⚑ 3 OPEN DECISIONS     ┃  │                │
│   │  3    │ │  ┃ ① … ② … ③ …            ┃  │                │
│   └───────┘ │  ┗━━━━━━━━━━━━━━━━━━━━━━━━┛  │                │
│ SECTIONS    │                              │                │
│ ●1 fidelity │  ── 1 ── THE FIDELITY ────   │                │
│ ●2 no HTML  │  ┌────────────────────────┐  │                │
│ ◐3 provider │  │ one-line summary       │  │  ┌──────────┐  │
│ ○4 pipeline │  └────────────────────────┘  │  │ you      │  │
│ ○5 …        │                              │──│ ┈┈┈┈┈┈┈┈ │  │
│ ─────────   │  Prose. A commented span     │  │ claude   │  │
│ ● live      │  carries a coral underline▔▔ │  └──────────┘  │
│             │  ✓ ? ✕  ← section verdict    │                │
└─────────────┴──────────────────────────────┴────────────────┘
┌──────────────────────────────────────────────────────────────┐
│ 2 comments · 1 change · 2 of 3 decisions   [Request changes] │  ← sticky
│                                             [ Approve  ⏎ ]   │
└──────────────────────────────────────────────────────────────┘
```

Below 1200px the margin column collapses: threads render inline beneath the
paragraph they annotate, and the rail becomes a collapsed top bar.

### 3.4 The four components that carry the design

**Open Decisions block.** Directly under the lede, before section 1. Each
decision states the question, Claude's recommendation, and three chips:
`Yes, ship it` / `No —` / `Discuss`. Answering collapses the card to a single
line and decrements the rail badge. `No —` reveals a one-line input. `Discuss`
opens a margin thread.

**Section summary strip.** Under every `##`, a serif line in a `--well` tinted
block. Authored by Claude, not extracted from the first sentence.

**Selection comment.** Select text → a coral pill fades in at the selection →
click, or press `c` → a margin thread opens with the selection quoted above a
focused textarea. The span takes a soft coral underline that persists.
Text-level anchoring, not section-level, is what makes this feel like reviewing
a document rather than filling in a form.

**Verdict bar.** Sticky, bottom, always visible. Live tally on the left so the
shape of the pending submission is never a surprise. `Approve` is coral and
primary. `Request changes` stays quiet until at least one change is logged,
then warms to `--warn`.

### 3.5 Details that decide whether it feels alive

- Scroll-spy drives the rail; section dots fill hollow → half → solid as passed
- `thinking…` shimmer in a thread while Claude composes
- Connection dot: `live` / `reconnecting` / `offline`, so liveness is never ambiguous
- Keyboard: `j`/`k` sections, `c` comment on selection, `⌘↵` submit, `a` approve
- `prefers-reduced-motion` honoured throughout
- Tables, fenced code, and blockquotes all get real treatment; specs use all three heavily

## 4. The interaction, end to end

### 4.1 Trigger

Claude finishes a spec. The terminal gets three lines, and nothing else:

```
Spec written → docs/superpowers/specs/2026-08-08-….md
Review open  → http://localhost:7654   (3 decisions need you)
              or just tell me here — say "skip reviews" and I'll stop opening these.
```

The mute line renders every time. Because muting is session-scoped natural
language with no persisted config, Claude cannot know the user does not want a
page _before_ opening the first one. Putting the off-switch directly under the
URL places it exactly where the user will be looking at the moment it is wanted.

### 4.2 Build

Before opening anything, Claude reads its own spec and generates the annotation
layer of §2. Then `build_page.py` splits the markdown and renders the page.

### 4.3 Open

Server binds the first free port from 7654. Browser opens. Focus starts in the
document. No splash, no modal, no onboarding. The page is the product.

### 4.4 First ten seconds

Title, honest lede, Open Decisions block, rail showing section count and a
decision badge. The reader knows the shape of the document without having read
a word of the spec.

### 4.5 The skim path

Read three decision cards. `Yes, ship it` on two, `Discuss` on one. Scroll the
section summaries. Approve. Under a minute.

### 4.6 The deep path

Select a sentence in §4.2. Coral pill appears. `c` opens a thread with the
selection quoted. Type, `⌘↵`. Thread posts, span underlines, tally increments.

### 4.7 The live reply

Within ~3s a `thinking…` shimmer appears, then Claude's reply lands in the
thread. The reply must state plainly whether the spec is changing or the choice
is being defended. Two chips sit beneath it: `Change it` / `Fine as is`.

**The chip is what gets recorded, not the prose.** Claude's reply is reasoning;
the user's chip is the decision. This prevents a persuasive reply from being
mistaken for agreement. The user may also keep typing for another round.
Resolved threads collapse to a check in the margin.

### 4.8 Decisions and section verdicts

`Discuss` on a decision opens a thread identically. Each section carries an
optional `✓ / ? / ✕` which drives the rail dots, making visible at a glance
which sections the reader has actually formed an opinion about.

### 4.9 Submitting — three exits

| Exit                   | Effect                                                                                         |
| ---------------------- | ---------------------------------------------------------------------------------------------- |
| **Approve**            | Server shuts down, page settles into an approved end state, Claude proceeds to `writing-plans` |
| **Approve with notes** | Comments recorded as constraints carried into the plan. No second round.                       |
| **Request changes**    | Claude revises the spec, commits, rebuilds the page as **v2**                                  |

### 4.10 Round two

Identical, with a **change strip** in place of the decisions block: every point
raised, what was done about it, and a link to the changed text. Points that were
_not_ actioned are listed too, with the reason. The reader never re-reads a
document hunting for their own feedback.

### 4.11 Edge cases

| Situation                            | Behaviour                                                                                                                                                         |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Tab reloaded                         | Full state restores from the server, which is authoritative                                                                                                       |
| Tab closed                           | Server stays up, state safe; reopening the URL continues                                                                                                          |
| User answers in the terminal instead | Claude takes it, shuts the server down, page flips to a `closed from terminal` state so it never lies about being live                                            |
| 20 minutes idle                      | Claude stops polling and prints one line: _"Not watching any more — your review still saves, just say 'check the review' when you're done."_ Never a silent death |
| User never returns                   | Nothing lost; review file persists and a later session can resume it                                                                                              |
| Port unavailable / no browser        | Immediate fallback to the plain terminal message. **The skill never blocks the work because a port was busy.**                                                    |
| Second review while one is live      | Prior server shut down and its page marked stale first. One live review at a time.                                                                                |

## 5. Architecture

### 5.1 Repo layout

```
~/Desktop/repos/marginalia/
  SKILL.md                   trigger + workflow instructions for Claude
  README.md                  npx skills add seyonv/marginalia
  LICENSE                    MIT
  .claude-plugin/
    plugin.json
    marketplace.json
  scripts/
    serve.py                 stdlib-only server, no pip deps
    build_page.py            splits the doc, injects annotations
  assets/
    template.html            the design
    marked.min.js            vendored markdown renderer
  tests/
```

Review state lives in `~/.claude/marginalia/<project>/<slug>/`, never inside the
user's repo — no `.gitignore` to edit, no risk of committing review chatter.

### 5.2 The server is the only writer

Both the page and Claude speak HTTP to the server. Neither touches the state
file. This removes the write-race outright.

```
page   ──▶  POST /comment  /decision  /verdict  /submit
       ◀──  GET  /state              (long-poll)

claude ──▶  POST /reply  /close
       ◀──  GET  /events?since=N     (long-poll)

server ──▶  review.json               (mirrored on every mutation, for restore)
```

### 5.3 Why the polling stays cheap

A naive loop of `curl` calls would burn a turn every few seconds and make a
twenty-minute review absurdly expensive. Instead the server **holds the
connection open**:

```bash
curl -s --max-time 300 "localhost:7654/events?since=3"
```

The call blocks up to five minutes and returns the instant something happens.
One Bash call buys five minutes of attentive waiting for effectively zero
tokens. A twenty-minute review with three comments costs roughly seven calls.
Four consecutive empty polls constitutes the twenty-minute idle timeout.

### 5.4 Rendering split

Python splits the markdown on `##` into sections and attaches anchors,
summaries, and decisions. The browser renders each section body with a vendored
`marked.js`. This avoids both a pip dependency and a hand-rolled markdown parser
that would get tables and Swift fences subtly wrong.

No syntax highlighter in v1. Good mono typography on the dark `--code` ground is
sufficient.

### 5.5 Comment anchoring

Quote-based fuzzy matching — `prefix` / `exact` / `suffix` — not character
offsets, which shatter on revision. Threads survive into round two. When a
revision destroys an anchor, the thread renders as `text changed` in the margin,
which is precisely the signal the reader wants.

### 5.6 The build contract

Claude does not template HTML. It writes one file — `annotations.json` — next to
the spec in the state directory, and `build_page.py` does the rest. This keeps
the model's job to authoring judgement, and the builder's job to layout.

```json
{
  "lede": "One honest paragraph on what is actually risky here.",
  "sections": {
    "4-the-pipeline": "Extraction is local and free; generation batches."
  },
  "decisions": [
    {
      "id": "d1",
      "question": "Should the on-add toggle ship defaulting to \"ask\"?",
      "recommendation": "Yes — automatic has to be chosen, so nobody's first month in Phase 2 is a surprise bill.",
      "anchor": "7-phasing"
    }
  ]
}
```

`sections` keys are the slugs `build_page.py` derives from each `##`. A missing
key renders the section with no summary strip rather than failing the build —
one absent summary must never cost the reader the whole page. `decisions` may be
empty, in which case the block does not render, per §2.

### 5.7 Event shape

`GET /events?since=N` returns a monotonic log. Claude replies to `comment` and
`decision_discuss`; `verdict` and `submit` end the loop.

```json
{
  "cursor": 4,
  "events": [
    {
      "seq": 4,
      "type": "comment",
      "thread": "t3",
      "section": "4-the-pipeline",
      "quote": "charges zero so the queue is genuinely exercised",
      "body": "Why zero rather than a token cost?"
    }
  ]
}
```

`POST /reply` carries `{ "thread": "t3", "body": "…", "changing": true }`.
`changing` drives whether the reply is framed as a commitment or a defence, and
it is Claude's claim — the user's chip in §4.7 is what actually gets recorded.

## 6. Triggers and muting

Three automatic trigger points, claimed in `SKILL.md`'s `description` so the
skill fires without being asked:

- The `superpowers:brainstorming` spec-review gate — the core case
- `superpowers:writing-plans` output, and anything under `docs/superpowers/plans/`
- Before `ExitPlanMode` — build the page, take the review, then exit plan mode
  with the **revised** plan

Plus `/marginalia <file>` for any document on demand.

**Muting is session-scoped natural language only.** `skip reviews` /
`auto-approve everything` stops the pages; `let me review this one` restores
them. No config file, no page button, no size threshold.

**Known consequence, accepted deliberately:** `ExitPlanMode` is by far the
highest-frequency trigger, so a three-step plan currently receives the same
ceremony as a 334-line spec. A size gate was considered and declined in favour
of discovering the right threshold through use. The mitigation is that the
threshold, if wanted later, is a one-line change in `SKILL.md`.

## 7. Testing

Python unit tests:

- Section splitting on `##`, including specs with `###` subsections, tables, and fenced code containing `#`
- Annotation injection, including the zero-decisions case where the block must not render
- Anchor round-trip through a revision: survives edits nearby, reports `text changed` when the quote is destroyed
- Server state machine: comment → reply → chip → resolved
- Long-poll returns immediately on event, and times out at the boundary
- Port fallback when 7654 is bound
- Stale-review shutdown when a second review starts

Golden-file test on `build_page` output.

End-to-end: build the page from
`delightful_note_experience/docs/superpowers/specs/2026-08-07-the-source-in-two-registers-design.md`
and drive it through `/browse` to verify rendering and the full comment → reply
→ verdict flow.

## 8. Publishing

Mirrors `padawan-no-more`:

- `README.md` opening with `npx skills add seyonv/marginalia`
- MIT `LICENSE`
- `.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`
- Symlinked to `~/.claude/skills/marginalia` for local use

## 9. Out of scope for v1

- Syntax highlighting in code blocks
- Multiple simultaneous reviewers
- Persisted cross-session review history or a review archive UI
- Diff rendering between spec v1 and v2 (round two uses the change strip, not a diff)
- Any hosted or non-localhost deployment
