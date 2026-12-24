import "./styles.css";
import { waitForApi, onEvent } from "./bridge.js";
import { CodeEditor, setDslCatalog } from "./editor.js";
import { VisualDslBuilder } from "./visual_builder.js";
import { esc } from "./utils.js";
import { showToast } from "./toasts.js";
import { unsavedChangesDialog } from "./dialogs.js";
import {
  formatWindowTitle,
  parseErrorLocation,
  routeDroppedPath,
} from "./gui_helpers.js";
import {
  buildCommandRegistry,
  renderMenuBar,
  openCommandPaletteModal,
} from "./commands.js";
import { createSettingsModal } from "./settings.js";
import { createBatchTableController } from "./batch.js";
import { createExplorerController } from "./explorer.js";
import { createQuickJsPanel } from "./quickjs_panel.js";
import { createTracePanel } from "./trace_panel.js";
import { createWarcPanel } from "./warc_panel.js";
import { createEidosPanel } from "./eidos_panel.js";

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
let batchTargetFolder = "";
let batchWorkspaceFolder = "";
let batchRunning = false;
let sampleFiles = [];
let sampleIndex = -1;
let workspaceRoot = "";
let tabCounter = 1;
let menuCtrl = null;
let commands = [];
let closePromptInFlight = false;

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

function allEditors() {
  return [
    groups.source.editor,
    groups.dsl.editor,
    rightOutEd,
    botOutEd,
    qjsDbgEd,
    qjsShimEd,
    queryExprEd,
    queryResEd,
    traceEd,
    warcOutEd,
    eidosModelEd,
    eidosCtxEd,
    eidosOutEd,
  ].filter(Boolean);
}

function setStatus(text, tone = "muted") {
  const el = $("run-status");
  el.textContent = text;
  el.className = `status-pill ${tone === "ok" ? "ok-text" : tone === "err" ? "err-text" : tone === "warn" ? "warn-text" : "muted"}`;
}

function updateWindowTitle() {
  const tab = activeTab(activePane);
  const wsName = workspaceRoot ? workspaceRoot.split(/[\\/]/).pop() || workspaceRoot : "";
  const title = formatWindowTitle({
    tabTitle: tab?.title || "",
    dirty: Boolean(tab?.dirty),
    workspaceName: wsName,
  });
  document.title = title;
  api?.set_window_title?.(title);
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
  appState.batch_threads = Math.max(1, Math.min(32, parseInt($("batch-threads").value || "4", 10)));
  appState.open_source_tabs = groups.source.tabs.map((t) => t.path).filter(Boolean);
  appState.open_dsl_tabs = groups.dsl.tabs.map((t) => t.path).filter(Boolean);
  appState.active_source_tab = activeTab("source")?.path || "";
  appState.active_dsl_tab = activeTab("dsl")?.path || "";
  appState.expanded_dirs = explorer.getExpanded();
  appState.run_config = appState.run_config || {};
  appState.run_config.selector = $("selector-input").value;
  return api.save_state(appState);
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
  updateWindowTitle();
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
      btn.type = "button";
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
      btn.type = "button";
      btn.className = "recent-item";
      const parts = p.split(/[\\/]/);
      const name = parts[parts.length - 1] || p;
      btn.innerHTML = `<span class="bold xs">${esc(name)}</span><span class="sub">${esc(p)}</span>`;
      btn.onclick = () => openFileFromPath(p, null);
      fEl.appendChild(btn);
    }
  }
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
  updateWindowTitle();
}

function cycleTab(delta) {
  const pane = activeGroupName();
  const g = groups[pane];
  if (g.tabs.length <= 1) return;
  const idx = g.tabs.findIndex((t) => t.id === g.activeId);
  const next = (idx + delta + g.tabs.length) % g.tabs.length;
  activateTab(pane, g.tabs[next].id);
}

async function closeTab(pane, id, { force = false } = {}) {
  const g = groups[pane];
  const targetId = id || g.activeId;
  const idx = g.tabs.findIndex((t) => t.id === targetId);
  if (idx < 0) return true;
  const tab = g.tabs[idx];

  if (tab.dirty && !force) {
    const choice = await unsavedChangesDialog({
      title: "Unsaved Changes",
      message: `Save changes to "${tab.title}" before closing?`,
    });
    if (choice === "cancel") return false;
    if (choice === "save") {
      const saved = await saveTab(pane, tab, false);
      if (!saved) return false;
    }
  }

  g.tabs.splice(idx, 1);
  if (g.activeId === targetId) {
    const next = g.tabs[Math.min(idx, g.tabs.length - 1)];
    g.activeId = next ? next.id : null;
    if (next) activateTab(pane, next.id);
    else g.editor.setText("", { notify: false });
  }
  renderTabs(pane);
  updateWindowTitle();
  persistState();
  return true;
}

