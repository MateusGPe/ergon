import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SRC_DIR = path.resolve(__dirname, "../src");

// Top-level state/functions owned by main.js that extracted modules must receive via ctx.
const MAIN_GLOBALS = [
  "api",
  "appState",
  "features",
  "palettes",
  "theme",
  "layoutMode",
  "autoRunMode",
  "sidebarVisible",
  "bottomVisible",
  "activeBottomTab",
  "openSecondary",
  "activePane",
  "dslViewMode",
  "setDslViewMode",
  "visualSyncing",
  "htmlMinified",
  "runSeq",
  "lastResult",
  "snapshotConfig",
  "batchTargetFolder",
  "batchWorkspaceFolder",
  "batchRunning",
  "sampleFiles",
  "sampleIndex",
  "workspaceRoot",
  "tabCounter",
  "groups",
  "rightOutEd",
  "botOutEd",
  "qjsDbgEd",
  "qjsShimEd",
  "queryExprEd",
  "queryResEd",
  "traceEd",
  "warcOutEd",
  "eidosModelEd",
  "eidosCtxEd",
  "eidosOutEd",
  "visualBuilder",
];

function stripCommentsAndStrings(code) {
  return code
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/\/\/.*$/gm, "")
    .replace(/`(?:\\[\s\S]|[^`])*`/g, "``")
    .replace(/"(?:\\.|[^"\\])*"/g, '""')
    .replace(/'(?:\\.|[^'\\])*'/g, "''");
}

function escapeRe(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

describe("frontend extracted module integrity", () => {
  const skip = new Set(["main.js", "visual_builder.js", "editor.js", "bridge.js"]);
  const files = fs
    .readdirSync(SRC_DIR)
    .filter((f) => f.endsWith(".js") && !skip.has(f))
    .sort();

  it("does not reference undeclared main.js globals or functions", () => {
    const violations = [];
    for (const file of files) {
      const raw = fs.readFileSync(path.join(SRC_DIR, file), "utf8");
      const code = stripCommentsAndStrings(raw);
      for (const name of MAIN_GLOBALS) {
        const re = new RegExp(`(?<![.\\w$])${escapeRe(name)}(?![\\w$:])`, "g");
        if (!re.test(code)) continue;
        // Allowed if declared locally in the module (let/const/var/function/param destructuring).
        const declared = new RegExp(
          `\\b(?:let|const|var|function)\\s+${escapeRe(name)}\\b|\\{[^}]*\\b${escapeRe(name)}\\b[^}]*\\}\\s*=`
        );
        if (declared.test(code)) continue;
        violations.push(`${file}: undeclared reference to '${name}'`);
      }
    }
    assert.deepEqual(violations, []);
  });
});
