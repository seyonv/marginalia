// Quote-based anchoring for margin threads.
//
// Character offsets shatter the moment a spec is revised, so a thread anchored
// by offset lands on unrelated prose in round two. Prefix/exact/suffix survives
// edits elsewhere in the document, and returns null honestly when the quoted
// text is genuinely gone — which is what drives the "text changed" badge.
//
// This file is loaded two ways: as an ES module by the Node tests, and inlined
// as a classic script by build_page.py, which strips the `export ` keywords.

const CTX = 32;

export function makeAnchor(text, start, end) {
  if (!(end > start)) return null;
  const norm = (s) => s.replace(/\s+/g, " ");
  return {
    prefix: norm(text.slice(Math.max(0, start - CTX), start)),
    exact: norm(text.slice(start, end)),
    suffix: norm(text.slice(end, Math.min(text.length, end + CTX))),
  };
}

export function resolveAnchor(text, anchor) {
  if (!anchor || !anchor.exact) return null;

  // Flatten whitespace while keeping a map back to raw offsets, so a quote
  // still resolves after the paragraph has been rewrapped.
  let flat = "";
  const raw = [];
  let prevSpace = false;
  for (let i = 0; i < text.length; i++) {
    const isSpace = /\s/.test(text[i]);
    if (isSpace && prevSpace) continue;
    flat += isSpace ? " " : text[i];
    raw.push(i);
    prevSpace = isSpace;
  }

  const hits = [];
  for (
    let i = flat.indexOf(anchor.exact);
    i !== -1;
    i = flat.indexOf(anchor.exact, i + 1)
  ) {
    hits.push(i);
  }
  if (hits.length === 0) return null;

  let best = hits[0];
  if (hits.length > 1) {
    let bestScore = -1;
    for (const h of hits) {
      const pre = flat.slice(Math.max(0, h - CTX), h);
      const suf = flat.slice(
        h + anchor.exact.length,
        h + anchor.exact.length + CTX,
      );
      // Context nearest the quote is the most diagnostic: compare the prefix
      // from its end and the suffix from its start.
      const score =
        commonSuffix(pre, anchor.prefix || "") +
        commonPrefix(suf, anchor.suffix || "");
      if (score > bestScore) {
        bestScore = score;
        best = h;
      }
    }
  }

  return {
    start: raw[best],
    end: raw[best + anchor.exact.length - 1] + 1,
  };
}

function commonPrefix(a, b) {
  let n = 0;
  while (n < a.length && n < b.length && a[n] === b[n]) n++;
  return n;
}

function commonSuffix(a, b) {
  let n = 0;
  while (
    n < a.length &&
    n < b.length &&
    a[a.length - 1 - n] === b[b.length - 1 - n]
  )
    n++;
  return n;
}
