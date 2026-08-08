<div align="center">

# Marginalia

**Stop reviewing specs in a pager. Read them in the margin, and argue with them live.**

```bash
npx skills add seyonv/marginalia
```

</div>

---

Here is how a coding agent hands you a 334-line spec today:

> Spec written and committed to `docs/superpowers/specs/2026-08-07-the-source-in-two-registers-design.md.`
>
> Self-review caught three things a fixture provider would otherwise have hidden, now written into Phase 1 explicitly: the on-add toggle **ships defaulting to "ask"** (automatic has to be chosen, so nobody's first month in Phase 2 is a surprise bill), `FixtureComposer` takes a **configurable delay and charges zero** so the queue and the growing state get genuinely exercised rather than skipped past instantly, and `⌘⌥3` gets checked against `HotkeyCollision` before it's bound.
>
> Please review it and tell me if you want changes before I write out the implementation plan.

Three things are wrong with that.

**The review is buried in the message.** The genuinely useful content is the
middle paragraph — three judgment calls a human might reverse. It arrives as
prose, in a terminal, and scrolls away.

**Reviewing means reading 334 lines of markdown in a pager.** There is no skim
path. To find the part you disagree with, you read all of it.

**Engaging costs a context switch.** Reacting to §4.2 means typing a message
that _describes where §4.2 is_, because there is no way to point.

Marginalia replaces that message with this:

![The review page: title, honest lede, and the three open decisions surfaced first](docs/screenshots/hero.png)

## What it does, exactly

It does not just render your markdown. Before opening anything, the agent reads
its own document and writes an **annotation layer** — and that layer is the
whole point.

- **A one-line summary under every section.** Nine of them tell you the whole
  spec. This is the skim path.
- **The open decisions, surfaced first.** Every place the author picked one of
  two defensible options, written as a real question with a recommendation and
  three chips. That buried paragraph becomes the first thing on the page.
- **An honest lede** on what is actually risky, so you know where to spend
  attention.

The rule that makes it work: **if there are no real open decisions, the block
does not render.** A page that always shows three decisions teaches you to
ignore them.

## Two ways through it

**The thirty-second path.** Read three decision cards. `Yes, ship it` on two,
`Discuss` on one. Answered cards collapse to a line and the counter ticks down.
Skim nine section summaries. Approve.

![Answered decisions collapse to a single line and the rail counter decrements](docs/screenshots/decisions.png)

**The deep path.** Select any sentence. A coral pill appears; `c` opens a thread
in the margin with your selection quoted above the box. Type, `⌘↵`.

Within about three seconds the agent answers — in the thread, not the terminal —
and says plainly whether it is changing the spec or defending the choice.

![A live margin thread anchored to the underlined phrase it is about](docs/screenshots/thread.png)

Two chips sit under the reply: `Change it` and `Fine as is`. **Whichever you
press is what gets recorded.** The agent's prose is reasoning; your chip is the
decision. A persuasive reply cannot count itself as your agreement.

## Requesting changes

`Request changes` sends the agent off to revise. Round two opens with a **change
strip** where the decisions were: every point you raised, what was done about
it, and a link to the changed text. Points that were _declined_ are listed too,
with the reason — so you never re-read a document hunting for your own feedback.

## Making it stop

Say so:

> skip reviews · auto-approve everything · don't stop for me on this one

That holds for the rest of the session. `let me review this one` brings it back.

There is no config file and no size threshold, which is deliberate: the terminal
message carries the off-switch on its third line, every time, so it is reachable
at exactly the moment you're annoyed by it.

```
Spec written → docs/superpowers/specs/2026-08-08-….md
Review open  → http://localhost:7654   (3 decisions need you)
              or just tell me here — say "skip reviews" and I'll stop opening these.
```

## How it works

A stdlib-only Python server owns all review state and is the only writer. The
page and the agent both speak HTTP to it, which removes the write race between
them.

```
page   ──▶  POST /comment  /decision  /verdict  /submit
       ◀──  GET  /state              (long-poll)

agent  ──▶  POST /reply  /close
       ◀──  GET  /events?since=N     (long-poll)

server ──▶  review.json               (mirrored on every mutation)
```

The interesting part is why an agent can afford to sit there while you read. A
naive loop of requests would burn a turn every few seconds. Instead the server
**holds the connection open**:

```bash
curl -s --max-time 300 "localhost:7654/events?since=3"
```

That call blocks for up to five minutes and returns the instant you do
something. One request buys five minutes of attentive waiting for effectively
nothing. **A twenty-minute review with three comments costs about seven calls.**

Comment anchors are quote-based — `prefix` / `exact` / `suffix` — not character
offsets, which shatter the moment a spec is revised. Threads survive into round
two, and when a revision genuinely destroys an anchor the thread says
`text changed` rather than silently drifting onto unrelated prose.

## Failure is not allowed to cost you the spec

Port busy, no browser, malformed annotations — every failure degrades to the
plain terminal message and the work continues. A review tool that can block a
spec from shipping is worse than no review tool.

Review state lives in `~/.claude/marginalia/<project>/<spec>/`, never inside your
repo. Nothing to `.gitignore`, no way to commit review chatter by accident. And
the page is fully self-contained: no CDN, no webfont, no network at runtime. If
the server dies, the file still opens from disk read-only.

## Requirements

Python 3.10+. That is the whole list — no pip installs, no npm installs, every
asset vendored.

Node 20+ only if you want to run the JS test suite.

```bash
python3 -m unittest discover -s tests   # 122 tests
node --test "tests/*.test.mjs"          # 12 tests
```

## License

MIT
