"use strict";

(() => {
  const root = document.querySelector("#dashboard");
  if (!root) return;
  const gettext = window.gettext || ((text) => text);
  const ngettext = window.ngettext || ((singular, plural, count) => count === 1 ? singular : plural);
  const interpolate = window.interpolate || ((format, values) => format.replace(/%\((\w+)\)s/g, (_, key) => values[key]));
  const byId = (id) => document.getElementById(id);
  const setText = (id, text) => { byId(id).textContent = text; };
  const error = byId("dashboard-error");
  const notice = byId("dashboard-notice");
  const dialog = byId("invite-dialog");
  const form = byId("invite-form");
  let allowed = false;
  let page = 1;
  let listBusy = false;
  let mutationBusy = false;
  let hasNext = false;
  const roles = {admin: gettext("Administrator"), manager: gettext("Manager"), agent: gettext("Agent")};

  function showMessage(element, text) {
    element.textContent = text;
    element.hidden = false;
  }
  function announce(text) {
    notice.classList.add("success");
    showMessage(notice, text);
  }
  function updateControls() {
    root.querySelectorAll("[data-open-invite]").forEach((button) => { button.disabled = !allowed || mutationBusy || listBusy; });
    byId("refresh-invitations").disabled = !allowed || listBusy || mutationBusy;
    byId("previous-page").disabled = !allowed || listBusy || mutationBusy || page === 1;
    byId("next-page").disabled = !allowed || listBusy || mutationBusy || !hasNext;
    byId("send-invite").disabled = !allowed || mutationBusy;
    root.querySelectorAll("[data-cancel-invite]").forEach((button) => { button.disabled = !allowed || listBusy || mutationBusy; });
  }
  function denyAccess() {
    allowed = false;
    notice.classList.remove("success");
    showMessage(notice, gettext("Team invitations are unavailable. Check your organization status, subscription, and administrator permissions."));
    byId("invitation-table-wrapper").hidden = true;
    byId("invitation-empty").hidden = true;
    byId("invitation-pagination").hidden = true;
    setText("invitation-count", gettext("Unavailable"));
    updateControls();
  }
  async function request(url, options = {}) {
    const response = await fetch(url, {credentials: "same-origin", cache: "no-store", ...options});
    if (response.status === 401) {
      window.location.replace(root.dataset.loginUrl);
      throw new Error("session");
    }
    return response;
  }
  async function csrf() {
    const response = await request(root.dataset.csrfUrl);
    if (!response.ok) throw new Error("csrf");
    const data = await response.json();
    if (typeof data.csrf_token !== "string" || !data.csrf_token) throw new Error("csrf");
    return data.csrf_token;
  }
  function dateText(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? gettext("Not available") : new Intl.DateTimeFormat(document.documentElement.lang, {dateStyle: "medium"}).format(date);
  }
  function cell(text) {
    const element = document.createElement("td");
    element.textContent = text;
    return element;
  }
  function renderInvitations(items) {
    const rows = byId("invitation-rows");
    rows.replaceChildren();
    items.forEach((item) => {
      const row = document.createElement("tr");
      const status = item.status === "pending" && !item.is_pending ? "expired" : item.status;
      const labels = {pending: gettext("Pending"), accepted: gettext("Accepted"), canceled: gettext("Canceled"), expired: gettext("Expired")};
      row.append(cell(item.email), cell(roles[item.role] || gettext("Not assigned")));
      const statusCell = cell("");
      const badge = document.createElement("span");
      badge.className = "status-pill";
      if (status === "pending" || status === "accepted") badge.classList.add(`status-${status}`);
      badge.textContent = labels[status] || gettext("Unknown");
      statusCell.append(badge);
      row.append(statusCell, cell(dateText(item.expires_at)));
      const action = cell("—");
      if (item.is_pending) {
        action.textContent = "";
        const button = document.createElement("button");
        button.type = "button";
        button.className = "table-action";
        button.dataset.cancelInvite = String(item.id);
        button.textContent = gettext("Cancel");
        button.setAttribute("aria-label", interpolate(gettext("Cancel invitation for %(email)s"), {email: item.email}, true));
        button.addEventListener("click", () => cancelInvitation(item));
        action.append(button);
      }
      row.append(action);
      rows.append(row);
    });
    byId("invitation-empty").hidden = items.length !== 0;
    byId("invitation-table-wrapper").hidden = items.length === 0;
  }
  async function loadInvitations(targetPage = page) {
    if (!allowed || listBusy) return;
    listBusy = true;
    byId("invitation-error").hidden = true;
    byId("invitation-loading").hidden = false;
    updateControls();
    try {
      const url = new URL(root.dataset.invitationsUrl, window.location.origin);
      url.searchParams.set("page", String(targetPage));
      const response = await request(url);
      if (response.status === 403) { denyAccess(); return; }
      if (!response.ok) throw new Error("invitations");
      const data = await response.json();
      page = targetPage;
      hasNext = Boolean(data.next);
      setText("invitation-count", String(data.count));
      setText("invitation-page", interpolate(ngettext("Page %(page)s · %(count)s invitation", "Page %(page)s · %(count)s invitations", data.count), {page, count: data.count}, true));
      renderInvitations(data.results);
      byId("invitation-pagination").hidden = data.count === 0;
    } catch {
      showMessage(byId("invitation-error"), gettext("Unable to load invitations. Select Refresh to try again."));
    } finally {
      listBusy = false;
      byId("invitation-loading").hidden = true;
      updateControls();
    }
  }
  async function cancelInvitation(item) {
    if (!allowed || listBusy || mutationBusy) return;
    if (!window.confirm(interpolate(gettext("Cancel the invitation for %(email)s? Their link will stop working."), {email: item.email}, true))) return;
    mutationBusy = true;
    error.hidden = true;
    updateControls();
    try {
      const token = await csrf();
      const response = await request(`${root.dataset.invitationsUrl}${encodeURIComponent(item.id)}/cancel/`, {
        method: "POST", headers: {"X-CSRFToken": token, "Content-Type": "application/json"}, body: "{}",
      });
      if (response.status === 403) { denyAccess(); return; }
      if (!response.ok) throw new Error("cancel");
      announce(gettext("Invitation canceled. The invitation link is no longer valid."));
      await loadInvitations();
    } catch {
      showMessage(error, gettext("Unable to cancel this invitation. Refresh the list and try again."));
    } finally {
      mutationBusy = false;
      updateControls();
    }
  }
  root.querySelectorAll("[data-open-invite]").forEach((button) => button.addEventListener("click", () => {
    if (!allowed || mutationBusy) return;
    byId("invite-form-error").hidden = true;
    dialog.showModal();
    byId("invite-email").focus();
  }));
  byId("close-invite").addEventListener("click", () => { if (!mutationBusy) dialog.close(); });
  dialog.addEventListener("cancel", (event) => { if (mutationBusy) event.preventDefault(); });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!allowed || mutationBusy) return;
    mutationBusy = true;
    byId("invite-form-error").hidden = true;
    byId("close-invite").disabled = true;
    setText("send-invite", gettext("Sending invitation..."));
    updateControls();
    try {
      const token = await csrf();
      const response = await request(root.dataset.invitationsUrl, {
        method: "POST", headers: {"Content-Type": "application/json", "X-CSRFToken": token},
        body: JSON.stringify({email: form.elements.email.value.trim(), role: form.elements.role.value}),
      });
      if (response.status === 403) {
        denyAccess();
        showMessage(byId("invite-form-error"), gettext("Your permissions or security token changed. Reload the page before trying again."));
        return;
      }
      if (!response.ok) {
        const text = response.status === 503
          ? gettext("Email delivery is unavailable. No invitation was created. Please try again later.")
          : response.status === 400
            ? gettext("Unable to invite this address. Check the email and role; an account or pending invitation may already exist.")
            : gettext("Unable to send the invitation. Please try again later.");
        showMessage(byId("invite-form-error"), text);
        return;
      }
      // Do not display or store the bearer token returned by the invitation API.
      form.reset();
      dialog.close();
      announce(gettext("Invitation sent. Your teammate will receive an email to join your organization."));
      await loadInvitations(1);
    } catch {
      showMessage(byId("invite-form-error"), gettext("Connection interrupted. Refresh the invitation list before retrying to check whether it was created."));
    } finally {
      mutationBusy = false;
      byId("close-invite").disabled = false;
      setText("send-invite", gettext("Send invitation"));
      updateControls();
    }
  });
  byId("refresh-invitations").addEventListener("click", () => loadInvitations());
  byId("previous-page").addEventListener("click", () => loadInvitations(page - 1));
  byId("next-page").addEventListener("click", () => loadInvitations(page + 1));
  byId("dashboard-logout").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    if (button.disabled) return;
    button.disabled = true;
    try {
      const token = await csrf();
      const response = await request(root.dataset.logoutUrl, {method: "POST", headers: {"X-CSRFToken": token}});
      if (!response.ok) throw new Error("logout");
      window.location.replace(root.dataset.loginUrl);
    } catch {
      showMessage(error, gettext("Unable to sign out. Please try again."));
      button.disabled = false;
    }
  });
  (async () => {
    try {
      const response = await request(root.dataset.meUrl);
      if (response.status === 403) { window.location.replace(root.dataset.loginUrl); return; }
      if (!response.ok) throw new Error("account");
      const data = await response.json();
      if (data.role !== "admin" || !data.organization) { window.location.replace("/"); return; }
      const name = [data.first_name, data.last_name].filter(Boolean).join(" ") || data.email;
      setText("profile-name", name);
      setText("profile-initials", (data.first_name || data.email).slice(0, 1).toUpperCase());
      setText("dashboard-welcome", data.first_name ? interpolate(gettext("Welcome back, %(name)s"), {name: data.first_name}, true) : gettext("Welcome back"));
      ["sidebar-organization", "summary-organization", "detail-organization"].forEach((id) => setText(id, data.organization.name));
      setText("organization-state", data.organization.is_active ? gettext("Active organization") : gettext("Organization is inactive"));
      setText("summary-access", data.can_access_workspace ? gettext("Active") : gettext("Inactive"));
      setText("subscription-detail", data.subscription?.is_valid
        ? interpolate(gettext("Subscription ends %(date)s"), {date: dateText(data.subscription.ends_at)}, true)
        : gettext("An active subscription is required"));
      setText("detail-name", name);
      setText("detail-email", data.email);
      setText("detail-subscription", !data.subscription ? gettext("No subscription")
        : data.subscription.is_valid ? gettext("Active")
          : data.subscription.status === "canceled" ? gettext("Canceled") : gettext("Inactive"));
      allowed = Boolean(data.can_access_workspace);
      if (allowed) { updateControls(); await loadInvitations(); }
      else denyAccess();
    } catch {
      showMessage(error, gettext("Unable to load your workspace. Please reload the page."));
    } finally {
      byId("dashboard-loading").hidden = true;
    }
  })();
})();
