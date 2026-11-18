"use strict";

(() => {
  const gettext = window.gettext || ((text) => text);
  const interpolate = window.interpolate || ((format, values) => format.replace(/%\((\w+)\)s/g, (_, key) => values[key]));
  const message = document.querySelector("#message");
  function showError(text) {
    message.textContent = text;
    message.hidden = false;
  }
  async function csrfToken(url) {
    const response = await fetch(url, {credentials: "same-origin", cache: "no-store"});
    if (!response.ok) throw new Error("csrf");
    const data = await response.json();
    if (typeof data.csrf_token !== "string" || !data.csrf_token) throw new Error("csrf");
    return data.csrf_token;
  }

  const form = document.querySelector("#login-form");
  if (form) {
    const password = form.elements.password;
    const toggle = document.querySelector("#toggle-password");
    const button = document.querySelector("#submit-button");
    let submitting = false;
    toggle.addEventListener("click", () => {
      const visible = password.type === "password";
      password.type = visible ? "text" : "password";
      toggle.textContent = visible ? gettext("Hide") : gettext("Show");
      toggle.setAttribute("aria-pressed", String(visible));
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (submitting) return;
      submitting = true;
      button.disabled = true;
      button.textContent = gettext("Signing in...");
      message.hidden = true;
      try {
        const token = await csrfToken(form.dataset.csrfUrl);
        const response = await fetch(form.dataset.loginUrl, {
          method: "POST", credentials: "same-origin", cache: "no-store",
          headers: {"Content-Type": "application/json", "X-CSRFToken": token},
          body: JSON.stringify({email: form.elements.email.value.trim(), password: password.value}),
        });
        if (response.ok) {
          password.value = "";
          window.location.assign(form.dataset.successUrl);
          return;
        }
        if (response.status === 429) {
          showError(gettext("Too many attempts. Please wait a moment and try again."));
        } else if (response.status === 400) {
          showError(gettext("Unable to sign in. Check your email and password."));
        } else if (response.status === 403) {
          showError(gettext("The security check failed. Reload the page and try again."));
        } else {
          showError(gettext("Unable to sign in. Please try again later."));
        }
      } catch {
        showError(gettext("Unable to connect to the server. Please try again."));
      } finally {
        submitting = false;
        button.disabled = false;
        button.textContent = gettext("Sign in");
      }
    });
  }

  const account = document.querySelector("#account");
  if (account) {
    (async () => {
      try {
        const response = await fetch(account.dataset.meUrl, {credentials: "same-origin", cache: "no-store"});
        if (response.status === 401 || response.status === 403) {
          window.location.replace(account.dataset.loginUrl);
          return;
        }
        if (!response.ok) throw new Error("account");
        const data = await response.json();
        document.querySelector("#welcome").textContent = data.first_name
          ? interpolate(gettext("Welcome, %(name)s"), {name: data.first_name}, true)
          : gettext("Welcome");
        document.querySelector("#account-email").textContent = data.email;
        document.querySelector("#account-organization").textContent = data.organization?.name || gettext("No organization");
        document.querySelector("#account-role").textContent = ({
          admin: gettext("Organization administrator"),
          manager: gettext("Team manager"),
          agent: gettext("Agent"),
        })[data.role] || gettext("Not assigned");
        document.querySelector("#account-access").textContent = data.can_access_workspace
          ? gettext("Workspace access is active")
          : gettext("Access is inactive. Ask your administrator to check your organization and subscription.");
        document.querySelector("#account-details").hidden = false;
      } catch {
        showError(gettext("Unable to load your account. Please reload the page."));
      } finally {
        document.querySelector("#loading").hidden = true;
      }
    })();
    document.querySelector("#logout-button").addEventListener("click", async (event) => {
      const button = event.currentTarget;
      if (button.disabled) return;
      button.disabled = true;
      message.hidden = true;
      try {
        const token = await csrfToken(account.dataset.csrfUrl);
        const response = await fetch(account.dataset.logoutUrl, {
          method: "POST", credentials: "same-origin", cache: "no-store",
          headers: {"X-CSRFToken": token},
        });
        if (response.ok || response.status === 401) {
          window.location.replace(account.dataset.loginUrl);
        } else throw new Error("logout");
      } catch {
        showError(gettext("Unable to sign out. Please try again."));
      } finally {
        button.disabled = false;
      }
    });
  }
})();
