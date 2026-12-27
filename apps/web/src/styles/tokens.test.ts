import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { describe, expect, it } from "vitest";

// Read the stylesheet from disk rather than importing it: the Tailwind Vite
// plugin owns .css imports and resolves them to an empty string under vitest,
// which would make every assertion below silently vacuous.
const tokens = readFileSync(
  join(dirname(fileURLToPath(import.meta.url)), "tokens.css"),
  "utf-8"
);

function tokenValue(name: string): string {
  const m = tokens.match(new RegExp(`--${name}:\\s*(#[0-9A-Fa-f]{6})`));
  if (!m) throw new Error(`token --${name} not found in tokens.css`);
  return m[1];
}

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
}

function luminance(hex: string): number {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrast(a: string, b: string): number {
  const [la, lb] = [luminance(a), luminance(b)];
  const [hi, lo] = la > lb ? [la, lb] : [lb, la];
  return (hi + 0.05) / (lo + 0.05);
}

/**
 * WCAG 2.1 AA text contrast for every foreground/background pair the design
 * system actually renders. These exact pairs regressed once: --text-muted
 * measured 4.14:1 on the canvas and --sidebar-muted 3.69:1 on the secondary
 * sidebar, so they are pinned here rather than trusted.
 */
describe("design token contrast (WCAG AA, 4.5:1 normal text)", () => {
  const CARD = "#FFFFFF";

  const pairs: Array<[string, () => string, () => string]> = [
    ["primary text on card", () => tokenValue("text-primary"), () => CARD],
    ["primary text on canvas", () => tokenValue("text-primary"), () => tokenValue("background")],
    ["secondary text on card", () => tokenValue("text-secondary"), () => CARD],
    ["secondary text on canvas", () => tokenValue("text-secondary"), () => tokenValue("background")],
    ["muted text on card", () => tokenValue("text-muted"), () => CARD],
    ["muted text on canvas", () => tokenValue("text-muted"), () => tokenValue("background")],
    ["muted text on secondary surface", () => tokenValue("text-muted"), () => tokenValue("secondary-surface")],
    ["sidebar text on sidebar", () => tokenValue("sidebar-text"), () => tokenValue("sidebar-background")],
    ["sidebar muted on sidebar", () => tokenValue("sidebar-muted"), () => tokenValue("sidebar-background")],
    ["sidebar muted on secondary sidebar", () => tokenValue("sidebar-muted"), () => tokenValue("sidebar-secondary")],
    ["white on primary", () => CARD, () => tokenValue("primary")],
    ["white on primary hover", () => CARD, () => tokenValue("primary-hover")],
    ["error text on error bg", () => tokenValue("error-text"), () => tokenValue("error-bg")],
    ["warning text on warning bg", () => tokenValue("warning-text"), () => tokenValue("warning-bg")],
    ["success text on success bg", () => tokenValue("success-text"), () => tokenValue("success-bg")],
    ["info text on info bg", () => tokenValue("info-text"), () => tokenValue("info-bg")],
  ];

  it.each(pairs)("%s meets 4.5:1", (_name, fg, bg) => {
    expect(contrast(fg(), bg())).toBeGreaterThanOrEqual(4.5);
  });

  it("every featured-gradient stop supports white text at 4.5:1", () => {
    const stops = tokens
      .slice(tokens.indexOf("--featured-gradient"))
      .match(/#[0-9A-Fa-f]{6}/g);
    expect(stops).not.toBeNull();
    expect(stops!.length).toBeGreaterThanOrEqual(3);
    for (const stop of stops!) {
      expect(contrast("#FFFFFF", stop), `white on ${stop}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it("motion tokens collapse under prefers-reduced-motion", () => {
    expect(tokens).toMatch(/@media \(prefers-reduced-motion: reduce\)/);
    expect(tokens).toMatch(/--transition-fast:\s*0ms/);
  });
});
