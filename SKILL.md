---
name: red-pen
description: Use when about to ask the user to review a spec, design doc, or implementation plan — including the superpowers:brainstorming spec-review gate, superpowers:writing-plans output, and before calling ExitPlanMode. Also use when the user asks to review a markdown document in a page, or says "open this for review", "let me mark this up", "review it in the margin", "red-pen". Do NOT use when the user has said "skip reviews", "auto-approve everything", or "don't stop for me" this session.
---

# Red Pen

Stop handing the user a file path and a paragraph. Render the document as an
annotated page with margin threads, and answer their comments live while they
read.

## Where the scripts are

Every command below uses `$RP`. Set it once per session, first thing:

```bash
RP=~/.claude/skills/red-pen
```

If this skill was loaded from somewhere else, use the **base directory printed
when the skill loaded** instead. Verify before relying on it:

```bash
test -f "$RP/scripts/redpen.py" && echo ok
```

If that fails, do not hunt for it — fall back to the plain terminal message
(see **When it fails**).

## When this fires

1. **The spec-review gate** in `superpowers:brainstorming` — instead of
   "please review it and tell me if you want changes", open the page.
2. **Plan review** — `superpowers:writing-plans` output, or anything under
   `docs/superpowers/plans/`.
3. **Before `ExitPlanMode`** — build the page, take the review, then exit plan
   mode with the _revised_ plan.
4. **On request** — `/red-pen <file>`, or any document the user asks to mark up.

## Muting

Session-scoped and spoken. If the user says **"skip reviews"**,
**"auto-approve everything"**, **"don't stop for me"**, or similar: stop opening
pages for the rest of the session and just proceed. **"let me review this one"**
turns it back on.

There is no config file and no size threshold — this is deliberate. The mute
line in the terminal output below is how the user discovers the off-switch.

## Step 1 — Write the annotations

Read your own document and write `annotations.json`. This is the whole value of
the skill; a page without it is just a prettier pager.

```json
{
  "lede": "One honest paragraph on what is actually risky here.",
  "sections": {
    "<slug>": "One line saying what this section decides."
  },
  "decisions": [
    {
      "question": "Should the on-add toggle ship defaulting to \"ask\"?",
      "recommendation": "Yes — automatic has to be chosen, so nobody's first month in Phase 2 is a surprise bill.",
      "anchor": "<slug>"
    }
  ]
}
```

Slugs come from each `##` heading: lowercased, punctuation collapsed to `-`.
`## 4. The pipeline` → `4-the-pipeline`. To check them:

```bash
python3 -c "import sys;sys.path.insert(0,'$RP/scripts');import doc;print([s['slug'] for s in doc.split_sections(open('SPEC').read())])"
```

**Rules that matter:**

- **Every section gets a summary.** Nine one-liners are the skim path; a gap in
  them is a gap in the review.
- **Open decisions must be true.** A decision is a place you picked one of two
  defensible options. If there genuinely aren't any, write `"decisions": []` and
  the block won't render. Never pad it — a block that always shows three
  decisions teaches the user to ignore it, which costs you the one mechanism
  that makes review fast.
- **Write the question as a question**, with your actual recommendation and the
  reason. "Should X default to Y?" not "The X default".

## Step 2 — Open it

```bash
python3 "$RP/scripts/redpen.py" open <spec.md> --annotations <annotations.json>
```

It prints one JSON line — `{"url", "port", "state_dir"}` — then blocks until the
review is submitted. Run it in the background and capture the line.

Then print exactly three lines to the user, **including the mute line every
time**:

```
Spec written → docs/superpowers/specs/2026-08-08-….md
Review open  → http://localhost:7654   (3 decisions need you)
              or just tell me here — say "skip reviews" and I'll stop opening these.
```

## Step 3 — Wait, and answer

```bash
curl -s --max-time 300 "$URL/events?since=$CURSOR"
```

This blocks for up to five minutes and returns the moment the user does
something. **Do not poll in a tight loop** — the long-poll is what makes a
twenty-minute review cost about seven tool calls instead of hundreds.

Returns `{"cursor": N, "events": [...]}`. Handle each event:

| `type`             | Do this                                                         |
| ------------------ | --------------------------------------------------------------- |
| `comment`          | Read the `quote` in its surrounding context, then `POST /reply` |
| `decision_discuss` | Same, for a decision the user wants to talk through             |
| `submit`           | Stop polling and branch on the verdict (Step 4)                 |

```bash
curl -s -X POST "$URL/reply" -H 'Content-Type: application/json' \
  -d '{"thread":"t1","body":"…","changing":true}'
```

Set `changing` honestly: `true` if you are going to change the spec, `false` if
you are defending the choice. Say which one in the reply text too. The user's
chip is what actually gets recorded — your claim never counts as their
agreement — so a defence costs nothing and a false promise costs trust.

Re-issue the long-poll after each reply, with the new cursor.

**Idle timeout.** After four consecutive empty polls (~20 minutes), stop and
print one line:

> Not watching any more — your review still saves, just say "check the review"
> when you're done.

Never die silently; the user must know the page went quiet.

## Step 4 — The verdict

| Verdict         | Do this                                                         |
| --------------- | --------------------------------------------------------------- |
| `approve`       | Proceed to `superpowers:writing-plans`                          |
| `approve_notes` | Carry every comment into the plan as a constraint, then proceed |
| `changes`       | Revise the spec, commit, and rebuild for round two (Step 5)     |

## Step 5 — Round two

Revise the spec, commit it, then rebuild with a `changes` array. It renders in
place of the decisions block.

```json
{
  "changes": [
    {
      "raised": "Why does the composer charge zero?",
      "action": "Made the delay configurable; the charge stays zero.",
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

**Every point the user raised goes in the strip, including the ones you
declined, with the reason.** Leaving a point out is the one failure that makes
round two useless — the user re-reads the whole document hunting for their own
feedback.

## If the user answers in the terminal instead

Take their answer, and close the page so it stops claiming to be live:

```bash
python3 "$RP/scripts/redpen.py" close --reason terminal
```

## When it fails

Port scan exhausted, no browser, malformed spec — **print the plain terminal
message and carry on**. A review tool that can block a spec from shipping is
worse than no review tool. Never retry more than once, and never make the user
debug it.

## Notes

- Only one review is live at a time; opening a new one closes the old one.
- State lives in `~/.claude/red-pen/<project>/<spec>/`, never in the user's
  repo. Nothing to `.gitignore`.
- The page is self-contained. If the server dies the file still renders from
  disk, read-only.
