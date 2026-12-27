import type { IconName } from "../../shared/ui";

/**
 * Schools type their website as plain text. These helpers find the structure
 * already in it (lists, "label: value" lines); text that has none is shown as
 * written, and nothing the school wrote is dropped.
 */
export function lines(text: string): string[] {
  return text
    .split("\n")
    .map((l) => l.replace(/^\s*[-•*]\s+/, "").trim())
    .filter(Boolean);
}

export interface Pair {
  label: string;
  value: string;
}

function pair(line: string): Pair | null {
  const m = /^([^:：]{1,60})[:：]\s*(\S.*)$/.exec(line);
  return m ? { label: m[1].trim(), value: m[2].trim() } : null;
}

/** "Grade 1 to 5: PKR 4,000/month" becomes a table row; other lines are notes. */
export function feeTable(text: string): { rows: Pair[]; notes: string[] } {
  const rows: Pair[] = [];
  const notes: string[] = [];
  for (const line of lines(text)) {
    const p = pair(line);
    if (p && /\d/.test(p.value)) rows.push(p);
    else notes.push(line);
  }
  return { rows, notes };
}

/** A list of short lines can be shown as tiles; prose cannot. */
export function asList(text: string): string[] | null {
  const items = lines(text);
  return items.length > 1 && items.every((l) => l.length <= 70) ? items : null;
}

/** The opening sentences for the welcome area, and everything after them. */
export function splitIntro(text: string): { lead: string; rest: string } {
  const [first, ...others] = text.trim().split("\n");
  const sentences = first.split(/(?<=[.!?۔])\s+/);
  let used = 1;
  while (used < sentences.length && sentences.slice(0, used + 1).join(" ").length <= 220) used++;
  return {
    lead: sentences.slice(0, used).join(" "),
    rest: [sentences.slice(used).join(" "), ...others].join("\n").trim(),
  };
}

export interface ContactLine extends Pair {
  href?: string;
}

export function contactLines(text: string): ContactLine[] {
  return lines(text).map((line) => {
    const email = /[^\s:<>]+@[^\s:<>]+\.[^\s:<>]+/.exec(line)?.[0];
    const p = pair(line) ?? { label: "", value: line };
    if (email) return { ...p, href: `mailto:${email}` };
    // Only one plain number becomes a link, so "0300…, 0301…" never dials a mixture.
    if (/^\+?[\d\s()-]{7,20}$/.test(p.value)) return { ...p, href: `tel:${p.value.replace(/[^\d+]/g, "")}` };
    return p;
  });
}

const FACILITY_ICONS: [RegExp, IconName][] = [
  [/parent|meeting|famil/i, "guardians"],
  [/teacher|staff|faculty|استاد/i, "teach"],
  [/computer|\bit\b|digital|online|portal|internet/i, "dashboard"],
  [/science|lab/i, "health"],
  [/library|book|کتب/i, "planning"],
  [/secur|safe|guard|cctv|camera/i, "roles"],
  [/attendance|exam|test/i, "exams"],
  [/sport|play|ground|game/i, "family"],
  [/transport|bus|van/i, "switch"],
];

export function facilityIcon(text: string): IconName {
  return FACILITY_ICONS.find(([re]) => re.test(text))?.[1] ?? "students";
}

function luminance(rgb: number[]): number {
  const [r, g, b] = rgb.map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrastWithWhite(hex: string): number {
  const rgb = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return 1.05 / (luminance(rgb) + 0.05);
}

/** The school's own colour, darkened only as far as white text on it needs. */
export function readableAccent(hex: string): string {
  let rgb = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const toHex = () => "#" + rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
  while (contrastWithWhite(toHex()) < 6) rgb = rgb.map((v) => v * 0.94);
  return toHex();
}
