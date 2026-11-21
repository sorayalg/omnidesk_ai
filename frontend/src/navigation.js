export function dashboardView(hash) {
  const view = hash.replace(/^#/, "");
  return [
    "overview",
    "tickets",
    "engineering",
    "team",
    "organization",
    "subscription",
  ].includes(view)
    ? view
    : "overview";
}
