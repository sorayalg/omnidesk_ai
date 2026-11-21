import EngineeringLink from "./EngineeringLink";
import EngineeringAlerts from "./EngineeringAlerts";
import { useEffect, useRef, useState } from "react";
import { Alert, Icon } from "./ui";
import { ticketCopy as t } from "../ticketMessages";
import TicketAnalytics from "./TicketAnalytics";
import TicketTabs from "./TicketTabs";

const statusStyle = {
  awaiting_support_reply: "bg-amber-50 text-amber-900 ring-amber-200",
  awaiting_engineering_reply: "bg-violet-50 text-violet-900 ring-violet-200",
  awaiting_customer_reply: "bg-sky-50 text-sky-900 ring-sky-200",
  non_support: "bg-slate-100 text-slate-600 ring-slate-300",
  pending: "bg-amber-50 text-amber-800 ring-amber-200",
  first_replied: "bg-sky-50 text-sky-800 ring-sky-200",
  resolved: "bg-emerald-50 text-emerald-800 ring-emerald-200",
};
function timeText(value) {
  if (!value) return "-";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}
function Avatar({ name, support = false, small = false }) {
  const initials = (name || "?")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0])
    .join("")
    .toUpperCase();
  return (
    <span
      aria-hidden="true"
      className={`grid shrink-0 place-items-center rounded-full font-semibold ${small ? "size-6 text-[10px]" : "size-10 text-sm"} ${support ? "bg-sky-100 text-sky-700" : "bg-slate-100 text-slate-600"}`}
    >
      {initials}
    </span>
  );
}
function Status({ value }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset ${statusStyle[value]}`}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {t[value]}
    </span>
  );
}
function ReplyIdentity({ reply }) {
  return (
    <span>{reply ? reply.agent?.name || t.externalReply : t.noReply}</span>
  );
}

export default function Tickets({ api, admin = false, account }) {
  const [view, setView] = useState(() =>
    new URLSearchParams(location.search).get("view") === "analytics"
      ? "analytics"
      : "inbox",
  );
  const [status, setStatus] = useState("all");
  const [ownership, setOwnership] = useState("all");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState(
    () => Number(new URLSearchParams(location.search).get("ticket")) || null,
  );
  const [data, setData] = useState(null);
  const [mailboxes, setMailboxes] = useState(null);
  const [members, setMembers] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [notice] = useState(() => {
    const result = new URLSearchParams(location.search).get("gmail");
    return result === "connected"
      ? t.connected
      : result === "failed"
        ? t.failed
        : "";
  });
  useEffect(() => {
    const url = new URL(location.href);
    if (url.searchParams.has("gmail")) {
      url.searchParams.delete("gmail");
      history.replaceState(null, "", url);
    }
  }, []);
  useEffect(() => {
    if (view !== "inbox") return;
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const [tickets, boxes, people] = await Promise.all([
          api.tickets(status, page, controller.signal, ownership),
          api.mailboxes(controller.signal),
          api.ticketAssignees(controller.signal),
        ]);
        if (!controller.signal.aborted) {
          setData(tickets);
          setMailboxes(boxes);
          setMembers(people.results);
          setError("");
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(t.error);
          if ([401, 403].includes(err.status)) {
            setData(null);
            setSelected(null);
            setMailboxes(null);
            setMembers([]);
          }
        }
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 30000);
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, status, ownership, page, refresh, view]);
  function filter(nextStatus, nextOwnership) {
    if (nextStatus === status && nextOwnership === ownership && page === 1)
      return;
    setStatus(nextStatus);
    setOwnership(nextOwnership);
    setPage(1);
    setSelected(null);
    setData(null);
  }
  async function connect() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const { url } = await api.connectGmail();
      const target = new URL(url);
      if (
        target.protocol !== "https:" ||
        target.hostname !== "accounts.google.com"
      )
        throw new Error();
      location.assign(target.href);
    } catch {
      setError(t.actionError);
      setBusy(false);
    }
  }
  async function disconnect(id) {
    if (busy || !window.confirm(t.confirmDisconnect)) return;
    setBusy(true);
    try {
      await api.disconnectGmail(id);
      setRefresh((value) => value + 1);
    } catch {
      setError(t.actionError);
    } finally {
      setBusy(false);
    }
  }
  const loaded = data && data.page === page;
  const inboxTab =
    ownership === "engineering"
      ? "engineering"
      : status === "non_support"
        ? "non_support"
        : ownership === "mine"
          ? "mine"
          : status === "pending"
            ? "awaiting"
            : "all";
  const inboxLabel =
    inboxTab === "engineering"
      ? t.referredEngineering
      : inboxTab === "non_support"
        ? t.non_support
        : inboxTab === "mine"
          ? t.mine
          : inboxTab === "awaiting"
            ? t.awaitingReply
            : t.all;
  const tabs = (
    <TicketTabs
      label={t.ticketViews}
      prefix="ticket-view"
      value={view}
      items={[
        { value: "inbox", label: t.inbox },
        { value: "analytics", label: t.ticketAnalytics },
      ]}
      onChange={(next) => {
        setView(next);
        const url = new URL(location.href);
        if (next === "analytics") url.searchParams.set("view", "analytics");
        else url.searchParams.delete("view");
        history.replaceState(null, "", url);
      }}
    />
  );
  if (view === "analytics")
    return (
      <div className="space-y-5">
        {tabs}
        <section
          id="ticket-view-panel"
          role="tabpanel"
          aria-labelledby="ticket-view-analytics"
        >
          <TicketAnalytics api={api} activityBase="/tickets/analytics/" />
        </section>
      </div>
    );
  return (
    <div className="space-y-5">
      {tabs}
      <EngineeringAlerts
        api={api}
        onSelect={(id) => {
          setSelected(id);
          setRefresh((value) => value + 1);
        }}
      />
      <section
        id="ticket-view-panel"
        role="tabpanel"
        aria-labelledby="ticket-view-inbox"
        className="space-y-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-slate-500">{t.shared}</p>
          <div className="flex gap-2">
            <button
              className="btn-secondary"
              onClick={() => setRefresh((value) => value + 1)}
            >
              <Icon name="refresh" className="size-4" />
              {t.refresh}
            </button>
            {admin && (
              <button
                className="btn-primary"
                disabled={busy || !mailboxes?.configured}
                onClick={connect}
              >
                <Icon name="plus" className="size-4" />
                {t.connect}
              </button>
            )}
          </div>
        </div>
        <Alert success>{notice}</Alert>
        <Alert>{error}</Alert>
        {mailboxes?.results.some(
          (mailbox) =>
            [
              "retrying",
              "stale",
              "reconnect_required",
              "disconnected",
            ].includes(mailbox.health) || mailbox.import_issue_count > 0,
        ) && (
          <section aria-label={t.intakeHealth} className="space-y-3">
            {mailboxes.results
              .filter(
                (mailbox) =>
                  [
                    "retrying",
                    "stale",
                    "reconnect_required",
                    "disconnected",
                  ].includes(mailbox.health) || mailbox.import_issue_count > 0,
              )
              .map((mailbox) => (
                <div
                  key={mailbox.id}
                  role="status"
                  className="space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"
                >
                  <strong className="block wrap-anywhere">
                    {mailbox.email}
                  </strong>
                  <p>
                    {mailbox.health === "reconnect_required"
                      ? t.reconnectRequired
                      : mailbox.health === "disconnected"
                        ? t.disconnectedIntake
                        : mailbox.health === "stale"
                          ? t.syncStale
                          : mailbox.health === "retrying"
                            ? t.syncDelayed
                            : ""}
                  </p>
                  {mailbox.import_issue_count > 0 && (
                    <p>
                      {t.importAttention} ({mailbox.import_issue_count})
                    </p>
                  )}
                  {mailbox.next_retry_at && (
                    <p className="text-xs">
                      {t.nextRetry}: {timeText(mailbox.next_retry_at)}
                    </p>
                  )}
                </div>
              ))}
          </section>
        )}
        {mailboxes && !mailboxes.configured && <Alert notice>{t.setup}</Alert>}
        {!!mailboxes?.results.length && (
          <details className="panel overflow-hidden">
            <summary className="cursor-pointer px-5 py-3 text-sm font-medium text-slate-600">
              {t.connectedMailboxes}
              <span className="ms-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs">
                {
                  mailboxes.results.filter((mailbox) => mailbox.is_active)
                    .length
                }
              </span>
            </summary>
            <div className="divide-y divide-slate-100 border-t border-slate-100">
              {mailboxes.results.map((mailbox) => (
                <div
                  key={mailbox.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm"
                >
                  <div className="min-w-0">
                    <strong className="block wrap-anywhere">
                      {mailbox.email}
                    </strong>
                    <span
                      className={`text-xs ${mailbox.sync_error ? "text-amber-700" : "text-slate-500"}`}
                    >
                      {!mailbox.is_active
                        ? t.disconnected
                        : mailbox.sync_error
                          ? t.syncError
                          : mailbox.last_synced_at
                            ? `${t.synced}: ${timeText(mailbox.last_synced_at)}`
                            : t.waiting}
                    </span>
                  </div>
                  {admin && mailbox.is_active && (
                    <button
                      className="btn-secondary"
                      disabled={busy}
                      onClick={() => disconnect(mailbox.id)}
                    >
                      {t.disconnect}
                    </button>
                  )}
                </div>
              ))}
            </div>
          </details>
        )}
        <TicketTabs
          prefix="inbox-filter"
          label={t.inboxFilters}
          value={inboxTab}
          items={[
            {
              value: "all",
              label: t.all,
              count: data?.tab_counts?.all ?? null,
            },
            {
              value: "awaiting",
              label: t.awaitingReply,
              count: data?.tab_counts?.awaiting ?? null,
            },
            {
              value: "mine",
              label: t.mine,
              count: data?.tab_counts?.mine ?? null,
            },
            {
              value: "engineering",
              label: t.referredEngineering,
              count: data?.tab_counts?.engineering ?? null,
            },
            {
              value: "non_support",
              label: t.non_support,
              count: data?.tab_counts?.non_support ?? null,
            },
          ]}
          onChange={(next) =>
            filter(
              next === "non_support"
                ? "non_support"
                : next === "awaiting"
                  ? "pending"
                  : "all",
              next === "engineering"
                ? "engineering"
                : next === "mine"
                  ? "mine"
                  : "all",
            )
          }
        />
        <section
          id="inbox-filter-panel"
          role="tabpanel"
          aria-labelledby={`inbox-filter-${inboxTab}`}
        >
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(17rem,0.9fr)_minmax(0,1.7fr)]">
            <section
              className="panel min-w-0 overflow-hidden"
              aria-label={inboxLabel}
            >
              <header className="flex items-center justify-between border-b border-slate-100 px-4 py-4">
                <h2 className="text-sm font-semibold">{t.conversations}</h2>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-500">
                  {data?.count ?? "-"}
                </span>
              </header>
              {!loaded ? (
                <p className="p-5 text-sm text-slate-500" role="status">
                  {error || t.loading}
                </p>
              ) : !data.results.length ? (
                <div className="space-y-3 px-5 py-12 text-center">
                  <Icon name="mail" className="mx-auto size-8 text-slate-300" />
                  <p className="text-sm text-slate-500">{t.empty}</p>
                </div>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.results.map((ticket) => (
                    <li key={ticket.id}>
                      <button
                        onClick={() => setSelected(ticket.id)}
                        aria-pressed={selected === ticket.id}
                        className={`w-full border-s-[3px] p-4 text-start transition ${selected === ticket.id ? "border-sky-500 bg-sky-50/70" : "border-transparent hover:bg-slate-50"}`}
                      >
                        <div className="mb-3 flex items-center gap-2">
                          <Avatar
                            name={ticket.customer_name || ticket.customer_email}
                            small
                          />
                          <span className="min-w-0 flex-1 truncate text-xs font-medium text-slate-600">
                            {ticket.customer_name || ticket.customer_email}
                          </span>
                          <span className="text-[10px] text-slate-400">
                            #{ticket.id}
                          </span>
                          <Status
                            value={ticket.waiting_status || ticket.status}
                          />
                        </div>
                        <strong className="block truncate text-sm font-semibold">
                          {ticket.subject}
                        </strong>
                        <p className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">
                          {ticket.preview}
                        </p>
                        {ticket.engineering_tickets?.[0] && (
                          <p className="mt-2 text-xs font-medium leading-5 text-slate-700">
                            {ticket.engineering_tickets[0].status === "resolved"
                              ? `Resolved by ${ticket.engineering_tickets[0].resolved_by?.name || "engineering team"}`
                              : ticket.engineering_tickets[0].assigned_to
                                ? `Engineer: ${ticket.engineering_tickets[0].assigned_to.name}`
                                : "Awaiting engineering assignment"}
                          </p>
                        )}
                        <div className="mt-3 flex min-w-0 items-center justify-between gap-2">
                          <span
                            className={`truncate rounded-full px-2 py-1 text-[11px] ${ticket.assigned_to ? "bg-sky-100/70 text-sky-800" : "bg-slate-100 text-slate-500"}`}
                          >
                            {ticket.assigned_to?.name || t.unassigned}
                          </span>
                          <time className="shrink-0 text-[10px] text-slate-400">
                            {timeText(ticket.last_message_at)}
                          </time>
                        </div>
                        {ticket.status === "non_support" && (
                          <p className="mt-2 text-xs text-slate-600">
                            {ticket.non_support_by
                              ? `${t.nonSupportBy}: ${ticket.non_support_by.name}`
                              : t.nonSupportUnknown}
                            {ticket.non_support_at && (
                              <time className="mt-1 block text-[10px] text-slate-400">
                                {timeText(ticket.non_support_at)}
                              </time>
                            )}
                          </p>
                        )}
                        <p className="mt-2 truncate text-[10px] text-slate-400">
                          {t.lastReply}:{" "}
                          <ReplyIdentity reply={ticket.last_reply} />
                        </p>
                      </button>
                      {ownership === "engineering" &&
                        ticket.engineering_tickets?.[0] && (
                          <a
                            className="mx-4 mb-4 inline-block text-xs font-medium text-sky-800 underline underline-offset-4 hover:text-sky-950"
                            href={`/engineering/?engineering=${ticket.engineering_tickets[0].id}`}
                          >
                            Engineering ticket #
                            {ticket.engineering_tickets[0].id}
                          </a>
                        )}
                    </li>
                  ))}
                </ul>
              )}
              <footer className="flex items-center justify-between gap-2 border-t border-slate-100 p-3">
                <button
                  className="btn-secondary"
                  disabled={page === 1}
                  onClick={() => {
                    setPage(page - 1);
                    setData(null);
                  }}
                >
                  {t.previous}
                </button>
                <span className="text-xs text-slate-400">{page}</span>
                <button
                  className="btn-secondary"
                  disabled={!data || page * 25 >= data.count}
                  onClick={() => {
                    setPage(page + 1);
                    setData(null);
                  }}
                >
                  {t.next}
                </button>
              </footer>
            </section>
            {selected ? (
              <Conversation
                key={selected}
                id={selected}
                api={api}
                account={account}
                members={members}
                refreshKey={refresh}
                onChange={() => setRefresh((value) => value + 1)}
              />
            ) : (
              <section className="panel grid min-h-96 place-content-center gap-4 px-8 py-16 text-center">
                <span className="mx-auto grid size-16 place-items-center rounded-2xl bg-sky-50 text-sky-500">
                  <Icon name="mail" className="size-8" />
                </span>
                <h2 className="text-lg font-semibold text-slate-700">
                  {t.choose}
                </h2>
                <p className="mx-auto max-w-xs text-sm leading-6 text-slate-400">
                  {t.chooseHelp}
                </p>
              </section>
            )}
          </div>
        </section>
      </section>
    </div>
  );
}

export function Conversation({
  id,
  api,
  account,
  members,
  refreshKey,
  onChange,
}) {
  const [ticket, setTicket] = useState(null);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [draftBusy, setDraftBusy] = useState(false);
  const [draftError, setDraftError] = useState("");
  const [draftNote, setDraftNote] = useState("");
  const draftAttempt = useRef(null);
  const bodyRef = useRef(body);
  bodyRef.current = body;
  const submission = useRef(null);
  const mounted = useRef(false);
  const actionLock = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const next = await api.ticket(id, null, controller.signal);
        if (!controller.signal.aborted)
          setTicket((previous) => {
            if (previous?.assignment_version > next.assignment_version) {
              next.assigned_to = previous.assigned_to;
              next.assigned_at = previous.assigned_at;
              next.assignment_version = previous.assignment_version;
            }
            if (
              !previous?.messages.length ||
              !next.messages.length ||
              previous.messages[0].id >= next.messages[0].id
            )
              return next;
            return {
              ...next,
              messages: [
                ...previous.messages.filter(
                  (message) => message.id < next.messages[0].id,
                ),
                ...next.messages,
              ],
              older_before: previous.older_before,
            };
          });
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(t.error);
          if ([401, 403, 404].includes(err.status)) setTicket(null);
        }
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 30000);
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, id, refresh, refreshKey]);
  useEffect(() => {
    const last = ticket?.messages.at(-1);
    if (
      !last ||
      ticket.status !== "pending" ||
      last.is_outbound ||
      account?.role === "engineer" ||
      !ticket.mailbox_active
    )
      return;
    const key = `${id}:${last.id}`;
    if (draftAttempt.current === key || bodyRef.current.trim()) return;
    draftAttempt.current = key;
    const controller = new AbortController();
    let timer;
    setDraftBusy(true);
    setDraftError("");
    setDraftNote("");
    async function load() {
      try {
        const draft = await api.supportDraft(id, controller.signal);
        if (controller.signal.aborted) return;
        if (draft.generating) {
          timer = setTimeout(load, 5000);
          return;
        }
        if (
          draft.body &&
          draft.source_message_id === last.id &&
          !bodyRef.current.trim()
        ) {
          setBody(draft.body);
          setDraftNote(
            "AI draft ? review and edit before sending. Nothing has been sent.",
          );
        }
        setDraftBusy(false);
      } catch {
        if (!controller.signal.aborted) {
          setDraftError("AI draft unavailable. Write your reply or retry.");
          setDraftBusy(false);
        }
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
      if (draftAttempt.current === key) draftAttempt.current = null;
      setDraftBusy(false);
    };
  }, [
    api,
    id,
    ticket?.messages.at(-1)?.id,
    ticket?.status,
    account?.role,
    ticket?.mailbox_active,
    refresh,
  ]);
  async function act(operation) {
    if (actionLock.current) return;
    actionLock.current = true;
    setBusy(true);
    setError("");
    try {
      await operation();
      if (mounted.current) {
        setRefresh((value) => value + 1);
        onChange();
      }
    } catch (err) {
      if (mounted.current) {
        setError(
          err.code === "assignment_conflict" ? t.conflict : t.actionError,
        );
        if (err.code === "assignment_conflict") {
          setRefresh((value) => value + 1);
          onChange();
        }
      }
    } finally {
      actionLock.current = false;
      if (mounted.current) setBusy(false);
    }
  }
  function send(event) {
    event.preventDefault();
    act(async () => {
      if (!submission.current || submission.current.body !== body)
        submission.current = { body, id: crypto.randomUUID() };
      const result = await api.reply(id, body, submission.current.id);
      if (mounted.current) {
        setBody("");
        submission.current = null;
        setNotice(
          ["sending", "uncertain"].includes(result.delivery) ? t.uncertain : "",
        );
      }
    });
  }
  async function older() {
    if (actionLock.current) return;
    actionLock.current = true;
    setBusy(true);
    try {
      const previous = await api.ticket(id, ticket.older_before);
      if (mounted.current)
        setTicket((value) => ({
          ...value,
          messages: [...previous.messages, ...value.messages],
          older_before: previous.older_before,
        }));
    } catch {
      if (mounted.current) setError(t.error);
    } finally {
      actionLock.current = false;
      if (mounted.current) setBusy(false);
    }
  }
  const canManage = ["admin", "manager"].includes(account?.role);
  const mine = ticket?.assigned_to?.id === account?.id;
  const available = !ticket?.assigned_to || canManage;
  function assign(target) {
    act(async () => {
      const updated = await api.assignTicket(
        id,
        target,
        ticket.assignment_version,
      );
      if (mounted.current) setTicket((value) => ({ ...value, ...updated }));
    });
  }
  return (
    <section className="panel min-w-0 overflow-hidden">
      <div className="space-y-3 px-5 pt-4">
        <Alert>{error}</Alert>
        <Alert notice>{notice}</Alert>
      </div>
      {!ticket ? (
        <p className="p-6 text-sm text-slate-500" role="status">
          {error || t.loading}
        </p>
      ) : (
        <>
          <header className="space-y-2 border-b border-slate-200 px-5 pb-4 pt-3 sm:px-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium tracking-wide text-slate-400">
                  #{ticket.id}
                </span>
                <Status value={ticket.waiting_status || ticket.status} />
              </div>
              <a
                className="inline-flex items-center gap-1.5 text-xs font-medium text-sky-700 hover:underline"
                target="_blank"
                rel="noreferrer"
                href={`https://mail.google.com/mail/?authuser=${encodeURIComponent(ticket.mailbox)}#all/${encodeURIComponent(ticket.gmail_thread_id)}`}
              >
                <Icon name="mail" className="size-3.5" />
                {t.gmail}
              </a>
            </div>
            {ticket.status === "non_support" && (
              <p className="text-xs text-slate-500">
                {ticket.non_support_by
                  ? `${t.nonSupportBy}: ${ticket.non_support_by.name}`
                  : t.nonSupportUnknown}
                {ticket.non_support_at &&
                  ` | ${timeText(ticket.non_support_at)}`}
              </p>
            )}
            <h2 className="text-lg font-semibold leading-7 tracking-tight text-slate-800 wrap-anywhere">
              {ticket.subject}
            </h2>
            <dl
              className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs sm:grid-cols-3"
              aria-label="Customer contact details"
            >
              <div>
                <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  Company
                </dt>
                <dd className="mt-1 font-medium text-slate-900 wrap-anywhere">
                  {ticket.customer_company || "Not provided"}
                </dd>
              </div>
              <div>
                <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  Customer
                </dt>
                <dd className="mt-1 font-medium text-slate-900 wrap-anywhere">
                  {ticket.customer_name || "Not provided"}
                </dd>
              </div>
              <div>
                <dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                  Email
                </dt>
                <dd className="mt-1 text-slate-700 wrap-anywhere">
                  {ticket.customer_email}
                </dd>
              </div>
            </dl>
          </header>
          <div className="grid lg:grid-cols-[minmax(0,1fr)_220px]">
            <aside
              className="space-y-4 border-t border-slate-200 bg-slate-50/80 p-4 lg:col-start-2 lg:row-start-1 lg:border-s lg:border-t-0"
              aria-label={t.assignee}
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-2.5">
                  <Avatar name={ticket.assigned_to?.name} support small />
                  <div className="min-w-0">
                    <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                      {t.assignee}
                    </p>
                    <p
                      className="text-sm font-semibold text-slate-700 wrap-anywhere"
                      data-testid="ticket-assignee"
                    >
                      {ticket.assigned_to?.name || t.unassigned}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {!mine && available && (
                    <button
                      className="btn-secondary"
                      disabled={busy || !account}
                      onClick={() => assign(account.id)}
                    >
                      {t.assignMe}
                    </button>
                  )}
                  {mine && (
                    <button
                      className="btn-secondary"
                      disabled={busy}
                      onClick={() => assign(null)}
                    >
                      {t.release}
                    </button>
                  )}
                </div>
              </div>
              {ticket.assigned_to && !ticket.assigned_to.is_active && (
                <p className="text-xs text-amber-700">{t.inactiveAssignee}</p>
              )}
              {canManage && (
                <div>
                  <label
                    htmlFor="ticket-assignee"
                    className="mb-1.5 block text-xs font-medium text-slate-500"
                  >
                    {t.assignTo}
                  </label>
                  <select
                    id="ticket-assignee"
                    className="min-h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-700"
                    disabled={busy}
                    value={ticket.assigned_to?.id || ""}
                    onChange={(event) =>
                      assign(
                        event.target.value ? Number(event.target.value) : null,
                      )
                    }
                  >
                    <option value="">{t.unassigned}</option>
                    {ticket.assigned_to &&
                      !members.some(
                        (member) => member.id === ticket.assigned_to.id,
                      ) && (
                        <option value={ticket.assigned_to.id} disabled>
                          {ticket.assigned_to.name}
                        </option>
                      )}
                    {members.map((member) => (
                      <option key={member.id} value={member.id}>
                        {member.name}
                        {member.name !== member.email
                          ? ` (${member.email})`
                          : ""}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <div className="flex flex-wrap justify-between gap-x-4 gap-y-2 text-[11px] text-slate-500">
                <span>
                  {t.lastReply}:{" "}
                  <strong className="font-medium text-slate-700">
                    <ReplyIdentity reply={ticket.last_reply} />
                  </strong>
                  {ticket.last_reply && ` / ${timeText(ticket.last_reply.at)}`}
                </span>
                {ticket.assigned_at && (
                  <span>
                    {t.assignedSince}: {timeText(ticket.assigned_at)}
                  </span>
                )}
              </div>
              <EngineeringLink
                key={ticket.id}
                ticket={ticket}
                api={api}
                account={account}
                onChange={() => {
                  setRefresh((value) => value + 1);
                  onChange();
                }}
              />
            </aside>
            <div className="min-w-0 lg:col-start-1 lg:row-start-1">
              <div className="space-y-5 bg-slate-100/80 p-4 sm:p-6">
                {ticket.older_before && (
                  <button
                    className="btn-secondary"
                    disabled={busy}
                    onClick={older}
                  >
                    {t.older}
                  </button>
                )}
                <ol className="space-y-5">
                  {ticket.messages.map((message) => (
                    <li
                      key={message.id}
                      className={`rounded-xl border shadow-sm ${message.is_outbound ? "border-sky-200 bg-sky-50" : "border-slate-300 bg-white"}`}
                    >
                      <div
                        className={`flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3 ${message.is_outbound ? "border-sky-100" : "border-slate-100"}`}
                      >
                        <div className="flex min-w-0 items-center gap-2">
                          <Avatar
                            name={message.agent?.name || message.sender_email}
                            support={message.is_outbound}
                            small
                          />
                          <strong className="text-xs font-medium text-slate-700 wrap-anywhere">
                            {message.agent?.name || message.sender_email}
                          </strong>
                          <span className="text-[10px] text-slate-400">
                            {message.is_outbound ? t.support : t.customer}
                          </span>
                        </div>
                        <time
                          dateTime={message.occurred_at}
                          className="text-[10px] text-slate-400"
                        >
                          {timeText(message.occurred_at)}
                        </time>
                      </div>
                      <div className="space-y-3 p-5 sm:p-6">
                        <p className="whitespace-pre-wrap text-base leading-8 text-slate-900 wrap-anywhere">
                          {message.body}
                        </p>
                        {message.has_attachments && (
                          <p className="text-xs text-slate-500">
                            {t.attachments}
                          </p>
                        )}
                        {message.body_truncated && (
                          <p className="text-xs text-slate-500">
                            {t.truncated}
                          </p>
                        )}
                        {["sending", "uncertain"].includes(
                          message.delivery,
                        ) && (
                          <p role="status" className="text-sm text-amber-800">
                            {t.uncertain}
                          </p>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
              <form
                onSubmit={send}
                className="space-y-3 border-t border-slate-300 bg-white p-5 sm:p-6"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label
                    htmlFor="ticket-reply"
                    className="text-sm font-semibold"
                  >
                    {t.reply}
                  </label>
                  <span className="text-[11px] text-slate-400 wrap-anywhere">
                    {ticket.mailbox}
                  </span>
                </div>
                {draftBusy && (
                  <p role="status" className="text-xs text-sky-700">
                    Preparing a reply from the conversation?
                  </p>
                )}
                {draftNote && (
                  <p
                    role="status"
                    className="rounded-lg bg-sky-50 p-3 text-xs text-sky-800"
                  >
                    {draftNote}
                  </p>
                )}
                {draftError && (
                  <div className="text-xs text-amber-700">
                    <span>{draftError}</span>
                    <button
                      type="button"
                      className="ms-2 underline"
                      onClick={() => {
                        draftAttempt.current = null;
                        setRefresh((value) => value + 1);
                      }}
                    >
                      Retry draft
                    </button>
                  </div>
                )}
                <textarea
                  id="ticket-reply"
                  className="w-full rounded-xl border border-slate-200 bg-slate-50/50 p-4 text-sm leading-6 outline-none transition focus:border-sky-400 focus:bg-white focus:ring-2 focus:ring-sky-100 disabled:opacity-50"
                  rows="5"
                  maxLength={20000}
                  required
                  disabled={
                    busy ||
                    account?.role === "engineer" ||
                    !ticket.mailbox_active
                  }
                  value={body}
                  onChange={(event) => setBody(event.target.value)}
                />
                <p className="text-xs leading-5 text-slate-400">
                  {ticket.mailbox_active ? t.replyHelp : t.mailboxDisconnected}
                </p>
                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  {ticket.status !== "non_support" && (
                    <button
                      type="button"
                      className="btn-secondary"
                      disabled={busy}
                      onClick={() =>
                        act(() => api.ticketStatus(id, "non_support"))
                      }
                    >
                      {t.moveNonSupport}
                    </button>
                  )}
                  <button
                    className="btn-primary"
                    disabled={
                      busy ||
                      account?.role === "engineer" ||
                      !ticket.mailbox_active ||
                      !body.trim()
                    }
                  >
                    <Icon name="mail" className="size-4" />
                    {busy ? t.sending : t.send}
                  </button>
                  <button
                    type="button"
                    className="btn-secondary"
                    disabled={busy || account?.role === "engineer"}
                    onClick={() =>
                      act(() =>
                        api.ticketStatus(
                          id,
                          ["resolved", "non_support"].includes(ticket.status)
                            ? "pending"
                            : "resolved",
                        ),
                      )
                    }
                  >
                    <Icon name="check" className="size-4" />
                    {ticket.status === "non_support"
                      ? t.restoreSupport
                      : ticket.status === "resolved"
                        ? t.reopen
                        : t.resolve}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
