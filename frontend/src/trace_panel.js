/** Visual Step Trace tree viewer and inspector panel. */

import { CodeEditor } from "./editor.js";
import {
  TRACE_KIND_META,
  formatTraceJson,
  formatTraceNs,
  traceSubtreeHasMatch,
  truncateTraceVal,
} from "./trace_utils.js";
import { esc } from "./utils.js";

const $ = (id) => document.getElementById(id);

export function createTracePanel(ctx) {
  let lastTraceReport = null;
  let lastTraceText = "";
  let traceViewMode = "visual";
  let traceFilterMode = "all"; // "all" | "diffs" | "errors" | "skips"
  let traceSearchQuery = "";
  let traceSelectedKey = null;
  let traceNodeMap = new Map();
  let traceEd = null;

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
    if (!ctx.getFeatures().has_debug_trace) {
      host.innerHTML = `<div class="scroll-body"><div class="card">
        <div class="bold" style="margin-bottom:6px">Step-by-Step Debugger (DebugSession) Not Bundled</div>
        <div class="muted xs">The installed xsel2 wheel (v${esc(ctx.getFeatures().version)}, ${esc(ctx.getFeatures().dom_backend)}) does not include <code>_scraperpy_debug.DebugSession</code> (HAS_DEBUG_TRACE = False).</div>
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
    traceEd = new CodeEditor($("trace-ed-host"), {
      lang: "json",
      theme: ctx.getTheme(),
      palettes: ctx.getPalettes(),
      readOnly: true,
    });
    ctx.onEditorCreated?.("traceEd", traceEd);

    $("btn-trace-visual").onclick = () => setTraceViewMode("visual");
    $("btn-trace-json").onclick = () => setTraceViewMode("json");

    $("btn-trace-copy").onclick = async () => {
      if (!lastTraceText) return;
      try {
        await navigator.clipboard.writeText(lastTraceText);
        ctx.showToast("Trace JSON copied");
      } catch {
        ctx.showToast("Copy failed");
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
        ctx.gotoDslLocation?.(ln, col);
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
      const res = await ctx.getApi().run_trace(
        ctx.getDslText(),
        ctx.getSourceText(),
        ctx.snapshotConfig().scraper_name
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

  return { initTracePanel, renderTraceVisual, setTraceViewMode };
}
