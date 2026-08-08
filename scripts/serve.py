"""HTTP layer over state.Review: routes, long-polling, persistence.

The server is the only writer. Neither the page nor Claude touches review.json,
which is what removes the write race between them.

Long-polling is the reason this is affordable. A five-minute blocking GET means
Claude spends about seven tool calls on a twenty-minute review instead of one
every few seconds. Both polls wait on the same condition variable and re-check
their own predicate on wake, so a Claude reply (which bumps the page's version)
does not also wake Claude's own event poll.
"""
import json
import os
import pathlib
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_MAX_WAIT = 300


class _Hub:
    def __init__(self, review, state_dir):
        self.review = review
        self.state_dir = pathlib.Path(state_dir)
        self.cond = threading.Condition()
        self.version = 0

    def mutate(self, fn):
        """Run a mutation, bump the version, persist, and wake every waiter."""
        with self.cond:
            result = fn()
            self.version += 1
            self._persist()
            self.cond.notify_all()
        return result

    def _persist(self):
        tmp = self.state_dir / "review.json.tmp"
        try:
            tmp.write_text(json.dumps(self.review.snapshot(), indent=2))
            os.replace(tmp, self.state_dir / "review.json")
        except OSError:
            # Persistence is a convenience for restore; losing it must never
            # take down a live review.
            tmp.unlink(missing_ok=True)

    def wait_events(self, since, max_wait):
        with self.cond:
            self.cond.wait_for(
                lambda: bool(self.review.events_since(since)[1]), timeout=max_wait)
            cursor, events = self.review.events_since(since)
        return {"cursor": cursor, "events": events}

    def wait_state(self, since_version, max_wait):
        with self.cond:
            self.cond.wait_for(lambda: self.version > since_version,
                               timeout=max_wait)
            return {"version": self.version, **self.review.snapshot()}

    def wait_closed(self, timeout):
        with self.cond:
            return self.cond.wait_for(lambda: self.review.closed, timeout=timeout)


class _Handler(BaseHTTPRequestHandler):
    hub = None
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass  # never spam the terminal underneath Claude's own output

    # — plumbing ——————————————————————————————————————————————

    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        data = json.loads(raw or b"{}")
        if not isinstance(data, dict):
            raise ValueError("body must be an object")
        return data

    def _query(self):
        parts = urllib.parse.urlsplit(self.path)
        return parts.path, urllib.parse.parse_qs(parts.query)

    @staticmethod
    def _max_wait(q):
        try:
            return min(float(q.get("max", [DEFAULT_MAX_WAIT])[0]), DEFAULT_MAX_WAIT)
        except (TypeError, ValueError):
            return DEFAULT_MAX_WAIT

    # — routes ————————————————————————————————————————————————

    def do_GET(self):
        try:
            path, q = self._query()
            hub = self.hub
            if path == "/":
                index = hub.state_dir / "index.html"
                return self._send(200, index.read_bytes(), "text/html; charset=utf-8")
            if path == "/events":
                since = int(q.get("since", ["0"])[0])
                return self._send(200, hub.wait_events(since, self._max_wait(q)))
            if path == "/state":
                # Bare /state means "current state, now" — that is how the page
                # bootstraps. Only an explicit ?v= asks to wait for a change.
                v = int(q.get("v", ["-1"])[0])
                return self._send(200, hub.wait_state(v, self._max_wait(q)))
            return self._send(404, {"error": "not found"})
        except (ValueError, KeyError) as e:
            self._send(400, {"error": str(e)})
        except Exception as e:  # never hand the client a traceback
            self._send(500, {"error": str(e)})

    def do_POST(self):
        try:
            path, _ = self._query()
            hub = self.hub
            r = hub.review
            try:
                b = self._body()
            except ValueError as e:
                return self._send(400, {"error": f"bad json: {e}"})

            if path == "/comment":
                tid = hub.mutate(lambda: r.add_comment(
                    b.get("section"), b.get("quote", ""), b.get("anchor"),
                    b.get("body", "")))
                return self._send(200, {"thread": tid})
            if path == "/thread":
                hub.mutate(lambda: r.add_comment_to(b.get("thread"), b.get("body", "")))
                return self._send(200, {"ok": True})
            if path == "/reply":
                hub.mutate(lambda: r.add_reply(b.get("thread"), b.get("body", ""),
                                               b.get("changing")))
                return self._send(200, {"ok": True})
            if path == "/chip":
                hub.mutate(lambda: r.set_chip(b.get("thread"), b.get("chip")))
                return self._send(200, {"ok": True})
            if path == "/decision":
                hub.mutate(lambda: r.answer_decision(
                    b.get("id"), b.get("chip"), b.get("note", "")))
                return self._send(200, {"ok": True})
            if path == "/verdict":
                hub.mutate(lambda: r.set_section_verdict(
                    b.get("section"), b.get("verdict")))
                return self._send(200, {"ok": True})
            if path == "/submit":
                verdict = b.get("verdict")
                try:
                    hub.mutate(lambda: r.submit(verdict))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                return self._send(200, {"ok": True})
            if path == "/close":
                hub.mutate(lambda: r.close(b.get("reason", "terminal")))
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "not found"})
        except Exception as e:
            self._send(500, {"error": str(e)})


class Server:
    def __init__(self, httpd, hub, thread):
        self._httpd = httpd
        self._hub = hub
        self._thread = thread
        self.port = httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"

    def wait_closed(self, timeout=None):
        return self._hub.wait_closed(timeout)

    def stop(self):
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)


def start(review, state_dir, port=7654, scan=20):
    """Bind the first free port in [port, port+scan] and serve in a thread.

    Raises OSError if the whole window is taken. Callers must treat that as a
    fall-back-to-terminal signal, never as a reason to fail the user's work.
    """
    hub = _Hub(review, state_dir)
    handler = type("_BoundHandler", (_Handler,), {"hub": hub})

    last = None
    for candidate in range(port, port + scan + 1):
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", candidate), handler)
            break
        except OSError as e:
            last = e
    else:
        raise OSError(f"no free port in {port}..{port + scan}") from last

    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return Server(httpd, hub, thread)
