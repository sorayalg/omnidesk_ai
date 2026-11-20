export function dashboardView(hash) {
  const view = hash.replace(/^#/, "");
  return [
    "overview",
    "tickets",
    "team",
    "organization",
    "subscription",
  ].includes(view)
    ? view
    : "overview";
}
