import { copy } from "../messages";
import { Brand, Icon, SignOut, roleLabel } from "./ui";
import { ticketCopy } from "../ticketMessages";

export default function WorkspaceSidebar({
  account,
  config,
  api,
  onError,
  active,
  inDashboard = false,
}) {
  const name =
    [account?.first_name, account?.last_name].filter(Boolean).join(" ") ||
    account?.email ||
    copy.yourAccount;
  return (
    <aside className="flex shrink-0 flex-wrap items-center gap-4 border-b border-slate-200 bg-white px-5 py-4 lg:sticky lg:top-0 lg:h-dvh lg:w-64 lg:flex-nowrap lg:flex-col lg:items-stretch lg:overflow-y-auto lg:gap-0 lg:border-e lg:border-b-0 lg:px-5 lg:py-8">
      <Brand config={config} />
      <span className="mb-3 mt-10 hidden px-3 text-xs font-semibold tracking-widest text-slate-400 lg:block">
        {copy.workspace.toUpperCase()}
      </span>
      <nav
        className="order-3 flex w-full gap-1 overflow-x-auto lg:order-0 lg:grid lg:shrink-0"
        aria-label={copy.workspaceNav}
      >
        {[
          ...(account?.role === "admin"
            ? [["overview", copy.overview, "grid"]]
            : []),
          ["tickets", ticketCopy.tickets, "mail"],
          ["engineering", "Engineering tickets", "grid"],
          ["calendar", "My calendar", "grid"],
          ...(account?.role === "admin"
            ? [
                ["team", copy.team, "mail"],
                ["organization", copy.organization, "building"],
                ["subscription", copy.subscription, "check"],
              ]
            : [["account", copy.yourAccount, "grid"]]),
        ].map(([id, label, icon]) => (
          <a
            className={`nav-link ${active === id ? "nav-active" : ""}`}
            aria-current={active === id ? "page" : undefined}
            href={
              id === "calendar"
                ? "/calendar/"
                : inDashboard
                ? `#${id}`
                : id === "tickets"
                  ? config.urls.ticketsPage
                  : id === "engineering"
                    ? "/engineering/"
                    : id === "account"
                      ? config.urls.workspace
                      : `${config.urls.dashboard}#${id}`
            }
            key={id}
          >
            <Icon name={icon} />
            {label}
          </a>
        ))}
      </nav>
      <div className="ms-auto lg:ms-0 lg:mt-auto lg:shrink-0 lg:pt-6">
        <div className="hidden rounded-xl border border-slate-200 bg-slate-50 p-4 lg:block">
          <span className="text-sm font-semibold text-brand-700">
            {copy.betterTogether}
          </span>
          <p className="mt-2 text-sm leading-6 text-slate-500">
            {copy.sidebarNote}
          </p>
        </div>
        <div className="mb-3 mt-6 hidden items-center gap-3 lg:flex">
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-50 text-sm font-semibold text-brand-600">
            {name[0]?.toUpperCase()}
          </span>
          <div className="min-w-0">
            <span className="mb-1 block text-sm font-semibold text-slate-800 wrap-anywhere">
              {account?.organization?.name || copy.organization}
            </span>
            <strong className="block text-sm font-medium text-slate-600 wrap-anywhere">
              {name}
            </strong>
            <span className="text-xs text-slate-500">
              {roleLabel(account?.role)}
            </span>
          </div>
        </div>
        <SignOut
          api={api}
          config={config}
          onError={onError}
          className="flex min-h-10 items-center gap-2 text-sm text-slate-500 hover:text-brand-700 lg:ms-12"
        />
      </div>
    </aside>
  );
}
