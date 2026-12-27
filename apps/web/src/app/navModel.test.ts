import { describe, expect, it } from "vitest";
import {
  NAV_GROUP_ORDER,
  NAV_META,
  groupNavItems,
  navMetaFor,
  type NavItem,
} from "./navModel";

describe("navModel", () => {
  it("groups a flat server menu into ordered, non-empty groups", () => {
    const items: NavItem[] = [
      { key: "finance", label: "Finance", path: "/office/finance" },
      { key: "students", label: "Students", path: "/office/students" },
      { key: "dash", label: "Dashboards", path: "/office/dashboards" },
    ];
    const groups = groupNavItems(items);
    expect(groups.map((g) => g.key)).toEqual(["overview", "people", "finance"]);
    expect(groups.every((g) => g.items.length > 0)).toBe(true);
  });

  it("keeps an unknown path visible instead of dropping it", () => {
    // Authorization is the server's call; an unmapped path must still render.
    const groups = groupNavItems([
      { key: "new", label: "Brand New Module", path: "/office/not-yet-mapped" },
    ]);
    expect(groups.flatMap((g) => g.items.map((i) => i.path))).toContain(
      "/office/not-yet-mapped"
    );
  });

  it("returns a fallback icon for unmapped paths", () => {
    expect(navMetaFor("/office/not-yet-mapped").icon).toBeTruthy();
  });

  it("assigns every mapped path to a known group", () => {
    for (const [path, meta] of Object.entries(NAV_META)) {
      expect(NAV_GROUP_ORDER, `${path} group`).toContain(meta.group);
    }
  });
});
