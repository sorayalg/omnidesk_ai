import { copy, welcome } from "../messages";
import { Alert, PublicLayout, roleLabel, SignOut } from "../components/ui";
import { useAccount } from "../hooks/useAccount";
import { ticketCopy } from "../ticketMessages";

export default function Account({ api, config }) {
  const { account, loading, error, setError } = useAccount(api, config);
  const entries = account
    ? [
        [copy.email, account.email],
        [copy.organization, account.organization?.name || copy.noOrganization],
        [copy.yourRole, roleLabel(account.role)],
        [
          copy.workspaceAccess,
          account.can_access_workspace
            ? copy.activeAccess
            : copy.inactiveAccess,
        ],
      ]
    : [];
  return (
    <PublicLayout config={config}>
      <section className="mx-auto w-full max-w-2xl rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
        <span className="eyebrow">{copy.yourWorkspace}</span>
        <h1 className="my-5 text-3xl font-bold tracking-tight">
          {welcome(account?.first_name)}
        </h1>
        {loading && <p role="status">{copy.loadingAccount}</p>}
        <Alert>{error}</Alert>
        {account && (
          <dl className="mt-5 grid gap-4 border-t border-slate-100 pt-6 sm:grid-cols-[1fr_2fr]">
            {entries.map(([label, value]) => (
              <Entry key={label} label={label} value={value} />
            ))}
          </dl>
        )}
        <div className="mt-6">
          {account?.can_access_workspace && (
            <a className="btn-primary mb-4" href={config.urls.ticketsPage}>
              {ticketCopy.tickets}
            </a>
          )}
          {account?.can_access_workspace && (
            <a className="btn-secondary mb-4 ms-2" href="/engineering/">
              Engineering tickets
            </a>
          )}
          <SignOut api={api} config={config} onError={setError} />
        </div>
      </section>
    </PublicLayout>
  );
}

function Entry({ label, value }) {
  return (
    <>
      <dt className="text-sm text-slate-500">{label}</dt>
      <dd className="min-w-0 wrap-anywhere">{value}</dd>
    </>
  );
}
