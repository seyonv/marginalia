"""The HTTP layer: routes, long-polling, persistence, port fallback.

The long-poll tests are the important ones. A /events call that returns
immediately instead of blocking turns a twenty-minute review from seven tool
calls into hundreds, and nothing else in the test suite would notice.
"""
import json
import pathlib
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from state import Review  # noqa: E402
import serve as serve_mod  # noqa: E402

DOC = {
    "lede": "L",
    "sections": [{"slug": "1-one", "title": "One", "number": "1",
                  "body": "a", "summary": "S"}],
    "decisions": [{"id": "d1", "question": "Q?", "recommendation": "R",
                   "anchor": "1-one"}],
    "changes": [],
}


def post(url, obj, timeout=5):
    req = urllib.request.Request(
        url, data=json.dumps(obj).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def get(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def make_dir():
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "index.html").write_text("<h1>page</h1>")
    return d


class ServerCase(unittest.TestCase):
    def setUp(self):
        self.dir = make_dir()
        self.review = Review(doc=DOC, title="T", path="/tmp/s.md", slug="s")
        self.srv = serve_mod.start(self.review, str(self.dir), port=0)
        self.base = self.srv.url

    def tearDown(self):
        self.srv.stop()


class TestRoutes(ServerCase):
    def test_root_serves_index(self):
        with urllib.request.urlopen(self.base + "/", timeout=5) as r:
            self.assertIn(b"page", r.read())

    def test_comment_creates_thread(self):
        out = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {}, "body": "why?"})
        self.assertIn("thread", out)
        self.assertEqual(len(self.review.snapshot()["threads"]), 1)

    def test_thread_followup(self):
        tid = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {},
                    "body": "why?"})["thread"]
        post(self.base + "/thread", {"thread": tid, "body": "more"})
        self.assertEqual(len(self.review.snapshot()["threads"][0]["messages"]), 2)

    def test_reply_lands_in_thread(self):
        tid = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {},
                    "body": "why?"})["thread"]
        post(self.base + "/reply",
             {"thread": tid, "body": "because", "changing": True})
        msgs = self.review.snapshot()["threads"][0]["messages"]
        self.assertEqual(msgs[-1]["author"], "claude")

    def test_chip_endpoint(self):
        tid = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {},
                    "body": "why?"})["thread"]
        post(self.base + "/chip", {"thread": tid, "chip": "change"})
        self.assertEqual(self.review.tally()["changes"], 1)

    def test_decision_endpoint(self):
        post(self.base + "/decision", {"id": "d1", "chip": "yes", "note": ""})
        self.assertEqual(self.review.tally()["decisions_answered"], 1)

    def test_section_verdict_endpoint(self):
        post(self.base + "/verdict", {"section": "1-one", "verdict": "ok"})
        self.assertEqual(self.review.snapshot()["section_verdicts"]["1-one"], "ok")

    def test_submit_closes_review(self):
        post(self.base + "/submit", {"verdict": "approve"})
        self.assertTrue(self.review.closed)

    def test_close_endpoint(self):
        post(self.base + "/close", {"reason": "terminal"})
        self.assertEqual(self.review.snapshot()["status"], "closed_terminal")

    def test_bad_verdict_returns_400(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            post(self.base + "/submit", {"verdict": "maybe"})
        self.assertEqual(cm.exception.code, 400)

    def test_malformed_json_returns_400_not_a_crash(self):
        req = urllib.request.Request(self.base + "/comment", data=b"{oops",
                                     method="POST")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(cm.exception.code, 400)
        # server still alive — bare /state must never block
        self.assertIn("version", get(self.base + "/state"))

    def test_unknown_route_404s(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(self.base + "/nope", timeout=5)
        self.assertEqual(cm.exception.code, 404)

    def test_path_traversal_is_refused(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(self.base + "/../../etc/passwd", timeout=5)
        self.assertIn(cm.exception.code, (403, 404))


class TestLongPoll(ServerCase):
    def test_events_returns_immediately_when_already_pending(self):
        post(self.base + "/comment",
             {"section": "1-one", "quote": "a", "anchor": {}, "body": "why?"})
        t0 = time.time()
        out = get(self.base + "/events?since=0")
        self.assertLess(time.time() - t0, 1.0)
        self.assertEqual(out["events"][0]["body"], "why?")
        self.assertEqual(out["cursor"], 1)

    def test_events_blocks_then_wakes_on_new_comment(self):
        got = {}

        def poll():
            got["out"] = get(self.base + "/events?since=0&max=10", timeout=15)

        t = threading.Thread(target=poll)
        t.start()
        time.sleep(0.4)
        self.assertFalse(got, "poll returned early instead of blocking")
        post(self.base + "/comment",
             {"section": "1-one", "quote": "a", "anchor": {}, "body": "late"})
        t.join(timeout=5)
        self.assertEqual(got["out"]["events"][0]["body"], "late")

    def test_events_times_out_empty(self):
        t0 = time.time()
        out = get(self.base + "/events?since=0&max=1", timeout=8)
        self.assertGreaterEqual(time.time() - t0, 0.9)
        self.assertEqual(out["events"], [])
        self.assertEqual(out["cursor"], 0)

    def test_replies_do_not_wake_the_author_poll(self):
        tid = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {},
                    "body": "q"})["thread"]
        cursor = get(self.base + "/events?since=0")["cursor"]
        t0 = time.time()
        post(self.base + "/reply", {"thread": tid, "body": "x", "changing": False})
        out = get(self.base + f"/events?since={cursor}&max=1", timeout=8)
        self.assertEqual(out["events"], [])
        self.assertGreaterEqual(time.time() - t0, 0.9)

    def test_state_poll_wakes_on_reply(self):
        tid = post(self.base + "/comment",
                   {"section": "1-one", "quote": "a", "anchor": {},
                    "body": "q"})["thread"]
        v = get(self.base + "/state?v=0")["version"]
        got = {}

        def poll():
            got["out"] = get(self.base + f"/state?v={v}&max=10", timeout=15)

        t = threading.Thread(target=poll)
        t.start()
        time.sleep(0.4)
        self.assertFalse(got, "state poll returned early")
        post(self.base + "/reply",
             {"thread": tid, "body": "because", "changing": False})
        t.join(timeout=5)
        self.assertGreater(got["out"]["version"], v)

    def test_state_returns_immediately_when_version_is_stale(self):
        post(self.base + "/comment",
             {"section": "1-one", "quote": "a", "anchor": {}, "body": "q"})
        t0 = time.time()
        out = get(self.base + "/state?v=0")
        self.assertLess(time.time() - t0, 1.0)
        self.assertEqual(len(out["threads"]), 1)

    def test_bare_state_never_blocks_on_a_fresh_review(self):
        t0 = time.time()
        out = get(self.base + "/state")
        self.assertLess(time.time() - t0, 1.0)
        self.assertEqual(out["version"], 0)
        self.assertEqual(out["threads"], [])

    def test_submit_wakes_a_blocked_author_poll(self):
        got = {}

        def poll():
            got["out"] = get(self.base + "/events?since=0&max=10", timeout=15)

        t = threading.Thread(target=poll)
        t.start()
        time.sleep(0.4)
        post(self.base + "/submit", {"verdict": "approve"})
        t.join(timeout=5)
        self.assertEqual(got["out"]["events"][-1]["type"], "submit")


class TestPersistence(ServerCase):
    def test_review_json_mirrored_on_mutation(self):
        post(self.base + "/comment",
             {"section": "1-one", "quote": "a", "anchor": {}, "body": "why?"})
        data = json.loads((self.dir / "review.json").read_text())
        self.assertEqual(len(data["threads"]), 1)

    def test_no_partial_file_left_behind(self):
        post(self.base + "/comment",
             {"section": "1-one", "quote": "a", "anchor": {}, "body": "why?"})
        leftovers = [p.name for p in self.dir.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])


