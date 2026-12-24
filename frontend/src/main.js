import "./styles.css";
import { waitForApi, onEvent } from "./bridge.js";
import { CodeEditor, setDslCatalog } from "./editor.js";
import { VisualDslBuilder } from "./visual_builder.js";

const PRIMARY_TABS = [
  ["batch", "Batch"],
  ["problems", "Problems"],
  ["metrics", "Metrics"],
];
const SECONDARY_TABS = [
  ["quickjs", "QuickJS"],
  ["trace", "Step Trace"],
  ["query", "Query"],
  ["warc", "WARC"],
  ["eidos", "Eidos"],
];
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

let api = null;
let appState = null;
let features = null;
let palettes = null;

// Runtime UI state
let theme = "dark";
let layoutMode = "three_col";
let autoRunMode = "on_save";
let sidebarVisible = true;
let bottomVisible = true;
let activeBottomTab = "batch";
let openSecondary = [];
let activePane = "dsl";
let dslViewMode = "code";
let visualSyncing = false;
let htmlMinified = false;
let runSeq = 0;
let liveRunTimer = null;
let statsTimer = null;
let lastResult = null;
let lastBatchResults = [];
let batchFilter = "all";
let batchTargetFolder = "";
let batchWorkspaceFolder = "";
let batchSubfolderOverride = false;
let batchRunning = false;
let sampleFiles = [];
let sampleIndex = -1;
let workspaceRoot = "";
let expandedDirs = new Set();
let selectedTreePath = "";
let tabCounter = 1;
const groups = {
  source: { tabs: [], activeId: null, editor: null },
  dsl: { tabs: [], activeId: null, editor: null },
};

let rightOutEd = null;
let botOutEd = null;
let qjsDbgEd = null;
let qjsShimEd = null;
let queryExprEd = null;
let queryResEd = null;
let traceEd = null;
let warcOutEd = null;
let eidosModelEd = null;
let eidosCtxEd = null;
let eidosOutEd = null;
let visualBuilder = null;

const $ = (id) => document.getElementById(id);

function showToast(msg, ms = 2200) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), ms);
}

function setStatus(text, tone = "muted") {
  const el = $("run-status");
  el.textContent = text;
  el.className = `status-pill ${tone === "ok" ? "ok-text" : tone === "err" ? "err-text" : tone === "warn" ? "warn-text" : "muted"}`;
}

function persistState() {
  if (!api || !appState) return;
  appState.theme = theme;
  appState.layout_mode = layoutMode;
  appState.auto_run_mode = autoRunMode;
  appState.sidebar_visible = sidebarVisible;
  appState.bottom_visible = bottomVisible;
  appState.bottom_tab = activeBottomTab;
  appState.open_secondary_panels = [...openSecondary];
  appState.batch_glob = $("batch-glob").value.trim() || "*.html, *.htm, *.xhtml, *.xml";
  appState.batch_recursive = $("batch-recursive").checked;
  appState.batch_exclude = $("batch-exclude").value.trim();
  appState.open_source_tabs = groups.source.tabs.map((t) => t.path).filter(Boolean);
  appState.open_dsl_tabs = groups.dsl.tabs.map((t) => t.path).filter(Boolean);
  appState.active_source_tab = activeTab("source")?.path || "";
  appState.active_dsl_tab = activeTab("dsl")?.path || "";
  appState.run_config = appState.run_config || {};
  appState.run_config.selector = $("selector-input").value;
  api.save_state(appState);
}

function activeTab(pane) {
  const g = groups[pane];
  return g.tabs.find((t) => t.id === g.activeId) || null;
}

function activeGroupName() {
  return activePane === "source" ? "source" : "dsl";
}

function showWelcome() {
  $("welcome-view").classList.remove("hidden");
  $("editor-row").classList.add("hidden");
  renderWelcomeRecents();
}

function hideWelcome() {
  $("welcome-view").classList.add("hidden");
  $("editor-row").classList.remove("hidden");
}

function renderWelcomeRecents() {
  const wsEl = $("wel-workspaces");
  const fEl = $("wel-files");
  wsEl.innerHTML = "";
  fEl.innerHTML = "";
  const wss = (appState?.recent_workspaces || []).slice(0, 8);
  if (!wss.length) {
    wsEl.innerHTML = `<div class="muted xs">No recent workspaces yet.</div>`;
  } else {
    for (const p of wss) {
      const btn = document.createElement("button");
      btn.className = "recent-item";
      const parts = p.split(/[\\/]/);
      const name = parts[parts.length - 1] || p;
      btn.innerHTML = `<span class="bold xs">${esc(name)}</span><span class="sub">${esc(p)}</span>`;
      btn.onclick = () => openWorkspace(p);
      wsEl.appendChild(btn);
    }
  }
  const files = (appState?.recent_files || []).slice(0, 8);
  if (!files.length) {
    fEl.innerHTML = `<div class="muted xs">No recent files yet.</div>`;
  } else {
    for (const p of files) {
      const btn = document.createElement("button");
      btn.className = "recent-item";
      const parts = p.split(/[\\/]/);
      const name = parts[parts.length - 1] || p;
      btn.innerHTML = `<span class="bold xs">${esc(name)}</span><span class="sub">${esc(p)}</span>`;
      btn.onclick = () => openFileFromPath(p, null);
      fEl.appendChild(btn);
    }
  }
}

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function ensureBlankTabs() {
  if (!groups.source.tabs.length) {
    newTab("source", { title: "untitled.html", content: "", lang: "html", dirty: false });
  }
  if (!groups.dsl.tabs.length) {
    newTab("dsl", { title: "untitled.dsl", content: "", lang: "dsl", dirty: false });
  }
}

function newTab(pane, opts = {}) {
  const g = groups[pane];
  const cur = activeTab(pane);
  if (cur) cur.content = g.editor.getText();
  const id = `tab_${tabCounter++}`;
  const ext = pane === "dsl" ? ".dsl" : ".html";
  const tab = {
    id,
    title: opts.title || `untitled-${tabCounter - 1}${ext}`,
    path: opts.path || null,
    lang: opts.lang || (pane === "dsl" ? "dsl" : "html"),
    content: opts.content ?? "",
    dirty: Boolean(opts.dirty),
    isSample: Boolean(opts.isSample),
  };
  g.tabs.push(tab);
  activateTab(pane, id);
  return tab;
}

function activateTab(pane, id) {
  const g = groups[pane];
  const cur = activeTab(pane);
  if (cur && cur.id !== id) cur.content = g.editor.getText();
  g.activeId = id;
  const tab = activeTab(pane);
  if (tab) {
    g.editor.setLang(tab.lang);
    g.editor.setText(tab.content, { notify: false });
    if (pane === "dsl") {
      syncScrapers(tab.content);
      if (dslViewMode === "visual" && !visualSyncing) {
        visualBuilder.loadFromDsl(tab.content).then((rc) => updateVisualHint(rc));
      }
    } else {
      updateDomStats();
      if (tab.path) syncSampleIndex(tab.path);
    }
    if (pane === activePane) {
      $("status-file").textContent = tab.path || tab.title;
    }
  }
  renderTabs(pane);
}

function closeTab(pane, id) {
  const g = groups[pane];
  const targetId = id || g.activeId;
  const idx = g.tabs.findIndex((t) => t.id === targetId);
  if (idx < 0) return;
  g.tabs.splice(idx, 1);
  if (g.activeId === targetId) {
    const next = g.tabs[Math.min(idx, g.tabs.length - 1)];
    g.activeId = next ? next.id : null;
    if (next) activateTab(pane, next.id);
    else g.editor.setText("", { notify: false });
  }
  renderTabs(pane);
  persistState();
}

function renderTabs(pane) {
  const strip = $(pane === "source" ? "source-tabs" : "dsl-tabs");
  const g = groups[pane];
  strip.innerHTML = "";
  for (const t of g.tabs) {
    const pill = document.createElement("div");
    pill.className = `tab-pill${t.id === g.activeId ? " active" : ""}`;
    pill.innerHTML = `<span>${t.dirty ? "● " : ""}${esc(t.title)}</span><span class="tab-close" data-close="${t.id}">×</span>`;
    pill.onclick = (e) => {
      if (e.target.dataset.close) {
        e.stopPropagation();
        closeTab(pane, t.id);
      } else {
        activePane = pane;
        activateTab(pane, t.id);
      }
    };
    strip.appendChild(pill);
  }
}

async function openFileFromPath(filePath, targetPane = null, { isSample = false } = {}) {
  hideWelcome();
  const low = filePath.toLowerCase();
  if (/\.(warc|warc\.gz|warc\.zst|wacz)$/.test(low) && !targetPane) {
    openSecondaryPanel("warc");
    warcOpenArchive(filePath);
    return;
  }
  const pane = targetPane || (low.endsWith(".dsl") ? "dsl" : "source");
  const g = groups[pane];
  const existing = g.tabs.find((t) => t.path === filePath);
  if (existing) {
    activateTab(pane, existing.id);
    activePane = pane;
    return;
  }
  const res = await api.read_file(filePath, pane === "dsl" ? "dsl" : "html");
  if (!res.ok) {
    showToast(`Open failed: ${res.error}`);
    return;
  }
  appState.recent_files = res.recent_files || appState.recent_files;
  if (isSample) {
    const cur = activeTab(pane);
    if (cur && cur.isSample && !cur.dirty) {
      cur.title = res.name;
      cur.path = res.path;
      cur.lang = res.lang;
      cur.content = res.content;
      activateTab(pane, cur.id);
      activePane = pane;
      ensureBlankTabs();
      return;
    }
  }
  newTab(pane, {
    title: res.name,
    path: res.path,
    lang: res.lang,
    content: res.content,
    dirty: false,
    isSample,
  });
  activePane = pane;
  ensureBlankTabs();
}

async function saveActiveTab(pane = activeGroupName(), saveAs = false) {
  const g = groups[pane];
  const tab = activeTab(pane);
  if (!tab) return;
  const content = g.editor.getText();
  tab.content = content;
  let dest = tab.path;
  if (!dest || saveAs) {
    dest = await api.dialog_save_file(pane === "dsl" ? ".dsl" : ".html", tab.title);
    if (!dest) return;
  }
  const res = await api.write_file(dest, content);
  if (!res.ok) {
    showToast(`Save failed: ${res.error}`);
    return;
  }
  tab.path = res.path;
  tab.title = res.name;
  tab.lang = res.lang;
  tab.dirty = false;
  appState.recent_files = res.recent_files || appState.recent_files;
  renderTabs(pane);
  $("status-file").textContent = tab.path;
  showToast(`Saved ${tab.title}`);
  if (workspaceRoot) refreshExplorer();
  if (autoRunMode === "on_save" || autoRunMode === "live") {
    runPipeline();
  }
  persistState();
}

async function saveAllTabs() {
  if (activeTab("source")?.dirty) await saveActiveTab("source", false);
  if (activeTab("dsl")?.dirty) await saveActiveTab("dsl", false);
}

// ---------------------------------------------------------------- Explorer

async function openWorkspace(folderPath) {
  const res = await api.set_workspace(folderPath);
  if (!res.ok) {
    showToast(res.error || "Failed to open folder");
    return;
  }
  workspaceRoot = res.path;
  appState.last_workspace = res.path;
  appState.recent_workspaces = res.recent_workspaces || appState.recent_workspaces;
  $("exp-ws-name").textContent = res.name;
  hideWelcome();
  ensureBlankTabs();
  setBatchFolder(res.path, false);
  renderTree(res.entries);
  persistState();
}

async function refreshExplorer() {
  if (!workspaceRoot) return;
  const filter = $("exp-filter").value.trim();
  const res = await api.list_dir(workspaceRoot, filter);
  if (res.ok) renderTree(res.entries);
}

