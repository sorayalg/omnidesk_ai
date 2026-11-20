import { useEffect, useState } from "react";
import { ticketCopy as t } from "../ticketMessages";

export default function ReportingPeriod({ value, today, busy, onApply }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const year = today ? Number(today.slice(0, 4)) : new Date().getFullYear();
  const currentMonth = today
    ? Number(today.slice(5, 7))
    : new Date().getMonth() + 1;
  const update = (key, next) =>
    setDraft((previous) => ({ ...previous, [key]: next }));
  function submit(event) {
    event.preventDefault();
    const preset = draft.preset || "this_week";
    const next = { preset };
    if (preset === "month" || preset === "year")
      next.year = String(draft.year || year);
    if (preset === "month") next.month = String(draft.month || currentMonth);
    if (preset === "custom") {
      next.from = draft.from;
      next.to = draft.to;
    }
    if (preset === "week") next.week = draft.week;
    onApply(next);
  }
  return (
    <form
      onSubmit={submit}
      className="panel flex flex-wrap items-end gap-4 p-5"
    >
      <label className="text-xs font-medium text-slate-500">
        {t.reportingPeriod}
        <select
          aria-label={t.reportingPeriod}
          value={draft.preset || "this_week"}
          onChange={(event) => update("preset", event.target.value)}
          className="mt-2 block min-h-10 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-700"
        >
          {[
            ["this_week", t.thisWeek],
            ["previous_week", t.lastWeek],
            ["this_month", t.thisMonth],
            ["previous_month", t.lastMonth],
            ["month", t.calendarMonth],
            ["this_year", t.thisYear],
            ["year", t.calendarYear],
            ["custom", t.customPeriod],
            ["week", t.weekOf],
          ].map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {draft.preset === "month" && (
        <label className="text-xs font-medium text-slate-500">
          {t.month}
          <select
            aria-label={t.month}
            value={draft.month || currentMonth}
            onChange={(event) => update("month", event.target.value)}
            className="mt-2 block min-h-10 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-700"
          >
            {Array.from({ length: 12 }, (_, index) => (
              <option key={index} value={index + 1}>
                {new Intl.DateTimeFormat("en", {
                  month: "long",
                  timeZone: "UTC",
                }).format(new Date(Date.UTC(2000, index, 1)))}
              </option>
            ))}
          </select>
        </label>
      )}
      {["month", "year"].includes(draft.preset) && (
        <label className="text-xs font-medium text-slate-500">
          {t.year}
          <input
            aria-label={t.year}
            type="number"
            min="1"
            max="9998"
            required
            value={draft.year || year}
            onChange={(event) => update("year", event.target.value)}
            className="mt-2 block min-h-10 w-28 rounded-lg border border-slate-200 px-3 text-sm text-slate-700"
          />
        </label>
      )}
      {draft.preset === "custom" && (
        <>
          <label className="text-xs font-medium text-slate-500">
            {t.fromDate}
            <input
              aria-label={t.fromDate}
              type="date"
              required
              max={draft.to || undefined}
              value={draft.from || ""}
              onChange={(event) => update("from", event.target.value)}
              className="mt-2 block min-h-10 rounded-lg border border-slate-200 px-3 text-sm"
            />
          </label>
          <label className="text-xs font-medium text-slate-500">
            {t.toDate}
            <input
              aria-label={t.toDate}
              type="date"
              required
              min={draft.from || undefined}
              value={draft.to || ""}
              onChange={(event) => update("to", event.target.value)}
              className="mt-2 block min-h-10 rounded-lg border border-slate-200 px-3 text-sm"
            />
          </label>
        </>
      )}
      {draft.preset === "week" && (
        <label className="text-xs font-medium text-slate-500">
          {t.weekOf}
          <input
            aria-label={t.weekOf}
            type="date"
            required
            value={draft.week || ""}
            onChange={(event) => update("week", event.target.value)}
            className="mt-2 block min-h-10 rounded-lg border border-slate-200 px-3 text-sm"
          />
        </label>
      )}
      <button className="btn-primary" disabled={busy}>
        {t.applyPeriod}
      </button>
    </form>
  );
}
