/** Pure trace formatting, diff detection, and filtering helpers. */

export const TRACE_KIND_META = {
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

export function formatTraceNs(ns) {
  if (typeof ns !== "number" || ns < 0) return "0 µs";
  if (ns >= 1_000_000) return `${(ns / 1_000_000).toFixed(2)} ms`;
  return `${(ns / 1_000).toFixed(1)} µs`;
}

export function truncateTraceVal(val, maxLen = 72) {
  let s;
  try {
    s = JSON.stringify(val);
  } catch {
    s = String(val);
  }
  if (s === undefined) return "undefined";
  return s.length > maxLen ? `${s.slice(0, maxLen - 1)}…` : s;
}

export function formatTraceJson(val) {
  try {
    return JSON.stringify(val, null, 2);
  } catch {
    return String(val);
  }
}

export function traceNodeHasDiff(node) {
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

export function traceNodeMatchesFilter(node, mode, query) {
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
    ...(Array.isArray(node.dict_diff)
      ? node.dict_diff.map((d) => `${d.op} ${d.path} ${truncateTraceVal(d.new, 120)}`)
      : []),
    ...(node.values_diff?.added || []).map((v) => String(v)),
    ...(node.values_diff?.removed || []).map((v) => String(v)),
    ...(node.values_diff?.modified || []).map((m) => `${m.old} ${m.new}`),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return hay.includes(q);
}

export function traceSubtreeHasMatch(node, mode, query) {
  if (traceNodeMatchesFilter(node, mode, query)) return true;
  if (Array.isArray(node.children)) {
    return node.children.some((c) => traceSubtreeHasMatch(c, mode, query));
  }
  return false;
}
