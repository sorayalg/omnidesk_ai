import { useEffect, useRef, useState } from "react";
import { Alert, dateText } from "./ui";
import { ticketCopy as t } from "../ticketMessages";

export default function Tickets({ api, admin = false }) {
  const [status, setStatus] = useState("pending");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState(null);
  const [data, setData] = useState(null);
  const [mailboxes, setMailboxes] = useState(null);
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
    const controller = new AbortController();
    let timer;
    setData(null);
    async function load() {
      try {
        const [tickets, boxes] = await Promise.all([
          api.tickets(status, page, controller.signal),
          api.mailboxes(controller.signal),
        ]);
        if (!controller.signal.aborted) {
          setData(tickets);
          setMailboxes(boxes);
          setError("");
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(t.error);
          if ([401, 403].includes(err.status)) {
            setData(null);
            setSelected(null);
            setMailboxes(null);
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
  }, [api, status, page, refresh]);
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
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-500">{t.shared}</p>
        <div className="flex gap-2">
          <button
            className="btn-secondary"
            onClick={() => setRefresh((value) => value + 1)}
          >
            {t.refresh}
          </button>
          {admin && (
            <button
              className="btn-primary"
              disabled={busy || !mailboxes?.configured}
              onClick={connect}
            >
              {t.connect}
            </button>
          )}
        </div>
      </div>
      <Alert success>{notice}</Alert>
      <Alert>{error}</Alert>
      {mailboxes && !mailboxes.configured && <Alert notice>{t.setup}</Alert>}
      {mailboxes?.results.length > 0 && (
        <section
          className="panel divide-y divide-slate-100"
          aria-label={t.connect}
        >
          {mailboxes.results.map((mailbox) => (
            <div
              key={mailbox.id}
              className="flex flex-wrap items-center justify-between gap-3 p-4 text-sm"
            >
              <div>
                <strong className="block wrap-anywhere">{mailbox.email}</strong>
                <span className="text-slate-500">
                  {!mailbox.is_active
                    ? t.disconnected
                    : mailbox.sync_error
                      ? t.syncError
                      : mailbox.last_synced_at
                        ? `${t.synced}: ${dateText(mailbox.last_synced_at)}`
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
        </section>
      )}
      <div className="grid gap-3 sm:grid-cols-3" aria-label={t.tickets}>
        {["pending", "first_replied", "resolved"].map((key) => (
          <button
            key={key}
            aria-pressed={status === key}
            className={`panel p-4 text-start ${status === key ? "border-sky-400 bg-sky-50" : ""}`}
            onClick={() => {
              setStatus(key);
              setPage(1);
              setSelected(null);
            }}
          >
            <span className="text-sm text-slate-600">{t[key]}</span>
            <strong className="mt-1 block text-2xl">
              {data?.counts[key] ?? "–"}
            </strong>
          </button>
        ))}
      </div>
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(18rem,1fr)_minmax(0,2fr)]">
        <section className="panel overflow-hidden" aria-label={t[status]}>
          {!data ? (
            <p className="p-5" role="status">
              {error || t.loading}
            </p>
          ) : !data.results.length ? (
            <p className="p-5 text-sm text-slate-500">{t.empty}</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.results.map((ticket) => (
                <li key={ticket.id}>
                  <button
                    className={`w-full p-4 text-start hover:bg-sky-50 ${selected === ticket.id ? "bg-sky-50" : ""}`}
                    onClick={() => setSelected(ticket.id)}
                    aria-pressed={selected === ticket.id}
                  >
                    <strong className="block wrap-anywhere">
                      {ticket.subject}
                    </strong>
                    <span className="mt-1 block text-sm text-slate-500 wrap-anywhere">
                      {ticket.customer_name || ticket.customer_email}
                    </span>
                    <span className="mt-2 block text-xs text-slate-400 wrap-anywhere">
                      {ticket.mailbox} · {dateText(ticket.last_message_at)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="flex justify-between border-t border-slate-100 p-3">
            <button
              className="btn-secondary"
              disabled={page === 1}
              onClick={() => setPage(page - 1)}
            >
              {t.previous}
            </button>
            <button
              className="btn-secondary"
              disabled={!data || page * 25 >= data.count}
              onClick={() => setPage(page + 1)}
            >
              {t.next}
            </button>
          </div>
        </section>
        {selected ? (
          <Conversation
            key={selected}
            id={selected}
            api={api}
            onChange={() => setRefresh((value) => value + 1)}
          />
        ) : (
          <section className="panel p-8 text-sm text-slate-500">
            {t.choose}
          </section>
        )}
      </div>
    </div>
  );
}

function Conversation({ id, api, onChange }) {
  const [ticket, setTicket] = useState(null);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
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
            if (
              !previous ||
              !previous.messages.length ||
              !next.messages.length ||
              previous.messages[0].id >= next.messages[0].id
            )
              return next;
            const oldest = next.messages[0].id;
            return {
              ...next,
              messages: [
                ...previous.messages.filter((message) => message.id < oldest),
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
  }, [api, id, refresh]);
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
    } catch {
      if (mounted.current) setError(t.actionError);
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
  return (
    <section className="panel space-y-5 p-5 lg:p-6">
      <Alert>{error}</Alert>
      <Alert notice>{notice}</Alert>
      {!ticket ? (
        <p role="status">{error || t.loading}</p>
      ) : (
        <>
          <header className="space-y-3">
            <h2 className="text-xl font-semibold wrap-anywhere">
              {ticket.subject}
            </h2>
            <p className="text-sm text-slate-500 wrap-anywhere">
              {ticket.customer_email} · {ticket.mailbox}
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <span className="rounded-md bg-sky-50 px-3 py-1 text-sm text-sky-800">
                {t[ticket.status]}
              </span>
              <button
                className="btn-secondary"
                disabled={busy}
                onClick={() =>
                  act(() =>
                    api.ticketStatus(
                      id,
                      ticket.status === "resolved" ? "pending" : "resolved",
                    ),
                  )
                }
              >
                {ticket.status === "resolved" ? t.reopen : t.resolve}
              </button>
              <a
                className="text-sm text-brand-600 underline"
                target="_blank"
                rel="noreferrer"
                href={`https://mail.google.com/mail/?authuser=${encodeURIComponent(ticket.mailbox)}#all/${encodeURIComponent(ticket.gmail_thread_id)}`}
              >
                {t.gmail}
              </a>
            </div>
          </header>
          {ticket.older_before && (
            <button className="btn-secondary" disabled={busy} onClick={older}>
              {t.older}
            </button>
          )}
          <ol className="space-y-4">
            {ticket.messages.map((message) => (
              <li
                key={message.id}
                className={`rounded-xl border p-4 ${message.is_outbound ? "border-sky-100 bg-sky-50/50" : "border-slate-200"}`}
              >
                <div className="mb-3 flex flex-wrap justify-between gap-2 text-xs text-slate-500">
                  <strong className="wrap-anywhere">
                    {message.sender_email}
                  </strong>
                  <time>{dateText(message.occurred_at)}</time>
                </div>
                <p className="whitespace-pre-wrap text-sm leading-6 wrap-anywhere">
                  {message.body}
                </p>
                {message.has_attachments && (
                  <p className="mt-3 text-xs text-slate-500">{t.attachments}</p>
                )}
                {message.body_truncated && (
                  <p className="mt-3 text-xs text-slate-500">{t.truncated}</p>
                )}
                {["sending", "uncertain"].includes(message.delivery) && (
                  <p role="status" className="mt-3 text-sm text-amber-800">
                    {t.uncertain}
                  </p>
                )}
              </li>
            ))}
          </ol>
          <form
            onSubmit={send}
            className="space-y-3 border-t border-slate-100 pt-5"
          >
            <label htmlFor="ticket-reply" className="block text-sm font-medium">
              {t.reply}
            </label>
            <textarea
              id="ticket-reply"
              className="w-full rounded-lg border border-slate-300 p-3 text-sm focus:border-sky-500"
              rows="5"
              maxLength={20000}
              required
              disabled={busy || !ticket.mailbox_active}
              value={body}
              onChange={(event) => setBody(event.target.value)}
            />
            <button
              className="btn-primary"
              disabled={busy || !ticket.mailbox_active || !body.trim()}
            >
              {busy ? t.sending : t.send}
            </button>
          </form>
        </>
      )}
    </section>
  );
}
