"""Load Claude's annotation layer and merge it onto split sections.

Every failure here degrades rather than raises. A review page missing one
summary is still useful; a build that dies over a malformed key is not.
"""
import json


def load(path):
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _entries(ann, key, required, fields, slugs):
    out = []
    for raw in ann.get(key) or []:
        if not isinstance(raw, dict):
            continue
        head = _text(raw.get(required))
        if not head:
            continue
        item = {"id": f"{key[0]}{len(out) + 1}", required: head}
        for f in fields:
            item[f] = _text(raw.get(f))
        anchor = raw.get("anchor")
        item["anchor"] = anchor if anchor in slugs else None
        if key == "changes":
            item["actioned"] = bool(raw.get("actioned"))
        out.append(item)
    return out


def merge(sections, ann):
    summaries = ann.get("sections")
    if not isinstance(summaries, dict):
        summaries = {}
    slugs = {s["slug"] for s in sections}

    merged = []
    for s in sections:
        val = summaries.get(s["slug"])
        merged.append({**s, "summary": val.strip()
                       if isinstance(val, str) and val.strip() else None})

    return {
        "lede": _text(ann.get("lede")),
        "sections": merged,
        "decisions": _entries(ann, "decisions", "question", ["recommendation"], slugs),
        "changes": _entries(ann, "changes", "raised", ["action"], slugs),
    }
