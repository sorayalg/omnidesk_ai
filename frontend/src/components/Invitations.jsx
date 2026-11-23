import { useEffect, useRef } from "react";
import { copy, cancelLabel, pageSummary } from "../messages";
import { Alert, dateText, Icon, roleLabel } from "./ui";

export function InviteDialog({ config, controller, onClose, onCreated }) {
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    if (
      await controller.invite(
        form.elements.email.value,
        form.elements.role.value,
      )
    )
      onCreated();
  }
  return (
    <dialog
      ref={ref}
      aria-labelledby="invite-title"
      className="fixed inset-0 m-auto max-h-[90dvh] w-[calc(100%-2rem)] max-w-md overflow-y-auto rounded-2xl border border-slate-200 bg-white p-7 text-slate-800 shadow-2xl"
      onCancel={(event) => {
        event.preventDefault();
        if (!controller.busy) onClose();
      }}
    >
      <div className="flex items-center justify-between gap-4">
        <span className="eyebrow">{copy.growTeam}</span>
        <button
          type="button"
          className="grid size-10 place-items-center rounded-lg text-slate-500 hover:bg-slate-50"
          disabled={controller.busy}
          onClick={onClose}
          aria-label={copy.closeInvite}
        >
          <Icon name="close" />
        </button>
      </div>
      <h2 id="invite-title" className="mt-2 text-2xl font-bold tracking-tight">
        {copy.inviteTeammate}
      </h2>
      <p className="mt-3 text-sm leading-6 text-slate-500">{copy.inviteHelp}</p>
      <form method="post" action={config.urls.invitations} onSubmit={submit}>
        <label htmlFor="invite-email">{copy.workEmail}</label>
        <input
          id="invite-email"
          className="field"
          name="email"
          type="email"
          autoComplete="email"
          maxLength={254}
          placeholder="teammate@company.com"
          required
          autoFocus
        />
        <label htmlFor="invite-role">{copy.role}</label>
        <select
          id="invite-role"
          name="role"
          defaultValue="agent"
          className="field pe-8"
          required
        >
          <option value="agent">{copy.agent}</option>
          <option value="engineer">Engineer</option>
          <option value="manager">{copy.manager}</option>
          <option value="admin">{copy.admin}</option>
        </select>
        <p className="mt-2 text-sm leading-6 text-slate-500">
          {copy.adminHelp}
        </p>
        <div className="mt-4">
          <Alert>{controller.formError}</Alert>
        </div>
        <button
          className="btn-primary mt-6 w-full"
          type="submit"
          disabled={controller.busy}
        >
          {controller.busy ? copy.sendingInvite : copy.sendInvite}
        </button>
      </form>
    </dialog>
  );
}

function InvitationRow({ item, controller }) {
  const status =
    item.status === "pending" && !item.is_pending ? "expired" : item.status;
  const colors =
    status === "pending"
      ? "bg-amber-50 text-amber-800"
      : status === "accepted"
        ? "bg-emerald-50 text-emerald-700"
        : "bg-slate-100 text-slate-500";
  const label =
    {
      pending: copy.pending,
      accepted: copy.accepted,
      canceled: copy.canceled,
      expired: copy.expired,
    }[status] || copy.unknown;
  return (
    <tr className="border-b border-slate-100 last:border-0">
      <td className="min-w-52 px-6 py-5 text-slate-700 wrap-anywhere">
        {item.email}
      </td>
      <td className="px-6 py-5">{roleLabel(item.role)}</td>
      <td className="px-6 py-5">
        <span
          className={`inline-block whitespace-nowrap rounded-md px-2.5 py-1 text-sm ${colors}`}
        >
          {label}
        </span>
      </td>
      <td className="whitespace-nowrap px-6 py-5">
        {dateText(item.expires_at)}
      </td>
      <td className="px-6 py-5">
        {item.is_pending ? (
          <button
            type="button"
            className="min-h-9 text-sm text-rose-700 hover:underline"
            aria-label={cancelLabel(item.email)}
            disabled={controller.disabled}
            onClick={() => controller.cancel(item)}
          >
            {copy.cancel}
          </button>
        ) : (
          "-"
        )}
      </td>
    </tr>
  );
}

export function Invitations({ controller, allowed, onInvite }) {
  const { data, loading, listError, page, disabled } = controller;
  return (
    <section
      className="panel scroll-mt-6"
      id="invitations"
      aria-labelledby="invitations-title"
    >
      <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-6 py-5">
        <div>
          <h2 id="invitations-title" className="font-semibold">
            {copy.teamInvitations}
          </h2>
          <p className="mt-1.5 text-sm leading-6 text-slate-500">
            {copy.invitationsHelp}
          </p>
        </div>
        <button
          type="button"
          className="btn-secondary"
          onClick={controller.refresh}
          disabled={disabled}
        >
          <Icon name="refresh" className="hidden size-4 sm:block" />
          {copy.refresh}
        </button>
      </div>
      {loading && (
        <p className="px-6 py-5 text-sm text-slate-500" role="status">
          {copy.loadingInvitations}
        </p>
      )}
      {listError && (
        <div className="m-5">
          <Alert>{listError}</Alert>
        </div>
      )}
      {allowed && data && data.results.length === 0 && !loading && (
        <div className="px-6 py-10 text-center">
          <span className="mx-auto grid size-12 place-items-center rounded-xl bg-brand-50 text-brand-600">
            <Icon name="mail" className="size-6" />
          </span>
          <h3 className="mt-4 font-semibold">{copy.teamStartsHere}</h3>
          <p className="mx-auto mb-5 mt-2 max-w-sm text-sm leading-6 text-slate-500">
            {copy.emptyHelp}
          </p>
          <button
            type="button"
            className="btn-secondary"
            onClick={onInvite}
            disabled={disabled}
          >
            {copy.firstInvitation}
          </button>
        </div>
      )}
      {allowed && data?.results.length > 0 && (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-start text-sm text-slate-500">
              <caption className="sr-only">{copy.teamInvitations}</caption>
              <thead className="border-b border-slate-100 bg-slate-50/70 text-slate-500">
                <tr>
                  {[
                    copy.emailAddress,
                    copy.role,
                    copy.status,
                    copy.expires,
                    copy.action,
                  ].map((label) => (
                    <th
                      key={label}
                      scope="col"
                      className="whitespace-nowrap px-6 py-3 text-start font-medium"
                    >
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.results.map((item) => (
                  <InvitationRow
                    key={item.id}
                    item={item}
                    controller={controller}
                  />
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-6 py-4 text-sm text-slate-500">
            <span aria-live="polite">{pageSummary(page, data.count)}</span>
            <div className="flex gap-2">
              <button
                type="button"
                className="btn-secondary min-h-8 px-3 py-1"
                disabled={disabled || page <= 1}
                onClick={controller.previous}
              >
                {copy.previous}
              </button>
              <button
                type="button"
                className="btn-secondary min-h-8 px-3 py-1"
                disabled={disabled || !data.next}
                onClick={controller.next}
              >
                {copy.next}
              </button>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
