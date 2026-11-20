import { useEffect, useState } from "react";
import { Alert, Brand, SignOut } from "../components/ui";
import { Conversation } from "../components/Tickets";
import { useAccount } from "../hooks/useAccount";
import ReportingPeriod from "../components/ReportingPeriod";
import { ticketCopy as t } from "../ticketMessages";

const categories = [
  ["assigned_week", "assignedPeriod"],
  ["weekend_assignments", "weekendAssignments"],
  ["pending", "pendingNow"],
  ["resolved_week", "resolvedPeriod"],
  ["assigned_open", "assignedOpen"],
];
function moveWeek(value, amount) {
  const date = new Date(`${value}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + amount * 7);
  return date.toISOString().slice(0, 10);
}

function DailyChart({ days, bucket }) {
  const max = Math.max(
    1,
    ...days.flatMap((day) => [day.assigned, day.resolved]),
  );
  const label = (value) =>
    new Intl.DateTimeFormat("en", {
      ...(bucket === "month"
        ? { month: "short", year: "2-digit" }
        : { weekday: "short" }),
      timeZone: "UTC",
    }).format(new Date(`${value}T12:00:00Z`));
  return (
    <section className="panel min-w-0 overflow-hidden p-5">
      <div className="flex flex-wrap justify-between gap-3">
        <h2 className="font-semibold">{t.activityTrend}</h2>
        <span className="text-xs text-amber-700">{t.weekend}</span>
      </div>
      <div className="mt-4 overflow-x-auto">
        <svg
          viewBox={`0 0 ${days.length * 90 + 10} 220`}
          width={Math.max(640, days.length * 80)}
          height="220"
          className="min-w-full"
          role="img"
          aria-label={t.activityTrend}
        >
          {days.map((day, index) => (
            <g key={day.date} transform={`translate(${index * 90 + 10},0)`}>
              {day.weekend && (
                <rect
                  x="0"
                  y="5"
                  width="80"
                  height="210"
                  rx="10"
                  className="text-amber-50"
                  fill="currentColor"
                />
              )}
              <rect
                x="15"
                y={165 - (day.assigned / max) * 125}
                width="20"
                height={(day.assigned / max) * 125}
                rx="4"
                fill="currentColor"
                className="text-sky-500"
              />
              <rect
                x="42"
                y={165 - (day.resolved / max) * 125}
                width="20"
                height={(day.resolved / max) * 125}
                rx="4"
                fill="currentColor"
                className="text-emerald-500"
              />
              <text
                x="25"
                y={155 - (day.assigned / max) * 125}
                textAnchor="middle"
                fontSize="11"
                fill="currentColor"
                className="text-sky-700"
              >
                {day.assigned}
              </text>
              <text
                x="52"
                y={155 - (day.resolved / max) * 125}
                textAnchor="middle"
                fontSize="11"
                fill="currentColor"
                className="text-emerald-700"
              >
                {day.resolved}
              </text>
              <text
                x="40"
                y="188"
                textAnchor="middle"
                fontSize="12"
                fill="currentColor"
                className="text-slate-600"
              >
                {label(day.date)}
              </text>
              <text
                x="40"
                y="205"
                textAnchor="middle"
                fontSize="10"
                fill="currentColor"
                className="text-slate-400"
              >
                {day.date.slice(5)}
              </text>
            </g>
          ))}
        </svg>
      </div>
      <div className="mt-3 flex flex-wrap gap-5 text-xs">
        <span className="text-sky-700">● {t.assignedPeriod}</span>
        <span className="text-emerald-700">● {t.resolvedPeriod}</span>
      </div>
      <p className="mt-3 text-xs leading-6 text-slate-400">
        {t.periodChartNote}
      </p>
      <div className="sr-only">
        <table>
          <caption>{t.activityTrend}</caption>
          <thead>
            <tr>
              <th>Date</th>
              <th>{t.assignedPeriod}</th>
              <th>{t.resolvedPeriod}</th>
            </tr>
          </thead>
          <tbody>
            {days.map((day) => (
              <tr key={day.date}>
                <th>{day.date}</th>
                <td>{day.assigned}</td>
                <td>{day.resolved}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function MemberActivity({ api, config }) {
  const {
    account,
    error: accountError,
    setError: setAccountError,
  } = useAccount(api, config);
  const [week, setWeek] = useState(() => {
    const query = new URLSearchParams(location.search);
    const value = {};
    for (const key of ["preset", "week", "year", "month", "from", "to"])
      if (query.has(key)) value[key] = query.get(key);
    if (!value.preset) value.preset = value.week ? "week" : "this_week";
    return value;
  });
  const [kind, setKind] = useState("assigned_week");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [members, setMembers] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const [selected, setSelected] = useState(null);
  useEffect(() => {
    if (!account?.can_access_workspace) return;
    const controller = new AbortController();
    let timer;
    setBusy(true);
    setData(null);
    async function load() {
      try {
        const [activity, people] = await Promise.all([
          api.memberActivity(
            config.activityMemberId,
            week,
            kind,
            page,
            controller.signal,
          ),
          api.ticketAssignees(controller.signal),
        ]);
        if (!controller.signal.aborted) {
          setData(activity);
          setMembers(people.results);
          setError("");
        }
      } catch (failure) {
        if (!controller.signal.aborted) {
          setData(null);
          setError(t.error);
          if ([401, 403, 404].includes(failure.status)) {
            setSelected(null);
            setMembers([]);
          }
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
  }, [
    api,
    account?.can_access_workspace,
    config.activityMemberId,
    week,
    kind,
    page,
    refresh,
  ]);
  function changeWeek(next) {
    setWeek(next);
    setPage(1);
    setSelected(null);
    const url = new URL(location.href);
    url.search = new URLSearchParams(next).toString();
    history.replaceState(null, "", url);
  }
  return (
    <div className="mx-auto max-w-7xl space-y-6 p-4 md:p-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <Brand config={config} />
        <SignOut api={api} config={config} onError={setAccountError} />
      </header>
      <a
        className="inline-block text-sm text-sky-700 hover:underline"
        href={`${config.urls.ticketsPage}?view=analytics`}
      >
        ← {t.backAnalytics}
      </a>
      <div>
        <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">
          {t.memberActivity}
        </p>
        <h1 className="mt-2 text-3xl font-semibold">
          {data?.member.name || t.memberActivity}
        </h1>
        <p className="mt-2 text-sm text-slate-500">{data?.member.email}</p>
        <p className="mt-2 text-sm text-slate-500">{t.activityHelp}</p>
      </div>
      <Alert>{accountError || error}</Alert>
      <ReportingPeriod
        value={week}
        today={data?.today}
        busy={busy}
        onApply={changeWeek}
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-400">
          {data && `${data.from} / ${data.to} / ${data.timezone}`}
        </p>
        <div className="flex flex-wrap gap-2">
          {["this_week", "previous_week", "week"].includes(week.preset) && (
            <>
              <button
                className="btn-secondary"
                disabled={busy || !data}
                onClick={() =>
                  changeWeek({ preset: "week", week: moveWeek(data.from, -1) })
                }
              >
                {t.previousWeek}
              </button>
              <button
                className="btn-secondary"
                disabled={busy || !data}
                onClick={() =>
                  changeWeek({ preset: "week", week: moveWeek(data.from, 1) })
                }
              >
                {t.nextWeek}
              </button>
            </>
          )}
          <button
            className="btn-secondary"
            disabled={busy}
            onClick={() => setRefresh((value) => value + 1)}
          >
            {t.refresh}
          </button>
        </div>
      </div>
      {busy && !data && <p role="status">{t.loading}</p>}
      {data && (
        <>
          {!data.member.is_active && <Alert notice>{t.inactiveMember}</Alert>}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            {categories.map(([key, text]) => (
              <button
                key={key}
                aria-pressed={kind === key}
                className={`panel p-4 text-start ${kind === key ? "border-sky-300 ring-1 ring-sky-100" : ""}`}
                onClick={() => {
                  setKind(key);
                  setPage(1);
                  setSelected(null);
                }}
              >
                <span className="text-xs text-slate-500">{t[text]}</span>
                <strong
                  className="mt-3 block text-3xl font-semibold text-sky-700"
                  data-testid={`activity-${key}`}
                >
                  {data.summary[key]}
                </strong>
              </button>
            ))}
          </div>
          <p className="text-xs leading-6 text-slate-500">{t.periodNote}</p>
          <DailyChart days={data.daily} bucket={data.bucket} />
          <section className="panel overflow-hidden">
            <h2 className="border-b border-slate-100 px-5 py-4 font-semibold">
              {t[categories.find(([key]) => key === kind)[1]]}
            </h2>
            {data.tickets.results.length ? (
              <ul className="divide-y divide-slate-100">
                {data.tickets.results.map((ticket) => (
                  <li key={ticket.id}>
                    <button
                      className="flex w-full flex-wrap items-center justify-between gap-3 px-5 py-4 text-start hover:bg-sky-50"
                      onClick={() => setSelected(ticket.id)}
                    >
                      <span className="min-w-0">
                        <strong className="block text-sm wrap-anywhere">
                          #{ticket.id} / {ticket.subject}
                        </strong>
                        <span className="text-xs text-slate-400 wrap-anywhere">
                          {ticket.customer_name || ticket.customer_email}
                        </span>
                      </span>
                      <span className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600">
                        {t[ticket.status]}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-5 py-8 text-sm text-slate-400">
                {t.noMemberTickets}
              </p>
            )}
            <div className="flex items-center justify-between border-t border-slate-100 p-4">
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
                disabled={busy || page * 25 >= data.tickets.count}
                onClick={() => setPage(page + 1)}
              >
                {t.next}
              </button>
            </div>
          </section>
          <p className="text-xs leading-6 text-slate-400">{t.historyNote}</p>
        </>
      )}
      {selected && account?.can_access_workspace && (
        <Conversation
          key={selected}
          id={selected}
          api={api}
          account={account}
          members={members}
          refreshKey={refresh}
          onChange={() => setRefresh((value) => value + 1)}
        />
      )}
    </div>
  );
}