function renderTree(entries) {
  const tree = $("exp-tree");
  tree.innerHTML = "";
  const appendEntries = (list, depth) => {
    for (const e of list) {
      const row = document.createElement("div");
      row.className = `tree-row${selectedTreePath === e.path ? " selected" : ""}`;
      row.style.paddingLeft = `${8 + depth * 14}px`;
      const isOpen = expandedDirs.has(e.path);
      const icon = e.is_dir ? (isOpen ? "▾" : "▸") : ICON_MAP[e.kind] || "·";
      row.innerHTML = `<span class="tree-icon">${icon}</span><span>${esc(e.name)}</span>`;
      row.onclick = async () => {
        selectedTreePath = e.path;
        if (e.is_dir) {
          if (expandedDirs.has(e.path)) expandedDirs.delete(e.path);
          else expandedDirs.add(e.path);
          refreshExplorer();
        } else {
          tree.querySelectorAll(".tree-row").forEach((r) => r.classList.remove("selected"));
          row.classList.add("selected");
        }
      };
      row.ondblclick = () => {
        if (!e.is_dir) openFileFromPath(e.path, null);
      };
      row.oncontextmenu = (ev) => {
        ev.preventDefault();
        selectedTreePath = e.path;
        showExplorerContextMenu(ev.clientX, ev.clientY, e);
      };
      tree.appendChild(row);
      if (e.is_dir && (isOpen || (e.children && e.children.length))) {
        if (e.children) {
          appendEntries(e.children, depth + 1);
        } else {
          api.list_dir(e.path, $("exp-filter").value.trim()).then((sub) => {
            if (sub.ok && sub.entries.length) {
              const frag = document.createDocumentFragment();
              for (const se of sub.entries) {
                const sr = document.createElement("div");
                sr.className = "tree-row";
                sr.style.paddingLeft = `${8 + (depth + 1) * 14}px`;
                const sicon = se.is_dir ? "▸" : ICON_MAP[se.kind] || "·";
                sr.innerHTML = `<span class="tree-icon">${sicon}</span><span>${esc(se.name)}</span>`;
                sr.ondblclick = () => !se.is_dir && openFileFromPath(se.path, null);
                sr.onclick = () => {
                  if (se.is_dir) {
                    if (expandedDirs.has(se.path)) expandedDirs.delete(se.path);
                    else expandedDirs.add(se.path);
                    refreshExplorer();
                  }
                };
                sr.oncontextmenu = (ev) => {
                  ev.preventDefault();
                  showExplorerContextMenu(ev.clientX, ev.clientY, se);
                };
                frag.appendChild(sr);
              }
              row.after(frag);
            }
          });
        }
      }
    }
  };
  appendEntries(entries, 0);
}

function showExplorerContextMenu(x, y, entry) {
  const menu = $("context-menu");
  const parentDir = entry.is_dir ? entry.path : entry.path.replace(/[\\/][^\\/]+$/, "");
  const items = [
    !entry.is_dir && ["Open (Auto)", () => openFileFromPath(entry.path, null)],
    !entry.is_dir && ["Open in Source Pane", () => openFileFromPath(entry.path, "source")],
    !entry.is_dir && ["Open in DSL Pane", () => openFileFromPath(entry.path, "dsl")],
    "sep",
    ["Batch Run Here", () => {
      showBottomTab("batch");
      setBatchFolder(parentDir, parentDir !== workspaceRoot);
      runBatch();
    }],
    "sep",
    ["New File…", async () => {
      const name = prompt(`New file in ${parentDir}:`);
      if (!name) return;
      const res = await api.create_file(parentDir, name);
      if (res.ok) {
        refreshExplorer();
        openFileFromPath(res.path, null);
      } else showToast(res.error);
    }],
    ["New Folder…", async () => {
      const name = prompt(`New folder in ${parentDir}:`);
      if (!name) return;
      const res = await api.create_folder(parentDir, name);
      if (res.ok) refreshExplorer();
      else showToast(res.error);
    }],
    entry.path !== workspaceRoot && ["Rename…", async () => {
      const nn = prompt("New name:", entry.name);
      if (!nn || nn === entry.name) return;
      const res = await api.rename_entry(entry.path, nn);
      if (res.ok) refreshExplorer();
      else showToast(res.error);
    }],
    entry.path !== workspaceRoot && ["Delete", async () => {
      if (!confirm(`Delete '${entry.name}' permanently?`)) return;
      const res = await api.delete_entry(entry.path);
      if (res.ok) refreshExplorer();
      else showToast(res.error);
    }],
    "sep",
    ["Copy Path", () => navigator.clipboard?.writeText(entry.path)],
  ].filter(Boolean);

  menu.innerHTML = "";
  for (const it of items) {
    if (it === "sep") {
      const sep = document.createElement("div");
      sep.className = "menu-sep";
      menu.appendChild(sep);
    } else {
      const btn = document.createElement("button");
      btn.className = "menu-item";
      btn.textContent = it[0];
      btn.onclick = () => {
        menu.classList.add("hidden");
        it[1]();
      };
      menu.appendChild(btn);
    }
  }
  menu.style.left = `${Math.min(x, window.innerWidth - 190)}px`;
  menu.style.top = `${Math.min(y, window.innerHeight - 260)}px`;
  menu.classList.remove("hidden");
}

// ---------------------------------------------------------------- Run / Output / Panels

function snapshotConfig() {
  const cfg = appState.run_config || {};
  cfg.mode = $("mode-select").value;
  cfg.selector = $("selector-input").value;
  const sc = $("scraper-select").value;
  cfg.scraper_name = sc === "(all)" ? null : sc;
  return cfg;
}

async function runPipeline() {
  clearTimeout(liveRunTimer);
  const cfg = snapshotConfig();
  const dsl = groups.dsl.editor.getText();
  const html = groups.source.editor.getText();
  runSeq += 1;
  setStatus("Running…", "warn");
  await api.run_pipeline_async(runSeq, dsl, html, cfg);
}

function handlePipelineResult(payload) {
  if (payload.seq < runSeq) return;
  const r = payload.result;
  lastResult = r;
  renderOutputResult(r);
  renderProblems(r);
  renderMetrics(r);
  renderQuickJsResult(r);
  if (r.ok) setStatus(`OK · ${r.elapsed_ms.toFixed(2)} ms`, "ok");
  else setStatus(`Error · ${r.elapsed_ms.toFixed(2)} ms`, "err");
}

function renderOutputResult(r) {
  const summary = r.ok
    ? `OK · ${r.summary_label} · ${r.elapsed_ms.toFixed(2)} ms · ${r.output_text.length} bytes`
    : `ERROR · ${r.summary_label} · ${r.elapsed_ms.toFixed(2)} ms`;
  $("right-out-summary").textContent = summary;
  $("bot-out-summary").textContent = summary;
  rightOutEd.setText(r.output_text, { forcePlain: !r.ok });
  botOutEd.setText(r.output_text, { forcePlain: !r.ok });
}

function renderProblems(r) {
  const items = [...(r.errors || [])];
  if (!r.ok && r.error_message && !items.includes(r.error_message)) items.unshift(r.error_message);
  $("problems-title").textContent = `Problems (${items.length})`;
  const body = $("problems-body");
  if (!items.length) {
    body.innerHTML = `<div class="ok-text xs">✓ No errors or warnings reported by xsel2.</div>`;
    return;
  }
  body.innerHTML = items
    .map((m) => `<div class="card problem-row"><span class="err-text bold">✖</span><span>${esc(m)}</span></div>`)
    .join("");
}

function renderMetrics(r) {
  $("metrics-title").textContent = `Metrics · ${r.ok ? "OK" : "ERROR"} · ${r.elapsed_ms.toFixed(2)} ms`;
  const body = $("metrics-body");
  const entries = Object.entries(r.metrics || {});
  if (!entries.length) {
    body.innerHTML = `<div class="muted xs">No metrics collected for this run.</div>`;
    return;
  }
  const active = entries.filter(([, v]) => v).sort();
  const zero = entries.filter(([, v]) => !v).sort();
  const card = (title, rows, cls) => `
    <div class="card">
      <div class="bold xs ${cls}" style="margin-bottom:6px">${title} (${rows.length})</div>
      ${rows.map(([k, v]) => `<div class="metric-row"><span>${esc(k)}</span><span class="bold">${v}</span></div>`).join("")}
    </div>`;
  body.innerHTML = card("Active Counters", active, r.ok ? "ok-text" : "err-text") + card("Zero Counters", zero, "muted");
}

// ---------------------------------------------------------------- Sample cycling & HTML Tools

async function refreshSamples(folder) {
  if (!folder) return;
  const res = await api.discover_batch_files(
    folder,
    $("batch-glob").value.trim(),
    $("batch-recursive").checked,
    $("batch-exclude").value.trim()
  );
  sampleFiles = res.ok ? res.files : [];
  $("batch-match-count").textContent = `${sampleFiles.length} files`;
  const tab = activeTab("source");
  if (tab?.path) syncSampleIndex(tab.path);
  else {
    sampleIndex = -1;
    updateSampleUi();
  }
}

function syncSampleIndex(filePath) {
  const idx = sampleFiles.indexOf(filePath);
  if (idx >= 0) sampleIndex = idx;
  updateSampleUi();
}

function updateSampleUi() {
  const total = sampleFiles.length;
  $("btn-prev-sample").disabled = total === 0;
  $("btn-next-sample").disabled = total === 0;
  $("sample-count").textContent =
    total === 0 ? "0 / 0" : sampleIndex < 0 ? `— / ${total}` : `${sampleIndex + 1} / ${total}`;
}

async function stepSample(delta) {
  if (!sampleFiles.length) return;
  sampleIndex = sampleIndex < 0 ? (delta > 0 ? 0 : sampleFiles.length - 1) : (sampleIndex + delta + sampleFiles.length) % sampleFiles.length;
  updateSampleUi();
  await openFileFromPath(sampleFiles[sampleIndex], "source", { isSample: true });
  runPipeline();
}

async function updateDomStats() {
  const text = groups.source.editor.getText();
  const st = await api.get_html_stats(text);
  $("dom-stats").textContent = text ? `${st.size_label} · ${st.tags} tags · ${st.scripts} scripts` : "0 B";
}

async function syncScrapers(dslText) {
  const names = await api.extract_scrapers(dslText);
  const sel = $("scraper-select");
  const cur = appState?.run_config?.scraper_name || "(all)";
  const opts = names.length > 1 ? ["(all)", ...names] : names.length ? names : ["(all)"];
  sel.innerHTML = opts.map((o) => `<option value="${esc(o)}">${esc(o)}</option>`).join("");
  if (opts.includes(cur)) sel.value = cur;
  else if (names.length === 1) {
    sel.value = names[0];
    appState.run_config.scraper_name = names[0];
  } else sel.value = "(all)";
}

function syncModeUi() {
  const mode = $("mode-select").value;
  if (mode === "dsl") {
    $("scraper-wrap").classList.remove("hidden");
    $("selector-input").classList.add("hidden");
  } else {
    $("scraper-wrap").classList.add("hidden");
    $("selector-input").classList.remove("hidden");
  }
}

function scheduleLiveRun() {
  if (autoRunMode !== "live") return;
  clearTimeout(liveRunTimer);
  liveRunTimer = setTimeout(runPipeline, 400);
}

// ---------------------------------------------------------------- Batch

async function setBatchFolder(folder, isOverride = false) {
  if (!isOverride) batchWorkspaceFolder = folder;
  batchTargetFolder = folder;
  batchSubfolderOverride = isOverride;
  const name = folder ? folder.split(/[\\/]/).pop() || folder : "No folder";
  $("batch-folder-lbl").textContent = name;
  $("batch-folder-lbl").title = folder || "";
  $("btn-batch-use-ws").classList.toggle("hidden", !isOverride || !batchWorkspaceFolder);
  if (folder) await refreshSamples(folder);
}

async function runBatch() {
  if (!batchTargetFolder) {
    const picked = await api.dialog_open_folder();
    if (!picked) return;
    await setBatchFolder(picked, picked !== batchWorkspaceFolder);
  }
  lastBatchResults = [];
  batchRunning = true;
  renderBatchTable();
  $("batch-progress-bar").style.width = "0%";
  $("batch-status").textContent = "Running…";
  $("btn-batch-cancel").disabled = false;
  $("btn-batch-run").disabled = true;
  $("btn-batch-export").disabled = true;
  const res = await api.run_batch_async(
    batchTargetFolder,
    groups.dsl.editor.getText(),
    snapshotConfig(),
    $("batch-glob").value.trim(),
    $("batch-recursive").checked,
    $("batch-exclude").value.trim(),
    parseInt($("batch-threads").value || "4", 10)
  );
  if (!res.ok) {
    batchRunning = false;
    $("btn-batch-cancel").disabled = true;
    $("btn-batch-run").disabled = false;
    $("batch-status").textContent = res.error;
    showToast(res.error);
  }
}

function renderBatchTable() {
  const counts = { all: lastBatchResults.length, ok: 0, empty: 0, failed: 0 };
  for (const r of lastBatchResults) counts[r.status] = (counts[r.status] || 0) + 1;
  $("batch-pills").querySelectorAll(".pill").forEach((p) => {
    const f = p.dataset.filter;
    p.classList.toggle("active", f === batchFilter);
    const label = f === "all" ? "All" : f === "ok" ? "OK" : f === "empty" ? "Empty" : "Failed";
    p.textContent = `${label} (${counts[f] || 0})`;
  });
  const q = $("batch-search").value.trim().toLowerCase();
  const rows = lastBatchResults.filter(
    (r) => (batchFilter === "all" || r.status === batchFilter) && (!q || r.name.toLowerCase().includes(q))
  );
  const tbody = $("batch-tbody");
  tbody.innerHTML = "";
  for (const r of rows.slice(0, 1000)) {
    const tr = document.createElement("tr");
    const cls = r.status === "ok" ? "ok-text" : r.status === "empty" ? "warn-text" : "err-text";
    tr.innerHTML = `<td class="${cls} bold">${r.status.toUpperCase()}</td><td>${esc(r.name)}</td><td style="text-align:right">${r.elapsed_ms.toFixed(1)} ms</td><td>${esc(r.preview)}</td>`;
    tr.onclick = () => {
      tbody.querySelectorAll("tr").forEach((x) => x.classList.remove("selected"));
      tr.classList.add("selected");
      inspectBatchItem(r);
    };
    tbody.appendChild(tr);
  }
}

