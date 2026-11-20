export class ApiError extends Error {
  constructor(status) {
    super(`Request failed (${status})`);
    this.status = status;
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
    if (!response.ok) throw new ApiError(response.status);
    return response;
  }

  async function post(url, data, signal) {
    // Obtain a fresh token for every mutation, including after session rotation.
    const tokenResponse = await request(urls.csrf, { signal });
    const { csrf_token: token } = await tokenResponse.json();
    if (typeof token !== "string" || !token)
      throw new Error("Missing CSRF token");
    await request(url, {
      method: "POST",
      signal,
      headers: { "Content-Type": "application/json", "X-CSRFToken": token },
      body: JSON.stringify(data),
    });
    // Invitation responses contain bearer tokens. Do not parse, display, or store them.
  }

  return {
    getMe: async (signal) => (await request(urls.me, { signal })).json(),
    listInvitations: async (page, signal) => {
      const separator = urls.invitations.includes("?") ? "&" : "?";
      return (
        await request(`${urls.invitations}${separator}page=${page}`, { signal })
      ).json();
    },
    listMembers: async (page, signal) =>
      (await request(`${urls.members}?page=${page}`, { signal })).json(),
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
