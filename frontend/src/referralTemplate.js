export const referralSections = [
  {
    key: "issue_description",
    title: "Issue description",
    hint: "Describe the problem reported by the customer.",
    required: true,
  },
  {
    key: "customer_impact",
    title: "Customer impact",
    hint: "Who is affected and how does this affect their work?",
  },
  {
    key: "steps_to_reproduce",
    title: "Steps to reproduce",
    hint: "Enter each step on a new line.",
  },
  {
    key: "expected_actual",
    title: "Expected vs actual behavior",
    hint: "What should happen, and what happens instead?",
  },
  {
    key: "environment_errors",
    title: "Environment and errors",
    hint: "Versions, browser, device, exact error messages.",
  },
  {
    key: "support_checks",
    title: "Support checks and results",
    hint: "What has support already tried?",
  },
  {
    key: "engineering_request",
    title: "Engineering investigation",
    hint: "What specifically needs engineering review?",
  },
  {
    key: "missing_information",
    title: "Missing information",
    hint: "What is still unknown?",
  },
];
export const emptySections = () =>
  Object.fromEntries(referralSections.map((section) => [section.key, ""]));
export function sectionsFromSummary(data) {
  const values = emptySections();
  if (data.sections && typeof data.sections === "object") {
    for (const { key } of referralSections)
      if (typeof data.sections[key] === "string")
        values[key] = data.sections[key];
    return values;
  }
  // Compatibility with an older summary response or a response without recognized headings.
  values.issue_description =
    typeof data.description === "string" ? data.description : "";
  return values;
}
export function referralDocument(values) {
  return {
    type: "doc",
    content: referralSections.flatMap((section) => [
      {
        type: "heading",
        attrs: { level: 2 },
        content: [
          { type: "text", text: section.title, marks: [{ type: "bold" }] },
        ],
      },
      {
        type: "bulletList",
        content: (values[section.key].trim() || "Not provided")
          .split("\n")
          .filter((line) => line.trim())
          .map((line) => ({
            type: "listItem",
            content: [
              {
                type: "paragraph",
                content: [
                  {
                    type: "text",
                    text: line.replace(/^\s*[-*?]\s*/, "").trim(),
                  },
                ],
              },
            ],
          })),
      },
    ]),
  };
}
export function referralPlainText(values) {
  return referralSections
    .map(
      (section) =>
        `${section.title}\n${values[section.key].trim() || "Not provided"}`,
    )
    .join("\n\n");
}
