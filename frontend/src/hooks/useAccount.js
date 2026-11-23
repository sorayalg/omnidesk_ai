import { useEffect, useState } from "react";
import { copy } from "../messages";

export function useAccount(api, config) {
  const [account, setAccount] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    api
      .getMe(controller.signal)
      .then((data) => {
        if (
          config.page === "dashboard" &&
          (data.role !== "admin" || !data.organization)
        ) {
          window.location.replace(config.urls.workspace);
          return;
        }
        setAccount(data);
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure.status === 401 || failure.status === 403)
          window.location.replace(config.urls.loginPage);
        else setError(copy.accountError);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [api, config]);
  return { account, error, setError, loading };
}
