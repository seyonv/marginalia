"""Merging Claude's annotation layer onto split sections.

Every case here is a degradation case. A build that dies over a typo in
annotations.json costs the user the whole review page; a build that renders one
section without a summary costs them one line. The tests pin that tradeoff.
"""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from doc import split_sections  # noqa: E402
from annotations import merge, load  # noqa: E402

MD = "# T\n\n## 1. One\n\na\n\n## 2. Two\n\nb\n"


def secs():
    return split_sections(MD)


class TestSummaries(unittest.TestCase):
    def test_summaries_attach_by_slug(self):
        d = merge(secs(), {"lede": "L", "sections": {"1-one": "S1", "2-two": "S2"}})
        self.assertEqual([s["summary"] for s in d["sections"]], ["S1", "S2"])
        self.assertEqual(d["lede"], "L")

    def test_missing_summary_is_none_not_an_error(self):
        d = merge(secs(), {"sections": {"1-one": "S1"}})
        self.assertEqual([s["summary"] for s in d["sections"]], ["S1", None])

    def test_unknown_slug_is_ignored(self):
        d = merge(secs(), {"sections": {"nope": "X"}})
        self.assertEqual([s["summary"] for s in d["sections"]], [None, None])

    def test_blank_summary_is_none(self):
        d = merge(secs(), {"sections": {"1-one": "   "}})
        self.assertIsNone(d["sections"][0]["summary"])

    def test_non_string_summary_is_none(self):
        d = merge(secs(), {"sections": {"1-one": 42}})
        self.assertIsNone(d["sections"][0]["summary"])

    def test_sections_not_a_dict_is_survivable(self):
        d = merge(secs(), {"sections": ["oops"]})
        self.assertEqual([s["summary"] for s in d["sections"]], [None, None])

    def test_no_annotations_at_all_still_builds(self):
        d = merge(secs(), {})
        self.assertEqual(d["lede"], "")
        self.assertEqual(d["decisions"], [])
        self.assertEqual(d["changes"], [])
        self.assertEqual(len(d["sections"]), 2)


class TestDecisions(unittest.TestCase):
    def test_decisions_pass_through_with_ids(self):
        d = merge(secs(), {"decisions": [
            {"question": "Q?", "recommendation": "R", "anchor": "1-one"}]})
        self.assertEqual(d["decisions"][0]["id"], "d1")
        self.assertEqual(d["decisions"][0]["anchor"], "1-one")

    def test_ids_increment(self):
        d = merge(secs(), {"decisions": [{"question": "A?"}, {"question": "B?"}]})
        self.assertEqual([x["id"] for x in d["decisions"]], ["d1", "d2"])

    def test_bad_anchor_is_kept_but_unanchored(self):
        d = merge(secs(), {"decisions": [{"question": "Q?", "anchor": "ghost"}]})
        self.assertIsNone(d["decisions"][0]["anchor"])

    def test_decision_without_question_is_dropped(self):
        self.assertEqual(merge(secs(), {"decisions": [{"recommendation": "R"}]})["decisions"], [])

    def test_empty_decisions_are_never_padded(self):
        self.assertEqual(merge(secs(), {"decisions": []})["decisions"], [])

    def test_dropped_decision_does_not_skip_an_id(self):
        d = merge(secs(), {"decisions": [{"recommendation": "R"}, {"question": "Q?"}]})
        self.assertEqual([x["id"] for x in d["decisions"]], ["d1"])


class TestChanges(unittest.TestCase):
    """Round two, spec section 4.10."""

    def test_changes_pass_through_with_actioned_flag(self):
        d = merge(secs(), {"changes": [
            {"raised": "R1", "action": "A1", "actioned": True, "anchor": "1-one"}]})
        self.assertTrue(d["changes"][0]["actioned"])
        self.assertEqual(d["changes"][0]["anchor"], "1-one")

    def test_change_without_raised_is_dropped(self):
        self.assertEqual(merge(secs(), {"changes": [{"action": "A"}]})["changes"], [])

    def test_actioned_defaults_false_when_absent(self):
        d = merge(secs(), {"changes": [{"raised": "R", "action": "A"}]})
        self.assertFalse(d["changes"][0]["actioned"])

    def test_declined_change_keeps_its_reasoning(self):
        d = merge(secs(), {"changes": [
            {"raised": "Drop batch", "action": "Kept it — batch is the only way under $0.10",
             "actioned": False}]})
        self.assertIn("Kept it", d["changes"][0]["action"])

    def test_absent_changes_is_empty_list(self):
        self.assertEqual(merge(secs(), {})["changes"], [])

    def test_bad_anchor_is_unanchored(self):
        d = merge(secs(), {"changes": [{"raised": "R", "anchor": "ghost"}]})
        self.assertIsNone(d["changes"][0]["anchor"])


class TestLoad(unittest.TestCase):
    def test_missing_file_returns_empty(self):
        self.assertEqual(load("/nonexistent/annotations.json"), {})

    def test_malformed_json_returns_empty(self):
        p = pathlib.Path(tempfile.mkdtemp()) / "a.json"
        p.write_text("{not json")
        self.assertEqual(load(str(p)), {})

    def test_json_that_is_not_an_object_returns_empty(self):
        p = pathlib.Path(tempfile.mkdtemp()) / "a.json"
        p.write_text("[1, 2, 3]")
        self.assertEqual(load(str(p)), {})

    def test_valid_file_loads(self):
        p = pathlib.Path(tempfile.mkdtemp()) / "a.json"
        p.write_text(json.dumps({"lede": "x"}))
        self.assertEqual(load(str(p))["lede"], "x")


if __name__ == "__main__":
    unittest.main()
