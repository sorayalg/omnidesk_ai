import test from "node:test";
import assert from "node:assert/strict";
import {
  draftKey,
  readDraft,
  writeDraft,
  clearDraft,
  clearAllDrafts,
} from "../src/drafts.js";
function storage() {
  const entries = new Map();
  return {
    get length() {
      return entries.size;
    },
    key: (index) => [...entries.keys()][index],
    getItem: (key) => entries.get(key) ?? null,
    setItem: (key, value) => entries.set(key, value),
    removeItem: (key) => entries.delete(key),
  };
}
test("drafts are scoped, expire, and clear on logout without clearing other app data", () => {
  globalThis.sessionStorage = storage();
  const account = { id: 3, organization: { id: "alpha" } },
    key = draftKey(account, "reply", 42);
  assert.equal(writeDraft(key, "Unsent reply"), true);
  assert.equal(readDraft(key, ""), "Unsent reply");
  assert.equal(readDraft(draftKey({ ...account, id: 4 }, "reply", 42), ""), "");
  assert.equal(
    readDraft(
      draftKey({ ...account, organization: { id: "beta" } }, "reply", 42),
      "",
    ),
    "",
  );
  sessionStorage.setItem(
    key,
    JSON.stringify({ at: Date.now() - 9 * 60 * 60 * 1000, value: "old" }),
  );
  assert.equal(readDraft(key, ""), "");
  writeDraft(key, "new");
  clearDraft(key);
  assert.equal(readDraft(key, ""), "");
  writeDraft(key, "new");
  sessionStorage.setItem("unrelated", "keep");
  clearAllDrafts();
  assert.equal(readDraft(key, ""), "");
  assert.equal(sessionStorage.getItem("unrelated"), "keep");
});
test("unavailable or malformed draft storage does not break the editor", () => {
  globalThis.sessionStorage = storage();
  sessionStorage.setItem("bad", "not json");
  assert.equal(readDraft("bad", "fallback"), "fallback");
  globalThis.sessionStorage = {
    getItem() {
      throw Error();
    },
    setItem() {
      throw Error();
    },
    removeItem() {
      throw Error();
    },
  };
  assert.equal(writeDraft("key", "text"), false);
  assert.equal(readDraft("key", "fallback"), "fallback");
  clearAllDrafts();
});
