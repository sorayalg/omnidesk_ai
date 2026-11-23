import { useEffect, useState } from "react";
import { playReminderSound, unlockReminderSound } from "../reminderSound";

export default function CalendarReminders({ api, config }) {
  const [alerts, setAlerts] = useState([]);
  useEffect(() => {
    if (["login", "invitation"].includes(config.page)) return;
    let active = true;
    let running = false;
    const delivered = new Set();
    async function check() {
      if (!active || running) return;
      running = true;
      try {
        const now = Date.now();
        const data = await api.calendarEvents(
          new Date(now - 300000).toISOString(),
          new Date(now + 86460000).toISOString(),
        );
        if (!active) return;
        for (const event of data.results) {
          if (event.completed) continue;
          const start = new Date(event.starts_at).getTime();
          const reminders = [];
          if (
            event.reminder_minutes != null &&
            !(event.kind === "meeting" && event.reminder_minutes === 0)
          ) {
            reminders.push({
              type: "reminder",
              due: start - event.reminder_minutes * 60000,
            });
          }
          if (event.kind === "meeting")
            reminders.push({ type: "start", due: start });
          for (const reminder of reminders) {
            if (
              now < reminder.due ||
              now > start + 300000 ||
              (event.kind === "meeting" &&
                reminder.type === "reminder" &&
                now >= start)
            )
              continue;
            const key =
              reminder.type === "start"
                ? `omnidesk-meeting-start-${event.id}-${start}`
                : `omnidesk-reminder-${event.id}-${start}-${event.reminder_minutes}`;
            if (delivered.has(key)) continue;
            try {
              if (localStorage.getItem(key)) continue;
              localStorage.setItem(key, String(now));
            } catch {
              /* In-memory delivery still works when storage is unavailable. */
            }
            delivered.add(key);
            playReminderSound();
            const meetingUrl =
              event.kind === "meeting" &&
              /^https:\/\//i.test(event.meeting_url || "")
                ? event.meeting_url
                : "";
            setAlerts((previous) => [
              ...previous,
              {
                key,
                title: event.title,
                start,
                kind: event.kind,
                type: reminder.type,
                meetingUrl,
              },
            ]);
            if (
              typeof Notification !== "undefined" &&
              Notification.permission === "granted"
            ) {
              try {
                const notification = new Notification(
                  reminder.type === "start"
                    ? "Meeting starting: " + event.title
                    : event.title,
                  {
                    body: `${event.kind === "task" ? "Task" : "Meeting"} - ${new Date(start).toLocaleString()}${meetingUrl ? " - Click to join" : ""}`,
                    tag: key,
                  },
                );
                notification.onclick = () => {
                  if (meetingUrl)
                    window.open(meetingUrl, "_blank", "noopener,noreferrer");
                  else window.focus();
                  notification.close();
                };
              } catch {
                /* The in-app reminder remains visible. */
              }
            }
          }
        }
      } catch {
        /* Retry on the next check. */
      } finally {
        running = false;
      }
    }
    const onVisibility = () => {
      if (document.visibilityState === "visible") check();
    };
    const unlock = () => {
      unlockReminderSound();
    };
    document.addEventListener("pointerdown", unlock, { once: true });
    document.addEventListener("keydown", unlock, { once: true });
    check();
    const timer = setInterval(check, 30000);
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("focus", check);
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("focus", check);
      document.removeEventListener("pointerdown", unlock);
      document.removeEventListener("keydown", unlock);
    };
  }, [api, config]);
  if (!alerts.length) return null;
  return (
    <div
      aria-live="polite"
      className="fixed bottom-4 end-4 z-50 w-[min(24rem,calc(100vw-2rem))] space-y-2"
    >
      {alerts.map((alert) => (
        <div
          key={alert.key}
          role="status"
          className="rounded-xl border border-blue-200 bg-white p-4 shadow-lg"
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">
                {alert.type === "start"
                  ? "Meeting starting"
                  : "Calendar reminder"}
              </p>
              <p className="mt-1 font-semibold text-slate-900">{alert.title}</p>
              <p className="mt-1 text-sm text-slate-600">
                {alert.kind === "task" ? "Task" : "Meeting"} -{" "}
                {new Date(alert.start).toLocaleString()}
              </p>
              {alert.meetingUrl && (
                <a
                  className="btn-primary mt-3"
                  href={alert.meetingUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Join meeting
                </a>
              )}
            </div>
            <button
              aria-label="Dismiss reminder"
              className="rounded px-2 text-xl text-slate-500 hover:bg-slate-100"
              onClick={() =>
                setAlerts((previous) =>
                  previous.filter((item) => item.key !== alert.key),
                )
              }
            >
              &times;
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
