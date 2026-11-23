import { useEffect, useState } from "react";
import WorkspaceSidebar from "../components/WorkspaceSidebar";
import { Alert, Icon } from "../components/ui";
import { useAccount } from "../hooks/useAccount";
import { playReminderSound, unlockReminderSound } from "../reminderSound";

const pad = (value) => String(value).padStart(2, "0");
const local = (value) => {
  const d = new Date(value);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};
const dayKey = (date) => local(date).slice(0, 10);
const startOfMonth = (date) => new Date(date.getFullYear(), date.getMonth(), 1);
const onDay = (event, date) =>
  new Date(event.starts_at) <
    new Date(date.getFullYear(), date.getMonth(), date.getDate() + 1) &&
  new Date(event.ends_at) > date;
const time = (date) =>
  new Date(date).toLocaleTimeString(undefined, {
    hour: "numeric",
    minute: "2-digit",
  });
const button =
  "inline-flex min-h-9 items-center justify-center rounded-md border border-slate-200 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50";
const field =
  "mt-1.5 w-full rounded-md border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-800 focus:border-brand-600";

export default function CalendarPage({ api, config }) {
  const { account, error, setError, loading } = useAccount(api, config);
  const [month, setMonth] = useState(() => startOfMonth(new Date()));
  const [selected, setSelected] = useState(
    () =>
      new Date(
        new Date().getFullYear(),
        new Date().getMonth(),
        new Date().getDate(),
      ),
  );
  const [events, setEvents] = useState([]);
  const [members, setMembers] = useState([]);
  const [google, setGoogle] = useState(null);
  const [googleBusy, setGoogleBusy] = useState(false);
  const [invitations, setInvitations] = useState([]);
  const [invitees, setInvitees] = useState([]);
  const [form, setForm] = useState(null);
  const [message, setMessage] = useState("");
  const [revision, refresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [loadingEvents, setLoadingEvents] = useState(false);
  const [soundMessage, setSoundMessage] = useState("");
  const [notificationPermission, setNotificationPermission] = useState(() => typeof Notification === "undefined" ? "unsupported" : Notification.permission);

  useEffect(() => {
    const result = new URLSearchParams(window.location.search).get("google");
    if (result === "failed") setMessage("Google connection failed or was cancelled. Please try again.");
    if (result) window.history.replaceState(null, "", window.location.pathname + window.location.hash);
  }, []);

  useEffect(() => {
    if (!account?.can_access_workspace) return;
    let active = true;
    setLoadingEvents(true);
    const end = new Date(month.getFullYear(), month.getMonth() + 1, 1);
    api
      .calendarEvents(month.toISOString(), end.toISOString())
      .then((data) => {
        if (active) {
          setEvents(data.results);
        }
      })
      .catch(() => {
        if (active) setMessage("Could not load your calendar.");
      })
      .finally(() => {
        if (active) setLoadingEvents(false);
      });
    return () => {
      active = false;
    };
  }, [api, account?.can_access_workspace, month, revision]);

  useEffect(() => {
    if (!account?.can_access_workspace) return;
    let active = true;
    api.calendarGoogleStatus().then((data) => { if (active) setGoogle(data); }).catch(() => { if (active) setMessage("Could not check Google connection."); });
    api.calendarMembers().then((data) => { if (active) setMembers(data.results); }).catch(() => { if (active) setMessage("Could not load team members."); });
    api.calendarInvitations().then((data) => { if (active) setInvitations(data.results); }).catch(() => { if (active) setMessage("Could not load meeting invitations."); });
    return () => { active = false; };
  }, [api, account?.can_access_workspace, revision]);

  async function connectGoogle() {
    setGoogleBusy(true);
    try { const data = await api.calendarGoogleConnect(); window.location.assign(data.url); }
    catch { setMessage("Could not connect Google. Check the Google Calendar configuration."); setGoogleBusy(false); }
  }
  async function disconnectGoogle() {
    if (!window.confirm("Disconnect your Google Calendar?")) return;
    setGoogleBusy(true);
    try { await api.calendarGoogleDisconnect(); setGoogle({ ...google, connected: false }); }
    catch { setMessage("Could not disconnect Google Calendar."); } finally { setGoogleBusy(false); }
  }
  async function createMeet() {
    setGoogleBusy(true); setMessage("");
    try {
      const result = await api.calendarGoogleMeet(form.id);
      if (result.status === "ready") { setForm({ ...form, meeting_url: result.meeting_url }); refresh(n => n + 1); }
      else setMessage("Google is preparing your meeting. Try Generate Google Meet again in a few seconds.");
    } catch { setMessage("Could not create Google Meet. Check your connection and try again."); }
    finally { setGoogleBusy(false); }
  }

  async function respondInvitation(id, status) {
    try { await api.respondCalendarInvitation(id, status); refresh((n) => n + 1); }
    catch { setMessage("Could not respond to the invitation."); }
  }

  function newEvent(date = selected) {
    const start = new Date(
      date.getFullYear(),
      date.getMonth(),
      date.getDate(),
      9,
    );
    const end = new Date(
      date.getFullYear(),
      date.getMonth(),
      date.getDate(),
      10,
    );
    setInvitees([]);
    setForm({
      title: "",
      description: "",
      kind: "meeting",
      starts_at: local(start),
      ends_at: local(end),
      completed: false,
      reminder_minutes: null,
      meeting_url: "",
    });
    setMessage("");
  }
  function editEvent(event) {
    setInvitees((event.invitations || []).map((i) => i.id));
    setForm({
      ...event,
      starts_at: local(event.starts_at),
      ends_at: local(event.ends_at),
    });
    setMessage("");
  }
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const { id, is_owner, invitation_status, invitations: existingInvitations, ...data } = form;
      data.starts_at = new Date(data.starts_at).toISOString();
      data.ends_at = new Date(data.ends_at).toISOString();
      const saved = id ? await api.updateCalendarEvent(id, data) : await api.createCalendarEvent(data);
      if (data.kind === "meeting") {
        try { await api.inviteCalendarMembers(saved.id, invitees); }
        catch { setForm({ ...saved, starts_at: local(saved.starts_at), ends_at: local(saved.ends_at) }); setMessage("Event saved, but invitations could not be updated. Try saving again."); return; }
      }
      const date = new Date(data.starts_at);
      setSelected(
        new Date(date.getFullYear(), date.getMonth(), date.getDate()),
      );
      setMonth(startOfMonth(date));
      setForm(null);
      refresh((n) => n + 1);
    } catch {
      setMessage("Could not save. Check the dates and try again.");
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (!window.confirm("Delete this event?")) return;
    setBusy(true);
    try {
      await api.deleteCalendarEvent(form.id);
      setForm(null);
      refresh((n) => n + 1);
    } catch {
      setMessage("Could not delete this event.");
    } finally {
      setBusy(false);
    }
  }
  function moveMonth(delta) {
    const date = new Date(month.getFullYear(), month.getMonth() + delta, 1);
    setMonth(date);
    setSelected(date);
  }
  function today() {
    const date = new Date();
    setMonth(startOfMonth(date));
    setSelected(new Date(date.getFullYear(), date.getMonth(), date.getDate()));
  }
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  const cells = Math.ceil((month.getDay() + days) / 7) * 7;
  const todayKey = dayKey(new Date());
  const selectedEvents = events.filter((event) => onDay(event, selected));

  return (
    <div className="min-h-dvh bg-slate-50 lg:flex lg:items-start">
      <WorkspaceSidebar
        account={account}
        config={config}
        api={api}
        onError={setError}
        active="calendar"
      />
      <main className="min-w-0 flex-1 px-4 py-6 md:px-7 lg:px-8">
        <div className="mx-auto max-w-[1500px] space-y-5">
          <Alert>{error || message}</Alert>
          {loading && (
            <p role="status" className="text-sm text-slate-500">
              Loading workspace...
            </p>
          )}
          {account?.can_access_workspace && (
            <>
              <header className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand-600">
                    Your workspace
                  </p>
                  <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-900">
                    Calendar
                  </h1>
                  <p className="mt-1 text-sm text-slate-500">
                    A little space for your plans and priorities.
                  </p>
                </div>
                <button className="btn-primary" onClick={() => newEvent()}>
                  <Icon name="plus" className="size-4" /> New event
                </button>
              </header>
              {google && <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm"><span>{google.connected ? "Google Calendar connected" : google.configured ? "Connect Google to create Meet links" : "Google Calendar is not configured by the administrator"}</span>{google.configured && <button type="button" disabled={googleBusy} className="btn-secondary" onClick={google.connected ? disconnectGoogle : connectGoogle}>{google.connected ? "Disconnect Google" : "Connect Google"}</button>}</div>}
              {invitations.length > 0 && <section className="rounded-xl border border-blue-200 bg-blue-50 p-4"><h2 className="font-semibold text-slate-900">Meeting invitations</h2><div className="mt-3 space-y-3">{invitations.map((invitation) => <div key={invitation.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-white p-3"><div><p className="font-medium">{invitation.event.title}</p><p className="text-sm text-slate-500">{invitation.organizer} ? {new Date(invitation.event.starts_at).toLocaleString()}</p></div><div className="flex gap-2"><button className="btn-secondary" onClick={() => respondInvitation(invitation.id, "declined")}>Decline</button><button className="btn-primary" onClick={() => respondInvitation(invitation.id, "accepted")}>Accept</button></div></div>)}</div></section>}
              <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                <button type="button" className="font-semibold text-brand-700 hover:underline" onClick={async () => { const ready = await unlockReminderSound(); setSoundMessage(ready && playReminderSound() ? "Reminder sound is ready in this tab." : "Sound is unavailable. Check your browser and device settings."); }}>Test reminder sound</button>
                <span role="status">{soundMessage || "Reminder sounds play while this tab is open."}</span>
              </div>
              <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-4 sm:px-6">
                  <div className="flex items-center gap-2">
                    <button className={button} onClick={today}>
                      Today
                    </button>
                    <button
                      className={`${button} w-9 px-0`}
                      aria-label="Previous month"
                      onClick={() => moveMonth(-1)}
                    >
                      &lsaquo;
                    </button>
                    <button
                      className={`${button} w-9 px-0`}
                      aria-label="Next month"
                      onClick={() => moveMonth(1)}
                    >
                      &rsaquo;
                    </button>
                    <h2 className="ms-2 text-lg font-semibold text-slate-900 sm:text-xl">
                      {month.toLocaleDateString(undefined, {
                        month: "long",
                        year: "numeric",
                      })}
                    </h2>
                  </div>
                  <div className="flex items-center gap-3 text-xs text-slate-500">
                    <span className="flex items-center gap-1.5">
                      <span className="size-2 rounded-full bg-blue-500" />{" "}
                      Meeting
                    </span>
                    <span className="flex items-center gap-1.5">
                      <span className="size-2 rounded-full bg-violet-500" />{" "}
                      Task
                    </span>
                    <span className="rounded-md bg-slate-100 px-2.5 py-1.5 font-medium text-slate-600">
                      Month
                    </span>
                  </div>
                </div>
                <div className="xl:flex">
                  <div className="min-w-0 flex-1">
                    <div className="grid grid-cols-7 border-b border-slate-200">
                      {[
                        "Sunday",
                        "Monday",
                        "Tuesday",
                        "Wednesday",
                        "Thursday",
                        "Friday",
                        "Saturday",
                      ].map((day) => (
                        <div
                          key={day}
                          className="px-1 py-3 text-center text-xs font-medium text-slate-500"
                        >
                          <span className="hidden sm:inline">{day}</span>
                          <span className="sm:hidden">{day.slice(0, 3)}</span>
                        </div>
                      ))}
                    </div>
                    <div className="grid grid-cols-7">
                      {Array.from({ length: cells }, (_, i) => {
                        const date = new Date(
                          month.getFullYear(),
                          month.getMonth(),
                          i - month.getDay() + 1,
                        );
                        const current = date.getMonth() === month.getMonth();
                        const isToday = dayKey(date) === todayKey;
                        const isSelected = dayKey(date) === dayKey(selected);
                        const items = current
                          ? events.filter((event) => onDay(event, date))
                          : [];
                        return (
                          <div
                            key={dayKey(date)}
                            className={`min-h-20 border-b border-e border-slate-100 p-1 sm:min-h-28 sm:p-2 ${current ? "bg-white" : "bg-slate-50/70"} ${isSelected ? "ring-1 ring-inset ring-brand-500" : ""}`}
                          >
                            <button
                              aria-label={date.toLocaleDateString(undefined, {
                                dateStyle: "full",
                              })}
                              aria-pressed={isSelected}
                              className={`flex size-7 items-center justify-center rounded-full text-xs font-medium ${isToday ? "bg-brand-600 text-white" : current ? "text-slate-700 hover:bg-slate-100" : "text-slate-400 hover:bg-slate-100"}`}
                              onClick={() => {
                                setSelected(date);
                                if (!current) setMonth(startOfMonth(date));
                              }}
                            >
                              {date.getDate()}
                            </button>
                            <div className="mt-1 space-y-1">
                              {items.slice(0, 3).map((event) => (
                                <button
                                  key={event.id}
                                  onClick={() => editEvent(event)}
                                  title={`${time(event.starts_at)} ${event.title}`}
                                  className={`block w-full truncate rounded px-1.5 py-1 text-start text-xs font-medium ${event.kind === "task" ? "bg-violet-50 text-violet-700" : "bg-blue-50 text-blue-700"} ${event.completed ? "line-through opacity-60" : ""}`}
                                >
                                  <span className="hidden lg:inline">
                                    {time(event.starts_at)}{" "}
                                  </span>
                                  {event.title}
                                </button>
                              ))}
                              {items.length > 3 && (
                                <button
                                  onClick={() => setSelected(date)}
                                  className="px-1 text-xs text-slate-500"
                                >
                                  +{items.length - 3} more
                                </button>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                  <aside className="border-t border-slate-200 p-5 xl:w-72 xl:shrink-0 xl:border-s xl:border-t-0">
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Selected day
                    </p>
                    <h3 className="mt-2 text-lg font-semibold text-slate-900">
                      {selected.toLocaleDateString(undefined, {
                        weekday: "long",
                        month: "short",
                        day: "numeric",
                      })}
                    </h3>
                    <p className="mt-1 text-xs text-slate-500">
                      Only you can see your calendar
                    </p>
                    <div className="mt-5 space-y-2">
                      {loadingEvents ? (
                        <p className="text-sm text-slate-500">
                          Loading events...
                        </p>
                      ) : selectedEvents.length ? (
                        selectedEvents.map((event) => (
                          <button
                            key={event.id}
                            onClick={() => editEvent(event)}
                            className="w-full rounded-lg border border-slate-200 p-3 text-start hover:bg-slate-50"
                          >
                            <span
                              className={`text-xs font-medium ${event.kind === "task" ? "text-violet-600" : "text-blue-600"}`}
                            >
                              {event.kind === "task" ? "Task" : "Meeting"} ·{" "}
                              {time(event.starts_at)}
                            </span>
                            <span
                              className={`mt-1 block text-sm font-semibold text-slate-800 ${event.completed ? "line-through" : ""}`}
                            >
                              {event.title}
                            </span>
                            <span className="mt-1 block text-xs text-slate-500">
                              Until {time(event.ends_at)}
                              {event.completed ? " · Completed" : ""}
                            </span>
                          </button>
                        ))
                      ) : (
                        <div className="rounded-lg border border-dashed border-slate-200 px-4 py-6 text-center">
                          <p className="text-sm font-medium text-slate-600">
                            Nothing planned
                          </p>
                          <p className="mt-1 text-xs leading-5 text-slate-400">
                            Your day is clear. Add something when you're ready.
                          </p>
                        </div>
                      )}
                    </div>
                    <button
                      className={`${button} mt-4 w-full`}
                      onClick={() => newEvent(selected)}
                    >
                      <Icon name="plus" className="me-1 size-4" /> Add to this
                      day
                    </button>
                  </aside>
                </div>
              </div>
              {form && form.is_owner === false && <section className="rounded-xl border bg-white p-6"><h2 className="text-lg font-semibold">{form.title}</h2><p className="mt-2 text-sm text-slate-600">{time(form.starts_at)} ? {time(form.ends_at)}</p><p className="mt-3 whitespace-pre-wrap text-sm">{form.description}</p>{form.meeting_url && <a href={form.meeting_url} target="_blank" rel="noopener noreferrer" className="btn-primary mt-4">Join meeting</a>}<button className="btn-secondary mt-4 ms-3" onClick={() => setForm(null)}>Close</button></section>}
              {form && form.is_owner !== false && (
                <section
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
                  aria-labelledby="event-form-title"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-brand-600">
                        Personal calendar
                      </p>
                      <h2
                        id="event-form-title"
                        className="mt-1 text-lg font-semibold"
                      >
                        {form.id ? "Edit event" : "New event"}
                      </h2>
                    </div>
                    <button
                      type="button"
                      aria-label="Close event form"
                      onClick={() => setForm(null)}
                      className="rounded-md p-2 text-slate-500 hover:bg-slate-100"
                    >
                      <Icon name="close" />
                    </button>
                  </div>
                  <form
                    onSubmit={save}
                    className="mt-3 grid gap-x-5 sm:grid-cols-2"
                  >
                    <label>
                      Title
                      <input
                        autoFocus
                        required
                        maxLength="200"
                        className={field}
                        value={form.title}
                        onChange={(e) =>
                          setForm({ ...form, title: e.target.value })
                        }
                      />
                    </label>
                    <label>
                      Type
                      <select
                        className={field}
                        value={form.kind}
                        onChange={(e) =>
                          setForm({ ...form, kind: e.target.value })
                        }
                      >
                        <option value="meeting">Meeting</option>
                        <option value="task">Task</option>
                      </select>
                    </label>
                    {[["starts_at", "Starts"], ["ends_at", "Ends"]].map(([key, label]) => (
                      <fieldset key={key} className="mt-5 min-w-0">
                        <legend className="text-sm font-medium text-slate-700">{label}</legend>
                        <div className="grid grid-cols-[minmax(0,1fr)_5rem_5rem] gap-2">
                          <input aria-label={`${label} date`} required type="date" className={field} value={form[key].slice(0, 10)} onChange={(e) => setForm({ ...form, [key]: `${e.target.value}T${form[key].slice(11)}` })} />
                          <select aria-label={`${label} hour`} className={field} value={form[key].slice(11, 13)} onChange={(e) => setForm({ ...form, [key]: `${form[key].slice(0, 11)}${e.target.value}:${form[key].slice(14, 16)}` })}>
                            {Array.from({ length: 24 }, (_, hour) => <option key={hour} value={pad(hour)}>{pad(hour)}</option>)}
                          </select>
                          <select aria-label={`${label} minute`} className={field} value={form[key].slice(14, 16)} onChange={(e) => setForm({ ...form, [key]: `${form[key].slice(0, 14)}${e.target.value}` })}>
                            {Array.from({ length: 60 }, (_, minute) => <option key={minute} value={pad(minute)}>{pad(minute)}</option>)}
                          </select>
                        </div>
                        <p className="mt-1 text-xs text-slate-500">Date ? Hour ? Minute (24-hour time)</p>
                      </fieldset>
                    ))}
                    {form.kind === "meeting" && <>
                      <label className="sm:col-span-2">Meeting link<input type="url" maxLength="2048" placeholder="https://meet.google.com/..." className={field} value={form.meeting_url || ""} onChange={(e) => setForm({ ...form, meeting_url: e.target.value })} /><span className="mt-1 block text-xs font-normal text-slate-500">Use a secure HTTPS link from your meeting provider.</span>{google?.connected && form.id && !form.meeting_url && <button type="button" disabled={googleBusy} className="btn-secondary mt-2" onClick={createMeet}>{googleBusy ? "Creating..." : "Generate Google Meet"}</button>}{google?.connected && !form.id && <span className="mt-1 block text-xs font-normal text-slate-500">Save the event first, then open it to generate a Google Meet link. Changes made later are not synced to Google Calendar.</span>}{form.meeting_url && /^https:\/\//i.test(form.meeting_url) && <a href={form.meeting_url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-block text-brand-700 underline">Join meeting</a>}</label>
                      <fieldset className="mt-5 sm:col-span-2"><legend className="text-sm font-medium text-slate-700">Invite team members</legend><p className="mt-1 text-xs text-slate-500">They can accept or decline this invitation.</p><div className="mt-2 max-h-44 overflow-y-auto rounded-lg border border-slate-200 p-2">{members.length ? members.map((member) => <label key={member.id} className="!my-0 flex items-center gap-2 rounded p-2 hover:bg-slate-50"><input type="checkbox" checked={invitees.includes(member.id)} onChange={(e) => setInvitees(e.target.checked ? [...invitees, member.id] : invitees.filter((id) => id !== member.id))} />{member.name}{form.invitations?.find((i) => i.id === member.id) && <span className="ms-auto text-xs text-slate-500">{form.invitations.find((i) => i.id === member.id).status}</span>}</label>) : <p className="p-2 text-sm text-slate-500">No other active members.</p>}</div></fieldset>
                    </>}
                    <label>
                      Reminder
                      <select className={field} value={form.reminder_minutes ?? ""} onChange={(e) => setForm({ ...form, reminder_minutes: e.target.value === "" ? null : Number(e.target.value) })}>
                        <option value="">None</option><option value="0">At start time</option><option value="5">5 minutes before</option><option value="15">15 minutes before</option><option value="30">30 minutes before</option><option value="60">1 hour before</option><option value="1440">1 day before</option>
                      </select>
                      <span className="mt-2 block text-xs font-normal text-slate-500">Reminders appear while OmniDesk is open in this browser.</span>
                      {notificationPermission === "default" && <button type="button" className="mt-2 text-xs font-semibold text-brand-700" onClick={async () => setNotificationPermission(await Notification.requestPermission())}>Enable browser notifications</button>}
                      {notificationPermission === "denied" && <span className="mt-1 block text-xs font-normal text-red-700">Notifications are blocked. Allow them in your browser settings.</span>}
                      {notificationPermission === "unsupported" && <span className="mt-1 block text-xs font-normal text-red-700">Browser notifications are unavailable here.</span>}
                    </label>
                    <label className="sm:col-span-2">
                      Notes
                      <textarea
                        maxLength="5000"
                        rows="3"
                        className={field}
                        value={form.description}
                        onChange={(e) =>
                          setForm({ ...form, description: e.target.value })
                        }
                      />
                    </label>
                    {form.kind === "task" && (
                      <label className="flex items-center gap-2 sm:col-span-2">
                        <input
                          type="checkbox"
                          checked={form.completed}
                          onChange={(e) =>
                            setForm({ ...form, completed: e.target.checked })
                          }
                        />{" "}
                        Mark as completed
                      </label>
                    )}
                    <div className="mt-5 flex flex-wrap items-center gap-3 sm:col-span-2">
                      <button disabled={busy} className="btn-primary">
                        {busy ? "Saving..." : "Save event"}
                      </button>
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => setForm(null)}
                      >
                        Cancel
                      </button>
                      {form.id && (
                        <button
                          type="button"
                          disabled={busy}
                          className="ms-auto px-3 text-sm font-medium text-red-700 hover:text-red-900"
                          onClick={remove}
                        >
                          Delete event
                        </button>
                      )}
                    </div>
                  </form>
                </section>
              )}
            </>
          )}
        </div>
      </main>
    </div>
  );
}
