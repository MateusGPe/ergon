import { describe, it } from "node:test";
import assert from "node:assert/strict";
import {
  parseErrorLocation,
  computeBatchWindow,
  formatWindowTitle,
  routeDroppedPath,
  filterCommands,
} from "../src/gui_helpers.js";

describe("parseErrorLocation", () => {
  it("parses line and column formats", () => {
    assert.deepEqual(parseErrorLocation("Syntax error at line 12, column 5"), { line: 12, col: 5 });
    assert.deepEqual(parseErrorLocation("Unexpected token (line 7, col 3)"), { line: 7, col: 3 });
    assert.deepEqual(parseErrorLocation("Error on line 4:9"), { line: 4, col: 9 });
    assert.deepEqual(parseErrorLocation("Parse error on line 8"), { line: 8, col: 1 });
    assert.deepEqual(parseErrorLocation("parser.dsl 15:2 unexpected '}'"), { line: 15, col: 2 });
  });

  it("returns null when no location is present", () => {
    assert.equal(parseErrorLocation("Generic failure"), null);
    assert.equal(parseErrorLocation(""), null);
    assert.equal(parseErrorLocation(null), null);
  });
});

describe("computeBatchWindow", () => {
  it("returns empty window for zero rows", () => {
    assert.deepEqual(computeBatchWindow(0, 0, 26, 260, 5), {
      start: 0,
      end: 0,
      padTop: 0,
      padBottom: 0,
    });
  });

  it("computes virtual window with overscan and padding", () => {
    const win = computeBatchWindow(1000, 260, 26, 260, 4);
    // firstVisible = 10, visibleCount = 11 -> start = 6, end = 25
    assert.equal(win.start, 6);
    assert.equal(win.end, 25);
    assert.equal(win.padTop, 6 * 26);
    assert.equal(win.padBottom, (1000 - 25) * 26);
  });

  it("clamps end to total rows", () => {
    const win = computeBatchWindow(5, 0, 26, 500, 10);
    assert.equal(win.start, 0);
    assert.equal(win.end, 5);
    assert.equal(win.padTop, 0);
    assert.equal(win.padBottom, 0);
  });
});

describe("formatWindowTitle", () => {
  it("includes dirty marker, tab title, workspace, and app name", () => {
    assert.equal(
      formatWindowTitle({ tabTitle: "scraper.dsl", dirty: true, workspaceName: "demo" }),
      "● scraper.dsl — demo — Ergon"
    );
    assert.equal(
      formatWindowTitle({ tabTitle: "page.html", dirty: false, workspaceName: "" }),
      "page.html — Ergon"
    );
    assert.equal(formatWindowTitle({}), "Ergon");
  });
});

describe("routeDroppedPath", () => {
  it("routes by extension", () => {
    assert.equal(routeDroppedPath("/tmp/a.dsl"), "dsl");
    assert.equal(routeDroppedPath("/tmp/site.warc.gz"), "warc");
    assert.equal(routeDroppedPath("/tmp/site.wacz"), "warc");
    assert.equal(routeDroppedPath("/tmp/page.html"), "source");
    assert.equal(routeDroppedPath("/tmp/data.json"), "source");
  });
});

describe("filterCommands", () => {
  const cmds = [
    { group: "File", label: "Save All" },
    { group: "View", label: "Toggle Theme" },
    { group: "Run", label: "Run Batch on Workspace" },
  ];

  it("filters multi-token queries case-insensitively", () => {
    assert.equal(filterCommands(cmds, "").length, 3);
    assert.deepEqual(
      filterCommands(cmds, "run batch").map((c) => c.label),
      ["Run Batch on Workspace"]
    );
    assert.equal(filterCommands(cmds, "nonexistent").length, 0);
  });
});
