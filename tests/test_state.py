"""The review state machine.

Two rules here carry most of the weight and both are easy to get wrong:

1. Claude's own replies must NOT be events, or Claude wakes itself in a loop.
2. The user's chip is what gets recorded, never Claude's claim in its reply.
   A persuasive reply must not be able to count itself as agreement.
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from state import Review  # noqa: E402

DOC = {
    "lede": "L",
    "sections": [{"slug": "1-one", "title": "One", "number": "1",
                  "body": "a", "summary": "S"}],
    "decisions": [{"id": "d1", "question": "Q?", "recommendation": "R",
                   "anchor": "1-one"}],
    "changes": [],
}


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
        self.assertEqual(evs[0]["quote"], "quoted")

    def test_reply_is_not_an_event(self):
        r = fresh()
        tid = r.add_comment("1-one", "q", {}, "why?")
        r.add_reply(tid, "because X", changing=False)
        _, evs = r.events_since(0)
        self.assertEqual([e["type"] for e in evs], ["comment"])

    def test_reply_lands_in_the_thread(self):
        r = fresh()
        tid = r.add_comment("1-one", "q", {}, "why?")
        r.add_reply(tid, "because X", changing=False)
        msgs = r.snapshot()["threads"][0]["messages"]
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[1]["author"], "claude")
        self.assertFalse(msgs[1]["changing"])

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

    def test_followup_comment_reopens_and_is_an_event(self):
        r = fresh()
        tid = r.add_comment("1-one", "q", {}, "why?")
        r.set_chip(tid, "keep")
        r.add_comment_to(tid, "actually, no")
        self.assertFalse(r.snapshot()["threads"][0]["resolved"])
        _, evs = r.events_since(1)
        self.assertEqual(evs[-1]["body"], "actually, no")

    def test_invalid_chip_is_ignored(self):
        r = fresh()
        tid = r.add_comment("1-one", "q", {}, "why?")
        r.set_chip(tid, "maybe")
        self.assertIsNone(r.snapshot()["threads"][0]["chip"])

    def test_unknown_thread_is_ignored_not_fatal(self):
        r = fresh()
        r.add_reply("nope", "x", changing=False)
        r.set_chip("nope", "keep")
        r.add_comment_to("nope", "x")
        self.assertEqual(r.snapshot()["threads"], [])

    def test_comment_count_in_tally(self):
        r = fresh()
        r.add_comment("1-one", "q", {}, "one")
        r.add_comment("1-one", "q", {}, "two")
        self.assertEqual(r.tally()["comments"], 2)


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
        self.assertEqual(evs[0]["decision"], "d1")
        self.assertEqual(len(r.snapshot()["threads"]), 1)

    def test_discuss_does_not_count_as_answered(self):
        r = fresh()
        r.answer_decision("d1", "discuss", "")
        self.assertEqual(r.tally()["decisions_answered"], 0)

    def test_discuss_twice_does_not_open_two_threads(self):
        r = fresh()
        r.answer_decision("d1", "discuss", "")
        r.answer_decision("d1", "discuss", "")
        self.assertEqual(len(r.snapshot()["threads"]), 1)

    def test_answer_is_changeable(self):
        r = fresh()
        r.answer_decision("d1", "yes", "")
        r.answer_decision("d1", "no", "nope")
        self.assertEqual(r.snapshot()["decisions"][0]["chip"], "no")
        self.assertEqual(r.tally()["decisions_answered"], 1)
        self.assertEqual(r.tally()["changes"], 1)

    def test_switching_from_no_back_to_yes_clears_the_change(self):
        r = fresh()
        r.answer_decision("d1", "no", "nope")
        r.answer_decision("d1", "yes", "")
        self.assertEqual(r.tally()["changes"], 0)

    def test_unknown_decision_is_ignored(self):
        r = fresh()
        r.answer_decision("d99", "yes", "")
        self.assertEqual(r.tally()["decisions_answered"], 0)

    def test_invalid_chip_is_ignored(self):
        r = fresh()
        r.answer_decision("d1", "sure", "")
        self.assertEqual(r.tally()["decisions_answered"], 0)


class TestSectionVerdicts(unittest.TestCase):
    def test_set_and_read(self):
        r = fresh()
        r.set_section_verdict("1-one", "ok")
        self.assertEqual(r.snapshot()["section_verdicts"]["1-one"], "ok")

    def test_unknown_section_is_ignored(self):
        r = fresh()
        r.set_section_verdict("ghost", "ok")
        self.assertEqual(r.snapshot()["section_verdicts"], {})

    def test_invalid_verdict_is_ignored(self):
        r = fresh()
        r.set_section_verdict("1-one", "meh")
        self.assertEqual(r.snapshot()["section_verdicts"], {})


class TestSubmit(unittest.TestCase):
    def test_submit_emits_event_and_closes(self):
        r = fresh()
        r.submit("approve")
        _, evs = r.events_since(0)
        self.assertEqual(evs[-1]["type"], "submit")
        self.assertEqual(evs[-1]["verdict"], "approve")
        self.assertTrue(r.closed)
        self.assertEqual(r.snapshot()["status"], "approve")

    def test_all_three_verdicts_are_accepted(self):
        for v in ("approve", "approve_notes", "changes"):
            r = fresh()
            r.submit(v)
            self.assertEqual(r.snapshot()["status"], v)

    def test_mutations_after_submit_are_refused(self):
        r = fresh()
        r.submit("approve")
        r.add_comment("1-one", "q", {}, "late")
        r.answer_decision("d1", "yes", "")
        self.assertEqual(r.snapshot()["threads"], [])
        self.assertEqual(r.tally()["decisions_answered"], 0)

    def test_invalid_verdict_is_refused(self):
        r = fresh()
        with self.assertRaises(ValueError):
            r.submit("maybe")
        self.assertFalse(r.closed)

    def test_double_submit_is_a_noop(self):
        r = fresh()
        r.submit("approve")
        r.submit("changes")
        self.assertEqual(r.snapshot()["status"], "approve")

    def test_close_from_terminal_marks_state(self):
        r = fresh()
        r.close("terminal")
        self.assertTrue(r.closed)
        self.assertEqual(r.snapshot()["status"], "closed_terminal")

    def test_close_stale_marks_state(self):
        r = fresh()
        r.close("stale")
        self.assertEqual(r.snapshot()["status"], "closed_stale")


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

    def test_cursor_beyond_the_end_returns_nothing(self):
        r = fresh()
        r.add_comment("1-one", "q", {}, "one")
        cursor, evs = r.events_since(99)
        self.assertEqual(evs, [])
        self.assertEqual(cursor, 1)


class TestSnapshot(unittest.TestCase):
    def test_snapshot_shape(self):
        keys = set(fresh().snapshot())
        self.assertEqual(keys, {"status", "title", "path", "doc", "threads",
                                "decisions", "section_verdicts", "tally"})

    def test_tally_shape(self):
        t = fresh().tally()
        self.assertEqual(set(t), {"comments", "changes", "decisions_answered",
                                  "decisions_total"})
        self.assertEqual(t["decisions_total"], 1)

    def test_snapshot_is_json_serialisable(self):
        import json
        r = fresh()
        tid = r.add_comment("1-one", "q", {"exact": "q"}, "why?")
        r.add_reply(tid, "because", changing=True)
        r.set_chip(tid, "change")
        json.dumps(r.snapshot())


if __name__ == "__main__":
    unittest.main()
