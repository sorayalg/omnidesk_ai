import { useEffect, useRef, useState } from "react";
import { copy, confirmMemberChange } from "../messages";
import { Alert, Icon, roleLabel } from "./ui";

export default function MemberDialog({
  member,
  api,
  config,
  onClose,
  onSaved,
  onDenied,
}) {
  const dialogRef = useRef(null);
  const lock = useRef(false);
  const [role, setRole] = useState(member.role);
  const [active, setActive] = useState(member.status === "active");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const verified = member.status !== "unverified";
  const changed =
    role !== member.role || active !== (member.status === "active");
  useEffect(() => {
    const dialog = dialogRef.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  async function submit(event) {
    event.preventDefault();
    if (
      !changed ||
      lock.current ||
      !window.confirm(
        confirmMemberChange(member.email, roleLabel(role), active),
      )
    )
      return;
    lock.current = true;
    setBusy(true);
    setError("");
    const changes = {};
    if (role !== member.role) changes.role = role;
    if (active !== (member.status === "active")) changes.is_active = active;
    try {
      const updated = await api.updateMember(member.id, changes);
      onSaved(updated);
    } catch (failure) {
      if (failure.status === 401 || failure.status === 403) {
        onDenied();
        return;
      }
      const codes = {
        last_admin: copy.lastAdminError,
        unverified_account: copy.verificationRequired,
        ineligible_admin: copy.activeAdminRequired,
        member_not_found: copy.memberMissing,
      };
      setError(
        codes[failure.code] ||
          (failure.status
            ? copy.memberChangeError
            : copy.memberChangeInterrupted),
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  async function remove() {
    if (
      lock.current ||
      !window.confirm(
        `Remove ${member.email}? Their access will be revoked and their work history retained. You can invite this email again as a new account.`,
      )
    )
      return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await api.removeMember(member.id);
      onSaved({ ...member, removed: true });
    } catch (failure) {
      if (failure.status === 401 || failure.status === 403) {
        onDenied();
        return;
      }
      setError(
        failure.code === "remove_self"
          ? "You cannot remove your own account."
          : failure.code === "last_admin"
            ? copy.lastAdminError
            : "Could not remove this member. Please try again.",
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="manage-member-title"
      className="fixed inset-0 m-auto max-h-[90dvh] w-[calc(100%-2rem)] max-w-md overflow-y-auto rounded-2xl border border-slate-200 bg-white p-7 text-slate-800 shadow-2xl"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
    >
      <div className="flex items-center justify-between gap-4">
        <span className="eyebrow">{copy.memberAccess}</span>
        <button
          type="button"
          aria-label={copy.closeMember}
          className="grid size-10 place-items-center rounded-lg text-slate-500 hover:bg-slate-50"
          disabled={busy}
          onClick={onClose}
        >
          <Icon name="close" />
        </button>
      </div>
      <h2
        id="manage-member-title"
        className="mt-2 text-2xl font-bold tracking-tight"
      >
        {copy.manageMember}
      </h2>
      <p className="mt-3 text-sm text-slate-600 wrap-anywhere">
        {member.email}
      </p>
      <form
        method="post"
        action={`${config.urls.members}${member.id}/`}
        onSubmit={submit}
      >
        <label htmlFor="member-role">{copy.role}</label>
        <select
          id="member-role"
          className="field"
          value={role}
          onChange={(event) => setRole(event.target.value)}
          disabled={busy}
          required
        >
          <option value="agent">{copy.agent}</option>
          <option value="engineer">Engineer</option>
          <option value="manager">{copy.manager}</option>
          <option value="admin" disabled={!verified || !active}>
            {copy.admin}
          </option>
        </select>
        <label className="mt-5 flex items-center gap-3" htmlFor="member-active">
          <input
            id="member-active"
            className="size-4 accent-brand-600"
            type="checkbox"
            checked={active}
            disabled={busy || !verified}
            onChange={(event) => setActive(event.target.checked)}
          />
          {copy.accountActive}
        </label>
        {!verified && (
          <p className="mt-3 text-sm leading-6 text-slate-500">
            {copy.verificationRequired}
          </p>
        )}
        <p className="mt-4 text-sm leading-6 text-slate-500">
          {copy.adminHandoverHelp}
        </p>
        <div className="mt-4">
          <Alert>{error}</Alert>
        </div>
        <button
          type="submit"
          className="btn-primary mt-6 w-full"
          disabled={!changed || busy}
        >
          {busy ? copy.savingMember : copy.saveMember}
        </button>
      </form>
      <button
        type="button"
        onClick={remove}
        disabled={busy}
        className="mt-4 w-full rounded-lg border border-red-200 px-4 py-2 text-sm font-semibold text-red-700 hover:bg-red-50"
      >
        Remove member
      </button>
    </dialog>
  );
}
