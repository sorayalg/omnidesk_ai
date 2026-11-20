const gettext = window.gettext || ((text) => text);
export const ticketCopy = {
  tickets: gettext("Tickets"),
  pending: gettext("Pending"),
  first_replied: gettext("First replied"),
  resolved: gettext("Resolved"),
  shared: gettext("One shared inbox for everyone in your organization."),
  connect: gettext("Connect Gmail"),
  setup: gettext(
    "Google connection is not configured yet. Ask your administrator to complete the server setup.",
  ),
  connected: gettext(
    "Gmail connected. New messages will appear automatically.",
  ),
  failed: gettext("Google connection failed. Please try connecting again."),
  disconnect: gettext("Disconnect"),
  confirmDisconnect: gettext(
    "Disconnect this mailbox? Existing tickets will remain available.",
  ),
  disconnected: gettext("Disconnected"),
  syncError: gettext(
    "Sync failed. Reconnect this mailbox or check Google access.",
  ),
  waiting: gettext("Waiting for the first sync"),
  synced: gettext("Last synced"),
  empty: gettext("No tickets in this status."),
  choose: gettext("Choose a ticket to read the conversation."),
  error: gettext("Unable to load tickets. Please try again."),
  actionError: gettext("The action could not be completed. Please try again."),
  refresh: gettext("Refresh"),
  previous: gettext("Previous"),
  next: gettext("Next"),
  older: gettext("Load older messages"),
  reply: gettext("Reply"),
  send: gettext("Send reply"),
  sending: gettext("Sending…"),
  uncertain: gettext(
    "Delivery is not confirmed. Check Gmail before sending again; this reply will not be resent automatically.",
  ),
  attachments: gettext(
    "This message has attachments. Open the conversation in Gmail to view them.",
  ),
  truncated: gettext(
    "This message was shortened. Open Gmail to read the full message.",
  ),
  gmail: gettext("Open in Gmail"),
  resolve: gettext("Mark resolved"),
  reopen: gettext("Reopen"),
  loading: gettext("Loading…"),
};
