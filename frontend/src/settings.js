/**
 * Settings / Preferences modal controller.
 */

export function createSettingsModal({ getAppState, onApply, onClose }) {
  const modal = () => document.getElementById("settings-modal");
  let keyHandler = null;

  function close() {
    const el = modal();
    if (!el) return;
    el.classList.add("hidden");
    if (keyHandler) {
      document.removeEventListener("keydown", keyHandler, true);
      keyHandler = null;
    }
    onClose?.();
  }

  function open() {
    const el = modal();
    if (!el) return;
    const s = getAppState();
    if (!s) return;

    const $ = (id) => document.getElementById(id);
    $("set-font-size").value = s.editor_font_size ?? 13;
    $("set-tab-size").value = s.editor_tab_size ?? 2;
    $("set-word-wrap").checked = Boolean(s.editor_word_wrap);
    $("set-live-debounce").value = s.live_run_debounce_ms ?? 400;

    $("set-autorun").value = s.auto_run_mode || "on_save";
    $("set-batch-threads").value = s.batch_threads ?? 4;
    $("set-batch-glob").value = s.batch_glob || "*.html, *.htm, *.xhtml, *.xml";
    $("set-batch-exclude").value = s.batch_exclude || "";
    $("set-compact-json").checked = Boolean(s.run_config?.compact);

    $("set-theme").value = s.theme || "dark";
    $("set-layout").value = s.layout_mode || "three_col";

    $("btn-settings-close").onclick = close;
    $("btn-settings-cancel").onclick = close;
    $("btn-settings-save").onclick = () => {
      const patch = {
        editor_font_size: Math.max(9, Math.min(28, parseInt($("set-font-size").value, 10) || 13)),
        editor_tab_size: Math.max(1, Math.min(8, parseInt($("set-tab-size").value, 10) || 2)),
        editor_word_wrap: $("set-word-wrap").checked,
        live_run_debounce_ms: Math.max(100, Math.min(3000, parseInt($("set-live-debounce").value, 10) || 400)),
        auto_run_mode: $("set-autorun").value,
        batch_threads: Math.max(1, Math.min(32, parseInt($("set-batch-threads").value, 10) || 4)),
        batch_glob: $("set-batch-glob").value.trim() || "*.html, *.htm, *.xhtml, *.xml",
        batch_exclude: $("set-batch-exclude").value.trim(),
        compact: $("set-compact-json").checked,
        theme: $("set-theme").value,
        layout_mode: $("set-layout").value,
      };
      close();
      onApply?.(patch);
    };

    el.onmousedown = (e) => {
      if (e.target === el) close();
    };

    keyHandler = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        close();
      }
    };
    document.addEventListener("keydown", keyHandler, true);
    el.classList.remove("hidden");
    requestAnimationFrame(() => $("set-font-size")?.focus());
  }

  return { open, close };
}
