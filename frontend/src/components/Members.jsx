import { useState } from "react";
import { copy, membersPageSummary, manageMemberLabel } from "../messages";
import { useMembers } from "../hooks/useMembers";
import { Alert, Icon, roleLabel } from "./ui";
import MemberDialog from "./MemberDialog";

function LastLogin({ value }) {
  if (!value) return copy.neverSignedIn;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "-";
  return (
    <time dateTime={value} title={date.toISOString()}>
      {new Intl.DateTimeFormat(document.documentElement.lang, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date)}
    </time>
  );
}

function Status({ status }) {
  const labels = {
    active: copy.active,
    inactive: copy.inactive,
    unverified: copy.unverified,
  };
  const colors =
    status === "active"
      ? "bg-emerald-50 text-emerald-700"
      : status === "unverified"
        ? "bg-amber-50 text-amber-800"
        : "bg-slate-100 text-slate-600";
  return (
    <span
      className={`inline-block whitespace-nowrap rounded-md px-2.5 py-1 text-sm ${colors}`}
    >
      {labels[status] || copy.unknown}
    </span>
  );
}

function Presence({ value }) {
  const label =
    value === "online"
      ? copy.online
      : value === "offline"
        ? copy.offline
        : copy.unavailable;
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap text-sm">
      <span
        aria-hidden="true"
        className={`size-2 rounded-full ${value === "online" ? "bg-emerald-500" : "bg-slate-300"}`}
      />
      {label}
    </span>
  );
}

function Devices({ presence, devices }) {
  if (presence === "unknown") return copy.unavailable;
  if (presence !== "online") return "-";
  const labels = {
    desktop: copy.desktop,
    mobile: copy.mobile,
    tablet: copy.tablet,
    unknown: copy.unknownDevice,
  };
  const values = Array.isArray(devices) ? [...new Set(devices)] : [];
  return (values.length ? values : ["unknown"])
    .map((kind) => labels[kind] || copy.unknownDevice)
    .join(", ");
}

export default function Members({
  api,
  config,
  currentUserId,
  allowed,
  onDenied,
  pollInterval,
}) {
  const [editing, setEditing] = useState(null);
  const [notice, setNotice] = useState("");
  const { data, page, error, loading, refresh, previous, next } = useMembers(
    api,
    allowed,
    onDenied,
    pollInterval,
  );
  const disabled = !allowed || loading || editing !== null;
  function saved(member) {
    if (
      member.id === currentUserId &&
      (member.role !== "admin" || member.status !== "active")
    ) {
      window.location.replace(
        member.status === "active"
          ? config.urls.workspace
          : config.urls.loginPage,
      );
      return;
    }
    setEditing(null);
    setNotice(
      member.removed
        ? "Member removed. You can invite their email again."
        : copy.memberUpdated,
    );
    refresh();
  }
  return (
    <section className="panel" aria-labelledby="members-title">
      <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-6 py-5">
        <div>
          <h2 id="members-title" className="font-semibold">
            {copy.members}
          </h2>
          <p className="mt-1.5 text-sm leading-6 text-slate-500">
            {copy.membersHelp}
          </p>
          <p className="mt-1 text-sm leading-6 text-slate-500">
            {copy.presenceHelp} {copy.devicesHelp}
          </p>
        </div>
        <button
          type="button"
          className="btn-secondary"
          onClick={refresh}
          disabled={disabled}
          aria-label={copy.refreshMembers}
        >
          <Icon name="refresh" className="hidden size-4 sm:block" />
          {copy.refresh}
        </button>
      </div>
      {!allowed && (
        <div className="m-5">
          <Alert notice>{copy.membersDenied}</Alert>
        </div>
      )}
      {loading && (
        <p className="px-6 py-5 text-sm text-slate-500" role="status">
          {copy.membersLoading}
        </p>
      )}
      {error && (
        <div className="m-5">
          <Alert>{error}</Alert>
        </div>
      )}
      {allowed && notice && (
        <div className="m-5">
          <Alert success>{notice}</Alert>
        </div>
      )}
      {allowed && data && data.results.length === 0 && !loading && (
        <p className="px-6 py-8 text-center text-sm text-slate-500">
          {copy.membersEmpty}
        </p>
      )}
      {allowed && data?.results.length > 0 && (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-start text-sm text-slate-500">
              <caption className="sr-only">{copy.members}</caption>
              <thead className="border-b border-slate-100 bg-slate-50/70">
                <tr>
                  {[
                    copy.name,
                    copy.email,
                    copy.role,
                    copy.status,
                    copy.presence,
                    copy.devices,
                    copy.lastLogin,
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
                {data.results.map((member) => (
                  <tr
                    key={member.id}
                    className="border-b border-slate-100 last:border-0"
                  >
                    <td className="min-w-40 px-6 py-5 text-slate-700 wrap-anywhere">
                      {[member.first_name, member.last_name]
                        .filter(Boolean)
                        .join(" ") || copy.unnamedMember}
                    </td>
                    <td className="min-w-52 px-6 py-5 wrap-anywhere">
                      {member.email}
                    </td>
                    <td className="whitespace-nowrap px-6 py-5">
                      {roleLabel(member.role)}
                    </td>
                    <td className="px-6 py-5">
                      <Status status={member.status} />
                    </td>
                    <td className="px-6 py-5">
                      <Presence value={member.presence} />
                    </td>
                    <td className="whitespace-nowrap px-6 py-5">
                      <Devices
                        presence={member.presence}
                        devices={member.devices}
                      />
                    </td>
                    <td className="whitespace-nowrap px-6 py-5">
                      <LastLogin value={member.last_login} />
                    </td>
                    <td className="px-6 py-5">
                      <button
                        type="button"
                        className="min-h-9 text-sm font-medium text-brand-700 hover:underline"
                        disabled={disabled}
                        aria-label={manageMemberLabel(member.email)}
                        onClick={() => {
                          setNotice("");
                          setEditing(member);
                        }}
                      >
                        {copy.manageMember}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-6 py-4 text-sm text-slate-500">
            <span aria-live="polite">
              {membersPageSummary(page, data.count)}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                className="btn-secondary min-h-8 px-3 py-1"
                disabled={disabled || page <= 1}
                onClick={previous}
              >
                {copy.previous}
              </button>
              <button
                type="button"
                className="btn-secondary min-h-8 px-3 py-1"
                disabled={disabled || !data.next}
                onClick={next}
              >
                {copy.next}
              </button>
            </div>
          </div>
        </>
      )}
      {editing && allowed && (
        <MemberDialog
          member={editing}
          api={api}
          config={config}
          onClose={() => setEditing(null)}
          onSaved={saved}
          onDenied={onDenied}
        />
      )}
    </section>
  );
}
