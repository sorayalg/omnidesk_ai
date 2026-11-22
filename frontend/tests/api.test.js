import test from "node:test";
import assert from "node:assert/strict";
import { createApi, ApiError } from "../src/api.js";

const urls = {
  tickets: "/api/tickets/",
  presence: "/api/accounts/presence/",
  members: "/api/accounts/members/",
  csrf: "/api/accounts/csrf/",
  login: "/api/accounts/login/",
  logout: "/api/accounts/logout/",
  me: "/api/accounts/me/",
  invitations: "/api/invitations/",
};

test("ticket assignment sends version and CSRF while filters stay in the shared inbox", async () => {
  const calls = [];
  const api = createApi(urls, async (url, options) => {
    calls.push({ url, ...options });
    return Response.json(
      url === urls.csrf ? { csrf_token: "fresh" } : { assigned_to: { id: 7 } },
    );
  });
  await api.assignTicket(3, 7, 2);
  assert.equal(calls[1].url, "/api/tickets/3/assignment/");
  assert.equal(calls[1].method, "PATCH");
  assert.equal(calls[1].headers["X-CSRFToken"], "fresh");
  assert.deepEqual(JSON.parse(calls[1].body), {
    assigned_to: 7,
    expected_version: 2,
  });
  await api.tickets("pending", 1, undefined, "mine");
  assert.equal(
    calls[2].url,
    "/api/tickets/?status=pending&page=1&ownership=mine",
  );
});

test("ticket analytics forwards the date range and cancellation to scoped read endpoints", async () => {
  const calls = [];
  const controller = new AbortController();
  const api = createApi(urls, async (url, options) => {
    calls.push({ url, ...options });
    return Response.json({ results: [] });
  });
  const range = { from: "2026-11-01", to: "2026-11-20" };
  await api.ticketAnalytics(range, 2, controller.signal);
  await api.memberTicketAnalytics(7, "resolved", range, 1, controller.signal);
  assert.equal(
    calls[0].url,
    "/api/tickets/analytics/?page=2&from=2026-11-01&to=2026-11-20",
  );
  assert.equal(
    calls[1].url,
    "/api/tickets/analytics/members/7/?kind=resolved&page=1&from=2026-11-01&to=2026-11-20",
  );
  for (const call of calls) {
    assert.equal(call.signal, controller.signal);
    assert.equal(call.credentials, "same-origin");
    assert.equal(call.cache, "no-store");
  }
});

test("member activity uses a scoped read endpoint and the chosen week", async () => {
  const calls = [];
  const controller = new AbortController();
  const api = createApi(urls, async (url, options) => {
    calls.push({ url, ...options });
    return Response.json({ results: [] });
  });
  await api.memberActivity(
    7,
    "2026-11-16",
    "weekend_assignments",
    2,
    controller.signal,
  );
  assert.equal(
    calls[0].url,
    "/api/tickets/analytics/members/7/activity/?kind=weekend_assignments&page=2&week=2026-11-16",
  );
  assert.equal(calls[0].signal, controller.signal);
  assert.equal(calls[0].credentials, "same-origin");
  assert.equal(calls[0].cache, "no-store");
});

test("company totals have no date filter and member calendar periods stay scoped", async () => {
  const calls = [];
  const api = createApi(urls, async (url, options) => {
    calls.push({ url, ...options });
    return Response.json({});
  });
  await api.companyAnalytics(2);
  await api.memberActivity(7, { preset: "month", year: "2025", month: "10" });
  assert.equal(calls[0].url, "/api/tickets/analytics/company/?page=2");
  assert.equal(
    calls[1].url,
    "/api/tickets/analytics/members/7/activity/?kind=assigned_week&page=1&preset=month&year=2025&month=10",
  );
});

test("login and logout obtain fresh CSRF tokens and keep passwords out of URLs", async () => {
  const calls = [];
  let token = 0;
  const api = createApi(urls, async (url, options) => {
    calls.push({ url, ...options });
    return url === urls.csrf
      ? Response.json({ csrf_token: `token-${++token}` })
      : new Response(null, { status: 204 });
  });
  await api.login(" member@example.com ", " Secret password ");
  await api.logout();
  assert.deepEqual(
    calls.map((call) => call.url),
    [urls.csrf, urls.login, urls.csrf, urls.logout],
  );
  assert.equal(calls[1].method, "POST");
  assert.deepEqual(JSON.parse(calls[1].body), {
    email: "member@example.com",
    password: " Secret password ",
  });
  assert.equal(calls[1].headers["X-CSRFToken"], "token-1");
  assert.equal(calls[3].headers["X-CSRFToken"], "token-2");
  for (const call of calls) {
    assert.equal(call.credentials, "same-origin");
    assert.equal(call.mode, "same-origin");
    assert.equal(call.cache, "no-store");
    assert.equal(call.url.includes("Secret"), false);
  }
});