async function inspectBatchItem(item) {
  await openFileFromPath(item.path, "source", { isSample: true });
  const text = item.ok ? JSON.stringify(item.data, null, appState.run_config.compact ? 0 : 2) : item.error;
  const synthetic = {
    ok: item.ok,
    output_text: text,
    elapsed_ms: item.elapsed_ms,
    summary_label: `batch: ${item.name}`,
  };
  renderOutputResult(synthetic);
}

// ---------------------------------------------------------------- QuickJS

function renderQuickJsConfig() {
  const cfg = appState.run_config;
  const wrap = $("qjs-cfg");
  wrap.innerHTML = `
    <div class="qjs-form">
      <label class="muted bold xs">Error Policy</label>
      <select id="qjs-err" class="select xs"><option value="collect">collect</option><option value="log">log</option><option value="throw">throw</option></select>
      <label class="muted bold xs">Missing JS Access</label>
      <select id="qjs-miss" class="select xs"><option value="log">log</option><option value="throw">throw</option><option value="auto_stub">auto_stub</option></select>
      <label class="muted bold xs">JS Timeout (ms)</label>
      <input id="qjs-to" class="input xs" type="number" value="${cfg.js_timeout_ms ?? 5000}" />
      <label class="muted bold xs">JS Memory (MB)</label>
      <input id="qjs-mem" class="input xs" type="number" value="${cfg.js_memory_mb ?? 64}" />
      <label class="muted bold xs">Max Scan Bytes</label>
      <input id="qjs-scan" class="input xs" type="number" value="${cfg.max_scan_bytes ?? 0}" />
      <label class="muted bold xs">Max Digger Tokens</label>
      <input id="qjs-tok" class="input xs" type="number" value="${cfg.max_digger_tokens ?? 0}" />
      <label class="muted bold xs">JS Base URL</label>
      <input id="qjs-url" class="input xs" style="grid-column: span 3" value="${esc(cfg.js_url || "")}" placeholder="https://example.com/page" />
    </div>
    <div style="display:flex;gap:14px;margin-top:12px;flex-wrap:wrap">
      <label class="check-inline xs"><input id="qjs-dbg-chk" type="checkbox" ${cfg.js_debug_enabled ? "checked" : ""} /> JS Debug Trace</label>
      <label class="check-inline xs"><input id="qjs-shim-chk" type="checkbox" ${cfg.js_browser_shims ? "checked" : ""} /> Browser Shims</label>
      <label class="check-inline xs"><input id="qjs-strict" type="checkbox" ${cfg.strict_js ? "checked" : ""} /> Strict JS</label>
      <label class="check-inline xs"><input id="qjs-strict-e" type="checkbox" ${cfg.strict_eidos ? "checked" : ""} /> Strict Eidos</label>
      <label class="check-inline xs"><input id="qjs-metrics" type="checkbox" ${cfg.collect_metrics ? "checked" : ""} /> Collect Metrics</label>
    </div>
  `;
  $("qjs-err").value = cfg.error_policy || "collect";
  $("qjs-miss").value = cfg.missing_access_mode || "log";
  const apply = () => {
    cfg.error_policy = $("qjs-err").value;
    cfg.missing_access_mode = $("qjs-miss").value;
    cfg.js_timeout_ms = parseInt($("qjs-to").value || "0", 10);
    cfg.js_memory_mb = parseInt($("qjs-mem").value || "0", 10);
    cfg.max_scan_bytes = parseInt($("qjs-scan").value || "0", 10);
    cfg.max_digger_tokens = parseInt($("qjs-tok").value || "0", 10);
    cfg.js_url = $("qjs-url").value;
    cfg.js_debug_enabled = $("qjs-dbg-chk").checked;
    cfg.js_browser_shims = $("qjs-shim-chk").checked;
    cfg.strict_js = $("qjs-strict").checked;
    cfg.strict_eidos = $("qjs-strict-e").checked;
    cfg.collect_metrics = $("qjs-metrics").checked;
    persistState();
  };
  wrap.querySelectorAll("input, select").forEach((el) => (el.onchange = apply));
  renderQuickJsMocks();
}

function renderQuickJsMocks() {
  const cfg = appState.run_config;
  cfg.js_mocks = cfg.js_mocks || [];
  const wrap = $("qjs-mocks");
  wrap.innerHTML = `
    <div class="mock-add-bar">
      <select id="mk-kind" class="select xs"><option>value</option><option>fn</option><option>fetch</option><option>spy</option></select>
      <input id="mk-path" class="input xs mono" style="width:200px" placeholder="window.foo or URL pattern" />
      <input id="mk-val" class="input xs mono" style="flex:1" placeholder="JSON value / JS fn body / fetch body" />
      <button id="btn-add-mock" class="btn xs primary bold">Add Mock</button>
    </div>
    <div id="mk-list" class="scroll-body"></div>
  `;
  $("btn-add-mock").onclick = () => {
    const p = $("mk-path").value.trim();
    if (!p) return;
    cfg.js_mocks.push({ kind: $("mk-kind").value, path: p, value: $("mk-val").value, enabled: true });
    renderQuickJsMocks();
    persistState();
  };
  const list = $("mk-list");
  if (!cfg.js_mocks.length) {
    list.innerHTML = `<div class="muted xs">No QuickJS mocks or spies configured.</div>`;
    return;
  }
  cfg.js_mocks.forEach((m, idx) => {
    const row = document.createElement("div");
    row.className = "mock-row";
    row.innerHTML = `
      <label class="check-inline xs mono bold"><input type="checkbox" ${m.enabled ? "checked" : ""} /> ${esc(m.kind)}</label>
      <span class="mono xs">${esc(m.path)}</span>
      <span class="muted mono xs truncate" style="flex:1">${esc((m.value || "").slice(0, 80))}</span>
      <button class="icon-btn-flat" title="Remove">✕</button>
    `;
    row.querySelector("input").onchange = (e) => {
      m.enabled = e.target.checked;
      persistState();
    };
    row.querySelector("button").onclick = () => {
      cfg.js_mocks.splice(idx, 1);
      renderQuickJsMocks();
      persistState();
    };
    list.appendChild(row);
  });
}

function renderQuickJsResult(r) {
  qjsDbgEd.setText(
    r.js_debug_report
      ? JSON.stringify(r.js_debug_report, null, 2)
      : '{\n  "note": "Enable JS Debug Trace in Config & Limits to capture calls, DOM mutations, and console logs."\n}'
  );
  qjsShimEd.setText(r.js_shim_state ? JSON.stringify(r.js_shim_state, null, 2) : "{}");
  const needed = $("qjs-needed");
  const items = r.js_needed_mocks || [];
  if (!items.length) {
    needed.innerHTML = `<div class="muted xs">No missing JS mocks detected (enable JS Debug Trace to inspect).</div>`;
    return;
  }
  needed.innerHTML = "";
  for (const item of items) {
    const p = String(item.path || item.name || item);
    const row = document.createElement("div");
    row.className = "mock-row";
    row.innerHTML = `<span class="mono xs truncate" style="flex:1">${esc(JSON.stringify(item))}</span><button class="btn xs">Add Mock</button>`;
    row.querySelector("button").onclick = () => {
      appState.run_config.js_mocks.push({ kind: "value", path: p, value: "null", enabled: true });
      renderQuickJsMocks();
      persistState();
      showToast(`Added mock for ${p}`);
    };
    needed.appendChild(row);
  }
}

// ---------------------------------------------------------------- Trace / WARC / Eidos

const TRACE_KIND_META = {
  ScraperRun: { label: "run", cls: "run" },
  ExtractorPass: { label: "extractor", cls: "extractor" },
  FinalizePass: { label: "finalize", cls: "finalize" },
  NodeMatch: { label: "match", cls: "match" },
  StepExec: { label: "step", cls: "step" },
  Branch: { label: "branch", cls: "branch" },
  Guard: { label: "guard", cls: "guard" },
  Assertion: { label: "assert", cls: "guard" },
  Breakpoint: { label: "bp", cls: "err" },
  DebugPrint: { label: "debug", cls: "debug" },
};

function formatTraceNs(ns) {
  if (typeof ns !== "number" || ns < 0) return "0 µs";
  if (ns >= 1_000_000) return `${(ns / 1_000_000).toFixed(2)} ms`;
  return `${(ns / 1_000).toFixed(1)} µs`;
}

let lastTraceReport = null;
let lastTraceText = "";
let traceViewMode = "visual";
let traceFilterMode = "all"; // "all" | "diffs" | "errors" | "skips"
let traceSearchQuery = "";
let traceSelectedKey = null;
let traceNodeMap = new Map();

function truncateTraceVal(val, maxLen = 72) {
  let s;
  try {
    s = typeof val === "string" ? JSON.stringify(val) : JSON.stringify(val);
  } catch {
    s = String(val);
  }
  if (s === undefined) return "undefined";
  return s.length > maxLen ? `${s.slice(0, maxLen - 1)}…` : s;
}

function formatTraceJson(val) {
  try {
    return JSON.stringify(val, null, 2);
  } catch {
    return String(val);
  }
}

function traceNodeHasDiff(node) {
  const vd = node.values_diff;
  if (
    vd &&
    ((Array.isArray(vd.added) && vd.added.length > 0) ||
      (Array.isArray(vd.modified) && vd.modified.length > 0) ||
      (Array.isArray(vd.removed) && vd.removed.length > 0))
  ) {
    return true;
  }
  if (Array.isArray(node.dict_diff) && node.dict_diff.length > 0) return true;
  const sd = node.slots_diff;
  if (
    sd &&
    ((Array.isArray(sd.added) && sd.added.length > 0) ||
      (Array.isArray(sd.changed) && sd.changed.length > 0) ||
      (Array.isArray(sd.removed) && sd.removed.length > 0))
  ) {
    return true;
  }
  return false;
}

