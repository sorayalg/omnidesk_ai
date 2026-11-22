import { useEffect, useState } from "react";
export default function EngineeringAlerts({
  api,
  onSelect,
  onSelectEngineering,
}) {
  const [data, setData] = useState(null),
    [refresh, setRefresh] = useState(0),
    [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const next = await api.engineeringNotifications(controller.signal);
        if (!controller.signal.aborted) {
          setData(next);
          setError("");
        }
      } catch {
        if (!controller.signal.aborted)
          setError("Engineering notifications could not be loaded.");
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 30000);
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, refresh]);
  return (
    <div className="space-y-2">
      {error && (
        <p role="status" className="text-xs text-amber-700">
          {error}
        </p>
      )}
      {data?.count > 0 && (
        <p className="text-xs font-semibold text-slate-600" role="status">
          Engineering notifications{" "}
          <span className="ms-1 rounded-full bg-emerald-100 px-2 py-0.5 text-emerald-900">
            {data.count}
          </span>
        </p>
      )}
      {data?.results.map((row) => (
        <div
          key={row.id}
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm"
        >
          <button
            className="text-start text-emerald-900"
            onClick={() => {
              if (row.kind === "mention") {
                if (onSelectEngineering)
                  onSelectEngineering(row.engineering_ticket_id);
                else
                  location.href = `/engineering/?engineering=${row.engineering_ticket_id}`;
              } else onSelect(row.support_ticket_id);
            }}
          >
            {row.kind === "mention"
              ? "You were mentioned:"
              : "Engineering result ready:"}{" "}
            {row.subject} (#{row.support_ticket_id})
          </button>
          <button
            className="text-xs underline"
            onClick={async () => {
              try {
                await api.readEngineeringNotification(row.id);
                setRefresh((v) => v + 1);
              } catch {
                setError("Could not mark notification as read.");
              }
            }}
          >
            Mark read
          </button>
        </div>
      ))}
    </div>
  );
}
