/** Snapshot serialization with box-drawing borders. */

import { ljust, rstrip } from "./text.js";

/**
 * Render the terminal screen as a box-drawn string.
 *
 * Format matches tui-test's visual snapshot style.
 */
export function renderSnapshot(buffer: string[][], cols: number): string {
  const top = `╭${"─".repeat(cols)}╮`;
  const bottom = `╯${"─".repeat(cols)}╰`;

  const lines = [top];
  for (const row of buffer) {
    const line = ljust(rstrip(ljust(row.join(""), cols)), cols);
    lines.push(`│${line}│`);
  }
  lines.push(bottom);

  return lines.join("\n");
}
