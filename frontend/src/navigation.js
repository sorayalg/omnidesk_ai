export function dashboardView(hash) {
  const view = hash.replace(/^#/, "");
  return ["overview", "team", "organization", "subscription"].includes(view)
    ? view
    : "overview";
}