function traceNodeMatchesFilter(node, mode, query) {
  let okMode = true;
  if (mode === "diffs") okMode = traceNodeHasDiff(node);
  else if (mode === "errors") okMode = Boolean(node.error || node.aborted);
  else if (mode === "skips") okMode = Boolean(node.skipped);

  if (!okMode) return false;
  if (!query) return true;
  const q = query.toLowerCase();
  const hay = [
    node.kind,
    node.name,
    node.error,
    node.node?.tag,
    node.node?.id,
    node.node?.classes,
    node.node?.text_preview,
    node.loc?.label,
    ...(Array.isArray(node.dict_diff) ? node.dict_diff.map((d) => `${d.op} ${d.path} ${truncateTraceVal(d.new, 120)}`) : []),
    ...(node.values_diff?.added || []).map((v) => String(v)),
    ...(node.values_diff?.removed || []).map((v) => String(v)),
    ...(node.values_diff?.modified || []).map((m) => `${m.old} ${m.new}`),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return hay.includes(q);
}

function traceSubtreeHasMatch(node, mode, query) {
  if (traceNodeMatchesFilter(node, mode, query)) return true;
  if (Array.isArray(node.children)) {
    return node.children.some((c) => traceSubtreeHasMatch(c, mode, query));
  }
  return false;
}

function buildTraceNodeDiffChips(node, maxItems = 4) {
  const diffItems = [];
  if (node.values_diff) {
    const vd = node.values_diff;
    if (Array.isArray(vd.added) && vd.added.length) {
      const vals = vd.added.slice(0, maxItems).map((v) => truncateTraceVal(v, 48)).join(", ");
      const more = vd.added.length > maxItems ? `, +${vd.added.length - maxItems} more` : "";
      diffItems.push(
        `<span class="trace-diff-item trace-diff-item--add">+vals(${esc(vals + more)})</span>`
      );
    }
    if (Array.isArray(vd.modified) && vd.modified.length) {
      const vals = vd.modified
        .slice(0, maxItems)
        .map((m) => `${truncateTraceVal(m.old, 28)}→${truncateTraceVal(m.new, 28)}`)
        .join(", ");
      const more = vd.modified.length > maxItems ? `, +${vd.modified.length - maxItems} more` : "";
      diffItems.push(
        `<span class="trace-diff-item trace-diff-item--mod">~vals(${esc(vals + more)})</span>`
      );
    }
    if (Array.isArray(vd.removed) && vd.removed.length) {
      const vals = vd.removed.slice(0, maxItems).map((v) => truncateTraceVal(v, 48)).join(", ");
      const more = vd.removed.length > maxItems ? `, +${vd.removed.length - maxItems} more` : "";
      diffItems.push(
        `<span class="trace-diff-item trace-diff-item--rem">-vals(${esc(vals + more)})</span>`
      );
    }
    if (
      typeof vd.unchanged_count === "number" &&
      vd.unchanged_count > 0 &&
      !vd.added?.length &&
      !vd.modified?.length &&
      !vd.removed?.length
    ) {
      diffItems.push(
        `<span class="trace-diff-item trace-diff-item--muted">=${vd.unchanged_count} unchanged</span>`
      );
    }
  }
  if (Array.isArray(node.dict_diff) && node.dict_diff.length) {
    for (const d of node.dict_diff.slice(0, maxItems)) {
      const valPreview = d.new !== undefined && d.new !== null ? ` = ${truncateTraceVal(d.new, 42)}` : "";
      diffItems.push(
        `<span class="trace-diff-item trace-diff-item--dict">${esc(d.op)}:${esc(d.path)}${esc(valPreview)}</span>`
      );
    }
    if (node.dict_diff.length > maxItems) {
      diffItems.push(
        `<span class="trace-diff-item trace-diff-item--dict">+${node.dict_diff.length - maxItems} dict ops</span>`
      );
    }
  }
  if (node.slots_diff) {
    const sd = node.slots_diff;
    const slotItems = [
      ...(sd.added || []).map((k) => `+${k}`),
      ...(sd.changed || []).map((k) => `~${k}`),
      ...(sd.removed || []).map((k) => `-${k}`),
    ];
    if (slotItems.length) {
      diffItems.push(
        `<span class="trace-diff-item trace-diff-item--slots">slots(${esc(slotItems.join(", "))})</span>`
      );
    }
  }
  return diffItems;
}

function renderTraceNode(node, depth = 0, totalNs = 0, pathKey = "0") {
  if (traceFilterMode !== "all" || traceSearchQuery) {
    if (!traceSubtreeHasMatch(node, traceFilterMode, traceSearchQuery)) {
      return "";
    }
  }
  const key = node.seq !== undefined ? `seq:${node.seq}` : pathKey;
  traceNodeMap.set(key, node);

  const hasChildren = Array.isArray(node.children) && node.children.length > 0;
  const kindInfo = TRACE_KIND_META[node.kind] || {
    label: String(node.kind || "step").toLowerCase(),
    cls: "step",
  };
  const showName =
    node.name && !(node.kind === "ScraperRun" && node.name === "ScraperRun");
  const locText =
    node.loc && typeof node.loc.line === "number" && node.loc.line > 0
      ? `${node.loc.line}:${node.loc.column ?? 1}`
      : "";
  const nodeBadge =
    node.node && node.node.valid
      ? `<${node.node.tag}${node.node.id ? `#${node.node.id}` : ""}${
          node.node.classes
            ? `.${String(node.node.classes).trim().split(/\s+/).join(".")}`
            : ""
        }>`
      : "";
  const textPreview =
    node.node && node.node.valid && node.node.text_preview
      ? truncateTraceVal(String(node.node.text_preview).replace(/\s+/g, " ").trim(), 36)
      : "";
  const childCountBadge =
    node.node && node.node.valid && typeof node.node.child_count === "number" && node.node.child_count > 0
      ? `${node.node.child_count}ch`
      : "";

  const durNs = typeof node.duration_ns === "number" && node.duration_ns >= 0 ? node.duration_ns : 0;
  const pct = totalNs > 0 ? Math.min(100, (durNs / totalNs) * 100) : 0;
  const pctClass = pct >= 40 ? "hot" : pct >= 15 ? "warm" : "";

  const diffItems = buildTraceNodeDiffChips(node);

  const statusBadges = [
    node.error ? `<span class="trace-err">${esc(node.error)}</span>` : "",
    node.skipped ? '<span class="trace-skip">SKIPPED</span>' : "",
    node.aborted ? '<span class="trace-err">ABORTED</span>' : "",
  ]
    .filter(Boolean)
    .join("");

  const caret = hasChildren
    ? '<span class="trace-caret" aria-hidden="true"></span>'
    : '<span class="trace-caret trace-caret--leaf" aria-hidden="true"></span>';

  const seqBadge =
    typeof node.seq === "number" ? `<span class="trace-seq">#${node.seq}</span>` : "";

  const locHtml = locText
    ? `<button type="button" class="trace-loc trace-loc-btn" data-trace-line="${node.loc.line}" data-trace-col="${node.loc.column ?? 1}" title="Jump to DSL line ${node.loc.line}, col ${node.loc.column ?? 1}">@${esc(locText)}</button>`
    : "";

  const isSelected = traceSelectedKey === key;

  const header = `
    <div class="trace-row${isSelected ? " selected" : ""}" data-trace-key="${esc(key)}">
      ${caret}
      ${seqBadge}
      <span class="trace-kind trace-kind--${esc(kindInfo.cls)}">${esc(kindInfo.label)}</span>
      ${showName ? `<code class="trace-name">${esc(node.name)}</code>` : ""}
      ${locHtml}
      ${nodeBadge ? `<span class="trace-node">${esc(nodeBadge)}</span>` : ""}
      ${childCountBadge ? `<span class="trace-meta-pill">${esc(childCountBadge)}</span>` : ""}
      ${textPreview && textPreview !== '""' ? `<span class="trace-preview" title="${esc(node.node.text_preview)}">${esc(textPreview)}</span>` : ""}
      ${statusBadges}
      <span class="trace-dur-wrap" title="${pct.toFixed(1)}% of total (${durNs} ns)">
        <span class="trace-dur-bar"><span class="trace-dur-fill ${pctClass}" style="width:${pct.toFixed(1)}%"></span></span>
        <span class="trace-dur">${formatTraceNs(durNs)}</span>
      </span>
    </div>
    ${diffItems.length ? `<div class="trace-diff">${diffItems.join("")}</div>` : ""}
  `;

  if (hasChildren) {
    const forceOpen = traceFilterMode !== "all" || Boolean(traceSearchQuery);
    const openAttr = forceOpen || depth < 4 ? " open" : "";
    const renderedChildren = node.children
      .map((c, idx) => renderTraceNode(c, depth + 1, totalNs, `${pathKey}.${idx}`))
      .join("");
    return `<details class="trace-branch"${openAttr}>
      <summary>${header}</summary>
      <div class="trace-children">${renderedChildren}</div>
    </details>`;
  }
  return `<div class="trace-leaf">${header}</div>`;
}

