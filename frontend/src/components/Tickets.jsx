import { EngineeringStatus } from "./EngineeringPlanning";
import { useSessionDraft } from "../hooks/useSessionDraft";
import { draftKey } from "../drafts";
import { LabelChips } from "./EngineeringLabels";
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
function inboxTime(value) {
  if (!value) return "";
  const date = new Date(value);
  const now = new Date();
  if (date.toDateString() === now.toDateString())
    return new Intl.DateTimeFormat(undefined, {
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
  }).format(date);
}
function Avatar({ name, support = false, small = false }) {
  const initials = (name || "...")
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
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [unreadOnly, setUnreadOnly] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => {
      if (search.trim() === query) return;
      setQuery(search.trim());
      setPage(1);
      setData(null);
    }, 300);
    return () => clearTimeout(timer);
  }, [search, query]);
  const [selected, setSelected] = useState(
    () => Number(new URLSearchParams(location.search).get("ticket")) || null,
  );
  const [data, setData] = useState(null);
  const [mailboxes, setMailboxes] = useState(null);
  const [members, setMembers] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [syncing, setSyncing] = useState(false);
  const [refreshNotice, setRefreshNotice] = useState("");
  const syncLock = useRef(false);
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
          api.tickets(
            status,
            page,
            controller.signal,
            ownership,
            query,
            unreadOnly,
          ),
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
  }, [api, status, ownership, page, refresh, view, query, unreadOnly]);
  useEffect(() => {
    if (
      ownership === "engineering_resolved" &&
      data?.page === page &&
      selected &&
      !data.results.some((row) => row.id === selected)
    )
      setSelected(null);
  }, [data, ownership, page, selected]);
  function filter(nextStatus, nextOwnership) {
    if (nextStatus === status && nextOwnership === ownership && page === 1)
      return;
    setStatus(nextStatus);
    setOwnership(nextOwnership);
    setPage(1);
    setSelected(null);
    setData(null);
  }
  async function refreshInbox() {
    if (syncLock.current) return;
    syncLock.current = true;
    setSyncing(true);
    setRefreshNotice("");
    setError("");
    try {
      const result = await api.refreshInbox();
      setRefreshNotice(
        result.has_errors
          ? t.inboxRefreshPartial
          : !result.results.length
            ? t.inboxNoMailbox
            : t.inboxRefreshed,
      );
    } catch (err) {
      setError(
        err.status === 429 ? t.inboxRefreshLimited : t.inboxRefreshFailed,
      );
    } finally {
      setRefresh((value) => value + 1);
      setSyncing(false);
      syncLock.current = false;
    }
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
    ownership === "engineering_resolved"
      ? "engineering_resolved"
      : ownership === "engineering"
        ? "engineering"
        : status === "resolved"
          ? "resolved"
          : status === "non_support"
            ? "non_support"
            : ownership === "mine"
              ? "mine"
              : status === "awaiting_support_reply"
                ? "awaiting"
                : "all";
  const inboxLabel =
    inboxTab === "engineering_resolved"
      ? "Resolved by engineering"
      : inboxTab === "engineering"
        ? t.referredEngineering
        : inboxTab === "resolved"
          ? t.resolved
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
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center gap-3">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-sky-50 text-sky-700">
              <Icon name="mail" className="size-5" />
            </span>
            <div>
              <p className="text-sm font-semibold text-slate-900">{t.shared}</p>
              <p className="mt-1 text-xs text-slate-500">
                {syncing
                  ? t.refreshingInbox
                  : mailboxes?.results.some((box) => box.last_synced_at)
                    ? `${t.synced}: ${timeText(
                        mailboxes.results
                          .filter((box) => box.last_synced_at)
                          .map((box) => box.last_synced_at)
                          .sort()
                          .at(-1),
                      )}`
                    : t.waiting}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className={`inline-flex h-10 items-center justify-center gap-2 rounded-lg border px-3 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-600 disabled:cursor-wait ${syncing ? "border-slate-200 bg-slate-50 text-slate-500" : "border-slate-300 bg-white text-slate-600 hover:border-slate-400 hover:bg-slate-50 hover:text-slate-900"}`}
              disabled={syncing || busy}
              aria-busy={syncing}
              aria-label={t.sync}
              title="Sync email"
              onClick={refreshInbox}
            >
              <span className="inline-flex">
                <Icon
                  name="refresh"
                  className={`size-4 ${syncing ? "animate-spin motion-reduce:animate-none" : ""}`}
                />
              </span>
              {syncing ? t.refreshingInbox : t.sync}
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
        {refreshNotice && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-600"
          >
            <span
              className="mt-1.5 size-1.5 shrink-0 rounded-full bg-sky-600"
              aria-hidden="true"
            />
            <span>{refreshNotice}</span>
          </div>
        )}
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
        <div className="flex flex-wrap items-center gap-3">
          <label className="relative min-w-0 flex-1 sm:min-w-72">
            <span className="sr-only">Search support tickets</span>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search ticket #, customer, company, email or message..."
              className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-sky-400 focus:ring-2 focus:ring-sky-100"
            />
          </label>
          <button
            type="button"
            aria-pressed={unreadOnly}
            className={`rounded-xl border px-4 py-3 text-sm font-medium ${unreadOnly ? "border-sky-300 bg-sky-50 text-sky-800" : "border-slate-200 bg-white text-slate-600"}`}
            onClick={() => {
              setUnreadOnly((value) => !value);
              setPage(1);
              setData(null);
            }}
          >
            Unread{" "}
            <span className="ms-2 rounded-full bg-sky-100 px-2 py-0.5 text-xs text-sky-800">
              {data?.unread_count ?? "..."}
            </span>
          </button>
          <p className="w-full text-xs text-slate-500">
            Search applies to the selected tab
            {query && data ? ` - ${data.count} results` : "."}
          </p>
        </div>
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
              value: "engineering_resolved",
              label: "Resolved by engineering",
              count: data?.tab_counts?.engineering_resolved ?? null,
            },
            {
              value: "resolved",
              label: t.resolved,
              count: data?.tab_counts?.resolved ?? null,
            },
            {
              value: "non_support",
              label: t.non_support,
              count: data?.tab_counts?.non_support ?? null,
            },
          ]}
          onChange={(next) =>
            filter(
              next === "resolved"
                ? "resolved"
                : next === "non_support"
                  ? "non_support"
                  : next === "awaiting"
                    ? "awaiting_support_reply"
                    : "all",
              next === "engineering_resolved"
                ? "engineering_resolved"
                : next === "engineering"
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
          <div
            className={`grid items-start gap-5 ${ownership === "engineering_resolved" && !selected ? "" : "xl:grid-cols-[300px_minmax(0,1fr)]"}`}
          >
            <section
              className={`panel min-w-0 overflow-hidden ${ownership === "engineering_resolved" && !selected ? "" : "xl:flex xl:h-[max(680px,calc(100dvh-24px))] xl:flex-col"}`}
              aria-label={inboxLabel}
            >
              <header className="flex items-center justify-between border-b border-slate-100 px-4 py-4">
                <h2 className="text-sm font-semibold">
                  {ownership === "engineering_resolved"
                    ? "Engineering results"
                    : t.conversations}
                </h2>
                {ownership === "engineering_resolved" && selected && (
                  <button
                    type="button"
                    className="text-xs font-medium text-sky-800 hover:underline"
                    onClick={() => setSelected(null)}
                  >
                    Back to cards
                  </button>
                )}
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
              ) : ownership === "engineering_resolved" ? (
                <ResolvedEngineeringCards
                  tickets={data.results}
                  selected={selected}
                  onReply={setSelected}
                  compact={!!selected}
                />
              ) : (
                <ul className="min-h-0 space-y-2 overflow-y-auto bg-slate-50 p-2 xl:flex-1">
                  {data.results.map((ticket) => (
                    <li
                      key={ticket.id}
                      className={`overflow-hidden rounded-xl border shadow-sm transition ${selected === ticket.id ? "border-sky-400 bg-sky-50 ring-1 ring-sky-200" : "border-slate-200 bg-white hover:border-slate-300 hover:shadow-md"}`}
                    >
                      <button
                        onClick={() => setSelected(ticket.id)}
                        aria-label={ticket.subject}
                        title={`${ticket.subject} (#${ticket.id})`}
                        aria-pressed={selected === ticket.id}
                        className={`w-full border-s-[3px] px-3 py-4 text-start transition ${selected === ticket.id ? "border-sky-500 bg-sky-50/70" : "border-transparent hover:bg-slate-50/70"}`}
                      >
                        <div className="flex min-w-0 items-center gap-2">
                          <strong
                            data-testid={`conversation-name-${ticket.id}`}
                            className={`min-w-0 flex-1 truncate text-sm ${ticket.is_unread ? "font-bold text-slate-950" : "font-semibold text-slate-800"}`}
                            title={[
                              ticket.customer_name || ticket.customer_email,
                              ticket.customer_company,
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          >
                            {ticket.customer_name || ticket.customer_email}
                            {ticket.customer_company
                              ? ` · ${ticket.customer_company}`
                              : ""}
                          </strong>
                          {ticket.is_unread && (
                            <span
                              aria-label="Unread"
                              className="size-2 shrink-0 rounded-full bg-sky-600"
                            />
                          )}
                        </div>
                        <div className="mt-1 flex min-w-0 items-center gap-3">
                          <p
                            className={`min-w-0 flex-1 truncate text-xs leading-5 ${ticket.is_unread ? "font-medium text-slate-700" : "text-slate-500"}`}
                          >
                            {ticket.preview || ticket.subject}
                          </p>
                          <time
                            dateTime={ticket.last_message_at || undefined}
                            title={timeText(ticket.last_message_at)}
                            className="shrink-0 text-[11px] tabular-nums text-slate-500"
                          >
                            {inboxTime(ticket.last_message_at)}
                          </time>
                        </div>
                        <div className="mt-2">
                          {ticket.engineering_tickets?.[0] &&
                          !["resolved", "non_support"].includes(
                            ticket.status,
                          ) ? (
                            <EngineeringStatus
                              value={ticket.engineering_tickets[0].status}
                            />
                          ) : (
                            <Status
                              value={ticket.waiting_status || ticket.status}
                            />
                          )}
                        </div>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <footer className="flex shrink-0 items-center justify-between gap-2 border-t border-slate-100 p-3">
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
                focusReply={ownership === "engineering_resolved"}
                onChange={() => setRefresh((value) => value + 1)}
              />
            ) : ownership === "engineering_resolved" ? null : (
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

function ResolvedEngineeringCards({ tickets, selected, onReply, compact }) {
  return (
    <ul
      className={`grid gap-4 p-4 ${compact ? "" : "md:grid-cols-2 2xl:grid-cols-3"}`}
    >
      {tickets.map((ticket) => {
        const engineering = ticket.engineering_tickets[0];
        return (
          <li
            key={ticket.id}
            className={`flex min-w-0 flex-col gap-3 rounded-xl border bg-white p-4 shadow-sm ${selected === ticket.id ? "border-sky-400 ring-1 ring-sky-100" : "border-slate-200"}`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <a
                className="text-xs font-semibold text-sky-800 hover:underline"
                href={`/engineering/?engineering=${engineering.id}`}
              >
                Ticket #{ticket.id}
              </a>
              <span className="rounded-full bg-emerald-50 px-2 py-1 text-xs font-medium text-emerald-800">
                Resolved by engineering
              </span>
            </div>
            <h3
              className={`text-sm text-slate-900 ${ticket.is_unread ? "font-bold" : "font-semibold"}`}
            >
              {ticket.subject}
            </h3>
            <div className="text-xs leading-5 text-slate-600">
              <p className="font-medium">
                {ticket.customer_name || ticket.customer_email}
              </p>
              {ticket.customer_company && <p>{ticket.customer_company}</p>}
              {ticket.customer_name && (
                <p className="break-all">{ticket.customer_email}</p>
              )}
            </div>
            <LabelChips labels={engineering.labels || []} />
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
              <p className="mb-1 text-xs font-semibold text-slate-700">
                Engineering result
              </p>
              <p className="line-clamp-4 whitespace-pre-wrap break-words text-sm leading-6 text-slate-700">
                {engineering.result ||
                  "Open the engineering ticket to review the result."}
              </p>
            </div>
            <p className="text-xs text-slate-500">
              {engineering.resolved_by?.name || "Engineering team"} ?{" "}
              {timeText(engineering.resolved_at)}
            </p>
            <div className="mt-auto flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
              <Status value={ticket.waiting_status || ticket.status} />
              <button
                type="button"
                className="btn-primary"
                onClick={() => onReply(ticket.id)}
              >
                Reply to customer
              </button>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function Conversation({
  id,
  api,
  account,
  members,
  refreshKey,
  onChange,
  focusReply = false,
}) {
  const [ticket, setTicket] = useState(null);
  const conversationPanel = useRef(null);
  useEffect(() => {
    if (ticket?.id && !focusReply && window.innerWidth >= 1280)
      conversationPanel.current?.scrollIntoView({
        block: "start",
        behavior: "smooth",
      });
  }, [ticket?.id, focusReply]);
  const [body, setBody, clearReplyDraft, draftStorageAvailable] =
    useSessionDraft(draftKey(account, "reply", id), "");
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
  const replyFocused = useRef(false);
  useEffect(() => {
    if (!focusReply || !ticket || replyFocused.current) return;
    const input = document.getElementById("ticket-reply");
    if (input) {
      replyFocused.current = true;
      input.scrollIntoView({ behavior: "smooth", block: "center" });
      input.focus({ preventScroll: true });
    }
  }, [focusReply, ticket]);
  const readAttempt = useRef(null);
  useEffect(() => {
    if (!ticket?.latest_message_id || !ticket.is_unread) return;
    const key = `${id}:${ticket.latest_message_id}`;
    if (readAttempt.current === key) return;
    readAttempt.current = key;
    api
      .markSupportRead(id, ticket.latest_message_id)
      .then(() => {
        if (mounted.current) {
          setTicket((value) =>
            value ? { ...value, is_unread: false } : value,
          );
          onChange();
        }
      })
      .catch(() => {
        readAttempt.current = null;
      });
  }, [api, id, ticket?.latest_message_id, ticket?.is_unread]);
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
            "AI draft - review and edit before sending. Nothing has been sent.",
          );
        }
        setDraftBusy(false);
      } catch (err) {
        if (!controller.signal.aborted) {
          setDraftError(
            err.code === "ai_quota_exceeded"
              ? "Your company has reached today's AI limit. You can write the reply manually."
              : "AI draft unavailable. Write your reply or retry.",
          );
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
  const available =
    account?.role !== "engineer" && (!ticket?.assigned_to || canManage);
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
    <section
      ref={conversationPanel}
      aria-label="Open conversation"
      className="panel flex min-w-0 flex-col overflow-hidden xl:h-[max(680px,calc(100dvh-24px))]"
    >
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
          <header className="shrink-0 space-y-2 border-b border-slate-200 px-5 pb-4 pt-3 sm:px-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium tracking-wide text-slate-400">
                  #{ticket.id}
                </span>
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
          </header>
          <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_240px]">
            <aside
              className="space-y-4 border-t border-slate-200 bg-slate-50/80 p-4 xl:overflow-y-auto lg:col-start-2 lg:row-start-1 lg:border-s lg:border-t-0"
              aria-label={t.assignee}
            >
              <div className="space-y-2">
                <h3 className="text-xs font-semibold text-slate-600">
                  Ticket details
                </h3>
                <Status value={ticket.waiting_status || ticket.status} />
                {!ticket.is_unread && ticket.latest_message_id && (
                  <button
                    type="button"
                    className="block text-xs text-slate-500 hover:text-sky-800"
                    onClick={async () => {
                      try {
                        await api.markSupportRead(
                          id,
                          ticket.latest_message_id,
                          false,
                        );
                        readAttempt.current = `${id}:${ticket.latest_message_id}`;
                        setTicket((value) => ({ ...value, is_unread: true }));
                        onChange();
                      } catch {
                        setError(t.actionError);
                      }
                    }}
                  >
                    Mark unread
                  </button>
                )}
              </div>
              <dl
                className="space-y-3 border-t border-slate-200 pt-4 text-xs"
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
            <div className="flex min-h-0 min-w-0 flex-col lg:col-start-1 lg:row-start-1">
              <div
                aria-label="Message history"
                className="min-h-0 flex-1 space-y-6 bg-white p-4 sm:p-6 xl:overflow-y-auto"
              >
                {ticket.older_before && (
                  <button
                    className="btn-secondary"
                    disabled={busy}
                    onClick={older}
                  >
                    {t.older}
                  </button>
                )}
                <ol aria-label="Conversation messages" className="space-y-7">
                  {ticket.messages.map((message) => (
                    <li
                      key={message.id}
                      aria-label={
                        message.is_outbound
                          ? "Support message"
                          : "Customer message"
                      }
                      className={`w-[94%] overflow-hidden border shadow-sm sm:w-[88%] ${message.is_outbound ? "ms-auto rounded-2xl rounded-se-sm border-sky-200 bg-sky-100/60" : "me-auto rounded-2xl rounded-ss-sm border-slate-200 bg-white"}`}
                    >
                      <div
                        className={`flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3 ${message.is_outbound ? "border-sky-200/70 bg-sky-100/60" : "border-slate-100 bg-white"}`}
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
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${message.is_outbound ? "bg-sky-800 text-white" : "bg-slate-100 text-slate-600"}`}
                          >
                            {message.is_outbound ? t.support : t.customer}
                          </span>
                        </div>
                        <time
                          dateTime={message.occurred_at}
                          className="text-[11px] text-slate-500"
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
                className="shrink-0 space-y-2 rounded-t-xl border-t border-slate-200 bg-white p-4 shadow-[0_-4px_16px_rgba(15,23,42,0.04)] xl:max-h-[45%] xl:overflow-y-auto"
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
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                  <span>
                    {draftStorageAvailable
                      ? "Reply drafts are kept in this browser tab for 8 hours."
                      : "Draft storage is unavailable. Keep this page open until you send."}
                  </span>
                  {body.trim() && (
                    <button
                      type="button"
                      className="font-medium text-slate-600 underline"
                      disabled={busy}
                      onClick={() => {
                        clearReplyDraft();
                        setDraftNote("");
                      }}
                    >
                      Discard draft
                    </button>
                  )}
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
                  rows="3"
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
