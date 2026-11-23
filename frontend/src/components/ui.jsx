import { clearAllDrafts } from "../drafts";
import { useRef, useState } from "react";
import { copy } from "../messages";
import { useStopPresence } from "./PresenceProvider";

export function Icon({ name, className = "size-5" }) {
  const paths = {
    grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    mail: "M3 5h18v14H3z M3 6l9 7 9-7",
    building:
      "M4 21V7l8-4 8 4v14 M2 21h20 M8 9h1 M15 9h1 M8 13h1 M15 13h1 M10 21v-4h4v4",
    plus: "M12 5v14 M5 12h14",
    check: "M5 12l4 4L19 6",
    close: "M6 6l12 12 M6 18L18 6",
    logout: "M9 4H4v16h5 M14 8l4 4-4 4 M8 12h10",
    refresh:
      "M3 9a9 9 0 0 1 15-4l3 4 M21 3v6h-6 M21 15a9 9 0 0 1-15 4l-3-4 M3 21v-6h6",
  };
  return (
    <svg
      className={`shrink-0 ${className}`}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name] || paths.grid} />
    </svg>
  );
}

export function Brand({ config }) {
  return (
    <a
      href={config.urls.workspace}
      className="flex items-center gap-2.5 whitespace-nowrap text-xl font-bold tracking-tight text-slate-900"
    >
      <img
        className="size-10 object-contain"
        src={config.logoUrl}
        alt=""
        width="40"
        height="40"
      />
      OmniDesk{" "}
      <span className="text-xs font-semibold tracking-normal text-brand-600">
        AI
      </span>
    </a>
  );
}

export function Alert({ children, success = false, notice = false }) {
  if (!children) return null;
  return (
    <p
      role={success || notice ? "status" : "alert"}
      className={`rounded-lg border px-4 py-3 text-sm leading-6 ${success ? "border-emerald-200 bg-emerald-50 text-emerald-800" : notice ? "border-sky-200 bg-sky-50 text-sky-800" : "border-red-200 bg-red-50 text-red-800"}`}
    >
      {children}
    </p>
  );
}

export function SignOut({ api, config, onError, className = "btn-secondary" }) {
  const stopPresence = useStopPresence();
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  async function signOut() {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
      await api.logout();
      clearAllDrafts();
      stopPresence();
      window.location.replace(config.urls.loginPage);
    } catch {
      onError(copy.logoutError);
      lock.current = false;
      setBusy(false);
    }
  }
  return (
    <button
      type="button"
      onClick={signOut}
      disabled={busy}
      className={className}
    >
      <Icon name="logout" />
      {busy ? copy.signingOut : copy.signOut}
    </button>
  );
}

export function PublicLayout({ config, children }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex items-center justify-between border-b border-slate-200 px-[6vw] py-6">
        <Brand config={config} />
        <span className="hidden text-sm text-slate-500 sm:block">
          {copy.workspaceTagline}
        </span>
      </header>
      <main className="mx-auto flex w-[90%] max-w-6xl flex-1 items-center py-12">
        {children}
      </main>
      <footer className="px-6 py-6 text-center text-sm text-slate-500">
        OmniDesk - {copy.footer}
      </footer>
    </div>
  );
}

export function dateText(value) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "-"
    : new Intl.DateTimeFormat(document.documentElement.lang, {
        dateStyle: "medium",
      }).format(date);
}

export function dateTimeText(value) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "-"
    : new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
}

export function roleLabel(role) {
  return (
    {
      admin: copy.admin,
      manager: copy.manager,
      agent: copy.agent,
      engineer: "Engineer",
    }[role] || copy.notAssigned
  );
}
