import { useEffect, useRef, useState } from "react";
import { Alert, PublicLayout } from "../components/ui";

export default function AcceptInvitation({ api, config }) {
  const token = useRef(
    new URLSearchParams(window.location.search).get("token") || "",
  );
  const [invitation, setInvitation] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  useEffect(() => {
    window.history.replaceState(null, "", window.location.pathname);
    if (!token.current) {
      setError("The invitation link is missing or invalid.");
      return;
    }
    let active = true;
    api
      .previewInvitation(token.current)
      .then((data) => {
        if (active) setInvitation(data);
      })
      .catch(() => {
        if (active)
          setError(
            "This invitation is invalid or expired. Ask your administrator for a new one.",
          );
      });
    return () => {
      active = false;
    };
  }, [api]);
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    if (form.elements.password.value !== form.elements.confirm.value) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.acceptInvitation({
        token: token.current,
        first_name: form.elements.first_name.value,
        last_name: form.elements.last_name.value,
        password: form.elements.password.value,
      });
      token.current = "";
      setDone(true);
    } catch {
      setError(
        "Could not accept the invitation. Check that it is valid and choose a strong password of at least 8 characters.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <PublicLayout config={config}>
      <section className="mx-auto w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-7 shadow-xl">
        <h1 className="text-2xl font-bold">Join your team</h1>
        <p className="mt-2 text-sm text-slate-500">
          {invitation
            ? `You have been invited to ${invitation.organization}.`
            : "Set up your OmniDesk account."}
        </p>
        <div className="mt-4">
          <Alert>{error}</Alert>
        </div>
        {done ? (
          <div className="mt-5">
            <p>
              Your account is ready. Sign in with the email that was invited.
            </p>
            <a className="btn-primary mt-5" href={config.urls.loginPage}>
              Go to sign in
            </a>
          </div>
        ) : (
          invitation && (
            <form onSubmit={submit}>
              <label htmlFor="first_name">First name</label>
              <input
                className="field"
                id="first_name"
                name="first_name"
                required
                maxLength="150"
                autoComplete="given-name"
              />
              <label htmlFor="last_name">Last name</label>
              <input
                className="field"
                id="last_name"
                name="last_name"
                required
                maxLength="150"
                autoComplete="family-name"
              />
              <label htmlFor="password">Password</label>
              <input
                className="field"
                id="password"
                name="password"
                type="password"
                required
                minLength="8"
                autoComplete="new-password"
              />
              <label htmlFor="confirm">Confirm password</label>
              <input
                className="field"
                id="confirm"
                name="confirm"
                type="password"
                required
                minLength="8"
                autoComplete="new-password"
              />
              <button className="btn-primary mt-6 w-full" disabled={busy}>
                {busy ? "Creating account..." : "Create account"}
              </button>
            </form>
          )
        )}
      </section>
    </PublicLayout>
  );
}
