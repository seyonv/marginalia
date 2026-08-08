"""Splitting a spec into H2 sections.

The fence cases matter more than they look: specs in this project routinely
contain bash blocks with `## comment` lines, and a splitter that treats those
as headings shatters the document.
"""
import unittest
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from doc import split_sections, slugify  # noqa: E402


class TestSlugify(unittest.TestCase):
    def test_numbered_heading(self):
        self.assertEqual(slugify("4. The pipeline"), "4-the-pipeline")

    def test_strips_inline_markdown(self):
        self.assertEqual(slugify("The `FixtureComposer` seam"),
                         "the-fixturecomposer-seam")

    def test_collapses_punctuation(self):
        self.assertEqual(slugify("What you see — all three at once"),
                         "what-you-see-all-three-at-once")

    def test_keeps_digits(self):
        self.assertEqual(slugify("Phase 1 — everything"), "phase-1-everything")


class TestSplit(unittest.TestCase):
    def test_splits_on_h2_only(self):
        md = ("# Title\n\nlede\n\n## 1. One\n\nalpha\n\n"
              "### 1.1 Sub\n\nbeta\n\n## 2. Two\n\ngamma\n")
        secs = split_sections(md)
        self.assertEqual([s["slug"] for s in secs], ["1-one", "2-two"])
        self.assertIn("### 1.1 Sub", secs[0]["body"])
        self.assertIn("beta", secs[0]["body"])

    def test_preamble_is_not_a_section(self):
        secs = split_sections("# Title\n\nlede text\n\n## 1. One\n\nalpha\n")
        self.assertEqual(len(secs), 1)

    def test_hash_inside_fence_does_not_split(self):
        md = ("## 1. One\n\n```bash\n## not a heading\necho hi\n```\n\n"
              "still one\n\n## 2. Two\n\nb\n")
        secs = split_sections(md)
        self.assertEqual([s["slug"] for s in secs], ["1-one", "2-two"])
        self.assertIn("## not a heading", secs[0]["body"])
        self.assertIn("still one", secs[0]["body"])

    def test_tilde_fence_also_respected(self):
        md = "## 1. One\n\n~~~\n## nope\n~~~\n\n## 2. Two\n\nb\n"
        self.assertEqual([s["slug"] for s in split_sections(md)],
                         ["1-one", "2-two"])

    def test_backtick_fence_is_not_closed_by_a_tilde_fence(self):
        md = "## 1. One\n\n```\n~~~\n## nope\n```\n\n## 2. Two\n\nb\n"
        self.assertEqual([s["slug"] for s in split_sections(md)],
                         ["1-one", "2-two"])

    def test_duplicate_titles_get_unique_slugs(self):
        md = "## Notes\n\na\n\n## Notes\n\nb\n"
        self.assertEqual([s["slug"] for s in split_sections(md)],
                         ["notes", "notes-2"])

    def test_number_is_extracted(self):
        secs = split_sections("## 4. The pipeline\n\nx\n")
        self.assertEqual(secs[0]["number"], "4")
        self.assertEqual(secs[0]["title"], "The pipeline")

    def test_unnumbered_heading(self):
        secs = split_sections("## Overview\n\nx\n")
        self.assertIsNone(secs[0]["number"])
        self.assertEqual(secs[0]["title"], "Overview")

    def test_body_is_stripped_of_blank_edges(self):
        secs = split_sections("## One\n\n\nalpha\n\n\n")
        self.assertEqual(secs[0]["body"], "alpha")

    def test_empty_document(self):
        self.assertEqual(split_sections(""), [])

    def test_document_with_no_h2(self):
        self.assertEqual(split_sections("# Title\n\njust prose\n"), [])


if __name__ == "__main__":
    unittest.main()
