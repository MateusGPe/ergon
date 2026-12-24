import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { esc } from "../src/utils.js";

describe("esc", () => {
  it("escapes HTML special characters", () => {
    assert.equal(esc('<a href="x">&</a>'), "&lt;a href=&quot;x&quot;&gt;&amp;&lt;/a&gt;");
  });

  it("handles null and undefined safely", () => {
    assert.equal(esc(null), "");
    assert.equal(esc(undefined), "");
  });
});
