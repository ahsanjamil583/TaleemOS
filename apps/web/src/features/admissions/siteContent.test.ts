import { describe, expect, it } from "vitest";
import {
  asList,
  contactLines,
  contrastWithWhite,
  feeTable,
  readableAccent,
  splitIntro,
} from "./siteContent";

describe("school website content", () => {
  it("makes a fee table and keeps other lines as notes", () => {
    expect(feeTable("Grade 1 to 5: PKR 4,000/month\nSibling discounts are available.\nNote: ask us")).toEqual({
      rows: [{ label: "Grade 1 to 5", value: "PKR 4,000/month" }],
      notes: ["Sibling discounts are available.", "Note: ask us"],
    });
  });

  it("treats short lines as a list and leaves prose alone", () => {
    expect(asList("- Library\n• Science lab")).toEqual(["Library", "Science lab"]);
    expect(asList("One line only")).toBeNull();
    expect(asList("Library\n" + "long text ".repeat(10))).toBeNull();
  });

  it("splits the introduction without losing a word", () => {
    const text = "Welcome to us. " + "We teach well. ".repeat(20).trim() + "\nSecond paragraph.";
    const { lead, rest } = splitIntro(text);
    expect(lead.length).toBeLessThanOrEqual(220);
    expect(`${lead} ${rest}`.split(/\s+/)).toEqual(text.split(/\s+/));
    expect(splitIntro("Short.")).toEqual({ lead: "Short.", rest: "" });
  });

  it("links a phone number and an email, and nothing it is unsure of", () => {
    const got = contactLines(
      "Light School\nPhone: 0300 000-0000\nEmail: info@school.example\nCall: 0300 or 0301\nHours: 8:00 to 2:00"
    );
    expect(got.map((c) => c.href)).toEqual([
      undefined,
      "tel:03000000000",
      "mailto:info@school.example",
      undefined,
      undefined,
    ]);
    expect(got[4]).toMatchObject({ label: "Hours", value: "8:00 to 2:00" });
  });

  it("keeps white text readable on any school colour", () => {
    for (const c of ["#ffffff", "#ffee00", "#ff0000", "#254437", "#000000"])
      expect(contrastWithWhite(readableAccent(c))).toBeGreaterThanOrEqual(6);
    expect(readableAccent("#254437")).toBe("#254437");
  });
});
