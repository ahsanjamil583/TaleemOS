import { describe, expect, it } from "vitest";
import { classChoices, seesWholeSchool } from "./classChoices";

const own = [
  { section_id: "b", section_name: "Section B", class_name: "Grade 7" },
  { section_id: "b", section_name: "Section B", class_name: "Grade 7" },
] as never;
const year = (id: string, is_current: boolean) => ({ id, name: `Year ${id}`, is_current });
const section = (id: string, level: string, yearId = "1") => ({
  id,
  name: `Section ${id.toUpperCase()}`,
  class_level_id: level,
  school_year_id: yearId,
  campus_id: "c1",
});
const setup = {
  years: [year("1", true)],
  classes: [
    { id: "g10", name: "Grade 10", sort_order: 10 },
    { id: "g7", name: "Grade 7", sort_order: 7 },
  ],
  sections: [section("c", "g10"), section("b", "g7"), section("a", "g7")],
};
const labels = (...args: Parameters<typeof classChoices>) => classChoices(...args).map((c) => c.label);

describe("classChoices", () => {
  it("gives a teacher only their own sections, once each", () => {
    expect(labels(own)).toEqual(["Grade 7 - Section B"]);
  });

  it("gives a principal with no classes every section, in class order", () => {
    expect(labels([], setup as never)).toEqual([
      "Grade 7 - Section A",
      "Grade 7 - Section B",
      "Grade 10 - Section C",
    ]);
  });

  it("puts a principal's own classes first without repeating them", () => {
    expect(labels(own, setup as never)).toEqual([
      "Grade 7 - Section B",
      "Grade 7 - Section A",
      "Grade 10 - Section C",
    ]);
  });

  it("tells apart sections of different years, current year first", () => {
    const two = {
      ...setup,
      years: [year("0", false), year("1", true)],
      sections: [section("a", "g7", "0"), section("a2", "g7", "1")],
    };
    expect(labels([], two as never)).toEqual([
      "Grade 7 - Section A2 (Year 1)",
      "Grade 7 - Section A (Year 0)",
    ]);
  });

  it("widens the list only for roles the server lets open any register", () => {
    expect(seesWholeSchool(["attendance.submit"])).toBe(false);
    expect(seesWholeSchool(["attendance.submit", "attendance.correct"])).toBe(true);
  });
});
