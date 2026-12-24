/**
 * Throttled, windowed Batch Runner table renderer.
 */

import { esc } from "./utils.js";
import { computeBatchWindow } from "./gui_helpers.js";

const ROW_HEIGHT = 26;

export function createBatchTableController({ onInspectItem }) {
  let results = [];
  let filter = "all";
  let selectedPath = "";
  let rafId = 0;
  let scrollBound = false;

  const $ = (id) => document.getElementById(id);

  function getWrap() {
    return document.querySelector(".batch-table-wrap");
  }

  function bindScroll() {
    if (scrollBound) return;
    const wrap = getWrap();
    if (!wrap) return;
    scrollBound = true;
    wrap.addEventListener("scroll", () => scheduleRender(), { passive: true });
  }

  function getFilteredRows() {
    const q = ($("batch-search")?.value || "").trim().toLowerCase();
    return results.filter(
      (r) => (filter === "all" || r.status === filter) && (!q || r.name.toLowerCase().includes(q))
    );
  }

  function updatePills() {
    const counts = { all: results.length, ok: 0, empty: 0, failed: 0 };
    for (const r of results) counts[r.status] = (counts[r.status] || 0) + 1;
    $("batch-pills")?.querySelectorAll(".pill").forEach((p) => {
      const f = p.dataset.filter;
      p.classList.toggle("active", f === filter);
      const label = f === "all" ? "All" : f === "ok" ? "OK" : f === "empty" ? "Empty" : "Failed";
      p.textContent = `${label} (${counts[f] || 0})`;
    });
  }

  function renderNow() {
    rafId = 0;
    bindScroll();
    updatePills();
    const tbody = $("batch-tbody");
    const wrap = getWrap();
    if (!tbody || !wrap) return;

    const rows = getFilteredRows();
    if (!rows.length) {
      const msg = results.length
        ? "No batch rows match the current filter."
        : "Run a batch extraction to inspect per-file results here.";
      tbody.innerHTML = `<tr class="empty-row"><td colspan="4" class="empty-state xs">${esc(msg)}</td></tr>`;
      return;
    }

    const { start, end, padTop, padBottom } = computeBatchWindow(
      rows.length,
      wrap.scrollTop,
      ROW_HEIGHT,
      wrap.clientHeight || 220,
      12
    );

    const frag = document.createDocumentFragment();
    if (padTop > 0) {
      const sp = document.createElement("tr");
      sp.className = "spacer-row";
      sp.style.height = `${padTop}px`;
      sp.innerHTML = `<td colspan="4"></td>`;
      frag.appendChild(sp);
    }

    for (let i = start; i < end; i++) {
      const r = rows[i];
      const tr = document.createElement("tr");
      tr.className = r.path === selectedPath ? "selected" : "";
      tr.style.height = `${ROW_HEIGHT}px`;
      const cls = r.status === "ok" ? "ok-text" : r.status === "empty" ? "warn-text" : "err-text";
      tr.innerHTML = `<td class="${cls} bold">${r.status.toUpperCase()}</td><td class="truncate" title="${esc(r.path)}">${esc(r.name)}</td><td style="text-align:right">${r.elapsed_ms.toFixed(1)} ms</td><td class="truncate">${esc(r.preview)}</td>`;
      tr.onclick = () => {
        selectedPath = r.path;
        tbody.querySelectorAll("tr.selected").forEach((x) => x.classList.remove("selected"));
        tr.classList.add("selected");
        onInspectItem?.(r);
      };
      frag.appendChild(tr);
    }

    if (padBottom > 0) {
      const sp = document.createElement("tr");
      sp.className = "spacer-row";
      sp.style.height = `${padBottom}px`;
      sp.innerHTML = `<td colspan="4"></td>`;
      frag.appendChild(sp);
    }

    tbody.innerHTML = "";
    tbody.appendChild(frag);
  }

  function scheduleRender() {
    if (rafId) return;
    rafId = requestAnimationFrame(renderNow);
  }

  return {
    setResults(items) {
      results = items;
      scheduleRender();
    },
    pushResult(item) {
      results.push(item);
      scheduleRender();
    },
    getResults() {
      return results;
    },
    clear() {
      results = [];
      selectedPath = "";
      const wrap = getWrap();
      if (wrap) wrap.scrollTop = 0;
      renderNow();
    },
    setFilter(f) {
      filter = f;
      const wrap = getWrap();
      if (wrap) wrap.scrollTop = 0;
      scheduleRender();
    },
    getFilter() {
      return filter;
    },
    render: scheduleRender,
    renderNow,
  };
}
