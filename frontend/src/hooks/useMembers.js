import { useEffect, useState } from "react";
import { copy } from "../messages";

export function useMembers(api, allowed, onDenied, pollInterval = 30000) {
  const [data, setData] = useState(null);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!allowed) {
      setData(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let timer;
    let inFlight = false;
    async function load(background = false) {
      if (inFlight || controller.signal.aborted) return;
      inFlight = true;
      clearTimeout(timer);
      if (!background) {
        setData(null);
        setLoading(true);
        setError("");
      }
      try {
        const response = await api.listMembers(page, controller.signal);
        if (!controller.signal.aborted) {
          setData(response);
          setError("");
        }
      } catch (failure) {
        if (controller.signal.aborted) return;
        if (failure.status === 401 || failure.status === 403) {
          setData(null);
          onDenied();
        } else if (failure.status === 404 && page > 1) {
          setPage(1);
        } else {
          // Old online indicators are not trustworthy after a failed refresh.
          setData((previous) =>
            previous
              ? {
                  ...previous,
                  results: previous.results.map((member) => ({
                    ...member,
                    presence: "unknown",
                    devices: [],
                  })),
                }
              : null,
          );
          setError(copy.membersError);
        }
      } finally {
        inFlight = false;
        if (!controller.signal.aborted) {
          setLoading(false);
          timer = setTimeout(poll, pollInterval);
        }
      }
    }
    function poll() {
      if (document.visibilityState === "visible") load(true);
      else timer = setTimeout(poll, pollInterval);
    }
    function becameVisible() {
      if (document.visibilityState === "visible") load(true);
    }
    load();
    document.addEventListener("visibilitychange", becameVisible);
    return () => {
      controller.abort();
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", becameVisible);
    };
  }, [api, allowed, page, revision, onDenied, pollInterval]);

  return {
    data,
    page,
    error,
    loading,
    refresh: () => {
      if (!loading) setRevision((value) => value + 1);
    },
    previous: () => {
      if (!loading && page > 1) setPage(page - 1);
    },
    next: () => {
      if (!loading && data?.next) setPage(page + 1);
    },
  };
}
