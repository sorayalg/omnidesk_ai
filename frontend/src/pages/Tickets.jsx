import { Brand, Alert, SignOut } from "../components/ui";
import { useAccount } from "../hooks/useAccount";
import Tickets from "../components/Tickets";
import { ticketCopy as t } from "../ticketMessages";

export default function TicketsPage({ api, config }) {
  const { account, error, setError } = useAccount(api, config);
  return (
    <div className="mx-auto max-w-7xl space-y-6 p-5 lg:p-10">
      <header className="flex items-center justify-between gap-4">
        <Brand config={config} />
        <SignOut api={api} config={config} onError={setError} />
      </header>
      <nav className="flex gap-4 text-sm">
        <a href="/tickets/">Support tickets</a>
        <a className="text-sky-700" href="/engineering/">
          Engineering tickets
        </a>
      </nav>
      <h1 className="text-3xl font-bold">{t.tickets}</h1>
      <Alert>{error}</Alert>
      {account?.can_access_workspace && (
        <Tickets api={api} admin={account.role === "admin"} account={account} />
      )}
    </div>
  );
}
