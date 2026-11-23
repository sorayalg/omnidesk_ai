import { Alert } from "../components/ui";
import WorkspaceSidebar from "../components/WorkspaceSidebar";
import { useAccount } from "../hooks/useAccount";
import Tickets from "../components/Tickets";

export default function TicketsPage({ api, config }) {
  const { account, error, setError, loading } = useAccount(api, config);
  return (
    <div className="min-h-dvh bg-slate-50 lg:flex lg:items-start">
      <WorkspaceSidebar
        account={account}
        config={config}
        api={api}
        onError={setError}
        active="tickets"
      />
      <main className="min-w-0 flex-1 px-4 py-7 md:px-7 lg:px-8">
        <div className="mx-auto max-w-7xl space-y-5">
          <Alert>{error}</Alert>
          {loading && (
            <p role="status" className="text-sm text-slate-500">
              Loading workspace...
            </p>
          )}
          <h1 className="text-2xl font-semibold">Support tickets</h1>
          {account?.can_access_workspace && (
            <Tickets
              api={api}
              account={account}
              admin={account.role === "admin"}
            />
          )}
        </div>
      </main>
    </div>
  );
}
