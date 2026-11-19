import { useRef, useState } from "react";
import { copy } from "../messages";
import { Alert, PublicLayout } from "../components/ui";

export default function Login({ api, config }) {
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  async function submit(event) {
    event.preventDefault();
    if (lock.current) return;
    const form = event.currentTarget;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await api.login(form.elements.email.value, form.elements.password.value);
      form.elements.password.value = "";
      window.location.assign(config.urls.workspace);
    } catch (failure) {
      setError(
        failure.status === 429
          ? copy.tooMany
          : failure.status === 400
            ? copy.invalidLogin
            : failure.status === 403
              ? copy.securityError
              : failure.status
                ? copy.loginFailed
                : copy.connectionError,
      );
      lock.current = false;
      setBusy(false);
    }
  }
  return (
    <PublicLayout config={config}>
      <div className="grid w-full items-center gap-10 md:grid-cols-2 md:gap-20">
        <section>
          <span className="eyebrow">{copy.startsHere}</span>
          <h1 className="my-5 text-4xl font-bold leading-tight tracking-tight text-slate-900 lg:text-5xl">
            {copy.yourTeam}
            <br />
            {copy.sharedSpace}
          </h1>
          <p className="max-w-sm leading-7 text-slate-500">{copy.loginIntro}</p>
          <p className="mt-12 hidden items-center gap-3 text-sm text-slate-500 md:flex">
            <span className="h-0.5 w-8 bg-brand-600" />
            {copy.together}
          </p>
        </section>
        <section
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xl shadow-slate-900/5 md:p-9"
          aria-labelledby="login-title"
        >
          <span className="eyebrow">{copy.welcomeBack}</span>
          <h2
            id="login-title"
            className="mt-3 text-2xl font-bold tracking-tight"
          >
            {copy.loginTitle}
          </h2>
          <p className="mb-7 mt-3 text-sm leading-6 text-slate-500">
            {copy.loginHelp}
          </p>
          <form method="post" action={config.urls.login} onSubmit={submit}>
            <label htmlFor="email">{copy.workEmail}</label>
            <input
              id="email"
              name="email"
              className="field"
              type="email"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck="false"
              placeholder="you@company.com"
              maxLength={254}
              required
            />
            <label htmlFor="password">{copy.password}</label>
            <div className="relative">
              <input
                className="field pe-20"
                id="password"
                name="password"
                type={visible ? "text" : "password"}
                autoComplete="current-password"
                maxLength={1024}
                required
              />
              <button
                type="button"
                className="absolute inset-y-0 end-2 px-2 text-sm font-medium text-brand-700"
                aria-controls="password"
                aria-pressed={visible}
                onClick={() => setVisible(!visible)}
              >
                {visible ? copy.hide : copy.show}
              </button>
            </div>
            <div className="mt-4">
              <Alert>{error}</Alert>
            </div>
            <button
              className="btn-primary mt-6 w-full"
              disabled={busy}
              type="submit"
            >
              {busy ? copy.signingIn : copy.signIn}
            </button>
          </form>
          <p className="mt-7 border-t border-slate-100 pt-5 text-sm leading-6 text-slate-500">
            {copy.needAccount}
          </p>
        </section>
      </div>
    </PublicLayout>
  );
}
