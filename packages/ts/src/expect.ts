/** expect() with auto-waiting assertions. */

import { AssertionError } from "node:assert";
import { setTimeout as sleep } from "node:timers/promises";
import { inspect } from "node:util";
import { Locator, locatorTarget } from "./locator.js";
import { Terminal, charAt, screenText } from "./terminal.js";
import type { CellStyle } from "./types.js";

export interface TimeoutOptions {
  /** Milliseconds. */
  timeout?: number;
}

/** Text attributes checked by `toHaveStyle()`. Colours have their own assertions. */
export type StyleFlags = Partial<
  Pick<CellStyle, "bold" | "dim" | "italic" | "underscore" | "reverse">
>;

export interface PollOptions {
  timeout: number;
  interval?: number;
  failureMessage?: string;
  screenFn?: () => string;
}

const COLOR_ALIASES = new Map<string, ReadonlySet<string>>([
  ["red", new Set(["red", "darkred"])],
  ["green", new Set(["green", "darkgreen"])],
  ["blue", new Set(["blue", "darkblue"])],
  ["yellow", new Set(["yellow", "brown"])],
  ["cyan", new Set(["cyan", "darkcyan"])],
  ["magenta", new Set(["magenta", "darkmagenta"])],
  ["white", new Set(["white", "lightgray"])],
  ["black", new Set(["black"])],
  ["default", new Set(["default"])],
]);

/** Normalize a color name to lowercase. */
export function normalizeColor(color: string): string {
  return color.toLowerCase().trim();
}

/** Check if an actual cell color matches the expected color name. */
export function colorMatches(actual: string, expected: string): boolean {
  const actualLower = actual.toLowerCase();
  const expectedLower = expected.toLowerCase();

  if (actualLower === expectedLower) {
    return true;
  }

  return COLOR_ALIASES.get(expectedLower)?.has(actualLower) ?? false;
}

function isHighlighted(char: CellStyle): boolean {
  return char.reverse || char.bg !== "default";
}

async function pollUntil(
  checkFn: () => boolean,
  wanted: boolean,
  { timeout, interval = 100, failureMessage = "", screenFn }: PollOptions,
): Promise<void> {
  const deadline = performance.now() + timeout;
  while (true) {
    if (checkFn() === wanted) {
      return;
    }
    const left = deadline - performance.now();
    if (left <= 0) {
      break;
    }
    await sleep(Math.min(interval, left));
  }

  let message = failureMessage;
  if (screenFn) {
    message += `\n\nScreen content:\n${screenFn()}`;
  }
  throw new AssertionError({ message });
}

/** Poll until checkFn() returns true or timeout expires. */
export function poll(
  checkFn: () => boolean,
  options: PollOptions,
): Promise<void> {
  return pollUntil(checkFn, true, options);
}

/** Poll until checkFn() returns false or timeout expires. */
export function pollNegative(
  checkFn: () => boolean,
  options: PollOptions,
): Promise<void> {
  return pollUntil(checkFn, false, options);
}

/** Assertions on a Locator with auto-waiting. */
export class LocatorAssertions {
  readonly #locator: Locator;
  readonly #terminal: Terminal;
  readonly #text: string | RegExp;

  constructor(locator: Locator) {
    this.#locator = locator;
    ({ terminal: this.#terminal, text: this.#text } = locatorTarget(locator));
  }

  #screenFn = (): string => screenText(this.#terminal);

  /** Assert the locator's text is visible on screen. */
  toBeVisible({ timeout = 5000 }: TimeoutOptions = {}): Promise<void> {
    return poll(() => this.#locator.isVisible(), {
      timeout,
      failureMessage: `Expected text to be visible: ${inspect(this.#text)}`,
      screenFn: this.#screenFn,
    });
  }

  /** Assert the locator's text is NOT visible on screen. */
  notToBeVisible({ timeout = 5000 }: TimeoutOptions = {}): Promise<void> {
    return pollNegative(() => this.#locator.isVisible(), {
      timeout,
      failureMessage: `Expected text NOT to be visible: ${inspect(this.#text)}`,
      screenFn: this.#screenFn,
    });
  }

