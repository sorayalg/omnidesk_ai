import { useEffect, useRef, useState } from "react";
import { copy, cancelQuestion } from "../messages";

export function useInvitations(api, allowed, onDenied) {
  const [data, setData] = useState(null);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [listError, setListError] = useState("");
  const [formError, setFormError] = useState("");
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");
  const lock = useRef(false);

  useEffect(() => {
    if (!allowed) {
      setData(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setListError("");
    api
      .listInvitations(page, controller.signal)
      .then(setData)
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure.status === 403 || failure.status === 401) onDenied();
        else setListError(copy.invitationsError);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [api, allowed, page, revision, onDenied]);

  async function invite(email, role) {
    if (!allowed || lock.current) return false;
    lock.current = true;
    setBusy(true);
    setFormError("");
    setNotice("");
    try {
      await api.invite(email, role);
      setPage(1);
      setRevision((value) => value + 1);
      setNotice(copy.inviteSuccess);
      return true;
    } catch (failure) {
      if (failure.status === 403 || failure.status === 401) onDenied();
      setFormError(
        failure.status === 503
          ? copy.deliveryError
          : failure.status === 400
            ? copy.invalidInvite
            : failure.status === 403
              ? copy.securityError
              : failure.status
                ? copy.inviteError
                : copy.inviteInterrupted,
      );
      return false;
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function cancel(item) {
    if (
      !allowed ||
      loading ||
      lock.current ||
      !window.confirm(cancelQuestion(item.email))
    )
      return;
    lock.current = true;
    setBusy(true);
    setActionError("");
    setNotice("");
    try {
      await api.cancel(item.id);
      setRevision((value) => value + 1);
      setNotice(copy.cancelSuccess);
    } catch (failure) {
      if (failure.status === 403 || failure.status === 401) onDenied();
      else setActionError(copy.cancelError);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  return {
    data,
    page,
    loading,
    busy,
    listError,
    formError,
    actionError,
    notice,
    invite,
    cancel,
    disabled: !allowed || loading || busy,
    clearFormError: () => setFormError(""),
    refresh: () => {
      if (!loading && !lock.current) setRevision((value) => value + 1);
    },
    previous: () => {
      if (!loading && !lock.current && page > 1) setPage(page - 1);
    },
    next: () => {
      if (!loading && !lock.current && data?.next) setPage(page + 1);
    },
  };
}
