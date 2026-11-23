import EngineeringLabels, { LabelChips } from "./EngineeringLabels";
import EngineeringCardDialog from "./EngineeringCardDialog";
import {
  EngineeringBoard,
  EngineeringTeam,
  PlanningFields,
  Priority,
} from "./EngineeringPlanning";
import { draftKey, readDraft, writeDraft, clearDraft } from "../drafts";
import EngineeringComments from "./EngineeringComments";
import EngineeringAlerts from "./EngineeringAlerts";
import { useEffect, useRef, useState, lazy, Suspense } from "react";
import { Alert, dateTimeText as timeText } from "./ui";
const Editor = lazy(() => import("./RichTextEditor"));
function RichTextEditor(props) {
  return (
    <Suspense
      fallback={<p className="p-5 text-sm text-slate-500">Loading editor...</p>}
    >
      <Editor {...props} />
    </Suspense>
  );
}

const states = {
  queued: {
    label: "Queued",
    style: "bg-violet-50 text-violet-900 ring-violet-200",
    dot: "bg-violet-500",
  },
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

function activityValue(key, value, engineers) {
  if (value === null || value === undefined) return "Not set";
  if (key === "assigned_to")
    return (
      engineers?.find((member) => member.id === value)?.name || "Team member"
    );
  if (key === "status") return states[value]?.label || value;
  if (key === "priority")
    return String(value).charAt(0).toUpperCase() + String(value).slice(1);
  return String(value);
}
export default function Engineering({ api, account }) {
  const [search, setSearch] = useState(""),
    [query, setQuery] = useState(""),
    [mine, setMine] = useState(false);
  const [workspaceView, setWorkspaceView] = useState("board"),
    [assignee, setAssignee] = useState(""),
    [unreadOnly, setUnreadOnly] = useState(false),
    [priorityFilter, setPriorityFilter] = useState("");
  const [detailOpen, setDetailOpen] = useState(
    () => !!new URLSearchParams(location.search).get("engineering"),
  );
  const [availableLabels, setAvailableLabels] = useState([]),
    [labelFilter, setLabelFilter] = useState("");
  const readAttempt = useRef(null);
  const [detailRefresh, setDetailRefresh] = useState(0);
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
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const [next, labels] = await Promise.all([
          api.engineeringList("all", 1, controller.signal),
          api.engineeringLabels(),
        ]);
        if (!controller.signal.aborted) setAvailableLabels(labels.results);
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
  }, [api, refresh]);
  useEffect(() => {
    if (!selected || !detailOpen) {
      setTicket(null);
      return;
    }
    const controller = new AbortController();
    let timer;
    let initial = true;
    setTicket(null);
    async function load() {
      try {
        if (!initial && dirtyRef.current) return;
        const value = await api.engineeringDetail(selected, controller.signal);
        if (controller.signal.aborted || (!initial && dirtyRef.current)) return;
        setTicket(value);
        if (initial) {
          const restored = readDraft(
            draftKey(account, "engineering", selected),
            {},
          );
          setDescription(restored.description || null);
          setResult(restored.result || null);
          initial = false;
        }
      } catch {
        if (!controller.signal.aborted)
          setError("Ticket could not be updated. Your draft is preserved.");
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 30000);
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, selected, detailRefresh, detailOpen]);
  useEffect(() => {
    if (!ticket || !ticket.is_unread || !detailOpen) return;
    const key = `${ticket.id}:${ticket.revision}`;
    if (readAttempt.current === key) return;
    readAttempt.current = key;
    let alive = true;
    api
      .markEngineeringRead(ticket.id, ticket.revision)
      .then((value) => {
        if (alive) {
          setTicket((current) =>
            current?.id === value.id
              ? {
                  ...current,
                  is_unread: value.is_unread,
                  read_by: value.read_by,
                }
              : current,
          );
          setRefresh((v) => v + 1);
        }
      })
      .catch(() => {
        readAttempt.current = null;
      });
    return () => {
      alive = false;
    };
  }, [api, ticket?.id, ticket?.revision, ticket?.is_unread, detailOpen]);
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
  function closeCard() {
    setDetailOpen(false);
    const url = new URL(location.href);
    url.searchParams.delete("engineering");
    history.replaceState(null, "", url);
  }
  function choose(id) {
    const url = new URL(location.href);
    url.searchParams.set("engineering", id);
    history.replaceState(null, "", url);
    setDetailOpen(true);
    if (id === selected) {
      readAttempt.current = null;
      setDetailRefresh((value) => value + 1);
      return;
    }
    if (
      dirty &&
      !window.confirm(
        "Your unsaved text is kept in this tab. Open another ticket?",
      )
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
      const next = await api.updateEngineering(selected, {
        ...patch,
        expected_updated_at: ticket.updated_at,
      });
      setTicket(next);
      if ("description_doc" in patch) setDescription(null);
      if ("result_doc" in patch || "result" in patch) setResult(null);
      const remaining = {
        description: "description_doc" in patch ? null : description,
        result: "result_doc" in patch || "result" in patch ? null : result,
      };
      if (!remaining.description && !remaining.result)
        clearDraft(draftKey(account, "engineering", selected));
      else writeDraft(draftKey(account, "engineering", selected), remaining);
      setNotice("Changes saved.");
      setRefresh((v) => v + 1);
    } catch (err) {
      setError(
        err.code === "engineering_conflict"
          ? "This investigation was changed by a teammate. Your draft is preserved. Reload the ticket to review the latest version before saving."
          : "Changes could not be saved. Claim the ticket before editing and add a result before resolving. Your edits are preserved.",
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
    (manager || ticket.assigned_to?.id === account.id);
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
      {!detailOpen && <Alert>{error}</Alert>}
      <EngineeringAlerts
        api={api}
        onSelectEngineering={choose}
        onSelect={(id) => {
          location.href = `/tickets/?ticket=${id}`;
        }}
      />
      {!detailOpen && (
        <div role="status" className="text-sm text-slate-600">
          {notice}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-3">
        <nav aria-label="Engineering views" className="flex gap-1">
          {[
            ["board", "Board"],
            ["team", "Team workload"],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={workspaceView === value}
              className={`rounded-lg px-3 py-2 text-sm font-medium ${workspaceView === value ? "bg-sky-50 text-sky-900" : "text-slate-600 hover:bg-slate-50"}`}
              onClick={() => setWorkspaceView(value)}
            >
              {label}
            </button>
          ))}
        </nav>
        <div
          className={`flex flex-wrap items-center gap-3 ${workspaceView === "team" ? "hidden" : ""}`}
        >
          <input
            aria-label="Search engineering tickets"
            placeholder="Search ticket #123 or keywords..."
            className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm outline-none focus:border-sky-500 sm:w-48"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />

          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(e) => {
                setUnreadOnly(e.target.checked);
              }}
            />
            Unread only
          </label>
          <select
            aria-label="Filter by member"
            className="max-w-44 rounded border border-slate-200 bg-white p-2 text-xs"
            value={assignee}
            onChange={(e) => {
              setAssignee(e.target.value);
              setMine(false);
            }}
          >
            <option value="">All members</option>
            <option value="unassigned">Unassigned</option>
            {data?.engineers.map((user) => (
              <option key={user.id} value={user.id}>
                {user.name}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={mine}
              onChange={(e) => setMine(e.target.checked)}
            />
            Assigned to me
          </label>
          <select
            aria-label="Filter by label"
            className="max-w-40 rounded border border-slate-200 bg-white p-2 text-xs"
            value={labelFilter}
            onChange={(e) => setLabelFilter(e.target.value)}
          >
            <option value="">All labels</option>
            {availableLabels.map((label) => (
              <option key={label.id} value={label.id}>
                {label.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by priority"
            className="rounded border border-slate-200 bg-white p-2 text-xs"
            value={priorityFilter}
            onChange={(e) => {
              setPriorityFilter(e.target.value);
            }}
          >
            <option value="">All priorities</option>
            {["urgent", "high", "normal", "low"].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </div>
      </div>
      <EngineeringLabels
        api={api}
        onChanged={() => setRefresh((value) => value + 1)}
      />
      {workspaceView === "board" && (
        <EngineeringBoard
          api={api}
          account={account}
          filters={{
            q: query,
            mine: mine ? "1" : "0",
            assignee,
            unread: unreadOnly ? "1" : "0",
            priority: priorityFilter,
            label: labelFilter,
          }}
          refresh={refresh}
          onOpen={choose}
          onChanged={() => setRefresh((v) => v + 1)}
        />
      )}
      {workspaceView === "team" && (
        <EngineeringTeam
          api={api}
          refresh={refresh}
          onOpen={choose}
          onFilter={(id) => {
            setAssignee(String(id));
            setMine(false);

            setWorkspaceView("board");
          }}
        />
      )}
      {detailOpen && selected && (
        <EngineeringCardDialog busy={busy} onClose={closeCard}>
          <Alert>{error}</Alert>
          <p role="status" className="px-5 pt-3 text-xs text-slate-600">
            {notice}
          </p>
          {!ticket ? (
            <div className="grid min-h-96 place-content-center p-10 text-center">
              <span className="mb-4 text-3xl text-slate-300">?</span>
              <p className="font-medium text-slate-700">
                {selected
                  ? "Loading investigation..."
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
                    Ticket #{ticket.support_ticket_id}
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
                    Open support conversation
                  </a>
                  <div className="flex flex-wrap gap-2">
                    {ticket.assigned_to?.id !== account.id && (
                      <button
                        disabled={busy}
                        className="btn-secondary"
                        onClick={() => update({ assigned_to: account.id })}
                      >
                        Assign to me
                      </button>
                    )}
                    {ticket.status !== "resolved" && (
                      <>
                        <button
                          type="button"
                          className="btn-secondary"
                          disabled={busy || ticket.status === "queued"}
                          onClick={() => update({ status: "queued" })}
                        >
                          Send to queue
                        </button>
                        <button
                          type="button"
                          className="btn-secondary"
                          disabled={
                            busy ||
                            (ticket.status === "in_progress" &&
                              ticket.assigned_to?.id === account.id)
                          }
                          onClick={() =>
                            update({
                              status: "in_progress",
                              assigned_to: account.id,
                            })
                          }
                        >
                          Start work
                        </button>
                      </>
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
              <div className="px-5 pb-3">
                <LabelChips labels={ticket.labels} />
              </div>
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
                        <div className={tab === "description" ? "" : "hidden"}>
                          <RichTextEditor
                            key={`${ticket.id}-description-${ticket.revision}`}
                            label="Issue description"
                            initialDoc={
                              description?.doc || ticket.description_doc
                            }
                            initialText={ticket.description}
                            disabled={!editable || busy}
                            onChange={(value) => {
                              setDescription(value);
                              writeDraft(
                                draftKey(account, "engineering", ticket.id),
                                { description: value, result },
                              );
                            }}
                          />
                        </div>
                        <div className={tab === "result" ? "" : "hidden"}>
                          <RichTextEditor
                            key={`${ticket.id}-result-${ticket.revision}`}
                            label="Investigation result"
                            initialDoc={result?.doc || ticket.result_doc}
                            initialText={ticket.result}
                            disabled={!editable || busy}
                            onChange={(value) => {
                              setResult(value);
                              writeDraft(
                                draftKey(account, "engineering", ticket.id),
                                { description, result: value },
                              );
                            }}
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
                        {ticket.activity?.map((event) => (
                          <article
                            key={event.id}
                            className="border-t border-slate-100 pt-3 text-xs leading-6 text-slate-600"
                          >
                            <strong>{event.actor?.name}</strong> ?{" "}
                            {timeText(event.at)}
                            <p>
                              {{
                                updated: "Updated ticket",
                                comment_added: "Added a comment",
                                comment_edited: "Edited a comment",
                                customer_information:
                                  "Added customer information",
                              }[event.kind] || "Updated investigation"}
                            </p>
                            {Object.entries(event.changes || {})
                              .filter(
                                ([, value]) =>
                                  value && typeof value === "object",
                              )
                              .map(([key, value]) => (
                                <p key={key}>
                                  {{
                                    status: "Status",
                                    assigned_to: "Engineer",
                                    priority: "Priority",
                                    due_date: "Due date",
                                    queue_position: "Queue position",
                                    label: "Label",
                                    label_color: "Label color",
                                  }[key] || "Changed"}
                                  :{" "}
                                  {activityValue(
                                    key,
                                    value.from,
                                    data?.engineers,
                                  )}{" "}
                                  ?{" "}
                                  {activityValue(
                                    key,
                                    value.to,
                                    data?.engineers,
                                  )}
                                </p>
                              ))}
                          </article>
                        ))}
                        {ticket.updates?.map((item) => (
                          <article
                            key={item.id}
                            className="border-t border-slate-100 pt-4"
                          >
                            <p className="mb-2 text-xs font-medium text-slate-600">
                              {item.author?.name} ? {timeText(item.created_at)}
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
                    <p className="text-xs text-slate-500">Assigned to</p>
                    <p className="mt-1 text-sm font-medium text-slate-900">
                      {ticket.assigned_to?.name || "Unassigned"}
                    </p>
                    {manager && ticket.status !== "resolved" && (
                      <label className="mt-3 block text-xs text-slate-600">
                        Assign member
                        <select
                          aria-label="Assign member"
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
                  <EngineeringLabels
                    api={api}
                    ticket={ticket}
                    onChanged={() => {
                      setRefresh((value) => value + 1);
                      setDetailRefresh((value) => value + 1);
                    }}
                  />
                  <PlanningFields
                    ticket={ticket}
                    account={account}
                    busy={busy}
                    onUpdate={update}
                  />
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
                account={account}
                ticketId={ticket.id}
              />
            </>
          )}
        </EngineeringCardDialog>
      )}
    </section>
  );
}
