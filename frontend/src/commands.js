/**
 * Unified command registry powering both the Menu Bar and Command Palette.
 */

import { esc } from "./utils.js";
import { filterCommands } from "./gui_helpers.js";

export function buildCommandRegistry(actions) {
  return [
    // File
    { id: "file.new_dsl", group: "File", label: "New DSL Tab", shortcut: "Ctrl+N", run: actions.newDslTab },
    { id: "file.new_source", group: "File", label: "New Source Tab", shortcut: "", run: actions.newSourceTab },
    { id: "file.open", group: "File", label: "Open File…", shortcut: "Ctrl+O", run: actions.openFileDialog },
    { id: "file.open_folder", group: "File", label: "Open Folder…", shortcut: "Ctrl+Shift+O", run: actions.openFolderDialog },
    { id: "file.save", group: "File", label: "Save", shortcut: "Ctrl+S", run: actions.saveActive },
    { id: "file.save_as", group: "File", label: "Save As…", shortcut: "Ctrl+Shift+S", run: actions.saveAs },
    { id: "file.save_all", group: "File", label: "Save All", shortcut: "", run: actions.saveAll },
    { id: "file.close_tab", group: "File", label: "Close Active Tab", shortcut: "Ctrl+W", run: actions.closeActiveTab },
    { id: "file.settings", group: "File", label: "Settings / Preferences…", shortcut: "Ctrl+,", run: actions.openSettings },

    // Edit
    { id: "edit.find", group: "Edit", label: "Find / Replace", shortcut: "Ctrl+F", run: actions.openFind },
    { id: "edit.format_html", group: "Edit", label: "Format HTML (Pretty)", shortcut: "", run: actions.formatHtmlPretty },
    { id: "edit.minify_html", group: "Edit", label: "Minify HTML", shortcut: "", run: actions.minifyHtml },
    { id: "edit.open_browser", group: "Edit", label: "Open Source in Browser", shortcut: "", run: actions.openInBrowser },

    // View
    { id: "view.sidebar", group: "View", label: "Toggle Explorer", shortcut: "Ctrl+B", run: actions.toggleSidebar },
    { id: "view.bottom", group: "View", label: "Toggle Bottom Panel", shortcut: "Ctrl+J", run: actions.toggleBottom },
    { id: "view.layout", group: "View", label: "Toggle Layout (3-Col / 2-Col)", shortcut: "", run: actions.toggleLayout },
    { id: "view.theme", group: "View", label: "Toggle Dark / Light Theme", shortcut: "", run: actions.toggleTheme },
    { id: "view.dsl_mode", group: "View", label: "Toggle DSL Code / Visual", shortcut: "", run: actions.toggleDslViewMode },
    { id: "view.palette", group: "View", label: "Command Palette…", shortcut: "Ctrl+Shift+P", run: actions.openCommandPalette },

    // Run
    { id: "run.pipeline", group: "Run", label: "Run Pipeline", shortcut: "Ctrl+Enter", run: actions.runPipeline },
    { id: "run.batch", group: "Run", label: "Run Batch on Workspace", shortcut: "", run: actions.runBatchWorkspace },
    { id: "run.prev_sample", group: "Run", label: "Previous Sample HTML", shortcut: "Alt+Left", run: actions.prevSample },
    { id: "run.next_sample", group: "Run", label: "Next Sample HTML", shortcut: "Alt+Right", run: actions.nextSample },
    { id: "run.copy_python", group: "Run", label: "Copy as Python (scraperpy)", shortcut: "", run: actions.copyAsPython },

    // Tools
    ...actions.primaryTabs.map(([id, lbl]) => ({
      id: `panel.${id}`,
      group: "Panel",
      label: `Show ${lbl}`,
      shortcut: "",
      run: () => actions.showBottomTab(id),
    })),
    ...actions.secondaryTabs.map(([id, lbl]) => ({
      id: `tool.${id}`,
      group: "Tool",
      label: `Open Tool: ${lbl}`,
      shortcut: "",
      run: () => actions.openSecondaryPanel(id),
    })),
  ];
}

