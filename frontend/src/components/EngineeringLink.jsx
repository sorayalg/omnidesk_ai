import { useState } from "react";
export default function EngineeringLink({ ticket, api, account, onChange }) {
  const [open, setOpen] = useState(false),
    [description, setDescription] = useState(""),
    [busy, setBusy] = useState(false),
    [generating, setGenerating] = useState(false),
    [summaryNote, setSummaryNote] = useState(""),
    [error, setError] = useState("");
  const active = ticket.engineering_tickets?.[0];
  async function refer(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (active) await api.addEngineeringUpdate(active.id, description);
      else await api.referEngineering(ticket.id, description);
      setOpen(false);
      setDescription("");
      onChange();
    } catch {
      setError("Referral failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }
  async function generate() {
    if (generating || busy) return;
    if (
      description.trim() &&
      !window.confirm("Replace the current draft with an AI summary?")
    )
      return;
    setGenerating(true);
    setError("");
    setSummaryNote("");
    try {
      const result = await api.summarizeEngineering(ticket.id);
      setDescription(result.description);
      setSummaryNote(
        `Draft generated from ${result.message_count} messages. Review and edit before sending.`,
      );
    } catch (err) {
      setError(
        err.code === "ai_not_configured"
          ? "AI is not configured yet. Ask the administrator to configure the server API key."
          : "Could not generate a summary. Your draft is preserved; retry or write it manually.",
      );
    } finally {
      setGenerating(false);
    }
  }
  return (
    <section
      className="space-y-3 border-t border-slate-200 pt-4"
      aria-label="Engineering referral"
    >
      <h3 className="text-xs font-semibold text-slate-600">Engineering</h3>
      {ticket.engineering_tickets?.map((row) => (
        <article key={row.id} className="space-y-3 text-sm">
          <a
            className="inline-flex font-semibold text-sky-800 underline decoration-sky-300 underline-offset-4 hover:text-sky-950 focus-visible:outline-2 focus-visible:outline-sky-600"
            href={`/engineering/?engineering=${row.id}`}
          >
            Engineering ticket #{row.id}
          </a>
          <p className="text-xs leading-5 text-slate-700">
            {row.status === "resolved"
              ? `Resolved by ${row.resolved_by?.name || "engineering team"}`
              : row.assigned_to
                ? `Engineer: ${row.assigned_to.name}`
                : "Awaiting engineering assignment"}
          </p>
          {row.status === "resolved" && row.result && (
            <div className="border-s-2 border-sky-600 ps-3">
              <p className="mb-1 text-[11px] font-semibold text-slate-600">
                Engineering result
              </p>
              <p className="whitespace-pre-wrap text-sm leading-6 text-slate-900 wrap-anywhere">
                {row.result}
              </p>
            </div>
          )}
        </article>
      ))}
      {!active &&
        account?.role !== "engineer" &&
        ticket.status !== "non_support" && (
          <button
            className="btn-secondary w-full"
            onClick={() => setOpen((v) => !v)}
            type="button"
          >
            Refer to engineering
          </button>
        )}
      {open && !active && (
        <form onSubmit={refer} className="space-y-2">
          <button
            type="button"
            className="btn-secondary w-full"
            disabled={generating || busy}
            onClick={generate}
          >
            {generating ? "Summarizing conversation?" : "Draft with AI"}
          </button>
          <p className="text-[11px] leading-5 text-slate-500">
            AI reviews the stored conversation to prepare an editable
            engineering brief.
          </p>
          {summaryNote && (
            <p role="status" className="text-xs text-sky-700">
              {summaryNote}
            </p>
          )}
          {generating && (
            <p role="status" className="text-xs text-slate-500">
              Reading the conversation and preparing the draft?
            </p>
          )}
          <label htmlFor="engineering-description" className="block text-xs">
            Describe the issue and what needs investigation
          </label>
          <textarea
            id="engineering-description"
            rows={5}
            required
            maxLength={20000}
            disabled={busy || generating}
            className="w-full rounded border border-slate-300 bg-white p-2 text-sm"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          <button
            className="btn-primary w-full"
            disabled={busy || generating || !description.trim()}
          >
            {active ? "Add to engineering ticket" : "Create engineering ticket"}
          </button>
        </form>
      )}
      {error && (
        <p role="alert" className="text-xs text-red-700">
          {error}
        </p>
      )}
    </section>
  );
}