test("CSRF failure prevents sending credentials", async () => {
  const calls = [];
  const api = createApi(urls, async (url) => {
    calls.push(url);
    return new Response(null, { status: 403 });
  });
  await assert.rejects(
    api.login("member@example.com", "password"),
    (error) => error instanceof ApiError && error.status === 403,
  );
  assert.deepEqual(calls, [urls.csrf]);
});

test("invalid CSRF payload also prevents mutation", async () => {
  let count = 0;
  const api = createApi(urls, async () => {
    count++;
    return Response.json({ csrf_token: null });
  });
  await assert.rejects(
    api.invite("member@example.com", "agent"),
    /Missing CSRF/,
  );
  assert.equal(count, 1);
});

test("invitation creation does not parse bearer tokens into application state", async () => {
  let parsed = false;
  const api = createApi(urls, async (url) =>
    url === urls.csrf
      ? Response.json({ csrf_token: "fresh-token" })
      : {
          ok: true,
          json() {
            parsed = true;
            return { token: "secret" };
          },
        },
  );
  assert.equal(await api.invite("member@example.com", "agent"), undefined);
  assert.equal(parsed, false);
});

test("list failures retain HTTP status without exposing response details", async () => {
  const api = createApi(
    urls,
    async () => new Response("private service details", { status: 503 }),
  );
  await assert.rejects(
    api.listInvitations(2),
    (error) => error.status === 503 && !error.message.includes("private"),
  );
});

test("pagination only constructs local endpoint URLs and forwards abort signal", async () => {
  const controller = new AbortController();
  const api = createApi(urls, async (url, options) => {
    assert.equal(url, "/api/invitations/?page=2");
    assert.equal(options.signal, controller.signal);
    return Response.json({ count: 51, results: [] });
  });
  assert.equal((await api.listInvitations(2, controller.signal)).count, 51);
});

test("member directory uses a read-only same-origin request with cancellation", async () => {
  const controller = new AbortController();
  const api = createApi(urls, async (url, options) => {
    assert.equal(url, "/api/accounts/members/?page=2");
    assert.equal(options.signal, controller.signal);
    assert.equal(options.credentials, "same-origin");
    assert.equal(options.cache, "no-store");
    assert.equal(options.method, undefined);
    assert.equal(options.body, undefined);
    return Response.json({ count: 51, results: [] });
  });
  assert.equal((await api.listMembers(2, controller.signal)).count, 51);
});

test("presence sends no user identity and forwards cancellation through CSRF and POST", async () => {
  const controller = new AbortController();
  const calls = [];
  const api = createApi(urls, async (url, options) => {
    calls.push({ url, ...options });
    return url === urls.csrf
      ? Response.json({ csrf_token: "fresh-token" })
      : new Response(null, { status: 204 });
  });
  await api.heartbeat(controller.signal);
  assert.deepEqual(
    calls.map((call) => call.url),
    [urls.csrf, urls.presence],
  );
  assert.equal(calls[1].method, "POST");
  assert.equal(calls[1].body, "{}");
  assert.equal(calls[1].headers["X-CSRFToken"], "fresh-token");
  for (const call of calls) assert.equal(call.signal, controller.signal);
});

test("member changes use PATCH with fresh CSRF and return updated member data", async () => {
  const calls = [];
  const api = createApi(urls, async (url, options) => {
    calls.push({ url, ...options });
    return url === urls.csrf
      ? Response.json({ csrf_token: "fresh-token" })
      : Response.json({ id: 12, role: "manager", status: "active" });
  });
  assert.equal(
    (await api.updateMember(12, { role: "manager" })).role,
    "manager",
  );
  assert.equal(calls[1].url, "/api/accounts/members/12/");
  assert.equal(calls[1].method, "PATCH");
  assert.equal(calls[1].headers["X-CSRFToken"], "fresh-token");
  assert.deepEqual(JSON.parse(calls[1].body), { role: "manager" });
});

test("member conflict codes are available without exposing raw error details", async () => {
  const api = createApi(urls, async () =>
    Response.json(
      { code: "last_admin", detail: "private service detail" },
      { status: 409 },
    ),
  );
  await assert.rejects(
    api.updateMember(12, { role: "agent" }),
    (error) =>
      error.status === 409 &&
      error.code === "last_admin" &&
      !error.message.includes("private"),
  );
});

test("manual inbox refresh syncs email through a CSRF protected POST", async () => {
  const calls = [];
  const api = createApi(urls, async (url, options) => {
    calls.push({ url, ...options });
    return Response.json(
      url === urls.csrf
        ? { csrf_token: "refresh-token" }
        : { results: [], has_errors: false },
    );
  });
  await api.refreshInbox();
  assert.equal(calls[1].url, "/api/tickets/refresh/");
  assert.equal(calls[1].method, "POST");
  assert.equal(calls[1].headers["X-CSRFToken"], "refresh-token");
  assert.deepEqual(JSON.parse(calls[1].body), {});
});
