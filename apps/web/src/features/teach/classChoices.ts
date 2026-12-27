import type { SetupStateResponse } from "../setup/api";
import type { TeacherDailyViewResponse } from "./api";

export interface ClassChoice {
  section_id: string;
  label: string;
}

/** The server lets these roles open any section's register, not only their own. */
export function seesWholeSchool(permissions: string[]): boolean {
  return ["setup.manage", "staff.manage", "attendance.correct"].some((p) => permissions.includes(p));
}

/**
 * Sections offered in the attendance and homework pickers: the user's own
 * classes first, then (when `setup` is given) every other section in the
 * school. One entry per section, however many subjects are taught in it.
 */
export function classChoices(
  own: TeacherDailyViewResponse["assigned_classes"] | undefined,
  setup?: Pick<SetupStateResponse, "sections" | "classes" | "years">,
  campuses: { id: string; name: string }[] = []
): ClassChoice[] {
  const choices = new Map<string, ClassChoice>();
  for (const c of own ?? []) {
    if (!choices.has(c.section_id)) {
      choices.set(c.section_id, {
        section_id: c.section_id,
        label: `${c.class_name} - ${c.section_name}`,
      });
    }
  }
  if (!setup) return [...choices.values()];

  const levels = new Map(setup.classes.map((c) => [c.id, c]));
  const years = new Map(setup.years.map((y) => [y.id, y]));
  const campusNames = new Map(campuses.map((c) => [c.id, c.name]));
  const rest = setup.sections
    .filter((s) => !choices.has(s.id))
    .map((s) => {
      const level = levels.get(s.class_level_id);
      const year = years.get(s.school_year_id);
      // Name the campus or year only when there is more than one to confuse.
      const extra = [
        campuses.length > 1 ? campusNames.get(s.campus_id) : undefined,
        setup.years.length > 1 ? year?.name : undefined,
      ].filter(Boolean);
      return {
        current: year?.is_current ? 0 : 1,
        order: level?.sort_order ?? 0,
        section_id: s.id,
        label:
          (level ? `${level.name} - ${s.name}` : s.name) +
          (extra.length ? ` (${extra.join(", ")})` : ""),
      };
    })
    .sort((a, b) => a.current - b.current || a.order - b.order || a.label.localeCompare(b.label));
  for (const { section_id, label } of rest) choices.set(section_id, { section_id, label });
  return [...choices.values()];
}
