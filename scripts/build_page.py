"""Compose spec + annotations + template into one self-contained page.

Everything is inlined: no CDN, no fetch on load, no webfont. The page must
render from file:// with the server gone, because "the server died" is not a
reason the user should lose their review.
"""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import annotations as ann_mod  # noqa: E402
import doc as doc_mod  # noqa: E402

ASSETS = pathlib.Path(__file__).resolve().parents[1] / "assets"
H1 = re.compile(r"^#\s+(.+?)\s*$", re.M)


def _json_island(obj):
    # `<` is escaped so a `</script>` anywhere in the spec cannot close the
    # island and blank the page.
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


def compose(md_path, ann_path, title=None):
    """Build the page's data payload. Separate from render so callers that
    need the payload (the CLI, to seed the review) don't parse it back out of
    the HTML."""
    md_path = pathlib.Path(md_path)
    md = md_path.read_text()

    sections = doc_mod.split_sections(md)
    data = ann_mod.merge(sections, ann_mod.load(str(ann_path)))

    m = H1.search(md)
    data["title"] = title or (m.group(1) if m else md_path.stem)
    data["path"] = str(md_path)
    return data


def build(md_path, ann_path, out_path, title=None, data=None):
    if data is None:
        data = compose(md_path, ann_path, title)

    # anchor.js is an ES module for the Node tests and a classic script here.
    anchor_js = (ASSETS / "anchor.js").read_text().replace("export function",
                                                           "function")
    html = ((ASSETS / "template.html").read_text()
            .replace("/*MARKED*/", (ASSETS / "marked.min.js").read_text())
            .replace("/*ANCHOR*/", anchor_js)
            .replace("/*DATA*/", _json_island(data)))

    pathlib.Path(out_path).write_text(html)
    return html


if __name__ == "__main__":
    build(*sys.argv[1:4])
