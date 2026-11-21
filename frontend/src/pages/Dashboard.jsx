import { useCallback, useEffect, useState } from "react";
import { copy, welcomeBack, subscriptionEnds } from "../messages";
import { Alert, Brand, dateText, Icon, SignOut } from "../components/ui";
import { Invitations, InviteDialog } from "../components/Invitations";
import Members from "../components/Members";
import Tickets from "../components/Tickets";
import Engineering from "../components/Engineering";
import { ticketCopy } from "../ticketMessages";
import { useAccount } from "../hooks/useAccount";
import { useInvitations } from "../hooks/useInvitations";
import { dashboardView } from "../navigation";

function Summary({ label, value, detail, icon }) {
  return (
    <article className="panel relative grid gap-1.5 p-5">
      <span className="absolute end-5 top-5 grid size-8 place-items-center rounded-lg bg-brand-50 text-brand-600">
        <Icon name={icon} className="size-4" />
      </span>
      <span className="pe-10 text-sm text-slate-500">{label}</span>
      <strong className="text-xl font-semibold tracking-tight wrap-anywhere">
        {value}
      </strong>
      <span className="text-sm text-slate-500">{detail}</span>
    </article>
  );
}

function Sidebar({ account, config, api, onError, active }) {
  const name =
    [account?.first_name, account?.last_name].filter(Boolean).join(" ") ||
    account?.email ||
    copy.yourAccount;
  return (
    <aside className="flex shrink-0 flex-wrap items-center gap-4 border-b border-slate-200 bg-white px-5 py-4 lg:sticky lg:top-0 lg:h-dvh lg:w-64 lg:flex-col lg:items-stretch lg:gap-0 lg:border-e lg:border-b-0 lg:px-5 lg:py-8">
      <Brand config={config} />
      <span className="mb-3 mt-10 hidden px-3 text-xs font-semibold tracking-widest text-slate-400 lg:block">
        {copy.workspace.toUpperCase()}
      </span>
      <nav
        className="order-3 flex w-full gap-1 overflow-x-auto lg:order-0 lg:grid"
        aria-label={copy.workspaceNav}
      >
        {[
          ["overview", copy.overview, "grid"],
          ["tickets", ticketCopy.tickets, "mail"],
          ["engineering", "Engineering tickets", "grid"],
          ["team", copy.team, "mail"],
          ["organization", copy.organization, "building"],
          ["subscription", copy.subscription, "check"],
        ].map(([id, label, icon]) => (
          <a
            className={`nav-link ${active === id ? "nav-active" : ""}`}
            aria-current={active === id ? "page" : undefined}
            href={`#${id}`}
            key={id}
          >
            <Icon name={icon} />
            {label}
          </a>
        ))}
      </nav>
      <div className="ms-auto lg:ms-0 lg:mt-auto lg:pt-10">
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
              {copy.organizationAdmin}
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

export default function Dashboard({ api, config }) {
  const { account, error, setError, loading } = useAccount(api, config);
  const [view, setView] = useState(() => dashboardView(window.location.hash));
  const viewTitles = {
    tickets: ticketCopy.tickets,
    engineering: "Engineering tickets",
    overview: copy.overview,
    team: copy.team,
    organization: copy.organization,
    subscription: copy.subscription,
  };
  useEffect(() => {
    function navigate() {
      if (window.location.hash !== "#dashboard-content")
        setView(dashboardView(window.location.hash));
    }
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    document.title = `${viewTitles[view]} | OmniDesk`;
  }, [view]);
  const [denied, setDenied] = useState(false);
  const [inviteOpen, setInviteOpen] = useState(false);
  const onDenied = useCallback(() => setDenied(true), []);
  const allowed = Boolean(account?.can_access_workspace && !denied);
  const invitations = useInvitations(api, allowed, onDenied);
  const name =
    [account?.first_name, account?.last_name].filter(Boolean).join(" ") ||
    account?.email ||
    "-";
  function openInvite() {
    if (invitations.disabled) return;
    invitations.clearFormError();
    setInviteOpen(true);
  }
  const orgEntries = [
    [copy.admin, name],
    [copy.email, account?.email || "-"],
    [copy.organization, account?.organization?.name || "-"],
    [
      copy.subscription,
      !account?.subscription
        ? copy.noSubscription
        : account.subscription.is_valid
          ? copy.active
          : account.subscription.status === "canceled"
            ? copy.canceled
            : copy.inactive,
    ],
  ];
  return (
    <div className="min-h-dvh lg:flex">
      <a
        href="#dashboard-content"
        className="sr-only fixed start-5 top-4 z-50 rounded-lg bg-white p-3 focus:not-sr-only"
      >
        {copy.skipContent}
      </a>
      <Sidebar
        account={account}
        config={config}
        api={api}
        onError={setError}
        active={view}
      />
      <div className="min-w-0 flex-1">
        <div className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-5 text-sm lg:h-20 lg:px-10">
          <span className="text-slate-400">
            {copy.workspace}
            <span className="mx-4 text-slate-300">/</span>
            <span className="text-slate-600">{viewTitles[view]}</span>
          </span>
          <span className="rounded-md border border-slate-200 px-3 py-1.5 text-xs text-slate-500">
            {copy.adminConsole}
          </span>
        </div>
        <main
          id="dashboard-content"
          className="mx-auto max-w-7xl space-y-6 px-4 py-7 md:px-7 lg:px-10 lg:py-9"
        >
          {loading && (
            <p role="status" className="text-sm text-slate-500">
              {copy.loadingAccount}
            </p>
          )}
          <Alert>{error || invitations.actionError}</Alert>
          {account && !allowed ? (
            <Alert notice>{copy.invitationsDenied}</Alert>
          ) : (
            <Alert success>{invitations.notice}</Alert>
          )}
          <section
            id={view}
            className="flex scroll-mt-6 flex-wrap items-center justify-between gap-5"
          >
            <div>
              <span className="text-xs font-semibold tracking-widest text-slate-400">
                {view === "overview"
                  ? copy.atGlance
                  : copy.workspace.toUpperCase()}
              </span>
              <h1 className="mb-2 mt-2 text-3xl font-bold tracking-tight">
                {view === "overview"
                  ? welcomeBack(account?.first_name)
                  : viewTitles[view]}
              </h1>
              <p className="text-sm leading-6 text-slate-500">
                {view === "overview"
                  ? copy.overviewHelp
                  : view === "team"
                    ? copy.teamHelp
                    : view === "tickets"
                      ? ticketCopy.inbox
                      : view === "organization"
                        ? copy.orgHelp
                        : copy.workspaceAccess}
              </p>
            </div>
            {(view === "overview" || view === "team") && (
              <button
                type="button"
                className="btn-primary"
                onClick={openInvite}
                disabled={invitations.disabled}
              >
                <Icon name="plus" />
                {copy.inviteTeammate}
              </button>
            )}
          </section>
          {view === "overview" && (
            <>
              <section className="relative flex items-center justify-between gap-8 overflow-hidden rounded-xl border border-sky-200 bg-linear-to-br from-sky-50 to-sky-100 px-7 py-8 lg:px-9">
                <div>
                  <span className="text-xs font-semibold tracking-widest text-sky-600">
                    {copy.madeForTeamwork}
                  </span>
                  <h2 className="my-3 text-3xl font-bold leading-tight tracking-tight text-sky-950">
                    {copy.greatWork}
                    <br />
                    {copy.rightPeople}
                  </h2>
                  <p className="mb-5 max-w-sm text-sm leading-6 text-sky-800/70">
                    {copy.heroHelp}
                  </p>
                  <button
                    type="button"
                    className="btn-secondary border-sky-200 text-brand-700"
                    onClick={openInvite}
                    disabled={invitations.disabled}
                  >
                    {copy.buildTeam}
                  </button>
                </div>
                <div
                  className="relative hidden h-56 w-64 shrink-0 place-items-center sm:grid"
                  aria-hidden="true"
                >
                  <div className="absolute size-60 rounded-full border border-sky-200" />
                  <div className="absolute size-48 rounded-full border border-sky-200" />
                  <div className="grid size-40 -rotate-6 place-items-center rounded-4xl bg-white shadow-xl shadow-sky-900/10">
                    <img
                      src={config.logoUrl}
                      className="size-28 object-contain"
                      width="112"
                      height="112"
                      alt=""
                    />
                  </div>
                  <span className="absolute -end-2 top-5 rotate-3 rounded-md border border-sky-100 bg-white px-3 py-2 text-xs text-sky-700 shadow-sm">
                    {copy.oneWorkspace}
                  </span>
                  <span className="absolute -start-8 bottom-3 -rotate-3 rounded-md border border-sky-100 bg-white px-3 py-2 text-xs text-sky-700 shadow-sm">
                    {copy.endless}
                  </span>
                </div>
              </section>
              <section className="grid gap-4 md:grid-cols-3">
                <Summary
                  label={copy.organization}
                  value={account?.organization?.name || "-"}
                  detail={
                    account?.organization?.is_active
                      ? copy.activeOrg
                      : account
                        ? copy.inactiveOrg
                        : "-"
                  }
                  icon="building"
                />
                <Summary
                  label={copy.workspaceAccess}
                  value={
                    account
                      ? denied
                        ? copy.unavailable
                        : account.can_access_workspace
                          ? copy.active
                          : copy.inactive
                      : "-"
                  }
                  detail={
                    account?.subscription?.is_valid
                      ? subscriptionEnds(dateText(account.subscription.ends_at))
                      : copy.subscriptionRequired
                  }
                  icon="check"
                />
                <Summary
                  label={copy.totalInvitations}
                  value={
                    !allowed && account
                      ? copy.unavailable
                      : (invitations.data?.count ?? "-")
                  }
                  detail={copy.allStatuses}
                  icon="mail"
                />
              </section>
            </>
          )}
          {view === "engineering" && allowed && (
            <Engineering api={api} account={account} />
          )}
          {view === "tickets" && allowed && (
            <Tickets api={api} admin account={account} />
          )}
          {view === "team" && (
            <>
              {account && (
                <section
                  className="panel p-6"
                  aria-labelledby="team-admin-title"
                >
                  <h2 id="team-admin-title" className="mb-5 font-semibold">
                    {copy.organizationAdmin}
                  </h2>
                  <dl className="grid gap-3 text-sm sm:grid-cols-[7rem_1fr]">
                    <Detail label={copy.name} value={name} />
                    <Detail label={copy.email} value={account.email} />
                  </dl>
                </section>
              )}
              <Members
                api={api}
                config={config}
                currentUserId={account?.id}
                allowed={allowed}
                onDenied={onDenied}
                pollInterval={config.presenceInterval}
              />
              <Invitations
                controller={invitations}
                allowed={allowed}
                onInvite={openInvite}
              />
            </>
          )}
          {view === "organization" && (
            <section
              aria-labelledby="organization-title"
              className="panel grid scroll-mt-6 gap-7 p-6 xl:grid-cols-2"
            >
              <div>
                <span className="text-xs font-semibold tracking-widest text-slate-400">
                  {copy.orgDetails}
                </span>
                <h2 id="organization-title" className="my-3 font-semibold">
                  {copy.spaceBelongs}
                </h2>
                <p className="text-sm leading-6 text-slate-500">
                  {copy.orgHelp}
                </p>
              </div>
              <dl className="grid grid-cols-[7rem_1fr] gap-x-4 gap-y-3 text-sm">
                {orgEntries.slice(0, 3).map(([label, value]) => (
                  <Detail key={label} label={label} value={value} />
                ))}
              </dl>
            </section>
          )}
          {view === "subscription" && (
            <section className="panel p-6" aria-label={copy.subscription}>
              <h2 className="mb-6 text-lg font-semibold">
                {copy.subscription}
              </h2>
              <dl className="grid gap-4 text-sm sm:grid-cols-[9rem_1fr]">
                <Detail label={copy.status} value={orgEntries[3][1]} />
                <Detail
                  label={copy.workspaceAccess}
                  value={
                    account?.can_access_workspace ? copy.active : copy.inactive
                  }
                />
                <Detail
                  label={copy.starts}
                  value={dateText(account?.subscription?.starts_at)}
                />
                <Detail
                  label={copy.ends}
                  value={dateText(account?.subscription?.ends_at)}
                />
              </dl>
            </section>
          )}
          <footer className="flex justify-between gap-6 text-xs text-slate-400">
            <span>OmniDesk AI</span>
            <span className="text-end">{copy.footer}</span>
          </footer>
        </main>
      </div>
      {inviteOpen && (
        <InviteDialog
          config={config}
          controller={invitations}
          onClose={() => setInviteOpen(false)}
          onCreated={() => {
            setInviteOpen(false);
            window.location.hash = "team";
          }}
        />
      )}
    </div>
  );
}

function Detail({ label, value }) {
  return (
    <>
      <dt className="text-slate-500">{label}</dt>
      <dd className="min-w-0 wrap-anywhere">{value}</dd>
    </>
  );
}
