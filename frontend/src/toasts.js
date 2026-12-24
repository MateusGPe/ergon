/**
 * Stacked, dismissible, severity-styled toast notifications.
 */

const ICONS = {
  info: "ℹ",
  success: "✓",
  warn: "⚠",
  error: "✖",
};

const MAX_TOASTS = 4;

export function showToast(msg, opts = {}) {
  const container = document.getElementById("toast-stack");
  if (!container) return;

  const normalized = typeof opts === "number" ? { duration: opts } : opts || {};
  const tone = ["info", "success", "warn", "error"].includes(normalized.tone)
    ? normalized.tone
    : "info";
  const duration = normalized.duration ?? (tone === "error" ? 4500 : 2600);

  while (container.children.length >= MAX_TOASTS) {
    container.firstElementChild?.remove();
  }

  const el = document.createElement("div");
  el.className = `toast-item toast-${tone}`;
  el.setAttribute("role", tone === "error" ? "alert" : "status");

  const icon = document.createElement("span");
  icon.className = "toast-icon";
  icon.textContent = ICONS[tone];

  const text = document.createElement("span");
  text.className = "toast-msg";
  text.textContent = String(msg ?? "");

  const close = document.createElement("button");
  close.type = "button";
  close.className = "toast-close";
  close.setAttribute("aria-label", "Dismiss");
  close.textContent = "×";

  let dismissed = false;
  let timer = null;
  const dismiss = () => {
    if (dismissed) return;
    dismissed = true;
    clearTimeout(timer);
    el.classList.add("toast-leaving");
    setTimeout(() => el.remove(), 160);
  };

  close.onclick = dismiss;
  el.append(icon, text, close);
  container.appendChild(el);

  if (duration > 0) {
    timer = setTimeout(dismiss, duration);
  }
  return dismiss;
}
