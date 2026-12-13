/** Unit tests for expect() polling, color matching, and assertion classes. */

import assert from "node:assert/strict";
import { describe, it, vi } from "vitest";
import {
  LocatorAssertions,
  TerminalAssertions,
  colorMatches,
  expect,
  normalizeColor,
  poll,
  pollNegative,
} from "./expect.js";
import { Locator } from "./locator.js";
import { Terminal, feed } from "./terminal.js";

function rejectsWith(promise: Promise<void>, pattern?: RegExp): Promise<void> {
  return assert.rejects(promise, (err: unknown) => {
    assert.ok(err instanceof assert.AssertionError);
    if (pattern) {
      assert.match(err.message, pattern);
    }
    return true;
  });
}

describe("normalizeColor", () => {
  it("lowercases", () => {
    assert.equal(normalizeColor("RED"), "red");
  });

  it("strips whitespace", () => {
    assert.equal(normalizeColor("  red  "), "red");
  });
});

describe("colorMatches", () => {
  it("matches exact color", () => {
    assert.ok(colorMatches("red", "red"));
  });

  it("is case insensitive", () => {
    assert.ok(colorMatches("Red", "red"));
    assert.ok(colorMatches("RED", "red"));
  });

  it("matches alias darkred to red", () => {
    assert.ok(colorMatches("darkred", "red"));
  });

  it("matches alias darkgreen to green", () => {
    assert.ok(colorMatches("darkgreen", "green"));
  });

  it("matches alias brown to yellow", () => {
    assert.ok(colorMatches("brown", "yellow"));
  });

  it("matches alias darkcyan to cyan", () => {
    assert.ok(colorMatches("darkcyan", "cyan"));
  });

  it("matches alias darkmagenta to magenta", () => {
    assert.ok(colorMatches("darkmagenta", "magenta"));
  });

  it("matches alias darkblue to blue", () => {
    assert.ok(colorMatches("darkblue", "blue"));
  });

  it("matches alias lightgray to white", () => {
    assert.ok(colorMatches("lightgray", "white"));
  });

  it("rejects mismatched colors", () => {
    assert.ok(!colorMatches("red", "green"));
    assert.ok(!colorMatches("blue", "red"));
  });

  it("matches default color", () => {
    assert.ok(colorMatches("default", "default"));
  });

  it("rejects unknown expected with no alias", () => {
    assert.ok(!colorMatches("red", "unknown_color"));
  });

  it("matches black", () => {
    assert.ok(colorMatches("black", "black"));
  });
});

describe("poll", () => {
  it("returns immediately when check passes", async () => {
    await poll(() => true, { timeout: 1000 });
  });

  it("raises on timeout", async () => {
    await rejectsWith(
      poll(() => false, { timeout: 200, failureMessage: "timed out" }),
      /timed out/,
    );
  });

  it("includes screen in error", async () => {
    await rejectsWith(
      poll(() => false, {
        timeout: 200,
        failureMessage: "fail",
        screenFn: () => "screen content here",
      }),
      /screen content here/,
    );
  });

  it("does not include screen when no screenFn", async () => {
    await assert.rejects(
      poll(() => false, { timeout: 200, failureMessage: "just fail" }),
      (err: unknown) => {
        assert.ok(err instanceof assert.AssertionError);
        assert.ok(!err.message.includes("Screen content"));
        return true;
      },
    );
  });

  it("waits for condition to become true", async () => {
    const state = { count: 0 };

    const check = () => {
      state.count += 1;
      return state.count >= 3;
    };

    await poll(check, { timeout: 2000, interval: 50 });
    assert.ok(state.count >= 3);
  });

  it("respects custom interval", async () => {
    const state = { count: 0 };

    const check = () => {
      state.count += 1;
      return state.count >= 2;
    };

    await poll(check, { timeout: 2000, interval: 10 });
    assert.ok(state.count >= 2);
  });

  it("stops at the deadline instead of sleeping a full interval", async () => {
    const start = performance.now();
    await assert.rejects(poll(() => false, { timeout: 10, interval: 1000 }));
    assert.ok(performance.now() - start < 500);
  });

  it("checks once more at the deadline", async () => {
    let count = 0;
    await poll(() => ++count >= 2, { timeout: 20, interval: 1000 });
    assert.equal(count, 2);
  });

  it("checks once when the timeout is zero", async () => {
    let count = 0;
    await poll(() => ++count >= 1, { timeout: 0 });
    assert.equal(count, 1);
  });
});

