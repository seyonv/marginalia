// Quote anchoring. The interesting assertion in every test is not that a match
// is found, but that the *right* one is — and that a genuinely destroyed quote
// returns null rather than silently landing the thread somewhere plausible.
import { test } from "node:test";
import assert from "node:assert";
import { makeAnchor, resolveAnchor } from "../assets/anchor.js";

const TEXT =
  "The composer takes a configurable delay and charges zero so the " +
  "queue and the growing state get genuinely exercised rather than skipped.";

test("round-trips an unmodified document", () => {
  const i = TEXT.indexOf("charges zero");
  const a = makeAnchor(TEXT, i, i + 12);
  assert.deepStrictEqual(resolveAnchor(TEXT, a), { start: i, end: i + 12 });
});

test("survives an edit elsewhere in the document", () => {
  const i = TEXT.indexOf("charges zero");
  const a = makeAnchor(TEXT, i, i + 12);
  const edited = "Preamble added. " + TEXT.replace("skipped", "bypassed");
  const r = resolveAnchor(edited, a);
  assert.strictEqual(edited.slice(r.start, r.end), "charges zero");
});

test("returns null when the quoted text is gone", () => {
  const i = TEXT.indexOf("charges zero");
  const a = makeAnchor(TEXT, i, i + 12);
  const revised = TEXT.replace("charges zero", "bills a cent");
  assert.strictEqual(resolveAnchor(revised, a), null);
});

test("disambiguates repeated text using trailing context", () => {
  const doc = "alpha TARGET omega and later beta TARGET gamma";
  const second = doc.lastIndexOf("TARGET");
  const a = makeAnchor(doc, second, second + 6);
  assert.deepStrictEqual(resolveAnchor(doc, a), {
    start: second,
    end: second + 6,
  });
});

test("disambiguates repeated text using leading context", () => {
  const doc = "alpha TARGET omega and later beta TARGET gamma";
  const first = doc.indexOf("TARGET");
  const a = makeAnchor(doc, first, first + 6);
  assert.deepStrictEqual(resolveAnchor(doc, a), {
    start: first,
    end: first + 6,
  });
});

test("tolerates whitespace reflow", () => {
  const i = TEXT.indexOf("configurable delay");
  const a = makeAnchor(TEXT, i, i + 18);
  const reflowed = TEXT.replace(
    "configurable delay",
    "configurable\n    delay",
  );
  const r = resolveAnchor(reflowed, a);
  assert.notStrictEqual(r, null);
  assert.strictEqual(
    reflowed.slice(r.start, r.end).replace(/\s+/g, " "),
    "configurable delay",
  );
});

test("handles a selection at the very start", () => {
  const a = makeAnchor(TEXT, 0, 3);
  assert.deepStrictEqual(resolveAnchor(TEXT, a), { start: 0, end: 3 });
});

test("handles a selection at the very end", () => {
  const a = makeAnchor(TEXT, TEXT.length - 8, TEXT.length);
  assert.deepStrictEqual(resolveAnchor(TEXT, a), {
    start: TEXT.length - 8,
    end: TEXT.length,
  });
});

test("empty selection yields a null anchor", () => {
  assert.strictEqual(makeAnchor(TEXT, 5, 5), null);
});

test("reversed selection yields a null anchor", () => {
  assert.strictEqual(makeAnchor(TEXT, 9, 5), null);
});

test("null anchor resolves to null rather than throwing", () => {
  assert.strictEqual(resolveAnchor(TEXT, null), null);
});

test("anchor with empty exact resolves to null", () => {
  assert.strictEqual(
    resolveAnchor(TEXT, { prefix: "a", exact: "", suffix: "b" }),
    null,
  );
});
