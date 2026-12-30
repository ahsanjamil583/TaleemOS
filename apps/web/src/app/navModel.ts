import type { IconName } from "../shared/ui/Icon";

/**
 * Presentation metadata for navigation.
 *
 * The server owns *which* items a role may see (`menu_items` from
 * GET /schools/{id}/context). This module only decides how those items are
 * grouped and iconified, so no authorization decision is duplicated here:
 * an unknown path still renders, it just lands in the "More" group.
 */
export interface NavMeta {
  icon: IconName;
  group: NavGroupKey;
}

export type NavGroupKey =
  | "overview"
  | "people"
  | "academics"
  | "finance"
  | "operations"
  | "governance"
  | "system";

export const NAV_GROUP_LABELS: Record<NavGroupKey, string> = {
  overview: "Overview",
  people: "People",
  academics: "Academics",
  finance: "Finance",
  operations: "Operations",
  governance: "Governance",
  system: "System",
};

export const NAV_GROUP_ORDER: NavGroupKey[] = [
  "overview",
  "people",
  "academics",
  "finance",
  "operations",
  "governance",
  "system",
];

export const NAV_META: Record<string, NavMeta> = {
  "/office/dashboards": { icon: "dashboard", group: "overview" },
  "/principal": { icon: "principal", group: "overview" },
  "/teach": { icon: "teach", group: "overview" },
  "/my-timetable": { icon: "timetable", group: "overview" },
  "/my-messages": { icon: "notifications", group: "overview" },
  "/my-leave": { icon: "staff", group: "overview" },
  "/my-payslips": { icon: "payroll", group: "overview" },
  "/family": { icon: "family", group: "overview" },

  "/office/students": { icon: "students", group: "people" },
  "/office/guardians": { icon: "guardians", group: "people" },
  "/office/admissions": { icon: "admissions", group: "people" },
  "/office/imports": { icon: "imports", group: "people" },

  "/office/timetable": { icon: "timetable", group: "academics" },
  "/office/exams": { icon: "exams", group: "academics" },
  "/office/planning": { icon: "planning", group: "academics" },
  "/office/documents": { icon: "documents", group: "academics" },
  "/office/conduct": { icon: "conduct", group: "academics" },

  "/office/finance": { icon: "finance", group: "finance" },
  "/office/payroll": { icon: "payroll", group: "finance" },

  "/office/operations": { icon: "operations", group: "operations" },
  "/office/library": { icon: "operations", group: "operations" },
  "/office/inventory": { icon: "operations", group: "operations" },
  "/office/assets": { icon: "operations", group: "operations" },
  "/office/transport": { icon: "operations", group: "operations" },
  "/office/pickup": { icon: "operations", group: "operations" },
  "/office/visitors": { icon: "operations", group: "operations" },
  "/office/staff-ops": { icon: "staff", group: "operations" },
  "/office/rollover": { icon: "rollover", group: "operations" },
  "/office/communications": { icon: "communications", group: "operations" },
  "/office/notifications": { icon: "notifications", group: "operations" },
  "/approvals": { icon: "approvals", group: "operations" },

  "/roles": { icon: "roles", group: "governance" },
  "/office/audit": { icon: "audit", group: "governance" },
  "/office/files": { icon: "files", group: "governance" },
  "/office/forms-reports": { icon: "forms", group: "governance" },
  "/setup": { icon: "setup", group: "governance" },
  "/pilot": { icon: "pilot", group: "governance" },

  "/": { icon: "health", group: "system" },
  "/health": { icon: "health", group: "system" },
  "/login": { icon: "login", group: "system" },
  "/platform": { icon: "platform", group: "system" },
  "/choose-school": { icon: "switch", group: "system" },
};

const FALLBACK: NavMeta = { icon: "files", group: "system" };

export function navMetaFor(path: string): NavMeta {
  return NAV_META[path] ?? FALLBACK;
}

export interface NavItem {
  key: string;
  label: string;
  path: string;
}

export interface NavGroup {
  key: NavGroupKey;
  label: string;
  items: NavItem[];
}

/** Bucket a flat server menu into ordered, non-empty display groups. */
export function groupNavItems(items: NavItem[]): NavGroup[] {
  const buckets = new Map<NavGroupKey, NavItem[]>();
  for (const item of items) {
    const { group } = navMetaFor(item.path);
    const bucket = buckets.get(group);
    if (bucket) bucket.push(item);
    else buckets.set(group, [item]);
  }
  return NAV_GROUP_ORDER.filter((key) => buckets.get(key)?.length).map((key) => ({
    key,
    label: NAV_GROUP_LABELS[key],
    items: buckets.get(key) ?? [],
  }));
}