describe("pollNegative", () => {
  it("returns immediately when check is false", async () => {
    await pollNegative(() => false, { timeout: 1000 });
  });

  it("raises when check stays true", async () => {
    await rejectsWith(
      pollNegative(() => true, {
        timeout: 200,
        failureMessage: "still visible",
      }),
    );
  });

  it("includes screen in error", async () => {
    await rejectsWith(
      pollNegative(() => true, {
        timeout: 200,
        failureMessage: "fail",
        screenFn: () => "screen dump",
      }),
      /screen dump/,
    );
  });

  it("waits for condition to become false", async () => {
    const state = { count: 0 };

    const check = () => {
      state.count += 1;
      return state.count < 3;
    };

    await pollNegative(check, { timeout: 2000, interval: 50 });
    assert.ok(state.count >= 3);
  });
});

async function locate(
  screen: string,
  text: string,
): Promise<LocatorAssertions> {
  const term = new Terminal("echo test", { rows: 5, cols: 40 });
  await feed(term, screen);
  return new LocatorAssertions(term.getByText(text));
}

describe("locator assertions", () => {
  it("toBeVisible passes when visible", async () => {
    const assertions = await locate("PRESENT", "PRESENT");
    await assertions.toBeVisible({ timeout: 500 });
  });

  it("toBeVisible raises when not visible", async () => {
    const assertions = await locate("other", "MISSING");
    await rejectsWith(assertions.toBeVisible({ timeout: 200 }), /MISSING/);
  });

  it("notToBeVisible passes when not visible", async () => {
    const assertions = await locate("other", "MISSING");
    await assertions.notToBeVisible({ timeout: 500 });
  });

  it("notToBeVisible raises when visible", async () => {
    const assertions = await locate("PRESENT", "PRESENT");
    await rejectsWith(assertions.notToBeVisible({ timeout: 200 }), /PRESENT/);
  });

  it("includes the screen in failure messages", async () => {
    const assertions = await locate("on screen", "MISSING");
    await rejectsWith(
      assertions.toBeVisible({ timeout: 200 }),
      /Screen content:\non screen/,
    );
  });

  it("toContainText passes", async () => {
    const assertions = await locate("Hello World", "Hello World");
    await assertions.toContainText("World", { timeout: 500 });
  });

  it("toContainText raises on mismatch", async () => {
    const assertions = await locate("Hello", "Hello");
    await rejectsWith(assertions.toContainText("NOPE", { timeout: 200 }));
  });

  it("toHaveFgColor passes", async () => {
    const assertions = await locate("\x1b[31mE\x1b[0m", "E");
    await assertions.toHaveFgColor("red", { timeout: 500 });
  });

  it("toHaveFgColor raises on mismatch", async () => {
    const assertions = await locate("\x1b[31mE\x1b[0m", "E");
    await rejectsWith(assertions.toHaveFgColor("green", { timeout: 200 }));
  });

  it("toHaveFgColor fails when no cells", async () => {
    const assertions = await locate("", "MISSING");
    await rejectsWith(assertions.toHaveFgColor("red", { timeout: 200 }));
  });

  it("toHaveBgColor passes", async () => {
    const assertions = await locate("\x1b[44mH\x1b[0m", "H");
    await assertions.toHaveBgColor("blue", { timeout: 500 });
  });

  it("toHaveBgColor raises on mismatch", async () => {
    const assertions = await locate("\x1b[44mH\x1b[0m", "H");
    await rejectsWith(assertions.toHaveBgColor("red", { timeout: 200 }));
  });

  it("toHaveBgColor fails when no cells", async () => {
    const assertions = await locate("", "MISSING");
    await rejectsWith(assertions.toHaveBgColor("red", { timeout: 200 }));
  });

  it("toHaveStyle passes when every cell has the flags", async () => {
    const assertions = await locate("\x1b[1mdue\x1b[0m", "due");
    await assertions.toHaveStyle({ bold: true, dim: false }, { timeout: 500 });
  });

  it("toHaveStyle checks dim", async () => {
    const assertions = await locate("\x1b[2m●\x1b[0m", "●");
    await assertions.toHaveStyle({ dim: true }, { timeout: 500 });
  });

  it("toHaveStyle raises when one cell lacks a flag", async () => {
    const assertions = await locate("\x1b[1md\x1b[0mue", "due");
    await rejectsWith(
      assertions.toHaveStyle({ bold: true }, { timeout: 200 }),
      /to have style \{ bold: true \}/,
    );
  });

  it("toHaveStyle with false passes on plain text", async () => {
    const assertions = await locate("due", "due");
    await assertions.toHaveStyle({ bold: false }, { timeout: 500 });
  });

  it("toHaveStyle fails when no cells", async () => {
    const assertions = await locate("", "MISSING");
    await rejectsWith(
      assertions.toHaveStyle({ bold: false }, { timeout: 200 }),
    );
  });

  it("toBeHighlighted passes for reverse video", async () => {
    const assertions = await locate("\x1b[7mS\x1b[0m", "S");
    await assertions.toBeHighlighted({ timeout: 200 });
  });

  it("toBeHighlighted passes for non-default background", async () => {
    const assertions = await locate("\x1b[44mH\x1b[0m", "H");
    await assertions.toBeHighlighted({ timeout: 200 });
  });

  it("toBeHighlighted raises on plain text", async () => {
    const assertions = await locate("P", "P");
    await rejectsWith(
      assertions.toBeHighlighted({ timeout: 200 }),
      /to be highlighted/,
    );
  });

  it("toBeHighlighted raises when only some cells are highlighted", async () => {
    const assertions = await locate("\x1b[7mS\x1b[0mP", "SP");
    await rejectsWith(assertions.toBeHighlighted({ timeout: 200 }));
  });

  it("toBeHighlighted fails when no cells", async () => {
    const assertions = await locate("", "MISSING");
    await rejectsWith(assertions.toBeHighlighted({ timeout: 200 }));
  });

  it("notToBeHighlighted passes on plain text", async () => {
    const assertions = await locate("P", "P");
    await assertions.notToBeHighlighted({ timeout: 200 });
  });

  it("notToBeHighlighted raises on highlighted text", async () => {
    const assertions = await locate("\x1b[7mS\x1b[0m", "S");
    await rejectsWith(
      assertions.notToBeHighlighted({ timeout: 200 }),
      /NOT to be highlighted/,
    );
  });

  it("notToBeHighlighted fails when no cells", async () => {
    const assertions = await locate("", "MISSING");
    await rejectsWith(assertions.notToBeHighlighted({ timeout: 200 }));
  });
});