  #pollCells(
    predicate: (char: CellStyle) => boolean,
    expectation: string,
    every: boolean,
    timeout: number,
  ): Promise<void> {
    const check = (): boolean => {
      const results = this.#locator.cells.map((cell) =>
        predicate(charAt(this.#terminal, cell.row, cell.col)),
      );
      return (
        results.length > 0 &&
        (every ? results.every(Boolean) : !results.some(Boolean))
      );
    };

    return poll(check, {
      timeout,
      failureMessage: `Expected text ${inspect(this.#text)} ${expectation}`,
      screenFn: this.#screenFn,
    });
  }

  /** Assert the matched text has the expected foreground color. */
  toHaveFgColor(
    color: string,
    { timeout = 5000 }: TimeoutOptions = {},
  ): Promise<void> {
    return this.#pollCells(
      (char) => colorMatches(char.fg, color),
      `to have fg color ${inspect(color)}`,
      true,
      timeout,
    );
  }

  /** Assert the matched text has the expected background color. */
  toHaveBgColor(
    color: string,
    { timeout = 5000 }: TimeoutOptions = {},
  ): Promise<void> {
    return this.#pollCells(
      (char) => colorMatches(char.bg, color),
      `to have bg color ${inspect(color)}`,
      true,
      timeout,
    );
  }

  /** Assert every matched cell has each given attribute, e.g. `{ bold: true }` or `{ dim: false }`. */
  toHaveStyle(
    style: StyleFlags,
    { timeout = 5000 }: TimeoutOptions = {},
  ): Promise<void> {
    const wanted = Object.entries(style) as [keyof StyleFlags, boolean][];
    return this.#pollCells(
      (char) => wanted.every(([key, value]) => char[key] === value),
      `to have style ${inspect(style)}`,
      true,
      timeout,
    );
  }

  /** Assert every matched cell is reverse video or has a non-default background. */
  toBeHighlighted({ timeout = 5000 }: TimeoutOptions = {}): Promise<void> {
    return this.#pollCells(isHighlighted, "to be highlighted", true, timeout);
  }

  /** Assert the matched text is on screen and no cell of it is highlighted. */
  notToBeHighlighted({ timeout = 5000 }: TimeoutOptions = {}): Promise<void> {
    return this.#pollCells(
      isHighlighted,
      "NOT to be highlighted",
      false,
      timeout,
    );
  }

  /** Assert the matched text contains the given substring. */
  toContainText(
    text: string,
    { timeout = 5000 }: TimeoutOptions = {},
  ): Promise<void> {
    return poll(() => this.#locator.text().includes(text), {
      timeout,
      failureMessage: `Expected locator to contain text ${inspect(text)}`,
      screenFn: this.#screenFn,
    });
  }
}

/** Assertions on a Terminal with auto-waiting. */
export class TerminalAssertions {
  readonly #terminal: Terminal;

  constructor(terminal: Terminal) {
    this.#terminal = terminal;
  }

  /** Assert that the terminal's process has exited. */
  toHaveExited({ timeout = 10_000 }: TimeoutOptions = {}): Promise<void> {
    return poll(() => !this.#terminal.isAlive, {
      timeout,
      failureMessage: "Expected process to have exited",
      screenFn: () => screenText(this.#terminal),
    });
  }

  /** Return the terminal snapshot for comparison. */
  toMatchSnapshot(): string {
    return this.#terminal.toSnapshot();
  }
}

function typeName(value: unknown): string {
  if (value === null) {
    return "null";
  }
  if (typeof value === "object") {
    return value.constructor?.name ?? "Object";
  }
  return typeof value;
}

/**
 * Create assertions on a locator or terminal.
 *
 * Usage:
 *     await expect(term.getByText("Hello")).toBeVisible();
 *     expect(term).toMatchSnapshot();
 */
export function expect(target: Locator): LocatorAssertions;
export function expect(target: Terminal): TerminalAssertions;
export function expect(
  target: Locator | Terminal,
): LocatorAssertions | TerminalAssertions {
  if (target instanceof Locator) {
    return new LocatorAssertions(target);
  }
  if (target instanceof Terminal) {
    return new TerminalAssertions(target);
  }
  throw new TypeError(
    `expect() requires a Locator or Terminal, got ${typeName(target)}`,
  );
}