function renderTabs(pane) {
  const strip = $(pane === "source" ? "source-tabs" : "dsl-tabs");
  const g = groups[pane];
  strip.innerHTML = "";
  for (const t of g.tabs) {
    const pill = document.createElement("div");
    pill.className = `tab-pill${t.id === g.activeId ? " active" : ""}${t.dirty ? " dirty" : ""}`;
    pill.title = t.dirty ? `${t.path || t.title} (unsaved changes)` : (t.path || t.title);
    pill.innerHTML = `<span>${t.dirty ? "● " : ""}${esc(t.title)}</span><span class="tab-close" data-close="${t.id}" title="Close">×</span>`;
    pill.onclick = (e) => {
      if (e.target.dataset.close) {
        e.stopPropagation();
        closeTab(pane, t.id);
      } else {
        activePane = pane;
        activateTab(pane, t.id);
      }
    };
    pill.onauxclick = (e) => {
      if (e.button === 1) {
        e.preventDefault();
        e.stopPropagation();
        closeTab(pane, t.id);
      }
    };
    strip.appendChild(pill);
  }
}

async function openFileFromPath(filePath, targetPane = null, { isSample = false, silent = false } = {}) {
  hideWelcome();
  const route = routeDroppedPath(filePath);
  if (route === "warc" && !targetPane) {
    openSecondaryPanel("warc");
    warcOpenArchive(filePath);
    return true;
  }
  const pane = targetPane || route;
  const g = groups[pane];
  const existing = g.tabs.find((t) => t.path === filePath);
  if (existing) {
    activateTab(pane, existing.id);
    activePane = pane;
    return true;
  }
  const res = await api.read_file(filePath, pane === "dsl" ? "dsl" : "html");
  if (!res.ok) {
    if (!silent) showToast(`Open failed: ${res.error}`, { tone: "error" });
    return false;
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
      return true;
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
  return true;
}

async function saveTab(pane, tab, saveAs = false) {
  if (!tab) return false;
  const g = groups[pane];
  const content = tab.id === g.activeId ? g.editor.getText() : tab.content;
  tab.content = content;
  let dest = tab.path;
  if (!dest || saveAs) {
    dest = await api.dialog_save_file(pane === "dsl" ? ".dsl" : ".html", tab.title);
    if (!dest) return false;
  }
  const res = await api.write_file(dest, content);
  if (!res.ok) {
    showToast(`Save failed: ${res.error}`, { tone: "error" });
    return false;
  }
  tab.path = res.path;
  tab.title = res.name;
  tab.lang = res.lang;
  tab.dirty = false;
  appState.recent_files = res.recent_files || appState.recent_files;
  renderTabs(pane);
  if (pane === activePane && tab.id === g.activeId) {
    $("status-file").textContent = tab.path;
  }
  updateWindowTitle();
  showToast(`Saved ${tab.title}`, { tone: "success" });
  if (workspaceRoot) explorer.refresh({ force: true });
  if (autoRunMode === "on_save" || autoRunMode === "live") {
    runPipeline();
  }
  persistState();
  return true;
}

async function saveActiveTab(pane = activeGroupName(), saveAs = false) {
  return saveTab(pane, activeTab(pane), saveAs);
}

async function saveAllTabs() {
  for (const pane of ["source", "dsl"]) {
    for (const tab of groups[pane].tabs) {
      if (tab.dirty) {
        const ok = await saveTab(pane, tab, false);
        if (!ok) return false;
      }
    }
  }
  return true;
}

function getDirtyTabs() {
  const dirty = [];
  for (const pane of ["source", "dsl"]) {
    for (const tab of groups[pane].tabs) {
      if (tab.dirty) dirty.push({ pane, tab });
    }
  }
  return dirty;
}

async function handleCloseRequest() {
  if (closePromptInFlight) return;
  const dirty = getDirtyTabs();
  if (!dirty.length) {
    await persistState();
    await api.force_close();
    return;
  }
  closePromptInFlight = true;
  try {
    const names = dirty.slice(0, 4).map((d) => d.tab.title).join(", ");
    const suffix = dirty.length > 4 ? ` and ${dirty.length - 4} more` : "";
    const choice = await unsavedChangesDialog({
      title: "Unsaved Changes",
      message: `You have ${dirty.length} unsaved tab${dirty.length === 1 ? "" : "s"} (${names}${suffix}). Save before exiting?`,
    });
    if (choice === "cancel") return;
    if (choice === "save") {
      const ok = await saveAllTabs();
      if (!ok) return;
    }
    await persistState();
    await api.force_close();
  } finally {
    closePromptInFlight = false;
  }
}

// ---------------------------------------------------------------- Explorer

const explorer = createExplorerController({
  getApi: () => api,
  getWorkspaceRoot: () => workspaceRoot,
  openFile: (path, pane) => openFileFromPath(path, pane),
  runBatchHere: (dir, isOverride) => {
    showBottomTab("batch");
    setBatchFolder(dir, isOverride);
    runBatch();
  },
  showToast,
  onExpandedChange: () => persistState(),
  onFileRenamed: (oldPath, newPath, newName) => {
    for (const pane of ["source", "dsl"]) {
      for (const tab of groups[pane].tabs) {
        if (tab.path === oldPath) {
          tab.path = newPath;
          tab.title = newName;
        }
      }
      renderTabs(pane);
    }
    updateWindowTitle();
    persistState();
  },
  onFileDeleted: (deletedPath) => {
    for (const pane of ["source", "dsl"]) {
      const idx = groups[pane].tabs.findIndex((t) => t.path === deletedPath);
      if (idx >= 0) {
        closeTab(pane, groups[pane].tabs[idx].id, { force: true });
      }
    }
  },
});

async function openWorkspace(folderPath) {
  const res = await api.set_workspace(folderPath);
  if (!res.ok) {
    showToast(res.error || "Failed to open folder", { tone: "error" });
    return;
  }
  workspaceRoot = res.path;
  appState.last_workspace = res.path;
  appState.recent_workspaces = res.recent_workspaces || appState.recent_workspaces;
  $("exp-ws-name").textContent = res.name;
  hideWelcome();
  ensureBlankTabs();
  setBatchFolder(res.path, false);
  explorer.setRootEntries(res.entries);
  updateWindowTitle();
  persistState();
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
  body.innerHTML = "";
  if (!items.length) {
    body.innerHTML = `<div class="ok-text xs empty-state">✓ No errors or warnings reported by xsel2.</div>`;
    return;
  }
  for (const m of items) {
    const loc = parseErrorLocation(m);
    const card = document.createElement("div");
    card.className = `card problem-row${loc ? " clickable" : ""}`;
    if (loc) card.title = `Click to jump to line ${loc.line}, column ${loc.col}`;
    card.innerHTML = `<span class="err-text bold">✖</span><span class="problem-text">${esc(m)}</span>${loc ? `<span class="problem-loc mono muted xs">Ln ${loc.line}:${loc.col}</span>` : ""}`;
    if (loc) {
      card.onclick = () => {
        if (dslViewMode === "visual") setDslViewMode("code");
        activePane = "dsl";
        groups.dsl.editor.gotoLine(loc.line, loc.col);
      };
    }
    body.appendChild(card);
  }
}

function renderMetrics(r) {
  $("metrics-title").textContent = `Metrics · ${r.ok ? "OK" : "ERROR"} · ${r.elapsed_ms.toFixed(2)} ms`;
  const body = $("metrics-body");
  const entries = Object.entries(r.metrics || {});
  if (!entries.length) {
    body.innerHTML = `<div class="muted xs empty-state">No metrics collected for this run.</div>`;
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
  const delay = appState?.live_run_debounce_ms ?? 400;
  liveRunTimer = setTimeout(runPipeline, delay);
}

// ---------------------------------------------------------------- Batch

const batchTable = createBatchTableController({
  onInspectItem: (item) => inspectBatchItem(item),
});

async function setBatchFolder(folder, isOverride = false) {
  if (!isOverride) batchWorkspaceFolder = folder;
  batchTargetFolder = folder;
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
  batchTable.clear();
  batchRunning = true;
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
    showToast(res.error, { tone: "error" });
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

// ---------------------------------------------------------------- Secondary Workbench Panels

const { renderQuickJsConfig, renderQuickJsMocks, renderQuickJsResult } = createQuickJsPanel({
  getAppState: () => appState,
  getEditors: () => ({ qjsDbgEd, qjsShimEd }),
  persistState,
  showToast: (msg) => showToast(msg, { tone: "info" }),
});

const { initTracePanel } = createTracePanel({
  getApi: () => api,
  getFeatures: () => features,
  getTheme: () => theme,
  getPalettes: () => palettes,
  getDslText: () => groups.dsl.editor.getText(),
  getSourceText: () => groups.source.editor.getText(),
  snapshotConfig,
  gotoDslLocation: (ln, col) => {
    if (dslViewMode !== "code") setDslViewMode("code");
    activePane = "dsl";
    groups.dsl.editor.gotoLine(ln, col);
  },
  showToast: (msg) => showToast(msg, { tone: "warn" }),
  onEditorCreated: (name, ed) => {
    if (name === "traceEd") traceEd = ed;
  },
});

const { initWarcPanel, warcOpenArchive } = createWarcPanel({
  getApi: () => api,
  getFeatures: () => features,
  getTheme: () => theme,
  getPalettes: () => palettes,
  getDslText: () => groups.dsl.editor.getText(),
  snapshotConfig,
  hideWelcome,
  newTab,
  showToast: (msg) => showToast(msg, { tone: "info" }),
  onEditorCreated: (name, ed) => {
    if (name === "warcOutEd") warcOutEd = ed;
  },
});

const { initEidosPanel } = createEidosPanel({
  getApi: () => api,
  getFeatures: () => features,
  getAppState: () => appState,
  getTheme: () => theme,
  getPalettes: () => palettes,
  getSourceText: () => groups.source.editor.getText(),
  onEditorsCreated: (eds) => {
    eidosModelEd = eds.eidosModelEd;
    eidosCtxEd = eds.eidosCtxEd;
    eidosOutEd = eds.eidosOutEd;
  },
});

// ---------------------------------------------------------------- Layout / Tabs / Theme / Settings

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
    b.type = "button";
    b.className = `btab${tid === activeBottomTab ? " active" : ""}`;
    b.textContent = label;
    b.onclick = () => selectBottomTab(tid);
    bw.appendChild(b);
    if (secIds.has(tid)) {
      const x = document.createElement("button");
      x.type = "button";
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
  if (tid === "batch") batchTable.render();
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

function setTheme(nextTheme) {
  theme = nextTheme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  $("btn-theme").textContent = theme === "dark" ? "Light" : "Dark";
  for (const ed of allEditors()) ed.setTheme(theme);
  visualBuilder?.setTheme(theme);
  persistState();
}

function toggleTheme() {
  setTheme(theme === "dark" ? "light" : "dark");
}

function applyEditorPrefs() {
  const prefs = {
    fontSize: appState.editor_font_size ?? 13,
    tabSize: appState.editor_tab_size ?? 2,
    wordWrap: Boolean(appState.editor_word_wrap),
  };
  for (const ed of allEditors()) ed.applyPreferences?.(prefs);
}

const settingsModal = createSettingsModal({
  getAppState: () => appState,
  onApply: (patch) => {
    appState.editor_font_size = patch.editor_font_size;
    appState.editor_tab_size = patch.editor_tab_size;
    appState.editor_word_wrap = patch.editor_word_wrap;
    appState.live_run_debounce_ms = patch.live_run_debounce_ms;
    appState.batch_threads = patch.batch_threads;
    appState.batch_glob = patch.batch_glob;
    appState.batch_exclude = patch.batch_exclude;
    appState.run_config.compact = patch.compact;

    autoRunMode = patch.auto_run_mode;
    $("autorun-select").value = autoRunMode;
    $("batch-threads").value = patch.batch_threads;
    $("batch-glob").value = patch.batch_glob;
    $("batch-exclude").value = patch.batch_exclude;
    $("right-out-compact").checked = patch.compact;
    $("bot-out-compact").checked = patch.compact;

    applyEditorPrefs();
    if (patch.theme !== theme) setTheme(patch.theme);
    if (patch.layout_mode !== layoutMode) applyLayoutMode(patch.layout_mode);
    if (batchTargetFolder) refreshSamples(batchTargetFolder);
    if (lastResult?.ok) {
      const text = JSON.stringify(lastResult.output_data, null, patch.compact ? 0 : 2);
      rightOutEd.setText(text);
      botOutEd.setText(text);
    }
    persistState();
    showToast("Preferences saved", { tone: "success" });
  },
});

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

// ---------------------------------------------------------------- Splitters (persisted)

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
      const rowWidth = $("editor-row").getBoundingClientRect().width || 1;

      const onMove = (ev) => {
        if (kind === "sidebar") {
          const w = Math.max(150, Math.min(480, Math.round(startSidebar + (ev.clientX - startX))));
          $("sidebar").style.width = `${w}px`;
          appState.sidebar_width = w;
        } else if (kind === "bottom") {
          const h = Math.max(130, Math.min(window.innerHeight - 200, Math.round(startBottom - (ev.clientY - startY))));
          $("bottom-drawer").style.height = `${h}px`;
          appState.bottom_height = h;
        } else if (kind === "output") {
          const w = Math.max(200, Math.min(820, Math.round(startOut - (ev.clientX - startX))));
          $("right-output-pane").style.flex = `0 0 ${w}px`;
          appState.output_width = w;
        } else if (kind === "ed1") {
          const w = Math.max(180, startSrc + (ev.clientX - startX));
          $("source-pane").style.flex = `0 0 ${Math.round(w)}px`;
          appState.source_pane_ratio = Math.max(0.15, Math.min(0.8, w / rowWidth));
        }
      };
      const onUp = () => {
        sp.classList.remove("dragging");
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        persistState();
      };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  });
}

// ---------------------------------------------------------------- Drag & Drop

function setupDragAndDrop() {
  const overlay = $("drop-overlay");
  let depth = 0;

  window.addEventListener("dragenter", (e) => {
    if (!e.dataTransfer?.types?.includes("Files")) return;
    e.preventDefault();
    depth += 1;
    overlay?.classList.remove("hidden");
  });

  window.addEventListener("dragover", (e) => {
    if (!e.dataTransfer?.types?.includes("Files")) return;
    e.preventDefault();
  });

  window.addEventListener("dragleave", () => {
    depth = Math.max(0, depth - 1);
    if (depth === 0) overlay?.classList.add("hidden");
  });

  window.addEventListener("drop", async (e) => {
    depth = 0;
    overlay?.classList.add("hidden");
    if (!e.dataTransfer?.files?.length) return;
    e.preventDefault();

    for (const file of e.dataTransfer.files) {
      if (file.path) {
        await openFileFromPath(file.path, null);
      } else {
        // Fallback when WebView doesn't expose native filesystem path
        const text = await file.text().catch(() => null);
        if (text === null) {
          showToast(`Cannot read dropped file "${file.name}"`, { tone: "warn" });
          continue;
        }
        hideWelcome();
        const route = routeDroppedPath(file.name);
        if (route === "warc") {
          showToast("WARC files require a local path — use Open File…", { tone: "warn" });
          continue;
        }
        newTab(route, {
          title: file.name,
          lang: route === "dsl" ? "dsl" : "html",
          content: text,
          dirty: true,
        });
      }
    }
  });
}

// ---------------------------------------------------------------- Unified Commands & Menu Bar

function initCommands() {
  commands = buildCommandRegistry({
    primaryTabs: PRIMARY_TABS,
    secondaryTabs: SECONDARY_TABS,
    newDslTab: () => { hideWelcome(); newTab("dsl"); },
    newSourceTab: () => { hideWelcome(); newTab("source"); },
    openFileDialog,
    openFolderDialog,
    saveActive: () => saveActiveTab(),
    saveAs: () => saveActiveTab(activeGroupName(), true),
    saveAll: saveAllTabs,
    closeActiveTab: () => closeTab(activeGroupName()),
    openSettings: () => settingsModal.open(),
    openFind: () => groups[activeGroupName()].editor.openFind(),
    formatHtmlPretty: () => formatSourceHtml(false),
    minifyHtml: () => formatSourceHtml(true),
    openInBrowser: openSourceInBrowser,
    toggleSidebar,
    toggleBottom,
    toggleLayout: () => applyLayoutMode(layoutMode === "three_col" ? "bottom_output" : "three_col"),
    toggleTheme,
    toggleDslViewMode: () => setDslViewMode(dslViewMode === "visual" ? "code" : "visual"),
    openCommandPalette: () => openCommandPaletteModal(commands),
    runPipeline,
    runBatchWorkspace: () => { showBottomTab("batch"); runBatch(); },
    prevSample: () => stepSample(-1),
    nextSample: () => stepSample(1),
    copyAsPython,
    showBottomTab,
    openSecondaryPanel,
  });

  const menuLayout = [
    {
      label: "File",
      items: [
        "file.new_dsl",
        "file.new_source",
        null,
        "file.open",
        "file.open_folder",
        null,
        "file.save",
        "file.save_as",
        "file.save_all",
        null,
        "file.close_tab",
        null,
        "file.settings",
      ],
    },
    {
      label: "Edit",
      items: [
        "edit.find",
        null,
        "edit.format_html",
        "edit.minify_html",
        "edit.open_browser",
      ],
    },
    {
      label: "View",
      items: [
        "view.sidebar",
        "view.bottom",
        "view.layout",
        null,
        "view.theme",
        "view.dsl_mode",
        null,
        "view.palette",
      ],
    },
    {
      label: "Run",
      items: [
        "run.pipeline",
        "run.batch",
        null,
        "run.prev_sample",
        "run.next_sample",
        null,
        "run.copy_python",
      ],
    },
    {
      label: "Tools",
      items: [
        ...PRIMARY_TABS.map(([id]) => `panel.${id}`),
        null,
        ...SECONDARY_TABS.map(([id]) => `tool.${id}`),
      ],
    },
  ];

  menuCtrl = renderMenuBar($("menubar"), commands, menuLayout);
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
    showToast(res.error, { tone: "error" });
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
    updateWindowTitle();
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
  showToast("Copied scraperpy Python snippet", { tone: "success" });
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
  $("batch-threads").value = appState.batch_threads ?? 4;
  $("right-out-compact").checked = Boolean(appState.run_config.compact);
  $("bot-out-compact").checked = Boolean(appState.run_config.compact);
  $("status-features").textContent = features.summary;

  explorer.setExpanded(appState.expanded_dirs || []);

  const editorPrefs = {
    fontSize: appState.editor_font_size ?? 13,
    tabSize: appState.editor_tab_size ?? 2,
    wordWrap: Boolean(appState.editor_word_wrap),
  };

  // Editors
  groups.source.editor = new CodeEditor($("source-editor-host"), {
    lang: "html",
    theme,
    palettes,
    ...editorPrefs,
    onRun: runPipeline,
    onFocus: () => { activePane = "source"; updateWindowTitle(); },
    onCursor: (ln, col) => ($("status-cursor").textContent = `Ln ${ln}, Col ${col}`),
    onChange: (txt) => {
      const t = activeTab("source");
      if (t) { t.content = txt; t.dirty = true; renderTabs("source"); updateWindowTitle(); }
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
    ...editorPrefs,
    onRun: runPipeline,
    onFocus: () => { activePane = "dsl"; updateWindowTitle(); },
    onCursor: (ln, col) => ($("status-cursor").textContent = `Ln ${ln}, Col ${col}`),
    onChange: (txt) => {
      const t = activeTab("dsl");
      if (t) { t.content = txt; t.dirty = true; renderTabs("dsl"); updateWindowTitle(); }
      syncScrapers(txt);
      scheduleLiveRun();
    },
  });

  rightOutEd = new CodeEditor($("right-output-host"), { lang: "json", theme, palettes, readOnly: true, ...editorPrefs, onRun: runPipeline });
  botOutEd = new CodeEditor($("bot-output-host"), { lang: "json", theme, palettes, readOnly: true, ...editorPrefs, onRun: runPipeline });
  qjsDbgEd = new CodeEditor($("qjs-dbg"), { lang: "json", theme, palettes, readOnly: true, ...editorPrefs });
  qjsShimEd = new CodeEditor($("qjs-shim"), { lang: "json", theme, palettes, readOnly: true, ...editorPrefs });
  queryExprEd = new CodeEditor($("query-expr-host"), { lang: "text", theme, palettes, value: "keys(@)", ...editorPrefs, onRun: () => $("btn-query-eval").click() });
  queryResEd = new CodeEditor($("query-res-host"), { lang: "json", theme, palettes, readOnly: true, ...editorPrefs });

  visualBuilder = new VisualDslBuilder($("visual-dsl-host"), {
    api,
    theme,
    palettes,
    onDslChange: (dsl) => {
      if (visualSyncing) return;
      visualSyncing = true;
      groups.dsl.editor.setText(dsl, { notify: false });
      const t = activeTab("dsl");
      if (t) { t.content = dsl; t.dirty = true; renderTabs("dsl"); updateWindowTitle(); }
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
  setupDragAndDrop();
  bindEvents();
  bindBackendEvents();
  batchTable.renderNow();

  if (!sidebarVisible) { $("sidebar").classList.add("hidden"); $("split-sidebar").classList.add("hidden"); }
  if (!bottomVisible) { $("bottom-drawer").classList.add("hidden"); $("split-bottom").classList.add("hidden"); }
  if (appState.sidebar_width) $("sidebar").style.width = `${appState.sidebar_width}px`;
  if (appState.bottom_height) $("bottom-drawer").style.height = `${appState.bottom_height}px`;
  if (appState.output_width) $("right-output-pane").style.flex = `0 0 ${appState.output_width}px`;
  if (appState.source_pane_ratio > 0.1) {
    $("source-pane").style.flex = `${appState.source_pane_ratio} 1 0%`;
  }

  syncModeUi();
  applyLayoutMode(layoutMode);

  // Restore session
  let hasWs = false;
  if (appState.last_workspace) {
    const res = await api.set_workspace(appState.last_workspace);
    if (res.ok) {
      workspaceRoot = res.path;
      $("exp-ws-name").textContent = res.name;
      explorer.setRootEntries(res.entries);
      if (explorer.getExpanded().length) explorer.refresh({ force: false });
      setBatchFolder(res.path, false);
      hasWs = true;
    }
  }
  for (const p of appState.open_source_tabs || []) {
    await openFileFromPath(p, "source", { silent: true });
  }
  for (const p of appState.open_dsl_tabs || []) {
    await openFileFromPath(p, "dsl", { silent: true });
  }
  if (appState.active_source_tab) {
    const t = groups.source.tabs.find((x) => x.path === appState.active_source_tab);
    if (t) activateTab("source", t.id);
  }
  if (appState.active_dsl_tab) {
    const t = groups.dsl.tabs.find((x) => x.path === appState.active_dsl_tab);
    if (t) activateTab("dsl", t.id);
  }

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
    updateWindowTitle();
    if (groups.dsl.editor.getText().trim() && groups.source.editor.getText().trim()) runPipeline();
  }
}

function bindEvents() {
  initCommands();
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
  $("btn-cmd-palette").onclick = () => openCommandPaletteModal(commands);
  $("btn-settings").onclick = () => settingsModal.open();

  // Explorer
  $("btn-exp-folder").onclick = openFolderDialog;
  $("btn-exp-open-footer").onclick = openFolderDialog;
  $("btn-wel-folder").onclick = openFolderDialog;
  $("btn-wel-file").onclick = openFileDialog;
  $("btn-wel-blank").onclick = () => { hideWelcome(); ensureBlankTabs(); };
  $("btn-exp-refresh").onclick = () => explorer.refresh({ force: true });
  $("btn-exp-new").onclick = () => {
    if (!workspaceRoot) return openFolderDialog();
    explorer.startInlineCreate(workspaceRoot, "file");
  };
  $("exp-filter").oninput = () => explorer.refresh({ force: false });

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
  const copyOut = () => { navigator.clipboard?.writeText(rightOutEd.getText()); showToast("Copied output", { tone: "success" }); };
  $("btn-right-out-copy").onclick = copyOut;
  $("btn-bot-out-copy").onclick = copyOut;
  const saveOut = async () => {
    const dest = await api.dialog_save_file(".json", "output.json");
    if (dest) { await api.write_file(dest, rightOutEd.getText()); showToast("Saved output", { tone: "success" }); }
  };
  $("btn-right-out-save").onclick = saveOut;
  $("btn-bot-out-save").onclick = saveOut;

  // Metrics copy
  $("btn-metrics-copy").onclick = () => {
    if (lastResult?.metrics) {
      navigator.clipboard?.writeText(JSON.stringify(lastResult.metrics, null, 2));
      showToast("Copied metrics JSON", { tone: "success" });
    }
  };

  // More tools menu
  const mtMenu = $("more-tools-menu");
  mtMenu.innerHTML = SECONDARY_TABS.map(([id, lbl]) => `<button type="button" class="menu-item" data-tool="${id}">${lbl}</button>`).join("");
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
  $("batch-threads").onchange = () => persistState();
  $("btn-batch-run").onclick = runBatch;
  $("btn-batch-cancel").onclick = () => api.cancel_batch();
  $("batch-search").oninput = () => batchTable.render();
  $("batch-pills").querySelectorAll(".pill").forEach((p) => {
    p.onclick = () => batchTable.setFilter(p.dataset.filter);
  });

  const expMenu = $("batch-export-menu");
  expMenu.innerHTML = [
    ["Export NDJSON…", "ndjson", ".ndjson"],
    ["Export JSON Array…", "json_array", ".json"],
    ["Export JSON Object…", "json_object", ".json"],
    ["Export to Directory…", "out_dir", null],
  ].map(([lbl, fmt, ext]) => `<button type="button" class="menu-item" data-fmt="${fmt}" data-ext="${ext || ""}">${lbl}</button>`).join("");
  expMenu.querySelectorAll(".menu-item").forEach((b) => {
    b.onclick = async () => {
      expMenu.classList.add("hidden");
      const fmt = b.dataset.fmt;
      const dest = fmt === "out_dir" ? await api.dialog_open_folder() : await api.dialog_save_file(b.dataset.ext, `batch${b.dataset.ext}`);
      if (!dest) return;
      const res = await api.export_batch(fmt, dest, batchTable.getFilter(), $("batch-search").value, Boolean(appState.run_config.compact));
      showToast(res.ok ? `Exported ${res.count} items` : res.error, { tone: res.ok ? "success" : "error" });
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
    menuCtrl?.close();
    $("context-menu").classList.add("hidden");
    $("more-tools-menu").classList.add("hidden");
    $("batch-export-menu").classList.add("hidden");
  });

  // Global shortcuts
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && menuCtrl?.isOpen()) {
      menuCtrl.close();
      return;
    }
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key === ",") { e.preventDefault(); settingsModal.open(); }
    else if (mod && e.key === "Enter") { e.preventDefault(); runPipeline(); }
    else if (mod && e.shiftKey && e.key.toLowerCase() === "p") { e.preventDefault(); openCommandPaletteModal(commands); }
    else if (mod && e.shiftKey && e.key.toLowerCase() === "o") { e.preventDefault(); openFolderDialog(); }
    else if (mod && e.shiftKey && e.key.toLowerCase() === "s") { e.preventDefault(); saveActiveTab(activeGroupName(), true); }
    else if (mod && e.key.toLowerCase() === "s") { e.preventDefault(); saveActiveTab(); }
    else if (mod && e.key.toLowerCase() === "o") { e.preventDefault(); openFileDialog(); }
    else if (mod && e.key.toLowerCase() === "n") { e.preventDefault(); hideWelcome(); newTab("dsl"); }
    else if (mod && e.key.toLowerCase() === "w") { e.preventDefault(); closeTab(activeGroupName()); }
    else if (mod && e.key.toLowerCase() === "b") { e.preventDefault(); toggleSidebar(); }
    else if (mod && e.key.toLowerCase() === "j") { e.preventDefault(); toggleBottom(); }
    else if (mod && e.key === "PageDown") { e.preventDefault(); cycleTab(1); }
    else if (mod && e.key === "PageUp") { e.preventDefault(); cycleTab(-1); }
    else if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); stepSample(-1); }
    else if (e.altKey && e.key === "ArrowRight") { e.preventDefault(); stepSample(1); }
  });
}

function bindBackendEvents() {
  onEvent("pipeline:result", handlePipelineResult);
  onEvent("app:close_requested", () => handleCloseRequest());
  onEvent("batch:progress", (p) => {
    batchTable.pushResult(p.item);
    const pct = p.total ? Math.round((p.done / p.total) * 100) : 0;
    $("batch-progress-bar").style.width = `${pct}%`;
    $("batch-status").textContent = `${p.done} / ${p.total}`;
  });
  onEvent("batch:done", (p) => {
    batchRunning = false;
    $("btn-batch-cancel").disabled = true;
    $("btn-batch-run").disabled = false;
    $("btn-batch-export").disabled = batchTable.getResults().length === 0;
    $("batch-status").textContent = p.cancelled ? `Cancelled (${p.done}/${p.total})` : `Done (${p.done}/${p.total})`;
    if (p.coverage?.length) {
      $("batch-coverage").textContent =
        "Coverage: " + p.coverage.slice(0, 8).map((c) => `${c.field} ${c.present}/${c.total}`).join(" · ");
    } else {
      $("batch-coverage").textContent = "Coverage: —";
    }
    batchTable.render();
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
