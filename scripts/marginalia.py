#!/usr/bin/env python3
"""Marginalia CLI.

    marginalia.py open <spec.md> [--annotations a.json] [--no-browser]
    marginalia.py close [--reason terminal|stale]

`open` builds the page, starts the server, prints one JSON line describing
where it is, and then blocks until the review is submitted. `close` ends
whatever review is currently live — used when the user answers in the terminal
instead, so the page never sits there claiming to be live when it isn't.
"""
import argparse
import json
import pathlib
import sys
import urllib.error
import urllib.request
import webbrowser

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import build_page  # noqa: E402
import doc as doc_mod  # noqa: E402
import serve as serve_mod  # noqa: E402
from state import Review  # noqa: E402


def home_root():
    return pathlib.Path.home() / ".claude" / "marginalia"


def project_slug(spec):
    """Name the review's home after the repo the spec lives in."""
    for parent in spec.resolve().parents:
        if (parent / ".git").exists():
            return doc_mod.slugify(parent.name) or "project"
    return doc_mod.slugify(spec.resolve().parent.name) or "project"


def poke(url, path, body, timeout=3):
    try:
        req = urllib.request.Request(
            url + path, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout):
            return True
    except (urllib.error.URLError, OSError):
        return False


def read_current():
    try:
        return json.loads((home_root() / "current.json").read_text())
    except (OSError, ValueError):
        return None


def close_current(reason):
    cur = read_current()
    if cur and cur.get("url"):
        poke(cur["url"], "/close", {"reason": reason})


def cmd_open(args):
    spec = pathlib.Path(args.spec)
    if not spec.is_file():
        print(f"marginalia: spec not found: {spec}", file=sys.stderr)
        return 2

    # Only one live review at a time; the previous page must stop claiming to
    # be live before this one opens.
    close_current("stale")

    state_dir = home_root() / project_slug(spec) / spec.stem
    state_dir.mkdir(parents=True, exist_ok=True)

    ann = args.annotations or str(state_dir / "annotations.json")
    payload = build_page.compose(str(spec), ann, title=args.title)
    build_page.build(str(spec), ann, str(state_dir / "index.html"),
                     data=payload)

    review = Review(doc=payload, title=payload["title"], path=str(spec),
                    slug=spec.stem)

    try:
        srv = serve_mod.start(review, str(state_dir), port=args.port)
    except OSError as e:
        print(f"marginalia: {e}", file=sys.stderr)
        return 3

    (home_root() / "current.json").write_text(json.dumps({
        "url": srv.url, "port": srv.port, "state_dir": str(state_dir),
        "spec": str(spec),
    }))

    print(json.dumps({"url": srv.url, "port": srv.port,
                      "state_dir": str(state_dir)}))
    sys.stdout.flush()

    if args.print_and_exit:
        srv.stop()
        return 0

    if not args.no_browser:
        webbrowser.open(srv.url)

    try:
        srv.wait_closed(timeout=None)
    except KeyboardInterrupt:
        pass
    finally:
        srv.stop()
    return 0


def cmd_close(args):
    close_current(args.reason)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="marginalia")
    sub = p.add_subparsers(dest="cmd", required=True)

    o = sub.add_parser("open")
    o.add_argument("spec")
    o.add_argument("--annotations")
    o.add_argument("--title")
    o.add_argument("--port", type=int, default=7654)
    o.add_argument("--no-browser", action="store_true")
    o.add_argument("--print-and-exit", action="store_true")
    o.set_defaults(fn=cmd_open)

    c = sub.add_parser("close")
    c.add_argument("--reason", default="terminal",
                   choices=["terminal", "stale"])
    c.set_defaults(fn=cmd_close)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
