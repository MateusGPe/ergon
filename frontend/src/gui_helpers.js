/**
 * Pure, framework-free GUI helpers (unit-tested in frontend/tests/).
 */

/**
 * Best-effort extraction of { line, col } from an xsel2 or Python error string.
 * Returns null if no line number is detected.
 */
export function parseErrorLocation(message) {
  const text = String(message ?? "");
  if (!text) return null;

  // Patterns: "line 12, column 5", "line 12, col 5", "line 12:5", "line 12"
  const lineColMatch = text.match(/\bline\s+(\d+)(?:\s*[,:]\s*(?:col(?:umn)?\s*)?(\d+))?/i);
  if (lineColMatch) {
    const line = Math.max(1, parseInt(lineColMatch[1], 10));
    const col = lineColMatch[2] ? Math.max(1, parseInt(lineColMatch[2], 10)) : 1;
    return { line, col };
  }

  // Patterns: "12:5" or "(12:5)" or "L12:C5"
  const compactMatch = text.match(/(?:^|[\s(])L?(\d+):C?(\d+)(?:$|[\s),])/);
  if (compactMatch) {
    const line = Math.max(1, parseInt(compactMatch[1], 10));
    const col = Math.max(1, parseInt(compactMatch[2], 10));
    return { line, col };
  }

  return null;
}

/**
 * Virtualization window calculator for fixed-height table rows.
 */
export function computeBatchWindow(totalRows, scrollTop, rowHeight, viewportHeight, overscan = 10) {
  const total = Math.max(0, Number(totalRows) || 0);
  const rh = Math.max(1, Number(rowHeight) || 26);
  const vh = Math.max(0, Number(viewportHeight) || 300);
  const st = Math.max(0, Number(scrollTop) || 0);
  const os = Math.max(0, Number(overscan) || 0);

  if (total === 0) {
    return { start: 0, end: 0, padTop: 0, padBottom: 0 };
  }

  const firstVisible = Math.floor(st / rh);
  const visibleCount = Math.ceil(vh / rh) + 1;
  const start = Math.max(0, Math.min(total - 1, firstVisible - os));
  const end = Math.min(total, firstVisible + visibleCount + os);
  const padTop = start * rh;
  const padBottom = Math.max(0, (total - end) * rh);
  return { start, end, padTop, padBottom };
}

/**
 * Formats the native window title reflecting active tab, dirty marker, and workspace.
 */
export function formatWindowTitle({ tabTitle = "", dirty = false, workspaceName = "" } = {}) {
  const parts = [];
  if (tabTitle) {
    parts.push(`${dirty ? "● " : ""}${tabTitle}`);
  }
  if (workspaceName) {
    parts.push(workspaceName);
  }
  parts.push("Ergon");
  return parts.join(" — ");
}

/**
 * Determines how a dropped file path should be routed.
 * Returns "warc" | "dsl" | "source".
 */
export function routeDroppedPath(filePath) {
  const low = String(filePath ?? "").toLowerCase();
  if (/\.(warc|warc\.gz|warc\.zst|wacz)$/.test(low)) return "warc";
  if (low.endsWith(".dsl")) return "dsl";
  return "source";
}

/**
 * Multi-token case-insensitive filter for command palette items.
 */
export function filterCommands(commands, query) {
  const q = String(query ?? "").trim().toLowerCase();
  if (!q) return commands;
  const tokens = q.split(/\s+/);
  return commands.filter((cmd) => {
    const hay = `${cmd.group} ${cmd.label}`.toLowerCase();
    return tokens.every((t) => hay.includes(t));
  });
}
