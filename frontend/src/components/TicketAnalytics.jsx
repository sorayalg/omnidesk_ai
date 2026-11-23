import { useEffect, useState } from "react";
import { Alert, dateText, Icon } from "./ui";
import { ticketCopy as t } from "../ticketMessages";

function duration(seconds) {
  if (seconds == null) return "-";
  const unit = seconds >= 3600 ? "hour" : seconds >= 60 ? "minute" : "second";
  const value = seconds / (unit === "hour" ? 3600 : unit === "minute" ? 60 : 1);
  return new Intl.NumberFormat("en", {
    style: "unit",
    unit,
    maximumFractionDigits: 1,
  }).format(value);
}
function Card({ label, value, accent = false }) {
  return (
    <article className="panel p-5">
      <p className="text-xs text-slate-500">{label}</p>
      <strong
        className={`mt-3 block text-2xl font-semibold ${accent ? "text-sky-700" : "text-slate-800"}`}
      >
        {value}
      </strong>
    </article>
  );
}
function MonthlyChart({ rows }) {
  const max = Math.max(
    1,
    ...rows.flatMap((row) => [row.incoming, row.resolved]),
  );
  return (
    <section className="panel min-w-0 overflow-hidden p-5">
      <h3 className="font-semibold">{t.monthlyVolume}</h3>
      <div className="mt-4 overflow-x-auto">
        <svg
          viewBox="0 0 960 205"
          width="960"
          height="205"
          role="img"
          aria-label={t.monthlyVolume}
        >
          {rows.map((row, index) => (
            <g key={row.month} transform={`translate(${index * 80},0)`}>
              <rect
                x="15"
                y={150 - (row.incoming / max) * 115}
                width="20"
                height={(row.incoming / max) * 115}
                rx="4"
                fill="currentColor"
                className="text-sky-500"
              />
              <rect
                x="40"
                y={150 - (row.resolved / max) * 115}
                width="20"
                height={(row.resolved / max) * 115}
                rx="4"
                fill="currentColor"
                className="text-emerald-500"
              />
              <text
                x="25"
                y={140 - (row.incoming / max) * 115}
                fontSize="10"
                textAnchor="middle"
                fill="currentColor"
                className="text-sky-700"
              >
                {row.incoming}
              </text>
              <text
                x="50"
                y={140 - (row.resolved / max) * 115}
                fontSize="10"
                textAnchor="middle"
                fill="currentColor"
                className="text-emerald-700"
              >
                {row.resolved}
              </text>
              <text
                x="38"
                y="175"
                textAnchor="middle"
                fontSize="11"
                fill="currentColor"
                className="text-slate-500"
              >
                {row.month}
              </text>
            </g>
          ))}
        </svg>
      </div>
      <div className="mt-3 flex flex-wrap gap-5 text-xs">
        <span className="text-sky-700">{t.incoming}</span>
        <span className="text-emerald-700">{t.totalResolved}</span>
      </div>
    </section>
  );
}

