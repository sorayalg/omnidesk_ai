import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
} from "react";
import { startPresence } from "../presence";

const PresenceContext = createContext(() => {});
export const useStopPresence = () => useContext(PresenceContext);

export function PresenceProvider({ api, config, children }) {
  const stopRef = useRef(() => {});
  const stop = useCallback(() => stopRef.current(), []);
  useEffect(() => {
    if (["login", "invitation"].includes(config.page)) return;
    stopRef.current = startPresence(api.heartbeat, {
      interval: config.presenceInterval,
    });
    return () => stopRef.current();
  }, [api, config]);
  return (
    <PresenceContext.Provider value={stop}>{children}</PresenceContext.Provider>
  );
}
