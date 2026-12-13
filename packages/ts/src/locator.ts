/** Locator for finding text on the terminal screen. */

import { inspect } from "node:util";
import type { Terminal } from "./terminal.js";
import { lstrip, strip } from "./text.js";
import { LookupError } from "./types.js";

/** A matched cell position on the screen. */
export interface CellMatch {
  readonly row: number;
  readonly col: number;
}

export interface LocatorOptions {
  /** Match the entire line (stripped) instead of a substring. */
  full?: boolean;
}

// Internal seam for expect.ts. index.ts doesn't export it.
export let locatorTarget: (locator: Locator) => {
  terminal: Terminal;
  text: string | RegExp;
};

function cell(row: number, col: number): CellMatch {
  return Object.freeze({ row, col });
}

// A cell can hold several code points (emoji + VS16, combining marks), so string
// offsets in the joined row don't equal columns.
function cellRange(row: string[], start: number, end: number): number[] {
  const cols: number[] = [];
  let offset = 0;
  row.forEach((text, col) => {
    const next = offset + text.length;
    if (next > start && offset < end) {
      cols.push(col);
    }
    offset = next;
  });
  return cols;
}

function withFlags(pattern: RegExp, source: string, global: boolean): RegExp {
  const flags = pattern.flags.replace(/[gy]/g, "");
  return new RegExp(source, global ? `${flags}g` : flags);
}

/**
 * Lazy locator that finds text on a terminal screen.
 *
 * Created by `Terminal.getByText()`. Doesn't search until properties
 * are accessed or the locator is passed to `expect()`.
 */
export class Locator {
  readonly #terminal: Terminal;
  readonly #text: string | RegExp;
  readonly #full: boolean;

  static {
    locatorTarget = (locator) => ({
      terminal: locator.#terminal,
      text: locator.#text,
    });
  }

  constructor(
    terminal: Terminal,
    text: string | RegExp,
    { full = false }: LocatorOptions = {},
  ) {
    this.#terminal = terminal;
    this.#text = text;
    this.#full = full;
  }

  /** Find all matching cell positions on the screen. */
  get cells(): CellMatch[] {
    const buffer = this.#terminal.getBuffer();
    const matches: CellMatch[] = [];

    buffer.forEach((row, rowIdx) => {
      if (this.#full) {
        this.#matchFullLine(row, rowIdx, matches);
      } else {
        this.#matchSubstring(row, rowIdx, matches);
      }
    });

    return matches;
  }

  #matchFullLine(row: string[], rowIdx: number, matches: CellMatch[]): void {
    const line = row.join("");
    const stripped = strip(line);
    const offset = line.length - lstrip(line).length;
    const matched =
      this.#text instanceof RegExp
        ? this.#fullMatch(stripped) !== null
        : stripped === this.#text;

    if (matched) {
      for (const col of cellRange(row, offset, offset + stripped.length)) {
        matches.push(cell(rowIdx, col));
      }
    }
  }

  #matchSubstring(row: string[], rowIdx: number, matches: CellMatch[]): void {
    const line = row.join("");
    const push = (index: number, matched: string) => {
      for (const col of cellRange(row, index, index + matched.length)) {
        matches.push(cell(rowIdx, col));
      }
    };

    if (this.#text instanceof RegExp) {
      const pattern = withFlags(this.#text, this.#text.source, true);
      for (const m of line.matchAll(pattern)) {
        push(m.index, m[0]);
      }
    } else {
      let start = 0;
      while (true) {
        const idx = line.indexOf(this.#text, start);
        if (idx === -1 || idx >= line.length) {
          break;
        }
        push(idx, this.#text);
        start = idx + ((line.codePointAt(idx) ?? 0) > 0xffff ? 2 : 1);
      }
    }
  }

  #fullMatch(stripped: string): string | null {
    const pattern = this.#text as RegExp;
    const anchored = withFlags(pattern, `^(?:${pattern.source})$`, false);
    return anchored.exec(stripped)?.[0] ?? null;
  }

  /** Check if the text is currently visible on screen (no waiting). */
  isVisible(): boolean {
    return this.cells.length > 0;
  }

  /**
   * Left-click the first matched cell in the viewport.
   *
   * Doesn't wait: assert `expect(locator).toBeVisible()` first if the
   * text may not have rendered yet. Throws LookupError if no match is in
   * the viewport (matches that have scrolled into scrollback can't be clicked).
   */
  click(): void {
    const cells = this.cells;
    const scrollback =
      this.#terminal.getBuffer().length -
      this.#terminal.getViewableBuffer().length;
    const visible = cells.filter((c) => c.row >= scrollback);
    const first = visible[0];
    if (first === undefined) {
      const where =
        cells.length > 0
          ? "has scrolled out of the viewport"
          : "is not on screen";
      throw new LookupError(
        `Cannot click ${inspect(this.#text)}: text ${where}`,
      );
    }
    this.#terminal.click(first.row - scrollback, first.col);
  }

  /** Return the matched text content. */
  text(): string {
    if (this.#text instanceof RegExp) {
      const search = withFlags(this.#text, this.#text.source, false);
      for (const row of this.#terminal.getBuffer()) {
        const line = row.join("");
        const matched = this.#full
          ? this.#fullMatch(strip(line))
          : (search.exec(line)?.[0] ?? null);
        if (matched !== null) {
          return matched;
        }
      }
      return "";
    }
    return this.#text;
  }
}
