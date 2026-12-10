// Shared labels and helpers for the feedback form and the admin inbox.

export const FEEDBACK_KINDS = {
  bug: { label: "Bug", icon: "mdi-bug-outline" },
  idea: { label: "Idea", icon: "mdi-lightbulb-outline" },
  other: { label: "Other", icon: "mdi-message-outline" },
};

export const FEEDBACK_STATUSES = {
  new: { label: "New", color: "warning" },
  planned: { label: "Planned", color: "info" },
  done: { label: "Done", color: "success" },
  wontfix: { label: "Won't fix", color: "secondary" },
};

/* global __BUILD_TIME__ */
// What the app knows about where the user is; sent with each report.
export function feedbackContext(view, theme) {
  return {
    page: window.location.pathname + window.location.search,
    view,
    build: __BUILD_TIME__,
    user_agent: navigator.userAgent,
    viewport: `${window.innerWidth}x${window.innerHeight}`,
    screen: `${window.screen.width}x${window.screen.height}@${window.devicePixelRatio || 1}x`,
    theme,
    language: navigator.language,
  };
}

// A GitHub issue for a piece of feedback, without who sent it (the repo is public).
export function githubIssueText(item) {
  const firstLine = item.message.split("\n")[0].trim();
  const title = `${FEEDBACK_KINDS[item.kind].label}: ${firstLine.length > 80 ? firstLine.slice(0, 77) + "…" : firstLine}`;
  const ctx = item.context || {};
  const details = [
    ["Page", ctx.page],
    ["Where", ctx.view],
    ["Build", ctx.build],
    ["Browser", ctx.user_agent],
    ["Viewport", ctx.viewport],
    ["Screen", ctx.screen],
    ["Theme", ctx.theme],
  ].filter(([, v]) => v);
  const body = [
    item.message,
    "",
    "<details><summary>Context</summary>",
    "",
    ...details.map(([k, v]) => `- **${k}:** ${v}`),
    "",
    "</details>",
    "",
    `_From in-app feedback #${item.id}${item.attachment_ids.length ? ` (${item.attachment_ids.length} screenshot(s) in the app)` : ""}._`,
  ].join("\n");
  return { title, body };
}

export const GITHUB_NEW_ISSUE_URL = "https://github.com/WisdomWolf/cider-adventure-log/issues/new";
