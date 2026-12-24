import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  formatTraceNs,
  truncateTraceVal,
  traceNodeHasDiff,
  traceNodeMatchesFilter,
  traceSubtreeHasMatch,
} from "../src/trace_utils.js";

describe("trace_utils", () => {
  it("formats nanoseconds into µs and ms", () => {
    assert.equal(formatTraceNs(500), "0.5 µs");
    assert.equal(formatTraceNs(2_500_000), "2.50 ms");
    assert.equal(formatTraceNs(-1), "0 µs");
    assert.equal(formatTraceNs(null), "0 µs");
  });

  it("truncates long serialized values with ellipsis", () => {
    assert.equal(truncateTraceVal("short", 20), '"short"');
    const out = truncateTraceVal("a".repeat(30), 10);
    assert.equal(out.length, 10);
    assert.ok(out.endsWith("…"));
    assert.equal(truncateTraceVal(undefined), "undefined");
  });

  it("detects diffs across values_diff, dict_diff, and slots_diff", () => {
    assert.equal(traceNodeHasDiff({}), false);
    assert.equal(traceNodeHasDiff({ values_diff: { added: ["x"] } }), true);
    assert.equal(traceNodeHasDiff({ dict_diff: [{ op: "set", path: "title" }] }), true);
    assert.equal(traceNodeHasDiff({ slots_diff: { changed: ["s1"] } }), true);
  });

  it("filters nodes by mode and search query including subtrees", () => {
    const child = { kind: "StepExec", name: "trim", error: "boom", values_diff: { added: ["ok"] } };
    const root = { kind: "ScraperRun", name: "main", children: [child] };

    assert.equal(traceNodeMatchesFilter(root, "errors", ""), false);
    assert.equal(traceNodeMatchesFilter(child, "errors", "boom"), true);
    assert.equal(traceSubtreeHasMatch(root, "errors", "trim"), true);
    assert.equal(traceSubtreeHasMatch(root, "skips", ""), false);
  });
});
