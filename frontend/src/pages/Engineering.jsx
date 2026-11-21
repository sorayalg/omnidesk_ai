import { Brand, Alert, SignOut } from "../components/ui";
import { useAccount } from "../hooks/useAccount";
import Engineering from "../components/Engineering";
export default function EngineeringPage({ api, config }) {
  const { account, error, setError } = useAccount(api, config);
  return (
    <main className="mx-auto max-w-7xl space-y-6 p-5 lg:p-10">
      <header className="flex justify-between">
        <Brand config={config} />
        <SignOut api={api} config={config} onError={setError} />
      </header>
      <nav className="flex gap-4 text-sm">
        <a href="/tickets/">Support tickets</a>
        <a className="text-sky-700" href="/engineering/">
          Engineering tickets
        </a>
      </nav>
      <Alert>{error}</Alert>
      {account?.can_access_workspace && (
        <Engineering api={api} account={account} />
      )}
    </main>
  );
}
