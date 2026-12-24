/**
 * In-app themed modal dialogs replacing native browser alert/confirm/prompt.
 */

let activeCleanup = null;

function openDialog({ title, bodyEl, buttons, focusEl, onCancel }) {
  if (activeCleanup) {
    activeCleanup();
  }
  const backdrop = document.getElementById("dialog-modal");
  const titleEl = document.getElementById("dialog-title");
  const bodyHost = document.getElementById("dialog-body");
  const actionsEl = document.getElementById("dialog-actions");
  if (!backdrop || !titleEl || !bodyHost || !actionsEl) {
    return;
  }

  const prevFocus = document.activeElement;
  titleEl.textContent = title || "";
  bodyHost.innerHTML = "";
  if (bodyEl) bodyHost.appendChild(bodyEl);
  actionsEl.innerHTML = "";

  const btnEls = [];
  for (const b of buttons) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `btn${b.primary ? " primary bold" : ""}${b.danger ? " danger bold" : ""}`;
    btn.textContent = b.label;
    btn.onclick = () => {
      cleanup();
      b.onClick?.();
    };
    actionsEl.appendChild(btn);
    btnEls.push(btn);
  }

  const onKeyDown = (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      cleanup();
      onCancel?.();
    } else if (e.key === "Tab") {
      const focusable = Array.from(
        backdrop.querySelectorAll("button, input, select, textarea, [tabindex]:not([tabindex='-1'])")
      ).filter((el) => !el.disabled && el.offsetParent !== null);
      if (!focusable.length) return;
      const idx = focusable.indexOf(document.activeElement);
      if (e.shiftKey && idx <= 0) {
        e.preventDefault();
        focusable[focusable.length - 1].focus();
      } else if (!e.shiftKey && (idx === -1 || idx >= focusable.length - 1)) {
        e.preventDefault();
        focusable[0].focus();
      }
    }
  };

  const onBackdropClick = (e) => {
    if (e.target === backdrop) {
      cleanup();
      onCancel?.();
    }
  };

  function cleanup() {
    backdrop.classList.add("hidden");
    backdrop.removeEventListener("mousedown", onBackdropClick);
    document.removeEventListener("keydown", onKeyDown, true);
    if (activeCleanup === cleanup) activeCleanup = null;
    if (prevFocus && typeof prevFocus.focus === "function") {
      try {
        prevFocus.focus();
      } catch {
        // ignore detached elements
      }
    }
  }

  activeCleanup = cleanup;
  backdrop.addEventListener("mousedown", onBackdropClick);
  document.addEventListener("keydown", onKeyDown, true);
  backdrop.classList.remove("hidden");

  requestAnimationFrame(() => {
    const target = focusEl || btnEls[btnEls.length - 1];
    target?.focus();
    if (target && target.tagName === "INPUT") {
      target.select();
    }
  });
}

export function confirmDialog({
  title = "Confirm",
  message = "",
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  danger = false,
}) {
  return new Promise((resolve) => {
    const p = document.createElement("p");
    p.className = "dialog-msg";
    p.textContent = message;
    openDialog({
      title,
      bodyEl: p,
      buttons: [
        { label: cancelLabel, onClick: () => resolve(false) },
        { label: confirmLabel, primary: !danger, danger, onClick: () => resolve(true) },
      ],
      onCancel: () => resolve(false),
    });
  });
}

export function promptDialog({
  title = "Input",
  message = "",
  defaultValue = "",
  placeholder = "",
  confirmLabel = "OK",
  cancelLabel = "Cancel",
  validate = null,
}) {
  return new Promise((resolve) => {
    const wrap = document.createElement("div");
    wrap.className = "dialog-field";
    if (message) {
      const p = document.createElement("p");
      p.className = "dialog-msg";
      p.textContent = message;
      wrap.appendChild(p);
    }
    const input = document.createElement("input");
    input.type = "text";
    input.className = "input full";
    input.value = defaultValue;
    input.placeholder = placeholder;
    wrap.appendChild(input);

    const errEl = document.createElement("div");
    errEl.className = "dialog-error err-text xs hidden";
    wrap.appendChild(errEl);

    const submit = () => {
      const val = input.value.trim();
      if (validate) {
        const msg = validate(val);
        if (msg) {
          errEl.textContent = msg;
          errEl.classList.remove("hidden");
          input.focus();
          return false;
        }
      }
      resolve(val);
      return true;
    };

    input.onkeydown = (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        const ok = submit();
        if (ok && activeCleanup) activeCleanup();
      }
    };

    openDialog({
      title,
      bodyEl: wrap,
      focusEl: input,
      buttons: [
        { label: cancelLabel, onClick: () => resolve(null) },
        {
          label: confirmLabel,
          primary: true,
          onClick: () => {
            if (!submit()) {
              // keep dialog open by re-opening with error state
              // handled via manual validation below
            }
          },
        },
      ],
      onCancel: () => resolve(null),
    });

    // Replace primary button handler to prevent closing when invalid
    const actionsEl = document.getElementById("dialog-actions");
    const okBtn = actionsEl?.lastElementChild;
    if (okBtn) {
      okBtn.onclick = () => {
        if (submit() && activeCleanup) activeCleanup();
      };
    }
  });
}

/**
 * Returns "save" | "discard" | "cancel"
 */
export function unsavedChangesDialog({ title = "Unsaved Changes", message = "" }) {
  return new Promise((resolve) => {
    const p = document.createElement("p");
    p.className = "dialog-msg";
    p.textContent = message;
    openDialog({
      title,
      bodyEl: p,
      buttons: [
        { label: "Cancel", onClick: () => resolve("cancel") },
        { label: "Don't Save", danger: true, onClick: () => resolve("discard") },
        { label: "Save", primary: true, onClick: () => resolve("save") },
      ],
      onCancel: () => resolve("cancel"),
    });
  });
}
