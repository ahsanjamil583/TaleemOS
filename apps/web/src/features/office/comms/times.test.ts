import { describe, expect, it } from "vitest";
import { addMonths, clock, countSlots, monthDays } from "./times";

describe("times", () => {
  it("writes a time as people say it", () => {
    expect([clock("00:05:00"), clock("09:00"), clock("12:30:00"), clock("13:10:00")]).toEqual([
      "12:05 AM", "9:00 AM", "12:30 PM", "1:10 PM",
    ]);
  });

  it("counts appointments with gaps and a break", () => {
    expect(countSlots("09:00", "10:00", 10, 0)).toBe(6);
    expect(countSlots("09:00", "10:00", 10, 5)).toBe(4);
    // 9:00, 9:10, then the break until 9:35, 9:35, 9:45.
    expect(countSlots("09:00", "10:00", 10, 0, { from: "09:25", to: "09:35" })).toBe(4);
    expect(countSlots("09:00", "09:05", 10, 0)).toBe(0);
    expect(countSlots("09:00", "10:00", 0, 0)).toBe(0);
  });

  it("fills a month with whole weeks from Monday", () => {
    const days = monthDays("2027-02");
    expect([days[0], days.at(-1), days.length]).toEqual(["2027-02-01", "2027-02-28", 28]);
    const may = monthDays("2027-05");
    expect([may[0], may.at(-1), may.length]).toEqual(["2027-04-26", "2027-06-06", 42]);
    expect([addMonths("2027-12", 1), addMonths("2027-01", -1)]).toEqual(["2028-01", "2026-12"]);
  });
});
