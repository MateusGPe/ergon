/** QuickJS configuration, mocks, and debug-result panel. */

import { esc } from "./utils.js";

const $ = (id) => document.getElementById(id);

export function createQuickJsPanel(ctx) {
  function renderQuickJsMocks() {
    const cfg = ctx.getAppState().run_config;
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
      ctx.persistState();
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
        ctx.persistState();
      };
      row.querySelector("button").onclick = () => {
        cfg.js_mocks.splice(idx, 1);
        renderQuickJsMocks();
        ctx.persistState();
      };
      list.appendChild(row);
    });
  }

  function renderQuickJsConfig() {
    const cfg = ctx.getAppState().run_config;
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
      ctx.persistState();
    };
    wrap.querySelectorAll("input, select").forEach((el) => (el.onchange = apply));
    renderQuickJsMocks();
  }

  function renderQuickJsResult(r) {
    const { qjsDbgEd, qjsShimEd } = ctx.getEditors();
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
        ctx.getAppState().run_config.js_mocks.push({ kind: "value", path: p, value: "null", enabled: true });
        renderQuickJsMocks();
        ctx.persistState();
        ctx.showToast(`Added mock for ${p}`);
      };
      needed.appendChild(row);
    }
  }

  return { renderQuickJsConfig, renderQuickJsMocks, renderQuickJsResult };
}
