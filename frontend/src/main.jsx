import "vite/modulepreload-polyfill";
import { Component } from "react";
import { createRoot } from "react-dom/client";
import { createApi } from "./api";
import Login from "./pages/Login";
import AcceptInvitation from "./pages/AcceptInvitation";
import Account from "./pages/Account";
import Dashboard from "./pages/Dashboard";
import TicketsPage from "./pages/Tickets";
import CalendarPage from "./pages/Calendar";
import CalendarReminders from "./components/CalendarReminders";
import EngineeringPage from "./pages/Engineering";
import MemberActivity from "./pages/MemberActivity";
import { copy } from "./messages";
import { PresenceProvider } from "./components/PresenceProvider";
import "./styles.css";

class ErrorBoundary extends Component {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (this.state.failed)
      return (
        <p
          role="alert"
          className="m-8 rounded-lg border border-red-200 bg-red-50 p-4 text-red-800"
        >
          {copy.accountError}
        </p>
      );
    return this.props.children;
  }
}

const config = JSON.parse(document.getElementById("app-config").textContent);
const api = createApi(config.urls);
const Page = {
  login: Login,
  invitation: AcceptInvitation,
  account: Account,
  dashboard: Dashboard,
  tickets: TicketsPage,
  engineering: EngineeringPage,
  calendar: CalendarPage,
  activity: MemberActivity,
}[config.page];
createRoot(document.getElementById("app")).render(
  <ErrorBoundary>
    <PresenceProvider api={api} config={config}>
      <CalendarReminders api={api} config={config} />
      <Page api={api} config={config} />
    </PresenceProvider>
  </ErrorBoundary>,
);
