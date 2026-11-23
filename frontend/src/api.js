export class ApiError extends Error {
  constructor(status, code = "") {
    super(`Request failed (${status})`);
    this.status = status;
    this.code = code;
  }
}

export function createApi(urls, fetcher = (...args) => fetch(...args)) {
  async function request(url, options = {}) {
    const response = await fetcher(url, {
      mode: "same-origin",
      credentials: "same-origin",
      cache: "no-store",
      ...options,
    });
    if (!response.ok) {
      let code = "";
      try {
        const payload = await response.json();
        if (typeof payload.code === "string") code = payload.code;
      } catch {
        /* Never expose raw server responses or connection details. */
      }
      throw new ApiError(response.status, code);
    }
    return response;
  }

  async function mutation(url, data, method = "POST", signal) {
    // Obtain a fresh token for every mutation, including after session rotation.
    const tokenResponse = await request(urls.csrf, { signal });
    const { csrf_token: token } = await tokenResponse.json();
    if (typeof token !== "string" || !token)
      throw new Error("Missing CSRF token");
    return request(url, {
      method,
      signal,
      headers: { "Content-Type": "application/json", "X-CSRFToken": token },
      body: JSON.stringify(data),
    });
  }

  async function post(url, data, signal) {
    // Invitation responses contain bearer tokens. Do not parse, display, or store them.
    await mutation(url, data, "POST", signal);
  }

  return {
    previewInvitation: async (token) =>
      (
        await request(
          `${urls.acceptInvitation}?${new URLSearchParams({ token })}`,
        )
      ).json(),
    acceptInvitation: async (data) => {
      await request(urls.acceptInvitation, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
    },
    calendarGoogleStatus: async () =>
      (await request(`${urls.calendar}google/`)).json(),
    calendarGoogleConnect: async () =>
      (await mutation(`${urls.calendar}google/connect/`, {})).json(),
    calendarGoogleDisconnect: async () => {
      await mutation(`${urls.calendar}google/`, {}, "DELETE");
    },
    calendarGoogleMeet: async (id) =>
      (await mutation(`${urls.calendar}${id}/google-meet/`, {})).json(),
    calendarMembers: async () =>
      (await request(`${urls.calendar}members/`)).json(),
    calendarInvitations: async () =>
      (await request(`${urls.calendar}invitations/`)).json(),
    respondCalendarInvitation: async (id, status) =>
      (await mutation(`${urls.calendar}invitations/${id}/`, { status })).json(),
    inviteCalendarMembers: async (id, members) =>
      (await mutation(`${urls.calendar}${id}/invite/`, { members })).json(),
    calendarEvents: async (start, end) =>
      (
        await request(`${urls.calendar}?${new URLSearchParams({ start, end })}`)
      ).json(),
    createCalendarEvent: async (data) =>
      (await mutation(`${urls.calendar}`, data)).json(),
    updateCalendarEvent: async (id, data) =>
      (await mutation(`${urls.calendar}${id}/`, data, "PATCH")).json(),
    deleteCalendarEvent: async (id) => {
      await mutation(`${urls.calendar}${id}/`, {}, "DELETE");
    },
    engineeringLabels: async () =>
      (await request(`${urls.tickets}engineering/labels/`)).json(),
    createEngineeringLabel: async (data) =>
      (
        await mutation(`${urls.tickets}engineering/labels/`, data, "POST")
      ).json(),
    editEngineeringLabel: async (id, data) =>
      (
        await mutation(
          `${urls.tickets}engineering/labels/${id}/`,
          data,
          "PATCH",
        )
      ).json(),
    selectEngineeringLabel: async (id, label_id, selected) =>
      (
        await mutation(
          `${urls.tickets}engineering/${id}/labels/`,
          { label_id, selected },
          "POST",
        )
      ).json(),
    markEngineeringRead: async (id, revision, read = true) =>
      (
        await mutation(
          `${urls.tickets}engineering/${id}/read/`,
          { revision, read },
          "POST",
        )
      ).json(),
    markSupportRead: async (id, message_id, read = true) =>
      (
        await mutation(
          `${urls.tickets}${id}/read/`,
          { message_id, read },
          "POST",
        )
      ).json(),
    engineeringBoard: async (filters = {}, signal) =>
      (
        await request(
          `${urls.tickets}engineering/board/?${new URLSearchParams(filters)}`,
          { signal },
        )
      ).json(),
    engineeringWorkload: async (signal) =>
      (
        await request(`${urls.tickets}engineering/workload/`, { signal })
      ).json(),
    refreshInbox: async () =>
      (await mutation(`${urls.tickets}refresh/`, {}, "POST")).json(),
    engineeringComments: async (id, before, signal) =>
      (
        await request(
          `${urls.tickets}engineering/${id}/comments/${before ? `?before=${before}` : ""}`,
          { signal },
        )
      ).json(),
    createEngineeringComment: async (id, data) =>
      (
        await mutation(
          `${urls.tickets}engineering/${id}/comments/`,
          data,
          "POST",
        )
      ).json(),
    editEngineeringComment: async (id, data) =>
      (
        await mutation(
          `${urls.tickets}engineering/comments/${id}/`,
          data,
          "PATCH",
        )
      ).json(),
    addEngineeringUpdate: async (id, body) =>
      (
        await mutation(
          `${urls.tickets}engineering/${id}/updates/`,
          { body },
          "POST",
        )
      ).json(),
    supportDraft: async (id, signal) =>
      (
        await mutation(
          `${urls.tickets}${id}/support-draft/`,
          {},
          "POST",
          signal,
        )
      ).json(),
    summarizeEngineering: async (id) =>
      (
        await mutation(`${urls.tickets}${id}/engineering-summary/`, {}, "POST")
      ).json(),
    engineeringList: async (
      status = "pending",
      page = 1,
      signal,
      search = "",
      mine = false,
      filters = {},
    ) =>
      (
        await request(
          `${urls.tickets}engineering/?status=${encodeURIComponent(status)}&page=${page}&q=${encodeURIComponent(search)}&mine=${mine ? "1" : "0"}&${new URLSearchParams(filters)}`,
          { signal },
        )
      ).json(),
    engineeringDetail: async (id, signal) =>
      (await request(`${urls.tickets}engineering/${id}/`, { signal })).json(),
    ticketScreenshots: async (id) =>
      (await request(`${urls.tickets}${id}/screenshots/`)).json(),
    importCustomerScreenshots: async (id) =>
      (
        await mutation(
          `${urls.tickets}${id}/screenshots/`,
          { import_customer: true },
          "POST",
        )
      ).json(),
    uploadScreenshot: async (id, file) =>
      (
        await mutation(`${urls.tickets}${id}/screenshots/`, file, "POST")
      ).json(),
    referEngineering: async (support_ticket_id, description, details = {}) =>
      (
        await mutation(
          `${urls.tickets}engineering/`,
          { support_ticket_id, description, ...details },
          "POST",
        )
      ).json(),
    updateEngineering: async (id, data) =>
      (
        await mutation(`${urls.tickets}engineering/${id}/`, data, "PATCH")
      ).json(),
    engineeringNotifications: async (signal) =>
      (
        await request(`${urls.tickets}engineering/notifications/`, { signal })
      ).json(),
    readEngineeringNotification: (id) =>
      mutation(`${urls.tickets}engineering/notifications/`, { id }, "PATCH"),
    companyAnalytics: async (page = 1, signal) =>
      (
        await request(`${urls.tickets}analytics/company/?page=${page}`, {
          signal,
        })
      ).json(),
    memberActivity: async (
      id,
      week,
      kind = "assigned_week",
      page = 1,
      signal,
    ) => {
      const query = new URLSearchParams({ kind, page: String(page) });
      if (typeof week === "object" && week) {
        for (const [key, value] of Object.entries(week))
          if (value !== "") query.set(key, value);
      } else if (week) query.set("week", week);
      return (
        await request(
          `${urls.tickets}analytics/members/${id}/activity/?${query}`,
          { signal },
        )
      ).json();
    },
    ticketAnalytics: async (range, page = 1, signal, week = "") => {
      const query = new URLSearchParams({ page: String(page) });
      if (range.from) query.set("from", range.from);
      if (range.to) query.set("to", range.to);
      if (week) query.set("week", week);
      return (
        await request(`${urls.tickets}analytics/?${query}`, { signal })
      ).json();
    },
    memberTicketAnalytics: async (id, kind, range, page = 1, signal) => {
      const query = new URLSearchParams({ kind, page: String(page) });
      if (range.from) query.set("from", range.from);
      if (range.to) query.set("to", range.to);
      return (
        await request(`${urls.tickets}analytics/members/${id}/?${query}`, {
          signal,
        })
      ).json();
    },
    tickets: async (
      status,
      page = 1,
      signal,
      ownership = "all",
      search = "",
      unread = false,
    ) =>
      (
        await request(
          `${urls.tickets}?status=${encodeURIComponent(status)}&page=${page}&ownership=${encodeURIComponent(ownership)}${search ? `&q=${encodeURIComponent(search)}` : ""}${unread ? "&unread=1" : ""}`,
          { signal },
        )
      ).json(),
    ticket: async (id, before, signal) =>
      (
        await request(
          `${urls.tickets}${id}/${before ? `?before=${before}` : ""}`,
          { signal },
        )
      ).json(),
    ticketStatus: (id, status) =>
      mutation(`${urls.tickets}${id}/`, { status }, "PATCH"),
    ticketAssignees: async (signal) =>
      (await request(`${urls.tickets}assignees/`, { signal })).json(),
    assignTicket: async (id, assigned_to, expected_version) =>
      (
        await mutation(
          `${urls.tickets}${id}/assignment/`,
          { assigned_to, expected_version },
          "PATCH",
        )
      ).json(),
    reply: async (id, body, request_id) =>
      (
        await mutation(`${urls.tickets}${id}/reply/`, { body, request_id })
      ).json(),
    mailboxes: async (signal) =>
      (await request(`${urls.tickets}mailboxes/`, { signal })).json(),
    connectGmail: async () =>
      (await mutation(`${urls.tickets}gmail/connect/`, {})).json(),
    disconnectGmail: (id) =>
      mutation(`${urls.tickets}mailboxes/${id}/disconnect/`, {}),
    getMe: async (signal) => (await request(urls.me, { signal })).json(),
    listInvitations: async (page, signal) => {
      const separator = urls.invitations.includes("?") ? "&" : "?";
      return (
        await request(`${urls.invitations}${separator}page=${page}`, { signal })
      ).json();
    },
    listMembers: async (page, signal) =>
      (await request(`${urls.members}?page=${page}`, { signal })).json(),
    removeMember: async (id) => {
      await mutation(`${urls.members}${id}/`, {}, "DELETE");
    },
    updateMember: async (id, changes) =>
      (
        await mutation(
          `${urls.members}${encodeURIComponent(id)}/`,
          changes,
          "PATCH",
        )
      ).json(),
    login: (email, password) =>
      post(urls.login, { email: email.trim(), password }),
    logout: () => post(urls.logout, {}),
    heartbeat: (signal) => post(urls.presence, {}, signal),
    invite: (email, role) =>
      post(urls.invitations, { email: email.trim(), role }),
    cancel: (id) =>
      post(`${urls.invitations}${encodeURIComponent(id)}/cancel/`, {}),
  };
}
