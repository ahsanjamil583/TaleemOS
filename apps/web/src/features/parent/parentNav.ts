import type { IconName } from "../../shared/ui/Icon";
import type { PortalMessages } from "../../i18n/messages";

export type ParentSection =
  | "dashboard"
  | "attendance"
  | "homework"
  | "results"
  | "calendar"
  | "fees"
  | "announcements"
  | "messages"
  | "meetings"
  | "forms"
  | "leave"
  | "transport"
  | "conduct"
  | "children";

const VALID_SECTIONS = new Set<ParentSection>([
  "dashboard",
  "attendance",
  "homework",
  "results",
  "calendar",
  "fees",
  "announcements",
  "messages",
  "meetings",
  "forms",
  "leave",
  "transport",
  "conduct",
  "children",
]);

export function parseParentSection(search: string): ParentSection {
  const tab = new URLSearchParams(search).get("tab");
  if (tab && VALID_SECTIONS.has(tab as ParentSection)) {
    return tab as ParentSection;
  }
  return "dashboard";
}

export interface ParentNavItem {
  id: ParentSection | "profile";
  label: string;
  icon: IconName;
  badge?: number;
}

export interface ParentNavGroup {
  key: string;
  label: string;
  items: ParentNavItem[];
}

export interface ParentNavBadges {
  homework?: number;
  fees?: number;
  announcements?: number;
  messages?: number;
  forms?: number;
}

export interface ParentAccessFlags {
  canViewAttendance: boolean;
  canViewAcademics: boolean;
  canViewFees: boolean;
}

export function buildParentNavGroups(
  t: PortalMessages,
  badges: ParentNavBadges,
  access: ParentAccessFlags
): ParentNavGroup[] {
  const academics: ParentNavItem[] = [
    ...(access.canViewAttendance
      ? [{ id: "attendance" as const, label: t.attendance, icon: "approvals" as const }]
      : []),
    ...(access.canViewAcademics
      ? [
          {
            id: "homework" as const,
            label: t.homework,
            icon: "planning" as const,
            badge: badges.homework,
          },
          { id: "results" as const, label: t.navResults, icon: "exams" as const },
        ]
      : []),
    { id: "calendar", label: t.navCalendar, icon: "timetable" },
  ];

  const groups: ParentNavGroup[] = [
    {
      key: "overview",
      label: t.navOverview,
      items: [{ id: "dashboard", label: t.navDashboard, icon: "dashboard" }],
    },
    {
      key: "academics",
      label: t.navAcademics,
      items: academics,
    },
    ...(access.canViewFees
      ? [
          {
            key: "finance",
            label: t.navFinance,
            items: [
              {
                id: "fees" as const,
                label: t.navFees,
                icon: "finance" as const,
                badge: badges.fees,
              },
            ],
          },
        ]
      : []),
    {
      key: "communication",
      label: t.navCommunication,
      items: [
        {
          id: "announcements",
          label: t.navAnnouncements,
          icon: "communications",
          badge: badges.announcements,
        },
        {
          id: "messages",
          label: t.navMessages,
          icon: "notifications",
          badge: badges.messages,
        },
        { id: "meetings", label: t.navMeetings, icon: "guardians" },
      ],
    },
    {
      key: "services",
      label: t.navServices,
      items: [
        { id: "forms", label: t.navForms, icon: "forms", badge: badges.forms },
        { id: "leave", label: t.navLeave, icon: "staff" },
        { id: "transport", label: t.navTransport, icon: "operations" },
        { id: "conduct", label: t.navConduct, icon: "conduct" },
      ],
    },
    {
      key: "account",
      label: t.navAccount,
      items: [
        { id: "children", label: t.navChildren, icon: "family" },
        { id: "profile", label: t.navProfile, icon: "user" },
      ],
    },
  ];

  return groups.filter((g) => g.items.length > 0);
}
