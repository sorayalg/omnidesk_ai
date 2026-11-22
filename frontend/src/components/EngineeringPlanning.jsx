import EngineeringLabels, { LabelChips } from "./EngineeringLabels";
import { useEffect, useState } from "react";
import { dateTimeText } from "./ui";
export const engineeringStates = {
  pending: {
    label: "Pending",
    color: "border-amber-200 bg-amber-50 text-amber-900",
  },
  queued: {
    label: "Queued",
    color: "border-violet-200 bg-violet-50 text-violet-900",
  },
  in_progress: {
    label: "In progress",
    color: "border-sky-200 bg-sky-50 text-sky-900",
  },
  resolved: {
    label: "Resolved",
    color: "border-emerald-200 bg-emerald-50 text-emerald-900",
  },
};
export function EngineeringStatus({ value }) {
  const state = engineeringStates[value] || engineeringStates.pending;
  return (
    <span
      aria-label={`Engineering status: ${state.label}`}
      className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium ${state.color}`}
    >
      {state.label}
    </span>
  );
}
export function Priority({ value }) {
  const colors = {
    urgent: "bg-red-50 text-red-900",
    high: "bg-orange-50 text-orange-900",
    normal: "bg-slate-100 text-slate-700",
    low: "bg-slate-50 text-slate-500",
  };
  return (
    <span
      className={`rounded px-2 py-1 text-[10px] font-semibold ${colors[value] || colors.normal}`}
    >
      {value || "normal"}
    </span>
  );
}
function canTriage(account, row) {
  return !!account?.id;
}
export function PlanningFields({ ticket, account, busy, onUpdate }) {
  const allowed =
    ["admin", "manager"].includes(account?.role) ||
    !ticket.assigned_to ||
    ticket.assigned_to.id === account.id;
  return (
    <section
      className="space-y-4 border-t border-slate-100 pt-4"
      aria-label="Ticket planning"
    >
      <label className="block text-xs text-slate-600">
        Status
        <select
          aria-label="Engineering status"
          className="mt-1 w-full rounded border border-slate-200 bg-white p-2 text-xs"
          value={ticket.status}
          disabled={busy}
          onChange={(e) => onUpdate({ status: e.target.value })}
        >
          {Object.entries(engineeringStates).map(([value, item]) => (
            <option key={value} value={value}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
      <label className="block text-xs text-slate-600">
        Priority
        <select
          aria-label="Engineering priority"
          className="mt-1 w-full rounded border border-slate-200 bg-white p-2 text-xs"
          value={ticket.priority || "normal"}
          disabled={!allowed || busy}
          onChange={(e) => onUpdate({ priority: e.target.value })}
        >
          {["urgent", "high", "normal", "low"].map((value) => (
            <option key={value}>{value}</option>
          ))}
        </select>
      </label>
      <label className="block text-xs text-slate-600">
        Due date
        <input
          type="date"
          aria-label="Engineering due date"
          className="mt-1 w-full min-w-0 rounded border border-slate-200 bg-white p-2 text-xs"
          value={ticket.due_date || ""}
          disabled={!allowed || busy}
          onChange={(e) => onUpdate({ due_date: e.target.value || null })}
        />
      </label>
      {ticket.is_overdue && (
        <p className="text-xs font-medium text-red-800">Overdue</p>
      )}
      <label className="block text-xs text-slate-600">
        Queue position
        <input
          type="number"
          aria-label="Engineering queue position"
          min={1}
          max={10000}
          defaultValue={ticket.queue_position || 1000}
          key={`${ticket.id}-${ticket.queue_position}`}
          disabled={!allowed || busy}
          className="mt-1 w-full rounded border border-slate-200 bg-white p-2 text-xs"
          onBlur={(e) => {
            const value = Number(e.target.value);
            if (
              Number.isInteger(value) &&
              value >= 1 &&
              value <= 10000 &&
              value !== ticket.queue_position
            )
              onUpdate({ queue_position: value });
          }}
        />
      </label>
      <p className="text-[10px] leading-5 text-slate-500">
        Highest priority first, then queue position and due date. Lower position
        comes first.
      </p>
      <div>
        <h4 className="text-xs font-semibold text-slate-600">Read receipts</h4>
        {ticket.read_by?.length ? (
          <ul className="mt-2 space-y-2">
            {ticket.read_by.map((reader) => (
              <li
                key={reader.id}
                className="text-[11px] leading-5 text-slate-600"
              >
                Read by <strong>{reader.name}</strong>
                {!reader.current && (
                  <span className="text-amber-800"> ? new updates unseen</span>
                )}
                <br />
                <time>{dateTimeText(reader.read_at)}</time>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-xs text-slate-500">Not read yet</p>
        )}
      </div>
    </section>
  );
}
export function EngineeringBoard({
  api,
  account,
  filters,
  onOpen,
  onChanged,
  refresh,
}) {
  const [data, setData] = useState(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const key = JSON.stringify(filters);
  const [pages, setPages] = useState({
    pending: 1,
    queued: 1,
    in_progress: 1,
    resolved: 1,
  });
  const pagesKey = JSON.stringify(pages);
  useEffect(
    () => setPages({ pending: 1, queued: 1, in_progress: 1, resolved: 1 }),
    [key],
  );
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const result = await api.engineeringBoard(
          JSON.parse(key),
          controller.signal,
        );
        for (const column of result.columns) {
          const loaded = JSON.parse(pagesKey)[column.status] || 1;
          for (let page = 2; page <= loaded; page++) {
            const extra = await api.engineeringBoard(
              { ...JSON.parse(key), column: column.status, page },
              controller.signal,
            );
            const next = extra.columns[0];
            if (next) {
              column.results = Array.from(
                new Map(
                  [...column.results, ...next.results].map((row) => [
                    row.id,
                    row,
                  ]),
                ).values(),
              );
              column.has_more = next.has_more;
              column.count = next.count;
            }
          }
        }

        if (!controller.signal.aborted) setData(result);
      } catch {
        if (!controller.signal.aborted) setError("Board could not be loaded.");
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 30000);
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, key, refresh, pagesKey]);
  async function mutate(row, patch) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await api.updateEngineering(row.id, {
        ...patch,
        expected_updated_at: row.updated_at,
      });
      onChanged();
    } catch (e) {
      setError(
        e.code === "engineering_conflict"
          ? "This ticket changed. Refresh the board before moving it."
          : "Could not update this card. Refresh if it changed, and add an investigation result before resolving it.",
      );
    } finally {
      setBusy(false);
    }
  }
  function move(row, status) {
    if (status !== row.status) mutate(row, { status });
  }
  return (
    <section aria-label="Engineering board" className="space-y-3">
      {error && (
        <p role="alert" className="rounded bg-red-50 p-3 text-sm text-red-800">
          {error}
        </p>
      )}
      <p className="text-xs text-slate-500">
        Drag a card to another column, or use its Move menu. Open a card to set
        priority, due date and queue position.
      </p>
      {!data ? (
        <p role="status">Loading board...</p>
      ) : (
        <div className="grid items-start gap-3 md:grid-cols-2 xl:grid-cols-4">
          {data.columns.map((column) => (
            <section
              key={column.status}
              aria-label={`${engineeringStates[column.status].label} column`}
              className="min-h-44 min-w-0 rounded-xl border border-slate-200 bg-slate-100/60 p-3 md:min-h-80"
              onDragOver={(e) => {
                if (!busy) e.preventDefault();
              }}
              onDrop={(e) => {
                e.preventDefault();
                try {
                  const row = JSON.parse(
                    e.dataTransfer.getData("application/x-engineering-ticket"),
                  );
                  const current = data.columns
                    .flatMap((item) => item.results)
                    .find((item) => item.id === row.id);
                  if (current && canTriage(account, current))
                    move(current, column.status);
                } catch {}
              }}
            >
              <header className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-800">
                  {engineeringStates[column.status].label}
                </h3>
                <span className="rounded bg-white px-2 py-1 text-xs text-slate-600">
                  {column.count}
                </span>
              </header>
              <ul className="space-y-3">
                {column.results.map((row) => (
                  <li
                    key={row.id}
                    draggable={!busy && canTriage(account, row)}
                    onDragStart={(e) =>
                      e.dataTransfer.setData(
                        "application/x-engineering-ticket",
                        JSON.stringify({ id: row.id }),
                      )
                    }
                    className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm"
                  >
                    <button
                      type="button"
                      className="w-full space-y-2 text-start"
                      onClick={() => onOpen(row.id)}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] text-slate-500">
                          Ticket #{row.support_ticket_id}
                        </span>
                        <Priority value={row.priority} />
                      </div>
                      <strong
                        className={`block text-sm leading-6 wrap-anywhere ${row.is_unread ? "font-bold text-slate-950" : "font-medium text-slate-700"}`}
                      >
                        {row.is_unread && (
                          <span
                            className="me-1 inline-block size-2 rounded-full bg-sky-600"
                            aria-label="Unread"
                          />
                        )}
                        {row.subject}
                      </strong>
                      <LabelChips labels={row.labels} />
                      <p className="text-xs text-slate-600">
                        {row.assigned_to?.name || "Unassigned"}
                      </p>
                      {row.due_date && (
                        <p
                          className={`text-[11px] ${row.is_overdue ? "font-semibold text-red-800" : "text-slate-500"}`}
                        >
                          Due {row.due_date}
                          {row.is_overdue ? " ? Overdue" : ""}
                        </p>
                      )}
                      <p className="text-[10px] text-slate-500">
                        {row.read_by
                          ?.filter((reader) => reader.current)
                          .map((reader) => reader.name)
                          .join(", ")
                          ? `Read by ${row.read_by
                              .filter((reader) => reader.current)
                              .map((reader) => reader.name)
                              .join(", ")}`
                          : "Not read yet"}
                      </p>
                    </button>
                    {(row.last_moved_by || row.last_assigned_by) && (
                      <div className="mt-2 space-y-1 text-[10px] leading-4 text-slate-500">
                        {row.last_moved_by && (
                          <p>Moved by {row.last_moved_by.name}</p>
                        )}
                        {row.last_assigned_by && (
                          <p>Assigned by {row.last_assigned_by.name}</p>
                        )}
                      </div>
                    )}
                    <div className="mt-3 space-y-2">
                      {row.assigned_to?.id !== account.id && (
                        <button
                          type="button"
                          className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs font-medium text-sky-800 hover:bg-sky-50"
                          disabled={busy}
                          onClick={() =>
                            mutate(row, { assigned_to: account.id })
                          }
                        >
                          Assign to me
                        </button>
                      )}
                      <EngineeringLabels
                        api={api}
                        ticket={row}
                        onChanged={onChanged}
                      />
                    </div>
                    {canTriage(account, row) && (
                      <label className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-2 text-[10px] text-slate-500">
                        Move
                        <select
                          aria-label={`Move ticket #${row.support_ticket_id}`}
                          value={row.status}
                          disabled={busy}
                          className="min-w-0 flex-1 rounded border border-slate-200 bg-white p-1 text-xs"
                          onChange={(e) => move(row, e.target.value)}
                        >
                          {Object.entries(engineeringStates).map(
                            ([value, item]) => (
                              <option key={value} value={value}>
                                {item.label}
                              </option>
                            ),
                          )}
                        </select>
                      </label>
                    )}
                  </li>
                ))}
              </ul>
              {!column.results.length && (
                <p className="p-4 text-center text-xs text-slate-500">
                  No tickets
                </p>
              )}
              {column.has_more && (
                <button
                  type="button"
                  className="mt-3 text-xs text-sky-800 underline"
                  onClick={() =>
                    setPages((current) => ({
                      ...current,
                      [column.status]: (current[column.status] || 1) + 1,
                    }))
                  }
                >
                  Load more cards ({column.results.length} of {column.count})
                </button>
              )}
            </section>
          ))}
        </div>
      )}
    </section>
  );
}
export function EngineeringTeam({ api, refresh, onOpen, onFilter }) {
  const [data, setData] = useState(null),
    [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const value = await api.engineeringWorkload(controller.signal);
        if (!controller.signal.aborted) {
          setData(value);
          setError("");
        }
      } catch {
        if (!controller.signal.aborted)
          setError("Team workload could not be loaded.");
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
    <section aria-label="Engineering team workload" className="space-y-3">
      {error && (
        <p role="alert" className="text-sm text-red-800">
          {error}
        </p>
      )}
      {!data ? (
        <p role="status">Loading team...</p>
      ) : (
        <>
          <p className="text-xs text-slate-600">
            {data.unassigned} open tickets are unassigned.
          </p>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {data.results.map((member) => (
              <article
                key={member.id}
                className="rounded-xl border border-slate-200 bg-white p-4"
              >
                <h3 className="font-semibold text-slate-900">{member.name}</h3>
                <p className="my-2 text-xs leading-6 text-slate-600">
                  {member.pending} pending ? {member.queued} queued ?{" "}
                  {member.in_progress} in progress ? {member.resolved} resolved
                </p>
                <h4 className="mb-2 text-xs font-semibold text-slate-600">
                  Working on
                </h4>
                {member.working_on.length ? (
                  <ul className="space-y-2">
                    {member.working_on.map((row) => (
                      <li key={row.id}>
                        <button
                          type="button"
                          className="w-full rounded border border-slate-100 p-2 text-start text-sm text-sky-900 hover:bg-sky-50"
                          onClick={() => onOpen(row.id)}
                        >
                          Ticket #{row.support_ticket_id} · {row.subject}
                          <span className="mt-1 block">
                            <Priority value={row.priority} />
                            {row.due_date && (
                              <span className="ms-2 text-[10px]">
                                Due {row.due_date}
                              </span>
                            )}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-slate-400">
                    No active investigation
                  </p>
                )}
                <button
                  type="button"
                  className="mt-4 text-xs font-medium text-sky-800 underline"
                  onClick={() => onFilter(member.id)}
                >
                  View all tickets for this member
                </button>
                {member.in_progress > 10 && (
                  <p className="mt-1 text-[10px] text-slate-500">
                    Showing 10 of {member.in_progress} active investigations.
                  </p>
                )}
              </article>
            ))}
          </div>
          {!data.results.length && (
            <p className="rounded-xl border border-dashed border-slate-300 p-6 text-sm text-slate-500">
              No assigned members yet. Assign a card to yourself to get started.
            </p>
          )}
        </>
      )}
    </section>
  );
}
