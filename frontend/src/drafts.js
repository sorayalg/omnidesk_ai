const PREFIX = "omnidesk:draft:v1:";
const TTL = 8 * 60 * 60 * 1000;
export function draftKey(account, kind, id) {
  return `${PREFIX}${account?.organization?.id || "none"}:${account?.id || "none"}:${kind}:${id}`;
}
export function readDraft(key, fallback) {
  try {
    const raw = sessionStorage.getItem(key);
    if (!raw) return fallback;
    const entry = JSON.parse(raw);
    if (
      !entry ||
      typeof entry.at !== "number" ||
      Date.now() - entry.at > TTL ||
      typeof entry.value !== typeof fallback
    ) {
      sessionStorage.removeItem(key);
      return fallback;
    }
    return entry.value;
  } catch {
    return fallback;
  }
}
export function writeDraft(key, value) {
  try {
    if (value === null || value === "") sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, JSON.stringify({ at: Date.now(), value }));
    return true;
  } catch {
    return false;
  }
}
export function clearDraft(key) {
  try {
    sessionStorage.removeItem(key);
  } catch {}
}
export function clearAllDrafts() {
  try {
    const keys = [];
    for (let index = 0; index < sessionStorage.length; index++) {
      const key = sessionStorage.key(index);
      if (key?.startsWith(PREFIX)) keys.push(key);
    }
    keys.forEach((key) => sessionStorage.removeItem(key));
  } catch {}
}