function renderTraceInspector(node) {
  const pane = $("trace-inspector");
  if (!pane) return;
  if (!node) {
    pane.innerHTML = `<div class="trace-inspector-empty muted xs">Select any step in the trace tree to inspect full DOM context, values/dict/slots diffs, timing, and raw JSON.</div>`;
    return;
  }

  const totalNs = lastTraceReport?.total_duration_ns || lastTraceReport?.root?.duration_ns || 0;
  const durNs = typeof node.duration_ns === "number" ? node.duration_ns : 0;
  const pct = totalNs > 0 ? ((durNs / totalNs) * 100).toFixed(1) : "0.0";
  const kindInfo = TRACE_KIND_META[node.kind] || {
    label: String(node.kind || "step").toLowerCase(),
    cls: "step",
  };

  const sections = [];

  // Header
  const badges = [
    typeof node.seq === "number" ? `<span class="trace-seq">#${node.seq}</span>` : "",
    `<span class="trace-kind trace-kind--${esc(kindInfo.cls)}">${esc(kindInfo.label)}</span>`,
    node.skipped ? '<span class="trace-skip">SKIPPED</span>' : "",
    node.aborted ? '<span class="trace-err">ABORTED</span>' : "",
  ]
    .filter(Boolean)
    .join("");

  sections.push(`
    <div class="trace-insp-head">
      <div class="trace-insp-title-row">
        ${badges}
        <code class="trace-insp-name">${esc(node.name || node.kind || "node")}</code>
      </div>
      <div class="trace-insp-meta muted xs mono">
        ${formatTraceNs(durNs)} (${pct}% of total · ${durNs.toLocaleString()} ns)
        ${Array.isArray(node.children) ? ` · ${node.children.length} children` : ""}
      </div>
    </div>
  `);

  // Error block
  if (node.error) {
    sections.push(`
      <div class="trace-insp-sec">
        <div class="trace-insp-label">ERROR</div>
        <div class="trace-error-box err-text xs mono">${esc(node.error)}</div>
      </div>
    `);
  }

  // Location block
  if (node.loc && (node.loc.line > 0 || node.loc.file || node.loc.label)) {
    const locLine = node.loc.line ?? 0;
    const locCol = node.loc.column ?? 1;
    sections.push(`
      <div class="trace-insp-sec">
        <div class="trace-insp-label-row">
          <span class="trace-insp-label">SOURCE LOCATION</span>
          ${locLine > 0 ? `<button type="button" class="btn xs" data-trace-line="${locLine}" data-trace-col="${locCol}">Jump to DSL</button>` : ""}
        </div>
        <div class="trace-insp-kv mono xs">
          ${node.loc.file ? `<div><span class="muted">file:</span> ${esc(node.loc.file)}</div>` : ""}
          ${locLine > 0 ? `<div><span class="muted">pos:</span> line ${locLine}, col ${locCol}</div>` : ""}
          ${node.loc.label ? `<div><span class="muted">label:</span> ${esc(node.loc.label)}</div>` : ""}
        </div>
      </div>
    `);
  }

  // DOM Node block
  if (node.node && node.node.valid) {
    const n = node.node;
    const selector = `${n.tag || ""}${n.id ? `#${n.id}` : ""}${
      n.classes ? `.${String(n.classes).trim().split(/\s+/).join(".")}` : ""
    }`;
    const attrsHtml =
      n.attrs && typeof n.attrs === "object" && Object.keys(n.attrs).length
        ? `<div class="trace-insp-attrs">${Object.entries(n.attrs)
            .map(([k, v]) => `<div><span class="muted">${esc(k)}=</span><span class="trace-val-str">${esc(JSON.stringify(v))}</span></div>`)
            .join("")}</div>`
        : "";
    sections.push(`
      <div class="trace-insp-sec">
        <div class="trace-insp-label">DOM NODE</div>
        <div class="trace-insp-kv mono xs">
          <div><span class="muted">element:</span> <span class="trace-node">&lt;${esc(selector)}&gt;</span></div>
          ${typeof n.child_count === "number" ? `<div><span class="muted">children:</span> ${n.child_count}</div>` : ""}
          ${n.text_preview ? `<div class="trace-insp-pre-wrap"><span class="muted">text:</span> <pre class="trace-insp-pre">${esc(n.text_preview)}</pre></div>` : ""}
          ${attrsHtml}
        </div>
      </div>
    `);
  }

  // Values Diff
  if (node.values_diff) {
    const vd = node.values_diff;
    const rows = [];
    if (Array.isArray(vd.added) && vd.added.length) {
      rows.push(`<div class="trace-insp-diff-block"><span class="trace-diff-item trace-diff-item--add">+ added (${vd.added.length})</span><pre class="trace-insp-pre">${esc(formatTraceJson(vd.added))}</pre></div>`);
    }
    if (Array.isArray(vd.modified) && vd.modified.length) {
      rows.push(
        `<div class="trace-insp-diff-block"><span class="trace-diff-item trace-diff-item--mod">~ modified (${vd.modified.length})</span>` +
          vd.modified
            .map(
              (m) =>
                `<div class="trace-mod-pair mono xs"><pre class="trace-insp-pre trace-mod-old">${esc(formatTraceJson(m.old))}</pre><span class="muted">→</span><pre class="trace-insp-pre trace-mod-new">${esc(formatTraceJson(m.new))}</pre></div>`
            )
            .join("") +
          `</div>`
      );
    }
    if (Array.isArray(vd.removed) && vd.removed.length) {
      rows.push(`<div class="trace-insp-diff-block"><span class="trace-diff-item trace-diff-item--rem">- removed (${vd.removed.length})</span><pre class="trace-insp-pre">${esc(formatTraceJson(vd.removed))}</pre></div>`);
    }
    if (typeof vd.unchanged_count === "number") {
      rows.push(`<div class="muted xs mono">unchanged_count: ${vd.unchanged_count}</div>`);
    }
    sections.push(`
      <div class="trace-insp-sec">
        <div class="trace-insp-label">VALUES DIFF</div>
        ${rows.join("") || '<div class="muted xs">No value changes</div>'}
      </div>
    `);
  }

  // Dict Diff
  if (Array.isArray(node.dict_diff) && node.dict_diff.length) {
    const cards = node.dict_diff
      .map(
        (d) => `
      <div class="trace-dict-card">
        <div class="trace-dict-card-head mono xs">
          <span class="trace-diff-item trace-diff-item--dict">${esc(d.op || "set")}</span>
          <span class="bold">${esc(d.path || "<root>")}</span>
        </div>
        ${d.old !== undefined && d.old !== null ? `<div class="trace-dict-kv"><span class="muted xs">old</span><pre class="trace-insp-pre trace-mod-old">${esc(formatTraceJson(d.old))}</pre></div>` : ""}
        <div class="trace-dict-kv"><span class="muted xs">new</span><pre class="trace-insp-pre trace-mod-new">${esc(formatTraceJson(d.new))}</pre></div>
      </div>`
      )
      .join("");
    sections.push(`
      <div class="trace-insp-sec">
        <div class="trace-insp-label">DICT DIFF (${node.dict_diff.length})</div>
        ${cards}
      </div>
    `);
  }

  // Slots Diff
  if (node.slots_diff) {
    sections.push(`
      <div class="trace-insp-sec">
        <div class="trace-insp-label">SLOTS DIFF</div>
        <pre class="trace-insp-pre">${esc(formatTraceJson(node.slots_diff))}</pre>
      </div>
    `);
  }

  // Extra metadata keys (anything not already rendered)
  const knownKeys = new Set([
    "seq",
    "kind",
    "name",
    "duration_ns",
    "loc",
    "node",
    "values_diff",
    "dict_diff",
    "slots_diff",
    "error",
    "skipped",
    "aborted",
    "children",
  ]);
  const extras = Object.fromEntries(
    Object.entries(node).filter(([k]) => !knownKeys.has(k))
  );
  if (Object.keys(extras).length > 0) {
    sections.push(`
      <div class="trace-insp-sec">
        <div class="trace-insp-label">EXTRA FIELDS</div>
        <pre class="trace-insp-pre">${esc(formatTraceJson(extras))}</pre>
      </div>
    `);
  }

  // Raw JSON (excluding children to keep readable)
  const rawCopy = { ...node };
  if (Array.isArray(rawCopy.children)) {
    rawCopy.children = `[${rawCopy.children.length} child nodes omitted]`;
  }
  sections.push(`
    <details class="trace-insp-raw">
      <summary class="trace-insp-label" style="cursor:pointer">RAW NODE JSON</summary>
      <pre class="trace-insp-pre">${esc(formatTraceJson(rawCopy))}</pre>
    </details>
  `);

  pane.innerHTML = sections.join("");
}

function renderTraceTreeOnly() {
  const treeHost = $("trace-tree-host");
  if (!treeHost || !lastTraceReport?.root) return;
  traceNodeMap = new Map();
  const totalNs = lastTraceReport.total_duration_ns || lastTraceReport.root.duration_ns || 0;
  const html = renderTraceNode(lastTraceReport.root, 0, totalNs, "0");
  treeHost.innerHTML = html || '<p class="trace-empty">No trace steps match the current filter.</p>';
}

function renderTraceVisual(trace) {
  const host = $("trace-visual-host");
  if (!host) return;
  if (!trace || !trace.root) {
    host.innerHTML =
      '<p class="trace-empty" style="padding:12px">Click <strong>Capture Trace</strong> to inspect per-step execution.</p>';
    return;
  }
  const summary = [
    typeof trace.total_steps === "number" ? `${trace.total_steps} steps` : null,
    typeof trace.total_extractors === "number"
      ? `${trace.total_extractors} extractors`
      : null,
    typeof trace.total_skips === "number" && trace.total_skips > 0
      ? `${trace.total_skips} skipped`
      : null,
    typeof trace.total_aborts === "number" && trace.total_aborts > 0
      ? `${trace.total_aborts} aborted`
      : null,
    typeof trace.total_errors === "number" && trace.total_errors > 0
      ? `${trace.total_errors} errors`
      : null,
    typeof trace.dropped_nodes === "number" && trace.dropped_nodes > 0
      ? `${trace.dropped_nodes} dropped`
      : null,
    typeof trace.total_duration_ns === "number"
      ? formatTraceNs(trace.total_duration_ns)
      : null,
  ]
    .filter(Boolean)
    .join(" · ");

  host.innerHTML = `
    <div class="trace-toolbar">
      <span class="trace-summary-stats">${esc(summary)}</span>
      <div class="pill-group" id="trace-filter-pills">
        <button type="button" class="pill${traceFilterMode === "all" ? " active" : ""}" data-trace-filter="all">All</button>
        <button type="button" class="pill${traceFilterMode === "diffs" ? " active" : ""}" data-trace-filter="diffs">Diffs</button>
        <button type="button" class="pill${traceFilterMode === "errors" ? " active" : ""}" data-trace-filter="errors">Errors</button>
        <button type="button" class="pill${traceFilterMode === "skips" ? " active" : ""}" data-trace-filter="skips">Skips</button>
      </div>
      <input id="trace-search" class="input xs trace-search" type="text" placeholder="Filter step, tag, diff…" value="${esc(traceSearchQuery)}" />
      <div class="trace-actions">
        <button type="button" class="btn xs" data-trace-action="expand">Expand all</button>
        <button type="button" class="btn xs" data-trace-action="collapse">Collapse all</button>
      </div>
    </div>
    <div class="trace-split">
      <div id="trace-tree-host" class="trace-tree"></div>
      <aside id="trace-inspector" class="trace-inspector"></aside>
    </div>
  `;

  renderTraceTreeOnly();

  // Preserve or select first node
  const selectedNode = (traceSelectedKey && traceNodeMap.get(traceSelectedKey)) || trace.root;
  traceSelectedKey =
    selectedNode.seq !== undefined ? `seq:${selectedNode.seq}` : "0";
  const rowEl = $("trace-tree-host").querySelector(
    `[data-trace-key="${CSS.escape(traceSelectedKey)}"]`
  );
  if (rowEl) rowEl.classList.add("selected");
  renderTraceInspector(selectedNode);

  $("trace-search").addEventListener("input", (e) => {
    traceSearchQuery = e.target.value.trim();
    renderTraceTreeOnly();
  });
}

function setTraceViewMode(mode) {
  traceViewMode = mode === "json" ? "json" : "visual";
  const visHost = $("trace-visual-host");
  const jsonHost = $("trace-ed-host");
  const btnVis = $("btn-trace-visual");
  const btnJson = $("btn-trace-json");
  if (visHost) visHost.classList.toggle("hidden", traceViewMode !== "visual");
  if (jsonHost) jsonHost.classList.toggle("hidden", traceViewMode !== "json");
  if (btnVis) btnVis.classList.toggle("active", traceViewMode === "visual");
  if (btnJson) btnJson.classList.toggle("active", traceViewMode === "json");
}

function initTracePanel() {
  const host = $("panel-trace");
  if (!features.has_debug_trace) {
    host.innerHTML = `<div class="scroll-body"><div class="card">
      <div class="bold" style="margin-bottom:6px">Step-by-Step Debugger (DebugSession) Not Bundled</div>
      <div class="muted xs">The installed xsel2 wheel (v${esc(features.version)}, ${esc(features.dom_backend)}) does not include <code>_scraperpy_debug.DebugSession</code> (HAS_DEBUG_TRACE = False).</div>
    </div></div>`;
    return;
  }
  host.innerHTML = `
    <div class="sub-bar">
      <div class="sub-left">
        <span class="muted bold xs">DebugSession Step Trace</span>
        <div class="segmented">
          <button id="btn-trace-visual" class="seg active" type="button">Visual</button>
          <button id="btn-trace-json" class="seg" type="button">JSON</button>
        </div>
      </div>
      <div class="sub-right">
        <button id="btn-trace-copy" class="btn xs" type="button" disabled>Copy JSON</button>
        <button id="btn-run-trace" class="btn xs primary bold" type="button">Capture Trace</button>
      </div>
    </div>
    <div id="trace-visual-host" class="trace-visual">
      <p class="trace-empty" style="padding:12px">Click <strong>Capture Trace</strong> to inspect per-step execution.</p>
    </div>
    <div id="trace-ed-host" class="editor-host hidden"></div>
  `;
  traceEd = new CodeEditor($("trace-ed-host"), { lang: "json", theme, palettes, readOnly: true });

  $("btn-trace-visual").onclick = () => setTraceViewMode("visual");
  $("btn-trace-json").onclick = () => setTraceViewMode("json");

  $("btn-trace-copy").onclick = async () => {
    if (!lastTraceText) return;
    try {
      await navigator.clipboard.writeText(lastTraceText);
      showToast("Trace JSON copied");
    } catch {
      showToast("Copy failed");
    }
  };

  $("trace-visual-host").addEventListener("click", (e) => {
    const target = e.target instanceof Element ? e.target : null;
    if (!target) return;

    // Jump to DSL line/col
    const locBtn = target.closest("[data-trace-line]");
    if (locBtn) {
      e.preventDefault();
      e.stopPropagation();
      const ln = Number(locBtn.getAttribute("data-trace-line"));
      const col = Number(locBtn.getAttribute("data-trace-col") || 1);
      if (dslViewMode !== "code") setDslViewMode("code");
      groups.dsl.editor.gotoLine(ln, col);
      return;
    }

    // Expand / collapse all
    const actionBtn = target.closest("[data-trace-action]");
    if (actionBtn) {
      const expand = actionBtn.getAttribute("data-trace-action") === "expand";
      $("trace-visual-host")
        .querySelectorAll("details.trace-branch")
        .forEach((el) => {
          el.open = expand;
        });
      return;
    }

    // Filter pills
    const filterBtn = target.closest("[data-trace-filter]");
    if (filterBtn) {
      traceFilterMode = filterBtn.getAttribute("data-trace-filter") || "all";
      $("trace-visual-host")
        .querySelectorAll("[data-trace-filter]")
        .forEach((el) => {
          el.classList.toggle("active", el === filterBtn);
        });
      renderTraceTreeOnly();
      return;
    }

    // Select node row for inspector
    const row = target.closest("[data-trace-key]");
    if (row) {
      const key = row.getAttribute("data-trace-key");
      const node = traceNodeMap.get(key);
      if (node) {
        traceSelectedKey = key;
        $("trace-tree-host")
          ?.querySelectorAll(".trace-row.selected")
          .forEach((el) => el.classList.remove("selected"));
        row.classList.add("selected");
        renderTraceInspector(node);
      }
    }
  });

  $("btn-run-trace").onclick = async () => {
    const res = await api.run_trace(
      groups.dsl.editor.getText(),
      groups.source.editor.getText(),
      snapshotConfig().scraper_name
    );
    if (res.ok) {
      lastTraceText = res.text || "";
      try {
        lastTraceReport = res.report || (res.text ? JSON.parse(res.text) : null);
      } catch {
        lastTraceReport = null;
      }
      traceSelectedKey = null;
      renderTraceVisual(lastTraceReport);
      traceEd.setText(lastTraceText, { forcePlain: false });
      $("btn-trace-copy").disabled = !lastTraceText;
      if (!lastTraceReport?.root) {
        setTraceViewMode("json");
      }
    } else {
      lastTraceReport = null;
      lastTraceText = res.error || "Trace capture failed.";
      $("trace-visual-host").innerHTML = `<div class="trace-error-box err-text xs mono" style="margin:10px">${esc(lastTraceText)}</div>`;
      traceEd.setText(lastTraceText, { forcePlain: true });
      $("btn-trace-copy").disabled = true;
    }
  };
}

let warcArchivePath = "";
let warcPackFiles = [];
function initWarcPanel() {
  const host = $("panel-warc");
  if (!features.has_warc) {
    host.innerHTML = `<div class="scroll-body muted xs">WARC/WACZ support is not available in this xsel2 build.</div>`;
    return;
  }
  host.innerHTML = `
    <div class="sub-bar">
      <div class="sub-left">
        <button id="btn-warc-open" class="btn xs">Open Archive…</button>
        <span id="warc-path-lbl" class="muted xs mono">No archive loaded</span>
        <input id="warc-type" class="input xs" style="width:110px" value="response,resource" placeholder="Types" />
        <input id="warc-status" class="input xs" style="width:58px" value="2xx" placeholder="Status" />
        <input id="warc-host" class="input xs" style="width:110px" placeholder="Host filter" />
        <input id="warc-max" class="input xs" style="width:54px" value="100" type="number" />
        <button id="btn-warc-filter" class="btn xs">Filter</button>
      </div>
      <div class="sub-right">
        <button id="btn-warc-pack" class="btn xs">Pack Files…</button>
        <button id="btn-warc-scrape" class="btn xs primary bold">Scrape Archive</button>
      </div>
    </div>
    <div class="split-2">
      <div id="warc-list" class="scroll-body mono xs" style="border:1px solid var(--border);border-radius:4px"></div>
      <div id="warc-out-host" class="editor-host"></div>
    </div>
  `;
  warcOutEd = new CodeEditor($("warc-out-host"), { lang: "json", theme, palettes, readOnly: true });
  $("btn-warc-open").onclick = async () => {
    const p = await api.dialog_open_file(["WARC and WACZ (*.warc;*.warc.gz;*.warc.zst;*.wacz)", "All files (*.*)"]);
    if (p) warcOpenArchive(p);
  };
  $("btn-warc-filter").onclick = () => warcListRecords();
  $("btn-warc-scrape").onclick = () => {
    if (!warcArchivePath) return;
    api.scrape_warc_async(
      warcArchivePath,
      groups.dsl.editor.getText(),
      snapshotConfig(),
      $("warc-type").value,
      $("warc-status").value,
      $("warc-host").value,
      parseInt($("warc-max").value || "100", 10)
    );
  };
  $("btn-warc-pack").onclick = async () => {
    warcPackFiles = await api.dialog_open_files();
    if (!warcPackFiles.length) return;
    const dest = await api.dialog_save_file(".warc.gz", "archive.warc.gz");
    if (!dest) return;
    const res = await api.pack_warc(dest, warcPackFiles, "https://local.archive/", true);
    showToast(res.ok ? `Packed ${res.count} records` : res.error);
  };
}

function warcOpenArchive(p) {
  warcArchivePath = p;
  const lbl = $("warc-path-lbl");
  if (lbl) lbl.textContent = p.split(/[\\/]/).pop();
  warcListRecords();
}

async function warcListRecords() {
  if (!warcArchivePath) return;
  const res = await api.list_warc(
    warcArchivePath,
    $("warc-type").value,
    $("warc-status").value,
    $("warc-host").value,
    parseInt($("warc-max").value || "100", 10)
  );
  const list = $("warc-list");
  if (!res.ok) {
    warcOutEd.setText(res.error, { forcePlain: true });
    return;
  }
  list.innerHTML = "";
  for (const r of res.records) {
    const row = document.createElement("div");
    row.className = "tree-row";
    row.textContent = `[${r.index}] ${r.status || "---"} ${r.warc_type} ${r.url}`;
    row.ondblclick = async () => {
      const rec = await api.read_warc_record(warcArchivePath, r.index, $("warc-type").value, $("warc-status").value, $("warc-host").value);
      if (rec.ok) {
        hideWelcome();
        newTab("source", { title: (rec.url.split("/").pop() || "warc.html").slice(0, 28), content: rec.text, lang: "html" });
      }
    };
    list.appendChild(row);
  }
}

function initEidosPanel() {
  const host = $("panel-eidos");
  if (!features.has_eidos) {
    host.innerHTML = `<div class="scroll-body muted xs">Eidos support is not available in this xsel2 build.</div>`;
    return;
  }
  host.innerHTML = `
    <div class="sub-bar">
      <div class="sub-left">
        <select id="eidos-op" class="select xs"><option>fit</option><option>extract</option><option>distill</option></select>
        <select id="eidos-mode" class="select xs"><option>auto</option><option>list</option><option>kv</option></select>
        <select id="eidos-fmt" class="select xs"><option>html</option><option>json</option></select>
        <label class="check-inline xs"><input id="eidos-strict" type="checkbox" /> Strict</label>
        <span id="eidos-status" class="muted xs"></span>
      </div>
      <div class="sub-right">
        <button id="btn-eidos-run" class="btn xs primary bold">Run Eidos</button>
      </div>
    </div>
    <div class="split-2">
      <div style="display:flex;flex-direction:column;min-height:0">
        <div class="sub-tabs" id="eidos-subtabs">
          <button class="sub-tab active" data-etab="model">Model JSON</button>
          <button class="sub-tab" data-etab="ctx">RuntimeContext</button>
        </div>
        <div id="eidos-model-host" class="editor-host"></div>
        <div id="eidos-ctx-host" class="editor-host hidden"></div>
      </div>
      <div id="eidos-out-host" class="editor-host"></div>
    </div>
  `;
  eidosModelEd = new CodeEditor($("eidos-model-host"), { lang: "json", theme, palettes });
  eidosCtxEd = new CodeEditor($("eidos-ctx-host"), {
    lang: "json",
    theme,
    palettes,
    value: appState.eidos_context_json || "",
    onChange: (t) => (appState.eidos_context_json = t),
  });
  eidosOutEd = new CodeEditor($("eidos-out-host"), { lang: "json", theme, palettes, readOnly: true });
  $("eidos-subtabs").querySelectorAll(".sub-tab").forEach((b) => {
    b.onclick = () => {
      $("eidos-subtabs").querySelectorAll(".sub-tab").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      $("eidos-model-host").classList.toggle("hidden", b.dataset.etab !== "model");
      $("eidos-ctx-host").classList.toggle("hidden", b.dataset.etab !== "ctx");
    };
  });
  $("btn-eidos-run").onclick = () => {
    $("eidos-status").textContent = "Running…";
    api.run_eidos_async(
      $("eidos-op").value,
      groups.source.editor.getText(),
      $("eidos-mode").value,
      $("eidos-strict").checked,
      eidosCtxEd.getText(),
      eidosModelEd.getText(),
      $("eidos-fmt").value
    );
  };
}

// ---------------------------------------------------------------- Layout / Tabs / Theme

function applyLayoutMode(mode) {
  layoutMode = mode;
  $("btn-toggle-layout").textContent = mode === "three_col" ? "◫ 3-Col" : "⬓ 2-Col";
  const showRight = mode === "three_col";
  $("right-output-pane").classList.toggle("hidden", !showRight);
  $("split-output").classList.toggle("hidden", !showRight);
  if (mode === "three_col" && activeBottomTab === "output") activeBottomTab = "batch";
  if (mode === "bottom_output") activeBottomTab = "output";
  renderBottomTabs();
  selectBottomTab(activeBottomTab);
  persistState();
}

function renderBottomTabs() {
  const wrap = $("bottom-tabs");
  wrap.innerHTML = "";
  const tabs = [];
  if (layoutMode === "bottom_output") tabs.push(["output", "Output"]);
  tabs.push(...PRIMARY_TABS);
  const secMap = Object.fromEntries(SECONDARY_TABS);
  for (const tid of openSecondary) {
    if (secMap[tid]) tabs.push([tid, secMap[tid]]);
  }
  const secIds = new Set(SECONDARY_TABS.map(([id]) => id));
  for (const [tid, label] of tabs) {
    const bw = document.createElement("div");
    bw.className = "btab-wrap";
    const b = document.createElement("button");
    b.className = `btab${tid === activeBottomTab ? " active" : ""}`;
    b.textContent = label;
    b.onclick = () => selectBottomTab(tid);
    bw.appendChild(b);
    if (secIds.has(tid)) {
      const x = document.createElement("button");
      x.className = "icon-btn-flat";
      x.textContent = "×";
      x.style.fontSize = "11px";
      x.onclick = () => closeSecondaryPanel(tid);
      bw.appendChild(x);
    }
    wrap.appendChild(bw);
  }
}

function selectBottomTab(tid) {
  if (tid === "output" && layoutMode !== "bottom_output") tid = "batch";
  activeBottomTab = tid;
  $("bottom-panels").querySelectorAll(".wb-panel").forEach((el) => el.classList.add("hidden"));
  const target = $(`panel-${tid}`);
  if (target) target.classList.remove("hidden");
  renderBottomTabs();
}

function showBottomTab(tid) {
  if (SECONDARY_TABS.some(([id]) => id === tid) && !openSecondary.includes(tid)) {
    openSecondary.push(tid);
  }
  if (!bottomVisible) toggleBottom();
  selectBottomTab(tid);
}

function openSecondaryPanel(tid) {
  if (!openSecondary.includes(tid)) openSecondary.push(tid);
  showBottomTab(tid);
}

function closeSecondaryPanel(tid) {
  openSecondary = openSecondary.filter((x) => x !== tid);
  if (activeBottomTab === tid) {
    selectBottomTab(layoutMode === "bottom_output" ? "output" : "batch");
  } else {
    renderBottomTabs();
  }
}

function toggleSidebar() {
  sidebarVisible = !sidebarVisible;
  $("sidebar").classList.toggle("hidden", !sidebarVisible);
  $("split-sidebar").classList.toggle("hidden", !sidebarVisible);
  persistState();
}

function toggleBottom() {
  bottomVisible = !bottomVisible;
  $("bottom-drawer").classList.toggle("hidden", !bottomVisible);
  $("split-bottom").classList.toggle("hidden", !bottomVisible);
  persistState();
}

function toggleTheme() {
  theme = theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  $("btn-theme").textContent = theme === "dark" ? "Light" : "Dark";
  for (const ed of [groups.source.editor, groups.dsl.editor, rightOutEd, botOutEd, qjsDbgEd, qjsShimEd, queryExprEd, queryResEd, traceEd, warcOutEd, eidosModelEd, eidosCtxEd, eidosOutEd]) {
    ed?.setTheme(theme);
  }
  visualBuilder?.setTheme(theme);
  persistState();
}

async function setDslViewMode(mode) {
  if (mode === dslViewMode) return;
  dslViewMode = mode;
  $("btn-dsl-code").classList.toggle("active", mode === "code");
  $("btn-dsl-visual").classList.toggle("active", mode === "visual");
  if (mode === "visual") {
    const rawCount = await visualBuilder.loadFromDsl(groups.dsl.editor.getText());
    updateVisualHint(rawCount);
    $("dsl-editor-host").classList.add("hidden");
    $("visual-dsl-host").classList.remove("hidden");
  } else {
    $("visual-hint").textContent = "";
    $("visual-dsl-host").classList.add("hidden");
    $("dsl-editor-host").classList.remove("hidden");
  }
}

function updateVisualHint(rc) {
  $("visual-hint").textContent =
    dslViewMode === "visual" && rc > 0 ? `${rc} raw DSL block${rc === 1 ? "" : "s"} preserved` : "";
}

// ---------------------------------------------------------------- Splitters

function setupSplitters() {
  document.querySelectorAll(".splitter").forEach((sp) => {
    sp.addEventListener("mousedown", (e) => {
      e.preventDefault();
      const kind = sp.dataset.split;
      sp.classList.add("dragging");
      const startX = e.clientX;
      const startY = e.clientY;
      const startSidebar = $("sidebar").getBoundingClientRect().width;
      const startBottom = $("bottom-drawer").getBoundingClientRect().height;
      const startOut = $("right-output-pane").getBoundingClientRect().width;
      const startSrc = $("source-pane").getBoundingClientRect().width;

      const onMove = (ev) => {
        if (kind === "sidebar") {
          const w = Math.max(150, Math.min(480, startSidebar + (ev.clientX - startX)));
          $("sidebar").style.width = `${w}px`;
        } else if (kind === "bottom") {
          const h = Math.max(130, Math.min(window.innerHeight - 200, startBottom - (ev.clientY - startY)));
          $("bottom-drawer").style.height = `${h}px`;
        } else if (kind === "output") {
          const w = Math.max(200, Math.min(820, startOut - (ev.clientX - startX)));
          $("right-output-pane").style.flex = `0 0 ${w}px`;
        } else if (kind === "ed1") {
          const w = Math.max(180, startSrc + (ev.clientX - startX));
          $("source-pane").style.flex = `0 0 ${w}px`;
        }
      };
      const onUp = () => {
        sp.classList.remove("dragging");
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
      };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  });
}

// ---------------------------------------------------------------- Menu Bar

let openMenuEl = null;

function closeMenuBar() {
  if (openMenuEl) {
    openMenuEl.classList.remove("open");
    openMenuEl.querySelector(".mb-dropdown")?.classList.add("hidden");
    openMenuEl = null;
  }
}

function initMenuBar() {
  const bar = $("menubar");
  if (!bar) return;

  const menus = [
    {
      label: "File",
      items: [
        ["New DSL Tab", () => { hideWelcome(); newTab("dsl"); }, "Ctrl+N"],
        ["New Source Tab", () => { hideWelcome(); newTab("source"); }, ""],
        null,
        ["Open File…", openFileDialog, "Ctrl+O"],
        ["Open Folder…", openFolderDialog, "Ctrl+Shift+O"],
        null,
        ["Save", () => saveActiveTab(), "Ctrl+S"],
        ["Save As…", () => saveActiveTab(activeGroupName(), true), "Ctrl+Shift+S"],
        ["Save All", saveAllTabs, ""],
        null,
        ["Close Active Tab", () => closeTab(activeGroupName()), "Ctrl+W"],
      ],
    },
    {
      label: "Edit",
      items: [
        ["Find / Replace", () => groups[activeGroupName()].editor.openFind(), "Ctrl+F"],
        null,
        ["Format HTML (Pretty)", () => formatSourceHtml(false), ""],
        ["Minify HTML", () => formatSourceHtml(true), ""],
        ["Open Source in Browser", openSourceInBrowser, ""],
      ],
    },
    {
      label: "View",
      items: [
        ["Toggle Explorer", toggleSidebar, "Ctrl+B"],
        ["Toggle Bottom Panel", toggleBottom, "Ctrl+J"],
        ["Toggle Layout (3-Col / 2-Col)", () => applyLayoutMode(layoutMode === "three_col" ? "bottom_output" : "three_col"), ""],
        null,
        ["Toggle Dark / Light Theme", toggleTheme, ""],
        ["Toggle DSL Code / Visual", () => setDslViewMode(dslViewMode === "visual" ? "code" : "visual"), ""],
        null,
        ["Command Palette…", openCommandPalette, "Ctrl+Shift+P"],
      ],
    },
    {
      label: "Run",
      items: [
        ["Run Pipeline", runPipeline, "Ctrl+Enter"],
        ["Run Batch on Workspace", () => { showBottomTab("batch"); runBatch(); }, ""],
        null,
        ["Previous Sample HTML", () => stepSample(-1), "Alt+Left"],
        ["Next Sample HTML", () => stepSample(1), "Alt+Right"],
        null,
        ["Copy as Python (scraperpy)", copyAsPython, ""],
      ],
    },
    {
      label: "Tools",
      items: [
        ...PRIMARY_TABS.map(([id, lbl]) => [lbl, () => showBottomTab(id), ""]),
        null,
        ...SECONDARY_TABS.map(([id, lbl]) => [lbl, () => openSecondaryPanel(id), ""]),
      ],
    },
  ];

  bar.innerHTML = "";
  for (const menu of menus) {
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

    for (const item of menu.items) {
      if (!item) {
        const sep = document.createElement("div");
        sep.className = "menu-sep";
        dropdown.appendChild(sep);
        continue;
      }
      const [label, action, shortcut] = item;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "mb-item";
      btn.setAttribute("role", "menuitem");
      btn.innerHTML = `<span>${esc(label)}</span>${shortcut ? `<span class="mb-shortcut">${esc(shortcut)}</span>` : ""}`;
      btn.onclick = (e) => {
        e.stopPropagation();
        closeMenuBar();
        action();
      };
      dropdown.appendChild(btn);
    }

    const openThis = () => {
      if (openMenuEl === root) return;
      closeMenuBar();
      root.classList.add("open");
      dropdown.classList.remove("hidden");
      openMenuEl = root;
    };

    trigger.onclick = (e) => {
      e.stopPropagation();
      if (openMenuEl === root) closeMenuBar();
      else openThis();
    };
    trigger.onmouseenter = () => {
      if (openMenuEl && openMenuEl !== root) openThis();
    };

    root.appendChild(trigger);
    root.appendChild(dropdown);
    bar.appendChild(root);
  }
}

// ---------------------------------------------------------------- Command Palette

function openCommandPalette() {
  const cmds = [
    ["Run", "Run Pipeline", runPipeline, "Ctrl+Enter"],
    ["Run", "Run Batch on Workspace", () => { showBottomTab("batch"); runBatch(); }, ""],
    ["Run", "Previous Sample HTML", () => stepSample(-1), "Alt+Left"],
    ["Run", "Next Sample HTML", () => stepSample(1), "Alt+Right"],
    ["Run", "Copy as Python (scraperpy)", copyAsPython, ""],
    ["File", "New DSL Tab", () => { hideWelcome(); newTab("dsl"); }, "Ctrl+N"],
    ["File", "New Source Tab", () => { hideWelcome(); newTab("source"); }, ""],
    ["File", "Open File…", openFileDialog, "Ctrl+O"],
    ["File", "Open Workspace Folder…", openFolderDialog, "Ctrl+Shift+O"],
    ["File", "Save Active", () => saveActiveTab(), "Ctrl+S"],
    ["File", "Save All", saveAllTabs, ""],
    ["File", "Close Active Tab", () => closeTab(activeGroupName()), "Ctrl+W"],
    ["Edit", "Find / Replace", () => groups[activeGroupName()].editor.openFind(), "Ctrl+F"],
    ["Edit", "Format HTML (Pretty)", () => formatSourceHtml(false), ""],
    ["Edit", "Minify HTML", () => formatSourceHtml(true), ""],
    ["Edit", "Open Source in Browser", openSourceInBrowser, ""],
    ["View", "Toggle Explorer Sidebar", toggleSidebar, "Ctrl+B"],
    ["View", "Toggle Bottom Panel", toggleBottom, "Ctrl+J"],
    ["View", "Toggle Layout (3-Col / 2-Col)", () => applyLayoutMode(layoutMode === "three_col" ? "bottom_output" : "three_col"), ""],
    ["View", "Toggle Dark / Light Theme", toggleTheme, ""],
    ["View", "Toggle DSL Code / Visual Mode", () => setDslViewMode(dslViewMode === "visual" ? "code" : "visual"), ""],
    ...PRIMARY_TABS.map(([id, lbl]) => ["Panel", `Show ${lbl}`, () => showBottomTab(id), ""]),
    ...SECONDARY_TABS.map(([id, lbl]) => ["Tool", `Open Tool: ${lbl}`, () => openSecondaryPanel(id), ""]),
  ];

  const modal = $("cmd-palette-modal");
  const inp = $("cmd-palette-input");
  const list = $("cmd-palette-list");
  let selIdx = 0;
  let filtered = cmds;

  const render = () => {
    const q = inp.value.trim().toLowerCase();
    filtered = q ? cmds.filter((c) => q.split(/\s+/).every((t) => `${c[0]} ${c[1]}`.toLowerCase().includes(t))) : cmds;
    selIdx = Math.min(selIdx, Math.max(0, filtered.length - 1));
    list.innerHTML = "";
    filtered.forEach((c, i) => {
      const el = document.createElement("div");
      el.className = `palette-item${i === selIdx ? " active" : ""}`;
      el.innerHTML = `<span><span class="muted">${c[0]}:</span> ${c[1]}</span><span class="muted xs mono">${c[3]}</span>`;
      el.onclick = () => {
        modal.classList.add("hidden");
        c[2]();
      };
      list.appendChild(el);
    });
  };

  inp.value = "";
  inp.oninput = () => { selIdx = 0; render(); };
  inp.onkeydown = (e) => {
    if (e.key === "Escape") modal.classList.add("hidden");
    else if (e.key === "ArrowDown") { e.preventDefault(); selIdx = Math.min(filtered.length - 1, selIdx + 1); render(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); selIdx = Math.max(0, selIdx - 1); render(); }
    else if (e.key === "Enter" && filtered[selIdx]) {
      e.preventDefault();
      modal.classList.add("hidden");
      filtered[selIdx][2]();
    }
  };
  modal.onclick = (e) => { if (e.target === modal) modal.classList.add("hidden"); };
  render();
  modal.classList.remove("hidden");
  inp.focus();
}

// ---------------------------------------------------------------- Actions

async function openFolderDialog() {
  const folder = await api.dialog_open_folder();
  if (folder) openWorkspace(folder);
}

async function openFileDialog() {
  const path = await api.dialog_open_file();
  if (path) openFileFromPath(path, null);
}

async function formatSourceHtml(minify) {
  const res = await api.format_html(groups.source.editor.getText(), minify);
  if (!res.ok) {
    showToast(res.error);
    return;
  }
  htmlMinified = minify;
  $("btn-format-html").textContent = minify ? "Pretty" : "Minify";
  groups.source.editor.setText(res.text, { notify: false });
  const tab = activeTab("source");
  if (tab) {
    tab.content = res.text;
    tab.dirty = true;
    renderTabs("source");
  }
  updateDomStats();
}

async function openSourceInBrowser() {
  const tab = activeTab("source");
  await api.open_in_browser(groups.source.editor.getText(), tab && !tab.dirty ? tab.path : null);
}

async function copyAsPython() {
  const tab = activeTab("source");
  const code = await api.to_python_snippet(groups.dsl.editor.getText(), snapshotConfig(), tab?.path || null);
  await navigator.clipboard?.writeText(code);
  setStatus("Copied Python snippet", "ok");
  showToast("Copied scraperpy Python snippet");
}

// ---------------------------------------------------------------- Init

async function boot() {
  api = await waitForApi();
  if (!api) {
    document.body.innerHTML = `<div style="padding:32px;font-family:sans-serif">Failed to connect to PyWebView ApiBridge.</div>`;
    return;
  }
  const init = await api.get_initial_state();
  appState = init.state;
  features = init.features;
  palettes = init.palettes;

  const catalog = await api.get_dsl_catalog();
  setDslCatalog(catalog);

  theme = appState.theme || "dark";
  layoutMode = appState.layout_mode || "three_col";
  autoRunMode = appState.auto_run_mode || "on_save";
  sidebarVisible = appState.sidebar_visible !== false;
  bottomVisible = appState.bottom_visible !== false;
  activeBottomTab = appState.bottom_tab || (layoutMode === "bottom_output" ? "output" : "batch");
  openSecondary = appState.open_secondary_panels || [];

  document.documentElement.dataset.theme = theme;
  $("btn-theme").textContent = theme === "dark" ? "Light" : "Dark";
  $("mode-select").value = appState.run_config.mode || "dsl";
  $("selector-input").value = appState.run_config.selector || "";
  $("autorun-select").value = autoRunMode;
  $("batch-glob").value = appState.batch_glob || "*.html, *.htm, *.xhtml, *.xml";
  $("batch-recursive").checked = appState.batch_recursive !== false;
  $("batch-exclude").value = appState.batch_exclude || "";
  $("status-features").textContent = features.summary;

  // Editors
  groups.source.editor = new CodeEditor($("source-editor-host"), {
    lang: "html",
    theme,
    palettes,
    onRun: runPipeline,
    onFocus: () => { activePane = "source"; },
    onCursor: (ln, col) => ($("status-cursor").textContent = `Ln ${ln}, Col ${col}`),
    onChange: (txt) => {
      const t = activeTab("source");
      if (t) { t.content = txt; t.dirty = true; renderTabs("source"); }
      clearTimeout(statsTimer);
      statsTimer = setTimeout(updateDomStats, 280);
      scheduleLiveRun();
    },
    onHighlightState: (skipped, reason) => {
      const btn = $("btn-hl-badge");
      if (skipped) {
        btn.textContent = `${reason} · HL off (Enable)`;
        btn.classList.remove("hidden");
      } else if (groups.source.editor.highlightForced) {
        btn.textContent = "HL forced";
        btn.classList.remove("hidden");
      } else btn.classList.add("hidden");
    },
  });

  groups.dsl.editor = new CodeEditor($("dsl-editor-host"), {
    lang: "dsl",
    theme,
    palettes,
    onRun: runPipeline,
    onFocus: () => { activePane = "dsl"; },
    onCursor: (ln, col) => ($("status-cursor").textContent = `Ln ${ln}, Col ${col}`),
    onChange: (txt) => {
      const t = activeTab("dsl");
      if (t) { t.content = txt; t.dirty = true; renderTabs("dsl"); }
      syncScrapers(txt);
      scheduleLiveRun();
    },
  });

  rightOutEd = new CodeEditor($("right-output-host"), { lang: "json", theme, palettes, readOnly: true, onRun: runPipeline });
  botOutEd = new CodeEditor($("bot-output-host"), { lang: "json", theme, palettes, readOnly: true, onRun: runPipeline });
  qjsDbgEd = new CodeEditor($("qjs-dbg"), { lang: "json", theme, palettes, readOnly: true });
  qjsShimEd = new CodeEditor($("qjs-shim"), { lang: "json", theme, palettes, readOnly: true });
  queryExprEd = new CodeEditor($("query-expr-host"), { lang: "text", theme, palettes, value: "keys(@)", onRun: () => $("btn-query-eval").click() });
  queryResEd = new CodeEditor($("query-res-host"), { lang: "json", theme, palettes, readOnly: true });

  visualBuilder = new VisualDslBuilder($("visual-dsl-host"), {
    api,
    theme,
    palettes,
    onDslChange: (dsl) => {
      if (visualSyncing) return;
      visualSyncing = true;
      groups.dsl.editor.setText(dsl, { notify: false });
      const t = activeTab("dsl");
      if (t) { t.content = dsl; t.dirty = true; renderTabs("dsl"); }
      syncScrapers(dsl);
      scheduleLiveRun();
      updateVisualHint(visualBuilder.rawNodeCount());
      visualSyncing = false;
    },
    onStatus: (msg, tone) => setStatus(msg, tone),
  });

  renderQuickJsConfig();
  initTracePanel();
  initWarcPanel();
  initEidosPanel();
  setupSplitters();
  bindEvents();
  bindBackendEvents();

  if (!sidebarVisible) { $("sidebar").classList.add("hidden"); $("split-sidebar").classList.add("hidden"); }
  if (!bottomVisible) { $("bottom-drawer").classList.add("hidden"); $("split-bottom").classList.add("hidden"); }
  if (appState.sidebar_width) $("sidebar").style.width = `${appState.sidebar_width}px`;
  if (appState.bottom_height) $("bottom-drawer").style.height = `${appState.bottom_height}px`;
  if (appState.output_width) $("right-output-pane").style.flex = `0 0 ${appState.output_width}px`;

  syncModeUi();
  applyLayoutMode(layoutMode);

  // Restore session
  let hasWs = false;
  if (appState.last_workspace) {
    const res = await api.set_workspace(appState.last_workspace);
    if (res.ok) {
      workspaceRoot = res.path;
      $("exp-ws-name").textContent = res.name;
      renderTree(res.entries);
      setBatchFolder(res.path, false);
      hasWs = true;
    }
  }
  for (const p of appState.open_source_tabs || []) await openFileFromPath(p, "source");
  for (const p of appState.open_dsl_tabs || []) await openFileFromPath(p, "dsl");
  if (init.initial_path) {
    if (init.initial_is_dir) { await openWorkspace(init.initial_path); hasWs = true; }
    else if (init.initial_is_file) await openFileFromPath(init.initial_path, null);
  }
  if (!hasWs && !groups.source.tabs.length && !groups.dsl.tabs.length) {
    showWelcome();
  } else {
    hideWelcome();
    ensureBlankTabs();
    syncScrapers(groups.dsl.editor.getText());
    updateDomStats();
    if (groups.dsl.editor.getText().trim() && groups.source.editor.getText().trim()) runPipeline();
  }
}

function bindEvents() {
  initMenuBar();
  $("btn-toggle-sidebar").onclick = toggleSidebar;
  $("btn-toggle-bottom").onclick = toggleBottom;
  $("btn-close-bottom").onclick = toggleBottom;
  $("btn-toggle-layout").onclick = () => applyLayoutMode(layoutMode === "three_col" ? "bottom_output" : "three_col");
  $("mode-select").onchange = () => { syncModeUi(); runPipeline(); };
  $("scraper-select").onchange = () => { appState.run_config.scraper_name = $("scraper-select").value === "(all)" ? null : $("scraper-select").value; runPipeline(); };
  $("selector-input").onkeydown = (e) => { if (e.key === "Enter") runPipeline(); };
  $("selector-input").oninput = scheduleLiveRun;
  $("autorun-select").onchange = () => { autoRunMode = $("autorun-select").value; persistState(); };
  $("btn-theme").onclick = toggleTheme;
  $("btn-batch-tab").onclick = () => showBottomTab("batch");
  $("btn-run").onclick = runPipeline;
  $("btn-cmd-palette").onclick = openCommandPalette;

  // Explorer
  $("btn-exp-folder").onclick = openFolderDialog;
  $("btn-exp-open-footer").onclick = openFolderDialog;
  $("btn-wel-folder").onclick = openFolderDialog;
  $("btn-wel-file").onclick = openFileDialog;
  $("btn-wel-blank").onclick = () => { hideWelcome(); ensureBlankTabs(); };
  $("btn-exp-refresh").onclick = refreshExplorer;
  $("btn-exp-new").onclick = async () => {
    if (!workspaceRoot) return openFolderDialog();
    const name = prompt("New file name:");
    if (!name) return;
    const res = await api.create_file(workspaceRoot, name);
    if (res.ok) { refreshExplorer(); openFileFromPath(res.path, null); }
    else showToast(res.error);
  };
  $("exp-filter").oninput = refreshExplorer;

  // Tabs & Sub-bars
  $("btn-new-source-tab").onclick = () => { hideWelcome(); newTab("source"); };
  $("btn-new-dsl-tab").onclick = () => { hideWelcome(); newTab("dsl"); };
  $("btn-prev-sample").onclick = () => stepSample(-1);
  $("btn-next-sample").onclick = () => stepSample(1);
  $("btn-format-html").onclick = () => formatSourceHtml(!htmlMinified);
  $("btn-open-browser").onclick = openSourceInBrowser;
  $("btn-hl-badge").onclick = () => groups.source.editor.setForceHighlight(!groups.source.editor.highlightForced);
  $("btn-dsl-code").onclick = () => setDslViewMode("code");
  $("btn-dsl-visual").onclick = () => setDslViewMode("visual");

  // Output buttons
  const syncCompact = (val) => {
    appState.run_config.compact = val;
    $("right-out-compact").checked = val;
    $("bot-out-compact").checked = val;
    if (lastResult?.ok) {
      const text = JSON.stringify(lastResult.output_data, null, val ? 0 : 2);
      rightOutEd.setText(text);
      botOutEd.setText(text);
    }
    persistState();
  };
  $("right-out-compact").onchange = (e) => syncCompact(e.target.checked);
  $("bot-out-compact").onchange = (e) => syncCompact(e.target.checked);
  const copyOut = () => { navigator.clipboard?.writeText(rightOutEd.getText()); showToast("Copied output"); };
  $("btn-right-out-copy").onclick = copyOut;
  $("btn-bot-out-copy").onclick = copyOut;
  const saveOut = async () => {
    const dest = await api.dialog_save_file(".json", "output.json");
    if (dest) { await api.write_file(dest, rightOutEd.getText()); showToast("Saved output"); }
  };
  $("btn-right-out-save").onclick = saveOut;
  $("btn-bot-out-save").onclick = saveOut;

  // Metrics copy
  $("btn-metrics-copy").onclick = () => {
    if (lastResult?.metrics) {
      navigator.clipboard?.writeText(JSON.stringify(lastResult.metrics, null, 2));
      showToast("Copied metrics JSON");
    }
  };

  // More tools menu
  const mtMenu = $("more-tools-menu");
  mtMenu.innerHTML = SECONDARY_TABS.map(([id, lbl]) => `<button class="menu-item" data-tool="${id}">${lbl}</button>`).join("");
  mtMenu.querySelectorAll(".menu-item").forEach((b) => {
    b.onclick = () => { mtMenu.classList.add("hidden"); openSecondaryPanel(b.dataset.tool); };
  });
  $("btn-more-tools").onclick = (e) => { e.stopPropagation(); mtMenu.classList.toggle("hidden"); };

  // Batch
  $("btn-batch-folder").onclick = async () => {
    const p = await api.dialog_open_folder();
    if (p) setBatchFolder(p, p !== batchWorkspaceFolder);
  };
  $("btn-batch-use-ws").onclick = () => setBatchFolder(batchWorkspaceFolder, false);
  const rescanBatch = () => { if (batchTargetFolder) refreshSamples(batchTargetFolder); persistState(); };
  $("batch-glob").onchange = rescanBatch;
  $("batch-recursive").onchange = rescanBatch;
  $("batch-exclude").onchange = rescanBatch;
  $("btn-batch-run").onclick = runBatch;
  $("btn-batch-cancel").onclick = () => api.cancel_batch();
  $("batch-search").oninput = renderBatchTable;
  $("batch-pills").querySelectorAll(".pill").forEach((p) => {
    p.onclick = () => { batchFilter = p.dataset.filter; renderBatchTable(); };
  });

  const expMenu = $("batch-export-menu");
  expMenu.innerHTML = [
    ["Export NDJSON…", "ndjson", ".ndjson"],
    ["Export JSON Array…", "json_array", ".json"],
    ["Export JSON Object…", "json_object", ".json"],
    ["Export to Directory…", "out_dir", null],
  ].map(([lbl, fmt, ext]) => `<button class="menu-item" data-fmt="${fmt}" data-ext="${ext || ""}">${lbl}</button>`).join("");
  expMenu.querySelectorAll(".menu-item").forEach((b) => {
    b.onclick = async () => {
      expMenu.classList.add("hidden");
      const fmt = b.dataset.fmt;
      const dest = fmt === "out_dir" ? await api.dialog_open_folder() : await api.dialog_save_file(b.dataset.ext, `batch${b.dataset.ext}`);
      if (!dest) return;
      const res = await api.export_batch(fmt, dest, batchFilter, $("batch-search").value, Boolean(appState.run_config.compact));
      showToast(res.ok ? `Exported ${res.count} items` : res.error);
    };
  });
  $("btn-batch-export").onclick = (e) => { e.stopPropagation(); expMenu.classList.toggle("hidden"); };

  // QuickJS sub-tabs
  $("qjs-subtabs").querySelectorAll(".sub-tab").forEach((b) => {
    b.onclick = () => {
      $("qjs-subtabs").querySelectorAll(".sub-tab").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      $("panel-quickjs").querySelectorAll(".qjs-view").forEach((v) => v.classList.add("hidden"));
      $(`qjs-${b.dataset.qtab}`).classList.remove("hidden");
    };
  });

  // Query panel
  $("btn-query-eval").onclick = async () => {
    const mode = $("query-mode").value;
    const target = $("query-target").value;
    const isJson = target === "output" && mode !== "aho" && mode !== "parse_js";
    const input = target === "output" ? rightOutEd.getText() : groups.source.editor.getText();
    const res = await api.eval_query(mode, input, queryExprEd.getText().trim(), isJson);
    queryResEd.setText(res.text, { forcePlain: !res.ok });
  };

  // Global clicks dismiss menus
  document.addEventListener("click", () => {
    closeMenuBar();
    $("context-menu").classList.add("hidden");
    $("more-tools-menu").classList.add("hidden");
    $("batch-export-menu").classList.add("hidden");
  });

  // Global shortcuts
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && openMenuEl) {
      closeMenuBar();
      return;
    }
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key === "Enter") { e.preventDefault(); runPipeline(); }
    else if (mod && e.shiftKey && e.key.toLowerCase() === "p") { e.preventDefault(); openCommandPalette(); }
    else if (mod && e.shiftKey && e.key.toLowerCase() === "o") { e.preventDefault(); openFolderDialog(); }
    else if (mod && e.shiftKey && e.key.toLowerCase() === "s") { e.preventDefault(); saveActiveTab(activeGroupName(), true); }
    else if (mod && e.key.toLowerCase() === "s") { e.preventDefault(); saveActiveTab(); }
    else if (mod && e.key.toLowerCase() === "o") { e.preventDefault(); openFileDialog(); }
    else if (mod && e.key.toLowerCase() === "n") { e.preventDefault(); hideWelcome(); newTab("dsl"); }
    else if (mod && e.key.toLowerCase() === "w") { e.preventDefault(); closeTab(activeGroupName()); }
    else if (mod && e.key.toLowerCase() === "b") { e.preventDefault(); toggleSidebar(); }
    else if (mod && e.key.toLowerCase() === "j") { e.preventDefault(); toggleBottom(); }
    else if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); stepSample(-1); }
    else if (e.altKey && e.key === "ArrowRight") { e.preventDefault(); stepSample(1); }
  });
}

function bindBackendEvents() {
  onEvent("pipeline:result", handlePipelineResult);
  onEvent("batch:progress", (p) => {
    lastBatchResults.push(p.item);
    const pct = p.total ? Math.round((p.done / p.total) * 100) : 0;
    $("batch-progress-bar").style.width = `${pct}%`;
    $("batch-status").textContent = `${p.done} / ${p.total}`;
    renderBatchTable();
  });
  onEvent("batch:done", (p) => {
    batchRunning = false;
    $("btn-batch-cancel").disabled = true;
    $("btn-batch-run").disabled = false;
    $("btn-batch-export").disabled = lastBatchResults.length === 0;
    $("batch-status").textContent = p.cancelled ? `Cancelled (${p.done}/${p.total})` : `Done (${p.done}/${p.total})`;
    if (p.coverage?.length) {
      $("batch-coverage").textContent =
        "Coverage: " + p.coverage.slice(0, 8).map((c) => `${c.field} ${c.present}/${c.total}`).join(" · ");
    } else {
      $("batch-coverage").textContent = "Coverage: —";
    }
    renderBatchTable();
  });
  onEvent("warc:result", (p) => {
    if (warcOutEd) warcOutEd.setText(p.text, { forcePlain: !p.ok });
  });
  onEvent("eidos:result", (p) => {
    if (eidosOutEd) eidosOutEd.setText(p.text, { forcePlain: !p.ok });
    if ($("eidos-status")) $("eidos-status").textContent = `${p.ok ? "OK" : "ERR"} · ${p.elapsed_ms.toFixed(2)} ms`;
    if (p.model && eidosModelEd) eidosModelEd.setText(p.model);
  });
}

boot();
