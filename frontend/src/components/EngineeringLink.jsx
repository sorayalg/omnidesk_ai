import { EngineeringStatus } from "./EngineeringPlanning";
import ReferralDialog from "./ReferralDialog";
import { useState } from "react";
export default function EngineeringLink({ ticket, api, account, onChange }) {
  const [open, setOpen] = useState(false);
  const active = ticket.engineering_tickets?.[0];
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
            View engineering ticket
          </a>
          <div>
            <EngineeringStatus value={row.status} />
          </div>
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
        <ReferralDialog
          ticket={ticket}
          account={account}
          api={api}
          onClose={() => setOpen(false)}
          onSent={() => {
            setOpen(false);
            onChange();
          }}
        />
      )}
    </section>
  );
}
