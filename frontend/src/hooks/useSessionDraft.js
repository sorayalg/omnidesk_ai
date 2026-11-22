import { useCallback, useRef, useState } from "react";
import { readDraft, writeDraft, clearDraft } from "../drafts";
export function useSessionDraft(key, initial) {
  const fallback = useRef(initial);
  const [value, setValue] = useState(() => readDraft(key, initial));
  const current = useRef(value);
  current.current = value;
  const [available, setAvailable] = useState(true);
  const update = useCallback(
    (next) => {
      const result = typeof next === "function" ? next(current.current) : next;
      current.current = result;
      setValue(result);
      setAvailable(writeDraft(key, result));
    },
    [key],
  );
  const clear = useCallback(() => {
    clearDraft(key);
    current.current = fallback.current;
    setValue(fallback.current);
  }, [key]);
  return [value, update, clear, available];
}