function terminalAssertions(isAlive: boolean): TerminalAssertions {
  const term = new Terminal("echo test");
  vi.spyOn(term, "isAlive", "get").mockReturnValue(isAlive);
  vi.spyOn(term, "toSnapshot").mockReturnValue("snapshot string");
  return new TerminalAssertions(term);
}

describe("terminal assertions", () => {
  it("returns snapshot", () => {
    const assertions = terminalAssertions(false);
    assert.equal(assertions.toMatchSnapshot(), "snapshot string");
  });

  it("toHaveExited passes when dead", async () => {
    const assertions = terminalAssertions(false);
    await assertions.toHaveExited({ timeout: 500 });
  });

  it("toHaveExited raises when alive", async () => {
    const assertions = terminalAssertions(true);
    await rejectsWith(
      assertions.toHaveExited({ timeout: 200 }),
      /Expected process to have exited/,
    );
  });
});

describe("expect function", () => {
  it("returns locator assertions for locator", () => {
    const term = new Terminal("echo test");
    const loc = new Locator(term, "test");
    const result = expect(loc);
    assert.ok(result instanceof LocatorAssertions);
  });

  it("returns terminal assertions for terminal", () => {
    const term = new Terminal("echo test");
    const result = expect(term);
    assert.ok(result instanceof TerminalAssertions);
  });

  it("raises for invalid type", () => {
    assert.throws(
      // @ts-expect-error a string is neither a Locator nor a Terminal
      () => expect("not a locator"),
      (err: unknown) => {
        assert.ok(err instanceof TypeError);
        assert.match(err.message, /expect\(\) requires/);
        return true;
      },
    );
  });
});
