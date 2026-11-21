import EngineeringComments from "./EngineeringComments";
import EngineeringAlerts from "./EngineeringAlerts";
import { useEffect, useRef, useState, lazy, Suspense } from "react";
import { Alert, dateText as timeText } from "./ui";
const Editor = lazy(() => import("./RichTextEditor"));
function RichTextEditor(props) {
  return (
    <Suspense
      fallback={<p className="p-5 text-sm text-slate-500">Loading editor?</p>}
    >
      <Editor {...props} />
    </Suspense>
  );
}

const states = {
  pending: {
    label: "Pending",
    style: "bg-amber-50 text-amber-900 ring-amber-200",
    dot: "bg-amber-500",
  },
  in_progress: {
    label: "In progress",
    style: "bg-sky-50 text-sky-900 ring-sky-200",
    dot: "bg-sky-600",
  },
  resolved: {
    label: "Resolved",
    style: "bg-emerald-50 text-emerald-900 ring-emerald-200",
    dot: "bg-emerald-600",
  },
};
function Badge({ status }) {
  const item = states[status] || states.pending;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[11px] font-semibold ring-1 ring-inset ${item.style}`}
    >
      <span className={`size-1.5 rounded-full ${item.dot}`} />
      {item.label}
    </span>
  );
}

export default function Engineering({ api, account }) {
  const [status, setStatus] = useState("pending"),
    [page, setPage] = useState(1),
    [search, setSearch] = useState(""),
    [query, setQuery] = useState(""),
    [mine, setMine] = useState(false);
  const [data, setData] = useState(null),
    [selected, setSelected] = useState(
      () =>
        Number(new URLSearchParams(location.search).get("engineering")) || null,
    );
  const [ticket, setTicket] = useState(null),
    [description, setDescription] = useState(null),
    [result, setResult] = useState(null);
  const [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false),
    [refresh, setRefresh] = useState(0),
    [tab, setTab] = useState("description");
  const dirty = description !== null || result !== null;
  const dirtyRef = useRef(dirty);
  dirtyRef.current = dirty;
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const next = await api.engineeringList(
          status,
          page,
          controller.signal,
          query,
          mine,
        );
        if (!controller.signal.aborted) setData(next);
      } catch {
        if (!controller.signal.aborted)
          setError("Engineering tickets could not be loaded.");
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 30000);
      }
    }
    setData(null);
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, status, page, query, mine, refresh]);
  useEffect(() => {
    if (!selected) {
      setTicket(null);
      return;
    }
    const controller = new AbortController();
    setTicket(null);
    api
      .engineeringDetail(selected, controller.signal)
      .then((value) => {
        if (!controller.signal.aborted) {
          setTicket(value);
          setDescription(null);
          setResult(null);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Ticket unavailable.");
      });
    return () => controller.abort();
  }, [api, selected]);
  useEffect(() => {
    function leave(event) {
      if (dirtyRef.current) {
        event.preventDefault();
        event.returnValue = "";
      }
    }
    window.addEventListener("beforeunload", leave);
    return () => window.removeEventListener("beforeunload", leave);
  }, []);
  function choose(id) {
    if (id === selected) return;
    if (
      dirty &&
      !window.confirm("Discard unsaved changes and open another ticket?")
    )
      return;
    setSelected(id);
    setDescription(null);
    setResult(null);
    setTab("description");
    setNotice("");
    setError("");
  }
  async function update(patch) {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const next = await api.updateEngineering(selected, patch);
      setTicket(next);
      if ("description_doc" in patch) setDescription(null);
      if ("result_doc" in patch || "result" in patch) setResult(null);
      setNotice("Changes saved.");
      setRefresh((v) => v + 1);
    } catch {
      setError(
        "Changes could not be saved. Claim the ticket before editing and add a result before resolving. Your edits are preserved.",
      );
    } finally {
      setBusy(false);
    }
  }
  function save(resolve = false) {
    const patch = {};
    if (description) patch.description_doc = description.doc;
    if (result) patch.result_doc = result.doc;
    if (resolve) patch.status = "resolved";
    if (Object.keys(patch).length) update(patch);
  }
  const manager = ["admin", "manager"].includes(account?.role);
  const editable =
    !!ticket &&
    ticket.status !== "resolved" &&
    (manager ||
      (account?.role === "engineer" && ticket.assigned_to?.id === account.id));
  const resultText = result?.text ?? ticket?.result ?? "";
  return (
    <section className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="mb-1 text-[11px] font-semibold uppercase tracking-widest text-slate-500">
            Engineering workspace
          </p>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Engineering tickets
          </h1>
          <p className="mt-2 text-sm text-slate-600">
            Investigate, document and share a clear outcome with support.
          </p>
        </div>
        <button
          className="btn-secondary"
          onClick={() => setRefresh((v) => v + 1)}
        >
          Refresh queue
        </button>
      </header>
      <Alert>{error}</Alert>
      <EngineeringAlerts
        api={api}
        onSelectEngineering={choose}
        onSelect={(id) => {
          location.href = `/tickets/?ticket=${id}`;
        }}
      />
      <div role="status" className="text-sm text-slate-600">
        {notice}
      </div>
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-slate-50/80 px-4 py-3">
          <div className="flex flex-wrap gap-1" aria-label="Engineering queues">
            {["pending", "in_progress", "resolved", "all"].map((value) => (
              <button
                key={value}
                className={`rounded-md px-3 py-2 text-sm font-medium ${status === value ? "bg-white text-sky-900 shadow-sm ring-1 ring-slate-200" : "text-slate-600 hover:bg-slate-200/60"}`}
                aria-pressed={status === value}
                onClick={() => {
                  setStatus(value);
                  setPage(1);
                }}
              >
                {states[value]?.label || "All tickets"}
                <span className="ms-2 rounded bg-slate-100 px-1.5 text-xs tabular-nums text-slate-600">
                  {data?.counts?.[value] ?? "?"}
                </span>
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={mine}
              onChange={(event) => {
                setMine(event.target.checked);
                setPage(1);
              }}
            />
            Assigned to me
          </label>
        </div>
        <div className="grid items-start lg:grid-cols-[270px_minmax(0,1fr)] xl:grid-cols-[290px_minmax(0,1fr)]">
          <aside
            className="min-w-0 border-b border-slate-200 lg:border-e lg:border-b-0"
            aria-label="Engineering ticket list"
          >
            <div className="border-b border-slate-100 p-3">
              <input
                aria-label="Search engineering tickets"
                placeholder="Search subject or issue?"
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm outline-none focus:border-sky-500"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
            {!data ? (
              <p role="status" className="p-5 text-sm text-slate-500">
                Loading tickets?
              </p>
            ) : (
              <>
                <ul className="max-h-[680px] divide-y divide-slate-100 overflow-y-auto">
                  {data.results.map((row) => (
                    <li key={row.id}>
                      <button
                        onClick={() => choose(row.id)}
                        aria-pressed={selected === row.id}
                        className={`w-full border-s-[3px] px-4 py-4 text-start ${selected === row.id ? "border-sky-600 bg-sky-50/70" : "border-transparent hover:bg-slate-50"}`}
                      >
                        <div className="mb-2 flex items-center justify-between gap-2">
                          <span className="text-[11px] font-medium text-slate-500">
                            ENG-{row.id}
                          </span>
                          <Badge status={row.status} />
                        </div>
                        <strong className="line-clamp-2 block text-sm leading-6 text-slate-900">
                          {row.subject}
                        </strong>
                        <p className="mt-2 text-xs text-slate-600">
                          {row.assigned_to?.name || "Unassigned"}
                        </p>
                        <p className="mt-1 text-[10px] text-slate-500">
                          Updated {timeText(row.updated_at)}
                        </p>
                      </button>
                    </li>
                  ))}
                </ul>
                {!data.results.length && (
                  <div className="p-8 text-center">
                    <p className="font-medium text-slate-700">
                      No tickets here
                    </p>
                    <p className="mt-2 text-xs leading-5 text-slate-500">
                      Try another queue or change your search.
                    </p>
                  </div>
                )}
                <footer className="flex items-center justify-between border-t border-slate-200 p-3">
                  <button
                    className="text-xs text-slate-700 disabled:opacity-30"
                    disabled={page === 1}
                    onClick={() => setPage((v) => v - 1)}
                  >
                    Previous
                  </button>
                  <span className="text-xs text-slate-500">
                    {page} / {Math.max(1, Math.ceil(data.count / 25))}
                  </span>
                  <button
                    className="text-xs text-slate-700 disabled:opacity-30"
                    disabled={page * 25 >= data.count}
                    onClick={() => setPage((v) => v + 1)}
                  >
                    Next
                  </button>
                </footer>
              </>
            )}
          </aside>
          <div className="min-w-0">
            {!ticket ? (
              <div className="grid min-h-96 place-content-center p-10 text-center">
                <span className="mb-4 text-3xl text-slate-300">?</span>
                <p className="font-medium text-slate-700">
                  {selected
                    ? "Loading investigation?"
                    : "Select an engineering ticket"}
                </p>
                <p className="mt-2 text-sm text-slate-500">
                  The issue, investigation and outcome appear here.
                </p>
              </div>
            ) : (
              <>
                <header className="space-y-3 border-b border-slate-200 px-5 py-5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-slate-500">
                      ENG-{ticket.id}
                    </span>
                    <Badge status={ticket.status} />
                    <span className="rounded border border-slate-200 px-2 py-1 text-[10px] font-medium text-slate-600">
                      Internal
                    </span>
                    {dirty && (
                      <span className="text-xs text-amber-800">
                        Unsaved changes
                      </span>
                    )}
                  </div>
                  <h2 className="text-xl font-semibold leading-8 tracking-tight text-slate-900 wrap-anywhere">
                    {ticket.subject}
                  </h2>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <a
                      className="text-xs font-medium text-sky-800 underline underline-offset-4"
                      href={`/tickets/?ticket=${ticket.support_ticket_id}`}
                    >
                      Open support ticket #{ticket.support_ticket_id}
                    </a>
                    <div className="flex flex-wrap gap-2">
                      {account?.role === "engineer" &&
                        !ticket.assigned_to &&
                        ticket.status !== "resolved" && (
                          <button
                            disabled={busy}
                            className="btn-secondary"
                            onClick={() => update({ assigned_to: account.id })}
                          >
                            Assign to me
                          </button>
                        )}
                      {editable && (
                        <>
                          <button
                            className="btn-secondary"
                            disabled={busy || !dirty}
                            onClick={() => save()}
                          >
                            Save changes
                          </button>
                          <button
                            className="btn-primary"
                            disabled={busy || !resultText.trim()}
                            onClick={() => save(true)}
                          >
                            Resolve and notify support
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                </header>
                <div className="grid xl:grid-cols-[minmax(0,1fr)_195px]">
                  <div className="min-w-0">
                    <nav
                      aria-label="Investigation sections"
                      className="flex flex-wrap gap-4 border-b border-slate-200 px-5"
                    >
                      {[
                        ["description", "Issue description"],
                        ["result", "Investigation result"],
                        ["history", "History"],
                        ["attachments", "Images & links"],
                      ].map(([value, label]) => (
                        <button
                          key={value}
                          className={`border-b-2 py-3 text-xs font-medium ${tab === value ? "border-sky-600 text-sky-900" : "border-transparent text-slate-600"}`}
                          aria-pressed={tab === value}
                          onClick={() => setTab(value)}
                        >
                          {label}
                        </button>
                      ))}
                    </nav>
                    <div className="bg-slate-100/70 p-4 sm:p-5">
                      {
                        <div
                          className={
                            ["history", "attachments"].includes(tab)
                              ? "hidden"
                              : ""
                          }
                        >
                          <div className="mb-3 flex items-center justify-between gap-2">
                            <h3 className="text-xs font-semibold text-slate-700">
                              {tab === "description"
                                ? "Issue description"
                                : "Investigation result"}
                            </h3>
                            <span className="text-[10px] text-slate-500">
                              {editable ? "Editable document" : "Read only"}
                            </span>
                          </div>
                          <div
                            className={tab === "description" ? "" : "hidden"}
                          >
                            <RichTextEditor
                              key={`${ticket.id}-description`}
                              label="Issue description"
                              initialDoc={ticket.description_doc}
                              initialText={ticket.description}
                              disabled={!editable || busy}
                              onChange={setDescription}
                            />
                          </div>
                          <div className={tab === "result" ? "" : "hidden"}>
                            <RichTextEditor
                              key={`${ticket.id}-result`}
                              label="Investigation result"
                              initialDoc={ticket.result_doc}
                              initialText={ticket.result}
                              disabled={!editable || busy}
                              onChange={setResult}
                              compact
                            />
                          </div>
                          <p className="mt-3 text-[11px] leading-5 text-slate-500">
                            {editable
                              ? "Changes stay in this draft until you save. Internal notes are never emailed to the customer."
                              : ticket.status === "resolved"
                                ? "This investigation is complete."
                                : "The assigned engineer or a manager can edit this document."}
                          </p>
                        </div>
                      }
                      {tab === "attachments" && (
                        <section className="space-y-6 rounded-xl border border-slate-200 bg-white p-5">
                          {["customer", "support"].map((source) => (
                            <div key={source}>
                              <h3 className="mb-3 text-base font-bold text-slate-900">
                                {source === "customer"
                                  ? "Customer screenshots"
                                  : "Support screenshots"}
                              </h3>
                              <div className="grid grid-cols-2 gap-3">
                                {ticket.screenshots
                                  ?.filter((image) => image.source === source)
                                  .map((image) => (
                                    <a
                                      key={image.id}
                                      href={image.url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="overflow-hidden rounded-lg border border-slate-200"
                                    >
                                      <img
                                        className="h-32 w-full bg-slate-50 object-contain"
                                        src={image.url}
                                        alt={image.filename}
                                      />
                                      <span className="block truncate p-2 text-xs text-slate-600">
                                        {image.filename}
                                      </span>
                                    </a>
                                  ))}
                              </div>
                              {!ticket.screenshots?.some(
                                (image) => image.source === source,
                              ) && (
                                <p className="text-xs text-slate-500">
                                  No screenshots attached.
                                </p>
                              )}
                            </div>
                          ))}
                          <div>
                            <h3 className="mb-3 text-base font-bold text-slate-900">
                              Related URLs
                            </h3>
                            {ticket.linked_urls?.length ? (
                              <ul className="list-disc space-y-2 ps-5">
                                {ticket.linked_urls.map((url, index) => (
                                  <li key={index}>
                                    <a
                                      className="text-sm text-sky-800 underline wrap-anywhere"
                                      href={url}
                                      target="_blank"
                                      rel="noreferrer"
                                    >
                                      {url}
                                    </a>
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              <p className="text-xs text-slate-500">
                                No URLs added.
                              </p>
                            )}
                          </div>
                        </section>
                      )}
                      {tab === "history" && (
                        <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
                          <h3 className="text-sm font-semibold text-slate-800">
                            Investigation history
                          </h3>
                          <p className="text-xs leading-6 text-slate-600">
                            Referred by {ticket.created_by?.name}
                            <br />
                            {timeText(ticket.created_at)}
                          </p>
                          {ticket.updates?.map((item) => (
                            <article
                              key={item.id}
                              className="border-t border-slate-100 pt-4"
                            >
                              <p className="mb-2 text-xs font-medium text-slate-600">
                                {item.author?.name} ?{" "}
                                {timeText(item.created_at)}
                              </p>
                              <p className="whitespace-pre-wrap text-sm leading-7 text-slate-800 wrap-anywhere">
                                {item.body}
                              </p>
                            </article>
                          ))}
                          {ticket.resolved_by && (
                            <p className="border-t border-slate-100 pt-4 text-xs leading-6 text-slate-600">
                              Resolved by {ticket.resolved_by.name}
                              <br />
                              {timeText(ticket.resolved_at)}
                            </p>
                          )}
                        </section>
                      )}
                    </div>
                  </div>
                  <aside
                    aria-label="Investigation details"
                    className="space-y-5 border-t border-slate-200 bg-white p-4 xl:border-s xl:border-t-0"
                  >
                    <section className="space-y-3 border-b border-slate-100 pb-4">
                      <h3 className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                        Customer details
                      </h3>
                      <dl className="space-y-3 text-xs">
                        <div>
                          <dt className="text-slate-500">Company</dt>
                          <dd className="mt-1 font-medium text-slate-900 wrap-anywhere">
                            {ticket.customer?.company || "Not provided"}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-slate-500">Customer</dt>
                          <dd className="mt-1 font-medium text-slate-900 wrap-anywhere">
                            {ticket.customer?.name || "Not provided"}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-slate-500">Email</dt>
                          <dd className="mt-1 text-slate-700 wrap-anywhere">
                            {ticket.customer?.email}
                          </dd>
                        </div>
                      </dl>
                    </section>
                    <div>
                      <h3 className="mb-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                        Ownership
                      </h3>
                      <p className="text-xs text-slate-500">
                        Assigned engineer
                      </p>
                      <p className="mt-1 text-sm font-medium text-slate-900">
                        {ticket.assigned_to?.name || "Unassigned"}
                      </p>
                      {manager && ticket.status !== "resolved" && (
                        <label className="mt-3 block text-xs text-slate-600">
                          Assign engineer
                          <select
                            aria-label="Assign engineer"
                            className="mt-1 w-full rounded border border-slate-200 bg-white p-2 text-xs"
                            value={ticket.assigned_to?.id || ""}
                            disabled={busy}
                            onChange={(event) =>
                              update({
                                assigned_to: event.target.value
                                  ? Number(event.target.value)
                                  : null,
                              })
                            }
                          >
                            <option value="">Unassigned</option>
                            {data?.engineers.map((user) => (
                              <option key={user.id} value={user.id}>
                                {user.name}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                    </div>
                    <div className="border-t border-slate-100 pt-4">
                      <h3 className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                        Status
                      </h3>
                      {editable ? (
                        <select
                          aria-label="Investigation status"
                          className="w-full rounded border border-slate-200 bg-white p-2 text-xs"
                          value={ticket.status}
                          disabled={busy}
                          onChange={(event) =>
                            update({ status: event.target.value })
                          }
                        >
                          <option value="pending">Pending</option>
                          <option value="in_progress">In progress</option>
                        </select>
                      ) : (
                        <Badge status={ticket.status} />
                      )}
                    </div>
                    <dl className="space-y-4 border-t border-slate-100 pt-4 text-xs">
                      <div>
                        <dt className="text-slate-500">Referred by</dt>
                        <dd className="mt-1 font-medium text-slate-800">
                          {ticket.created_by?.name}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Created</dt>
                        <dd className="mt-1 leading-5 text-slate-700">
                          {timeText(ticket.created_at)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Last saved</dt>
                        <dd className="mt-1 leading-5 text-slate-700">
                          {timeText(ticket.updated_at)}
                        </dd>
                      </div>
                      {ticket.resolved_by && (
                        <div>
                          <dt className="text-slate-500">Resolved by</dt>
                          <dd className="mt-1 font-medium text-slate-800">
                            {ticket.resolved_by.name}
                          </dd>
                        </div>
                      )}
                    </dl>
                  </aside>
                </div>
                <EngineeringComments
                  key={ticket.id}
                  api={api}
                  ticketId={ticket.id}
                />
              </>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