class TestLifecycle(unittest.TestCase):
    def test_wait_closed_returns_when_submitted(self):
        d = make_dir()
        review = Review(doc=DOC, title="T", path="p", slug="s")
        srv = serve_mod.start(review, str(d), port=0)
        try:
            threading.Timer(0.3, lambda: post(srv.url + "/submit",
                                              {"verdict": "approve"})).start()
            self.assertTrue(srv.wait_closed(timeout=5))
        finally:
            srv.stop()

    def test_wait_closed_times_out_while_open(self):
        d = make_dir()
        srv = serve_mod.start(Review(doc=DOC, title="T", path="p", slug="s"),
                              str(d), port=0)
        try:
            self.assertFalse(srv.wait_closed(timeout=0.5))
        finally:
            srv.stop()


class TestPortFallback(unittest.TestCase):
    def test_falls_forward_when_port_is_busy(self):
        blocker = socket.socket()
        blocker.bind(("127.0.0.1", 0))
        busy = blocker.getsockname()[1]
        blocker.listen(1)
        d = make_dir()
        srv = serve_mod.start(Review(doc=DOC, title="T", path="p", slug="s"),
                              str(d), port=busy)
        try:
            self.assertNotEqual(srv.port, busy)
            self.assertEqual(srv.port, busy + 1)
        finally:
            srv.stop()
            blocker.close()

    def test_gives_up_after_the_scan_window(self):
        blocker = socket.socket()
        blocker.bind(("127.0.0.1", 0))
        busy = blocker.getsockname()[1]
        blocker.listen(1)
        d = make_dir()
        try:
            with self.assertRaises(OSError):
                serve_mod.start(Review(doc=DOC, title="T", path="p", slug="s"),
                                str(d), port=busy, scan=0)
        finally:
            blocker.close()


if __name__ == "__main__":
    unittest.main()
