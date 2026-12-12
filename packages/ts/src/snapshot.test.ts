/** Unit tests for snapshot rendering logic. */

import assert from "node:assert/strict";
import { describe, it } from "vitest";
import { renderSnapshot } from "./snapshot.js";

function render(lines: string[], cols = 20): string {
  const buffer = lines.map((line) => [...line.padEnd(cols)]);
  return renderSnapshot(buffer, cols);
}

describe("renderSnapshot", () => {
  it("wraps content in box borders", () => {
    const snap = render(["hello", "world"], 10);
    const lines = snap.split("\n");
    assert.equal(lines[0], `╭${"─".repeat(10)}╮`);
    assert.equal(lines.at(-1), `╯${"─".repeat(10)}╰`);
  });

  it("uses vertical bars for content rows", () => {
    const snap = render(["hello"], 10);
    const lines = snap.split("\n");
    assert.ok(lines[1]?.startsWith("│"));
    assert.ok(lines[1]?.endsWith("│"));
  });

  it("pads content to full width", () => {
    const snap = render(["hi"], 10);
    const lines = snap.split("\n");
    // Content line: border + 10 chars + border = 12 total
    assert.equal(lines[1]?.length, 12);
  });

  it("preserves content text", () => {
    const snap = render(["Hello, World!"], 20);
    assert.ok(snap.includes("Hello, World!"));
  });

  it("renders correct number of rows", () => {
    const snap = render(["line1", "line2", "line3"], 10);
    const lines = snap.split("\n");
    // 1 top border + 3 content + 1 bottom border
    assert.equal(lines.length, 5);
  });

  it("is stable across calls", () => {
    const snap1 = render(["stable content"], 20);
    const snap2 = render(["stable content"], 20);
    assert.equal(snap1, snap2);
  });
});