export default function TicketAnalytics({
  api,
  activityBase = "/tickets/analytics/",
}) {
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    setBusy(true);
    async function load() {
      try {
        const result = await api.companyAnalytics(page, controller.signal);
        if (!controller.signal.aborted) {
          setData(result);
          setError("");
        }
      } catch {
        if (!controller.signal.aborted) {
          setData(null);
          setError(t.error);
        }
      } finally {
        if (!controller.signal.aborted) {
          setBusy(false);
          timer = setTimeout(load, 30000);
        }
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, page, refresh]);
  return (
    <section className="space-y-5" aria-label={t.companyAnalytics}>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-2xl font-semibold">{t.companyAnalytics}</h2>
            <span className="rounded-full bg-sky-50 px-3 py-1 text-xs font-medium text-sky-700">
              {t.allTime}
            </span>
          </div>
          <p className="mt-2 text-sm text-slate-500">{t.companyHelp}</p>
        </div>
        <button
          className="btn-secondary"
          disabled={busy}
          onClick={() => setRefresh((value) => value + 1)}
        >
          <Icon name="refresh" className="size-4" />
          {t.refresh}
        </button>
      </header>
      <Alert>{error}</Alert>
      {data?.mailboxes.some((mailbox) =>
        ["retrying", "stale", "reconnect_required", "disconnected"].includes(
          mailbox.health,
        ),
      ) && <Alert>{t.companyIntakeWarning}</Alert>}
      {busy && !data && <p role="status">{t.loading}</p>}
      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[
              [t.totalTickets, data.summary.total],
              [t.non_support, data.summary.non_support],
              [t.awaiting_support_reply, data.summary.awaiting_support_reply],
              [t.awaiting_customer_reply, data.summary.awaiting_customer_reply],
              [
                t.awaiting_engineering_reply,
                data.summary.awaiting_engineering_reply,
              ],
              [t.resolved, data.summary.resolved],
              ["Resolved by engineering", data.summary.engineering_resolved],
            ].map(([label, value]) => (
              <Card key={label} label={label} value={value} accent />
            ))}
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Card label={t.assignedOpen} value={data.summary.assigned_open} />
            <Card
              label={t.unassignedOpen}
              value={data.summary.unassigned_open}
            />
            <Card
              label={t.weekendIncoming}
              value={data.summary.weekend_incoming}
            />
          </div>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Card
              label={t.resolutionRate}
              value={`${data.summary.resolved_rate}%`}
            />
            <Card
              label={t.averageResponse}
              value={duration(data.summary.average_first_response_seconds)}
            />
            <Card label={t.reopenedNow} value={data.summary.reopened} />
            <Card
              label={t.oldestPending}
              value={dateText(data.summary.oldest_pending_at)}
            />
          </div>
          {data.ai_usage && (
            <section
              className="panel flex flex-wrap items-center justify-between gap-3 p-4"
              aria-label="AI usage today"
            >
              <div>
                <h3 className="text-sm font-semibold text-slate-800">
                  AI usage today
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  {data.ai_usage.day} ? {data.ai_usage.timezone}
                </p>
              </div>
              <div className="text-sm text-slate-700">
                <strong>
                  {data.ai_usage.used} / {data.ai_usage.limit}
                </strong>{" "}
                requests ? {data.ai_usage.remaining} remaining
                <p className="mt-1 text-xs text-slate-500">
                  {data.ai_usage.successful} successful ? {data.ai_usage.failed}{" "}
                  failed
                </p>
              </div>
            </section>
          )}
          <MonthlyChart rows={data.monthly} />
          <section
            className="panel overflow-hidden"
            aria-label={t.teamContributions}
          >
            <header className="space-y-2 p-5">
              <h3 className="font-semibold">{t.teamContributions}</h3>
              <p className="text-xs text-slate-500">{t.personalHint}</p>
            </header>
            <div className="overflow-x-auto">
              <table className="w-full text-sm" aria-label={t.analytics}>
                <thead className="border-y border-slate-100 bg-slate-50 text-xs text-slate-500">
                  <tr>
                    {[
                      t.member,
                      t.totalAssigned,
                      t.assignedOpen,
                      t.totalWeekendAssigned,
                      t.assignedSince,
                      t.totalResolved,
                    ].map((label) => (
                      <th
                        key={label}
                        scope="col"
                        className="whitespace-nowrap px-5 py-4 text-start font-medium"
                      >
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.results.map((member) => (
                    <tr key={member.id} className="hover:bg-slate-50">
                      <th
                        scope="row"
                        className="px-5 py-4 text-start font-normal"
                      >
                        <a
                          href={`${activityBase}${member.id}/`}
                          className="block font-medium text-sky-700 hover:underline"
                          aria-label={`${t.openProfile}: ${member.name}`}
                        >
                          {member.name}
                        </a>
                        <span className="text-xs text-slate-400">
                          {member.email}
                        </span>
                        {!member.is_active && (
                          <span className="ms-2 text-xs text-amber-700">
                            {t.inactiveMember}
                          </span>
                        )}
                      </th>
                      <td className="px-5 py-4 font-semibold text-sky-700">
                        {member.assigned_total}
                      </td>
                      <td className="px-5 py-4 font-semibold">
                        {member.assigned_open}
                      </td>
                      <td className="px-5 py-4 text-amber-700">
                        {member.weekend_total}
                      </td>
                      <td className="whitespace-nowrap px-5 py-4 text-xs text-slate-500">
                        {dateText(member.assigned_since)}
                      </td>
                      <td
                        className="px-5 py-4 font-semibold text-emerald-700"
                        data-testid={`resolved-total-${member.id}`}
                      >
                        {member.resolved_total}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <footer className="flex items-center justify-between border-t border-slate-100 p-4">
              <button
                className="btn-secondary"
                disabled={busy || page === 1}
                onClick={() => setPage(page - 1)}
              >
                {t.previous}
              </button>
              <span className="text-xs text-slate-400">{page}</span>
              <button
                className="btn-secondary"
                disabled={busy || page * 25 >= data.count}
                onClick={() => setPage(page + 1)}
              >
                {t.next}
              </button>
            </footer>
          </section>
          <section className="panel overflow-hidden">
            <h3 className="border-b border-slate-100 p-5 font-semibold">
              {t.mailboxBreakdown}
            </h3>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-xs text-slate-500">
                  <tr>
                    {[
                      t.connectedMailboxes,
                      t.totalTickets,
                      t.awaiting_support_reply,
                      t.resolved,
                    ].map((label) => (
                      <th
                        key={label}
                        className="px-5 py-3 text-start font-medium"
                      >
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.mailboxes.map((mailbox) => (
                    <tr key={mailbox.id}>
                      <th className="px-5 py-4 text-start font-normal">
                        <span className="block wrap-anywhere">
                          {mailbox.email}
                        </span>
                        <span
                          className={`text-xs ${mailbox.sync_error ? "text-amber-700" : "text-slate-400"}`}
                        >
                          {!mailbox.is_active
                            ? t.disconnected
                            : mailbox.sync_error
                              ? t.syncError
                              : `${t.synced}: ${dateText(mailbox.last_synced_at)}`}
                        </span>
                      </th>
                      <td className="px-5 py-4">{mailbox.total}</td>
                      <td className="px-5 py-4">{mailbox.pending}</td>
                      <td className="px-5 py-4">{mailbox.resolved}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <p className="text-xs leading-6 text-slate-400">
            {t.companyNote} {t.historyNote}
          </p>
          {data.summary.unattributed_resolved > 0 && (
            <p className="text-xs text-amber-700">
              {t.unattributed}: {data.summary.unattributed_resolved}
            </p>
          )}
        </>
      )}
    </section>
  );
}
