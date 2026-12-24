/**
 * Explorer tree with cached expanded subdirectories, inline create/rename,
 * and themed context menu actions.
 */

import { esc } from "./utils.js";
import { confirmDialog } from "./dialogs.js";

const ICON_MAP = {
  dir: "▸",
  dsl: "◈",
  html: "◇",
  xml: "⟨⟩",
  json: "{}",
  warc: "▤",
  js: "JS",
  file: "·",
};

export function createExplorerController({
  getApi,
  getWorkspaceRoot,
  openFile,
  runBatchHere,
  showToast,
  onExpandedChange,
  onFileRenamed,
  onFileDeleted,
}) {
  const expandedDirs = new Set();
  const dirCache = new Map();
  let selectedPath = "";
  let editing = null; // { mode: "rename"|"new_file"|"new_folder", targetPath, parentDir, defaultValue }

  const $ = (id) => document.getElementById(id);

  function setExpanded(paths) {
    expandedDirs.clear();
    for (const p of paths || []) expandedDirs.add(p);
  }

  function getExpanded() {
    return Array.from(expandedDirs);
  }

  function invalidateCache(dirPath = null) {
    if (!dirPath) dirCache.clear();
    else dirCache.delete(dirPath);
  }

  async function refresh({ force = true } = {}) {
    const root = getWorkspaceRoot();
    const api = getApi();
    if (!root || !api) {
      const tree = $("exp-tree");
      if (tree) tree.innerHTML = `<div class="empty-state xs">Open a folder to browse HTML and DSL files.</div>`;
      return;
    }
    const filter = $("exp-filter").value.trim();
    if (force) dirCache.clear();

    const res = await api.list_dir(root, filter);
    if (!res.ok) return;
    dirCache.set(root, res.entries);

    // Pre-fetch expanded subdirectories in parallel (bounded depth via loop)
    const dirsToFetch = Array.from(expandedDirs).filter((d) => d !== root && (!dirCache.has(d) || force));
    if (dirsToFetch.length) {
      await Promise.all(
        dirsToFetch.map(async (d) => {
          const sub = await api.list_dir(d, filter);
          if (sub.ok) dirCache.set(d, sub.entries);
          else expandedDirs.delete(d);
        })
      );
    }

    renderTree(res.entries);
  }

  function makeInlineRow(depth, icon, initialValue, onCommit) {
    const row = document.createElement("div");
    row.className = "tree-row tree-row-editing";
    row.style.paddingLeft = `${8 + depth * 14}px`;

    const ic = document.createElement("span");
    ic.className = "tree-icon";
    ic.textContent = icon;

    const input = document.createElement("input");
    input.type = "text";
    input.className = "tree-inline-input";
    input.value = initialValue;

    let done = false;
    const finish = async (commit) => {
      if (done) return;
      done = true;
      const val = input.value.trim();
      editing = null;
      if (commit && val) {
        await onCommit(val);
      } else {
        refresh({ force: false });
      }
    };

    input.onkeydown = (e) => {
      e.stopPropagation();
      if (e.key === "Enter") {
        e.preventDefault();
        finish(true);
      } else if (e.key === "Escape") {
        e.preventDefault();
        finish(false);
      }
    };
    input.onblur = () => finish(true);

    row.append(ic, input);
    requestAnimationFrame(() => {
      input.focus();
      const dot = initialValue.lastIndexOf(".");
      if (dot > 0) input.setSelectionRange(0, dot);
      else input.select();
    });
    return row;
  }

  function startInlineCreate(parentDir, kind) {
    const root = getWorkspaceRoot();
    if (!root) return;
    expandedDirs.add(parentDir);
    onExpandedChange?.(getExpanded());
    editing = {
      mode: kind === "folder" ? "new_folder" : "new_file",
      parentDir,
      defaultValue: "",
    };
    refresh({ force: false });
  }

  function startInlineRename(entry) {
    editing = {
      mode: "rename",
      targetPath: entry.path,
      defaultValue: entry.name,
    };
    refresh({ force: false });
  }

  function renderTree(rootEntries) {
    const tree = $("exp-tree");
    const api = getApi();
    const root = getWorkspaceRoot();
    if (!tree) return;
    tree.innerHTML = "";

    const appendInlineCreateIfNeeded = (dirPath, depth) => {
      if (editing && (editing.mode === "new_file" || editing.mode === "new_folder") && editing.parentDir === dirPath) {
        const isFolder = editing.mode === "new_folder";
        const row = makeInlineRow(depth, isFolder ? "▸" : "·", "", async (name) => {
          const res = isFolder
            ? await api.create_folder(dirPath, name)
            : await api.create_file(dirPath, name);
          if (res.ok) {
            await refresh({ force: true });
            if (!isFolder) openFile(res.path, null);
          } else {
            showToast(res.error || "Failed to create entry", { tone: "error" });
            refresh({ force: false });
          }
        });
        tree.appendChild(row);
      }
    };

    appendInlineCreateIfNeeded(root, 0);

    if (!rootEntries.length && !editing) {
      const msg = $("exp-filter").value.trim() ? "No files match the filter." : "This folder is empty.";
      const empty = document.createElement("div");
      empty.className = "empty-state xs";
      empty.textContent = msg;
      tree.appendChild(empty);
      return;
    }

    const appendEntries = (list, depth) => {
      for (const e of list) {
        if (editing && editing.mode === "rename" && editing.targetPath === e.path) {
          const row = makeInlineRow(depth, e.is_dir ? "▸" : ICON_MAP[e.kind] || "·", e.name, async (newName) => {
            if (newName === e.name) {
              refresh({ force: false });
              return;
            }
            const res = await api.rename_entry(e.path, newName);
            if (res.ok) {
              onFileRenamed?.(e.path, res.path, res.name);
              await refresh({ force: true });
            } else {
              showToast(res.error || "Rename failed", { tone: "error" });
              refresh({ force: false });
            }
          });
          tree.appendChild(row);
          continue;
        }

        const row = document.createElement("div");
        row.className = `tree-row${selectedPath === e.path ? " selected" : ""}`;
        row.style.paddingLeft = `${8 + depth * 14}px`;
        row.title = e.path;
        const isOpen = expandedDirs.has(e.path);
        const icon = e.is_dir ? (isOpen ? "▾" : "▸") : ICON_MAP[e.kind] || "·";
        row.innerHTML = `<span class="tree-icon">${icon}</span><span class="truncate">${esc(e.name)}</span>`;

        row.onclick = async () => {
          selectedPath = e.path;
          if (e.is_dir) {
            if (expandedDirs.has(e.path)) {
              expandedDirs.delete(e.path);
            } else {
              expandedDirs.add(e.path);
            }
            onExpandedChange?.(getExpanded());
            await refresh({ force: false });
          } else {
            tree.querySelectorAll(".tree-row.selected").forEach((r) => r.classList.remove("selected"));
            row.classList.add("selected");
          }
        };
        row.ondblclick = () => {
          if (!e.is_dir) openFile(e.path, null);
        };
        row.oncontextmenu = (ev) => {
          ev.preventDefault();
          selectedPath = e.path;
          tree.querySelectorAll(".tree-row.selected").forEach((r) => r.classList.remove("selected"));
          row.classList.add("selected");
          showContextMenu(ev.clientX, ev.clientY, e);
        };
        tree.appendChild(row);

        if (e.is_dir && isOpen) {
          appendInlineCreateIfNeeded(e.path, depth + 1);
          const children = e.children?.length ? e.children : dirCache.get(e.path) || [];
          appendEntries(children, depth + 1);
        }
      }
    };

    appendEntries(rootEntries, 0);
  }

  function showContextMenu(x, y, entry) {
    const menu = $("context-menu");
    const api = getApi();
    const root = getWorkspaceRoot();
    if (!menu || !api) return;
    const parentDir = entry.is_dir ? entry.path : entry.path.replace(/[\\/][^\\/]+$/, "");

    const items = [
      !entry.is_dir && ["Open (Auto)", () => openFile(entry.path, null)],
      !entry.is_dir && ["Open in Source Pane", () => openFile(entry.path, "source")],
      !entry.is_dir && ["Open in DSL Pane", () => openFile(entry.path, "dsl")],
      "sep",
      ["Batch Run Here", () => runBatchHere?.(parentDir, parentDir !== root)],
      "sep",
      ["New File", () => startInlineCreate(parentDir, "file")],
      ["New Folder", () => startInlineCreate(parentDir, "folder")],
      entry.path !== root && ["Rename", () => startInlineRename(entry)],
      entry.path !== root && [
        "Delete…",
        async () => {
          const ok = await confirmDialog({
            title: "Delete Entry",
            message: `Permanently delete "${entry.name}"?`,
            confirmLabel: "Delete",
            danger: true,
          });
          if (!ok) return;
          const res = await api.delete_entry(entry.path);
          if (res.ok) {
            onFileDeleted?.(entry.path);
            await refresh({ force: true });
            showToast(`Deleted ${entry.name}`, { tone: "info" });
          } else {
            showToast(res.error || "Delete failed", { tone: "error" });
          }
        },
      ],
      "sep",
      [
        "Copy Path",
        () => {
          navigator.clipboard?.writeText(entry.path);
          showToast("Copied path", { tone: "success" });
        },
      ],
    ].filter(Boolean);

    menu.innerHTML = "";
    for (const it of items) {
      if (it === "sep") {
        const sep = document.createElement("div");
        sep.className = "menu-sep";
        menu.appendChild(sep);
      } else {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "menu-item";
        btn.textContent = it[0];
        btn.onclick = () => {
          menu.classList.add("hidden");
          it[1]();
        };
        menu.appendChild(btn);
      }
    }
    menu.style.left = `${Math.min(x, window.innerWidth - 196)}px`;
    menu.style.top = `${Math.min(y, window.innerHeight - 280)}px`;
    menu.classList.remove("hidden");
  }

  return {
    refresh,
    setExpanded,
    getExpanded,
    invalidateCache,
    startInlineCreate,
    setRootEntries(entries) {
      const root = getWorkspaceRoot();
      if (root) dirCache.set(root, entries);
      renderTree(entries);
    },
  };
}
