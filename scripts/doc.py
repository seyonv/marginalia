"""Split a markdown spec into H2 sections.

Knows markdown. Knows nothing about reviews, annotations, or HTML — those live
in annotations.py and build_page.py respectively.
"""
import re

FENCE = re.compile(r"^\s{0,3}(```|~~~)")
H2 = re.compile(r"^##\s+(.+?)\s*$")
NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.\s+(.+)$")


def slugify(title):
    t = re.sub(r"`([^`]*)`", r"\1", title)
    t = re.sub(r"\*{1,2}([^*]*)\*{1,2}", r"\1", t)
    t = re.sub(r"[^a-z0-9]+", "-", t.lower())
    return t.strip("-")


def split_sections(md):
    sections, cur, fence = [], None, None

    for line in md.splitlines():
        m = FENCE.match(line)
        if m:
            tok = m.group(1)
            # A tilde fence cannot close a backtick fence, or vice versa.
            fence = None if fence == tok else (fence or tok)
        elif fence is None:
            h = H2.match(line)
            if h:
                raw = h.group(1)
                n = NUMBERED.match(raw)
                number, title = (n.group(1), n.group(2)) if n else (None, raw)
                cur = {"slug": slugify(raw), "number": number,
                       "title": title, "body": ""}
                sections.append(cur)
                continue
        if cur is not None:
            cur["body"] += line + "\n"

    seen = {}
    for s in sections:
        base = s["slug"] or "section"
        seen[base] = seen.get(base, 0) + 1
        s["slug"] = base if seen[base] == 1 else f"{base}-{seen[base]}"
        s["body"] = s["body"].strip("\n")
    return sections
