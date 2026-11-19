import { useEffect, useState } from "react";
import { copy } from "../messages";

export function useMembers(api, allowed, onDenied) {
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
    setData(null);
    setLoading(true);
    setError("");
    api
      .listMembers(page, controller.signal)
      .then((response) => {
        if (!controller.signal.aborted) setData(response);
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure.status === 401 || failure.status === 403) {
          setData(null);
          onDenied();
        } else if (failure.status === 404 && page > 1) {
          setPage(1);
        } else {
          setError(copy.membersError);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [api, allowed, page, revision, onDenied]);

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