export function renderMenuBar(barEl, commands, menuLayout) {
  if (!barEl) return { close: () => {}, isOpen: () => false };
  const byId = new Map(commands.map((c) => [c.id, c]));
  let openMenuEl = null;

  const close = () => {
    if (openMenuEl) {
      openMenuEl.classList.remove("open");
      openMenuEl.querySelector(".mb-dropdown")?.classList.add("hidden");
      openMenuEl = null;
    }
  };

  barEl.innerHTML = "";
  for (const menu of menuLayout) {
    const root = document.createElement("div");
    root.className = "mb-root";

    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "mb-trigger";
    trigger.setAttribute("role", "menuitem");
    trigger.textContent = menu.label;

    const dropdown = document.createElement("div");
    dropdown.className = "mb-dropdown hidden";
    dropdown.setAttribute("role", "menu");

    for (const entry of menu.items) {
      if (!entry) {
        const sep = document.createElement("div");
        sep.className = "menu-sep";
        dropdown.appendChild(sep);
        continue;
      }
      const cmd = byId.get(entry);
      if (!cmd) continue;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "mb-item";
      btn.setAttribute("role", "menuitem");
      btn.innerHTML = `<span>${esc(cmd.label)}</span>${cmd.shortcut ? `<span class="mb-shortcut">${esc(cmd.shortcut)}</span>` : ""}`;
      btn.onclick = (e) => {
        e.stopPropagation();
        close();
        cmd.run();
      };
      dropdown.appendChild(btn);
    }

    const openThis = () => {
      if (openMenuEl === root) return;
      close();
      root.classList.add("open");
      dropdown.classList.remove("hidden");
      openMenuEl = root;
    };

    trigger.onclick = (e) => {
      e.stopPropagation();
      if (openMenuEl === root) close();
      else openThis();
    };
    trigger.onmouseenter = () => {
      if (openMenuEl && openMenuEl !== root) openThis();
    };

    root.append(trigger, dropdown);
    barEl.appendChild(root);
  }

  return {
    close,
    isOpen: () => Boolean(openMenuEl),
  };
}

export function openCommandPaletteModal(commands) {
  const modal = document.getElementById("cmd-palette-modal");
  const inp = document.getElementById("cmd-palette-input");
  const list = document.getElementById("cmd-palette-list");
  if (!modal || !inp || !list) return;

  let selIdx = 0;
  let filtered = commands;

  const render = () => {
    filtered = filterCommands(commands, inp.value);
    selIdx = Math.min(selIdx, Math.max(0, filtered.length - 1));
    list.innerHTML = "";
    if (!filtered.length) {
      list.innerHTML = `<div class="empty-state xs">No matching commands.</div>`;
      return;
    }
    filtered.forEach((c, i) => {
      const el = document.createElement("div");
      el.className = `palette-item${i === selIdx ? " active" : ""}`;
      el.innerHTML = `<span><span class="muted">${esc(c.group)}:</span> ${esc(c.label)}</span><span class="muted xs mono">${esc(c.shortcut)}</span>`;
      el.onclick = () => {
        modal.classList.add("hidden");
        c.run();
      };
      list.appendChild(el);
    });
    list.querySelector(".palette-item.active")?.scrollIntoView({ block: "nearest" });
  };

  inp.value = "";
  inp.oninput = () => { selIdx = 0; render(); };
  inp.onkeydown = (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      modal.classList.add("hidden");
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      selIdx = Math.min(filtered.length - 1, selIdx + 1);
      render();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      selIdx = Math.max(0, selIdx - 1);
      render();
    } else if (e.key === "Enter" && filtered[selIdx]) {
      e.preventDefault();
      modal.classList.add("hidden");
      filtered[selIdx].run();
    }
  };
  modal.onclick = (e) => { if (e.target === modal) modal.classList.add("hidden"); };
  render();
  modal.classList.remove("hidden");
  inp.focus();
}
