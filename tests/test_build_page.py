"""Composing the self-contained page.

The escaping test is the one that would otherwise bite in production: a spec
containing `</script>` in a code block would terminate the data island and
render a blank page, and only a spec that happens to discuss HTML would trigger
it. Which is exactly the kind of spec this tool exists to review.
"""
import json
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from build_page import build  # noqa: E402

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
```
"""

ANN = {
    "lede": "Three things are risky.",
    "sections": {"1-the-fidelity-contract": "Facts only."},
    "decisions": [{"question": "Default to ask?", "recommendation": "Yes",
                   "anchor": "1-the-fidelity-contract"}],
}


def build_tmp(md=MD, ann=ANN):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "spec.md").write_text(md)
    ann_path = d / "annotations.json"
    if ann is not None:
        ann_path.write_text(json.dumps(ann))
    build(str(d / "spec.md"), str(ann_path), str(d / "index.html"))
    return (d / "index.html").read_text()


def payload(html):
    m = re.search(r"window\.MARGINALIA\s*=\s*(\{.*?\});", html, re.S)
    assert m, "no data island found"
    return json.loads(m.group(1))


class TestSelfContained(unittest.TestCase):
    def test_no_placeholder_tokens_remain(self):
        html = build_tmp()
        for tok in ("/*MARKED*/", "/*ANCHOR*/", "/*DATA*/"):
            self.assertNotIn(tok, html)

    def test_marked_is_inlined_not_linked(self):
        self.assertNotIn("cdn.jsdelivr", build_tmp())

    def test_no_external_requests_of_any_kind(self):
        self.assertNotRegex(build_tmp(), r'(src|href)\s*=\s*["\']https?://')

    def test_anchor_module_is_inlined_without_export_keywords(self):
        html = build_tmp()
        self.assertIn("function makeAnchor", html)
        self.assertNotIn("export function", html)


class TestPayload(unittest.TestCase):
    def test_data_payload_is_valid_json(self):
        d = payload(build_tmp())
        self.assertEqual(d["lede"], "Three things are risky.")
        self.assertEqual(len(d["sections"]), 2)
        self.assertEqual(d["decisions"][0]["id"], "d1")

    def test_section_bodies_survive_as_raw_markdown(self):
        body = payload(build_tmp())["sections"][1]["body"]
        self.assertIn("| Impl | Role |", body)
        self.assertIn("```swift", body)

    def test_title_comes_from_h1(self):
        self.assertEqual(payload(build_tmp())["title"],
                         "The source in two registers")

    def test_explicit_title_overrides_h1(self):
        d = pathlib.Path(tempfile.mkdtemp())
        (d / "spec.md").write_text(MD)
        build(str(d / "spec.md"), str(d / "none.json"), str(d / "index.html"),
              title="Override")
        self.assertEqual(payload((d / "index.html").read_text())["title"],
                         "Override")

    def test_title_falls_back_to_filename(self):
        d = pathlib.Path(tempfile.mkdtemp())
        (d / "no-heading.md").write_text("## 1. One\n\na\n")
        build(str(d / "no-heading.md"), str(d / "none.json"), str(d / "index.html"))
        self.assertEqual(payload((d / "index.html").read_text())["title"],
                         "no-heading")

    def test_path_is_recorded(self):
        d = payload(build_tmp())
        self.assertTrue(d["path"].endswith("spec.md"))


class TestDegradation(unittest.TestCase):
    def test_builds_with_no_annotations_file(self):
        d = payload(build_tmp(ann=None))
        self.assertEqual(d["decisions"], [])
        self.assertEqual(d["lede"], "")
        self.assertEqual(len(d["sections"]), 2)

    def test_builds_a_document_with_no_sections(self):
        d = payload(build_tmp(md="# Only a title\n\nprose\n", ann=None))
        self.assertEqual(d["sections"], [])


class TestEscaping(unittest.TestCase):
    def test_closing_script_tag_in_markdown_cannot_break_out(self):
        html = build_tmp(md=MD + "\n## 3. Danger\n\nA `</script>` in prose.\n")
        self.assertNotIn("</script> in prose", html)
        body = payload(html)["sections"][2]["body"]
        self.assertIn("</script>", body)

    def test_unicode_survives_the_round_trip(self):
        html = build_tmp(md=MD + "\n## 3. Keys\n\nThe ⌘⌥3 collision — em dash.\n")
        self.assertIn("⌘⌥3", payload(html)["sections"][2]["body"])


if __name__ == "__main__":
    unittest.main()
