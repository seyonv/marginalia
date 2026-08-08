"""The review state machine: threads, decisions, verdicts, and the event log.

Pure and synchronous. No HTTP, no threads, no files — serve.py wraps this and
adds all three. Keeping the rules here is what lets the server stay thin enough
to trust.

Two invariants are load-bearing:

* Claude's replies are not events. If they were, Claude's own reply would wake
  its own long-poll and it would talk to itself forever.
* The user's chip decides what is recorded, never Claude's `changing` claim.
  Claude saying "I'll change it" is reasoning; the chip is the decision.
"""

THREAD_CHIPS = ("change", "keep")
DECISION_CHIPS = ("yes", "no", "discuss")
SECTION_VERDICTS = ("ok", "question", "change")
VERDICTS = ("approve", "approve_notes", "changes")


class Review:
    def __init__(self, doc, title, path, slug):
        self.doc = doc
        self.title = title
        self.path = path
        self.slug = slug
        self.status = "open"
        self._threads = {}
        self._order = []
        self._events = []
        self._section_verdicts = {}
        self._decisions = {
            d["id"]: {**d, "chip": None, "note": "", "thread": None}
            for d in doc.get("decisions") or []
        }
        self._slugs = {s["slug"] for s in doc.get("sections") or []}

    # — event log —————————————————————————————————————————————

    def _emit(self, **payload):
        payload["seq"] = len(self._events) + 1
        self._events.append(payload)

    def events_since(self, n):
        return len(self._events), [e for e in self._events if e["seq"] > n]

    # — threads ———————————————————————————————————————————————

    def _new_thread(self, section, quote, anchor, kind, decision=None):
        tid = f"t{len(self._order) + 1}"
        self._threads[tid] = {
            "id": tid, "section": section, "quote": quote, "anchor": anchor,
            "kind": kind, "decision": decision, "chip": None,
            "resolved": False, "messages": [],
        }
        self._order.append(tid)
        return tid

    def add_comment(self, section, quote, anchor, body):
        if self.closed:
            return None
        tid = self._new_thread(section, quote, anchor, "comment")
        self._threads[tid]["messages"].append({"author": "user", "body": body})
        self._emit(type="comment", thread=tid, section=section,
                   quote=quote, body=body)
        return tid

    def add_comment_to(self, tid, body):
        t = self._threads.get(tid)
        if self.closed or t is None:
            return
        t["messages"].append({"author": "user", "body": body})
        t["resolved"] = False
        t["chip"] = None
        self._emit(type="comment", thread=tid, section=t["section"],
                   quote=t["quote"], body=body)

    def add_reply(self, tid, body, changing):
        t = self._threads.get(tid)
        if self.closed or t is None:
            return
        # Deliberately not an event: see the module docstring.
        t["messages"].append({"author": "claude", "body": body,
                              "changing": bool(changing)})

    def set_chip(self, tid, chip):
        t = self._threads.get(tid)
        if self.closed or t is None or chip not in THREAD_CHIPS:
            return
        t["chip"] = chip
        t["resolved"] = True

    # — decisions —————————————————————————————————————————————

    def answer_decision(self, did, chip, note):
        d = self._decisions.get(did)
        if self.closed or d is None or chip not in DECISION_CHIPS:
            return
        d["chip"] = chip
        d["note"] = note or ""
        if chip == "discuss" and d["thread"] is None:
            tid = self._new_thread(d["anchor"], d["question"], None,
                                   "decision", decision=did)
            d["thread"] = tid
            self._emit(type="decision_discuss", thread=tid, decision=did,
                       section=d["anchor"], quote=d["question"],
                       body=d["question"])

    # — section verdicts ——————————————————————————————————————

    def set_section_verdict(self, slug, verdict):
        if self.closed or slug not in self._slugs:
            return
        if verdict not in SECTION_VERDICTS:
            return
        self._section_verdicts[slug] = verdict

    # — closing ———————————————————————————————————————————————

    @property
    def closed(self):
        return self.status != "open"

    def submit(self, verdict):
        if verdict not in VERDICTS:
            raise ValueError(f"unknown verdict: {verdict!r}")
        if self.closed:
            return
        self.status = verdict
        self._emit(type="submit", verdict=verdict)

    def close(self, reason):
        if self.closed:
            return
        self.status = f"closed_{reason}"
        self._emit(type="close", reason=reason)

    # — projections ————————————————————————————————————————————

    def tally(self):
        changes = sum(1 for t in self._threads.values() if t["chip"] == "change")
        changes += sum(1 for d in self._decisions.values() if d["chip"] == "no")
        return {
            "comments": sum(1 for t in self._threads.values()
                            if t["kind"] == "comment"),
            "changes": changes,
            "decisions_answered": sum(1 for d in self._decisions.values()
                                      if d["chip"] in ("yes", "no")),
            "decisions_total": len(self._decisions),
        }

    def snapshot(self):
        return {
            "status": self.status,
            "title": self.title,
            "path": self.path,
            "doc": self.doc,
            "threads": [self._threads[t] for t in self._order],
            "decisions": [self._decisions[d] for d in self._decisions],
            "section_verdicts": dict(self._section_verdicts),
            "tally": self.tally(),
        }
