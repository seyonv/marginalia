"""The CLI: state directories, port reporting, and failing safely.

The state-dir test encodes a promise to the user: reviewing a spec never writes
anything into the repo the spec lives in, so there is no .gitignore to edit and
no way to accidentally commit review chatter.
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "marginalia.py"


def run(args, home, check=True):
    return subprocess.run(
        [sys.executable, str(CLI)] + args,
        capture_output=True, text=True, check=check,
        env={"HOME": str(home), "PATH": "/usr/bin:/bin"})


def run_open(md, home):
    out = run(["open", str(md), "--no-browser", "--print-and-exit"], home)
    return json.loads(out.stdout.strip().splitlines()[-1])


class TestOpen(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp())
        self.proj = pathlib.Path(tempfile.mkdtemp())
        self.md = self.proj / "2026-08-08-thing-design.md"
        self.md.write_text("# Thing\n\nlede\n\n## 1. One\n\nalpha\n")

    def test_state_dir_is_outside_the_project(self):
        out = run_open(self.md, self.home)
        self.assertNotIn(str(self.proj), out["state_dir"])
        self.assertIn(".claude/marginalia", out["state_dir"])

    def test_state_dir_is_named_for_the_spec(self):
        out = run_open(self.md, self.home)
        self.assertTrue(out["state_dir"].rstrip("/").endswith("2026-08-08-thing-design"))

    def test_index_html_is_written(self):
        out = run_open(self.md, self.home)
        self.assertTrue((pathlib.Path(out["state_dir"]) / "index.html").exists())

    def test_url_matches_port(self):
        out = run_open(self.md, self.home)
        self.assertTrue(out["url"].endswith(str(out["port"])))

    def test_nothing_is_written_into_the_project(self):
        before = sorted(p.name for p in self.proj.iterdir())
        run_open(self.md, self.home)
        self.assertEqual(sorted(p.name for p in self.proj.iterdir()), before)

    def test_annotations_are_picked_up(self):
        ann = self.proj / "ann.json"
        ann.write_text(json.dumps({"lede": "risky bits",
                                   "decisions": [{"question": "Q?"}]}))
        out = run(["open", str(self.md), "--annotations", str(ann),
                   "--no-browser", "--print-and-exit"], self.home)
        payload = json.loads(out.stdout.strip().splitlines()[-1])
        html = (pathlib.Path(payload["state_dir"]) / "index.html").read_text()
        self.assertIn("risky bits", html)

    def test_current_pointer_is_written(self):
        out = run_open(self.md, self.home)
        cur = json.loads((self.home / ".claude" / "marginalia" / "current.json").read_text())
        self.assertEqual(cur["url"], out["url"])


class TestFailsSafely(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp())

    def test_missing_spec_exits_nonzero_with_a_message(self):
        r = run(["open", "/nope.md", "--no-browser", "--print-and-exit"],
                self.home, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not found", (r.stderr + r.stdout).lower())

    def test_close_without_a_live_review_is_not_an_error(self):
        r = run(["close", "--reason", "terminal"], self.home, check=False)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
