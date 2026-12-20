import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { PILL_TONE } from "./status-pill";

/** The colour tokens as globals.css defines them. */
const css = readFileSync(join(__dirname, "..", "..", "app", "globals.css"), "utf-8");
const token = (name: string): string => {
  const match = new RegExp(`--color-${name}:\\s*(#[0-9a-fA-F]{6})`).exec(css);
  if (!match) throw new Error(`no token ${name}`);
  return match[1];
};

/** WCAG 2.x contrast ratio of two #rrggbb colours. */
function contrast(a: string, b: string): number {
  const luminance = (hex: string): number => {
    const [r, g, bl] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const colourOf = (cls: string): string => (cls === "white" ? "#ffffff" : token(cls));

describe("brand contrast (WCAG AA, normal text)", () => {
  it("keeps white on brand and brand on white at 4.5:1 or more", () => {
    expect(contrast("#ffffff", token("brand"))).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token("brand"), token("brand-soft"))).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token("muted"), token("canvas"))).toBeGreaterThanOrEqual(4.5);
  });

  it("gives every status badge 4.5:1 or more", () => {
    for (const [tone, classes] of Object.entries(PILL_TONE)) {
      const [, bg] = /bg-([\w-]+)/.exec(classes) ?? [];
      const [, fg] = /text-([\w-]+)/.exec(classes) ?? [];
      expect(contrast(colourOf(fg), colourOf(bg)), tone).toBeGreaterThanOrEqual(4.5);
    }
  });
});
