import type { PortalMessages, SupportedLocale } from "../../i18n/messages";
import type {
  FamilyBillingSummary,
  FamilyChildDetailResponse,
  FamilyChildSummary,
} from "../office/api";
import type { CalendarEventSummary, CircularSummary } from "../office/comms/api";
import { formatDay, money, today } from "../office/family/shared";
import { Icon, type IconName } from "../../shared/ui/Icon";
import { ChildSelector } from "./ChildSelector";
import type { ParentSection } from "./parentNav";

export interface AttentionItem {
  id: string;
  text: string;
  actionLabel: string;
  target: ParentSection;
  tone: "warning" | "error" | "info";
}

interface ParentDashboardProps {
  parentName?: string | null;
  childrenList: FamilyChildSummary[];
  child: FamilyChildSummary;
  detail: FamilyChildDetailResponse;
  attendanceRateValue: number | null;
  attendanceSessions: number | null;
  homeworkPendingCount: number | undefined;
  feesSummary: FamilyBillingSummary | undefined;
  nextFeeDueDate: string | null;
  pendingFormsCount: number;
  latestResultLabel: string | null;
  latestResultHint: string;
  attentionItems: AttentionItem[];
  latestCirculars: CircularSummary[];
  upcomingEvents: CalendarEventSummary[];
  onSelectChild: (child: FamilyChildSummary) => void;
  onNavigate: (section: ParentSection) => void;
  t: PortalMessages;
  locale: SupportedLocale;
}

export function ParentDashboard({
  parentName,
  childrenList,
  child,
  detail,
  attendanceRateValue,
  attendanceSessions,
  homeworkPendingCount,
  feesSummary,
  nextFeeDueDate,
  pendingFormsCount,
  latestResultLabel,
  latestResultHint,
  attentionItems,
  latestCirculars,
  upcomingEvents,
  onSelectChild,
  onNavigate,
  t,
  locale,
}: ParentDashboardProps) {
  const firstName = parentName?.trim().split(/\s+/)[0] || null;
  const nowStr = today();

  const kpis: {
    id: ParentSection;
    icon: IconName;
    label: string;
    value: string;
    hint: string;
  }[] = [
    ...(detail.can_view_attendance
      ? [
          {
            id: "attendance" as const,
            icon: "approvals" as const,
            label: t.attendance,
            value: attendanceRateValue === null ? "–" : `${attendanceRateValue}%`,
            hint: attendanceSessions !== null ? t.attendanceDays(attendanceSessions) : "",
          },
        ]
      : []),
    ...(detail.can_view_academics
      ? [
          {
            id: "homework" as const,
            icon: "planning" as const,
            label: t.homework,
            value: homeworkPendingCount === undefined ? "–" : String(homeworkPendingCount),
            hint:
              homeworkPendingCount === undefined ? "" : t.homeworkToDoHint(homeworkPendingCount),
          },
        ]
      : []),
    ...(detail.can_view_fees
      ? [
          {
            id: "fees" as const,
            icon: "finance" as const,
            label: t.feesDue,
            value: !feesSummary
              ? "–"
              : feesSummary.balance_due_paisa > 0
                ? money(feesSummary.balance_due_paisa)
                : t.feesClear,
            hint: !nextFeeDueDate
              ? ""
              : nextFeeDueDate < nowStr
                ? t.feesOverdue
                : `${t.feesNext} ${formatDay(nextFeeDueDate, locale)}`,
          },
        ]
      : []),
    {
      id: "forms",
      icon: "forms",
      label: t.myForms,
      value: String(pendingFormsCount),
      hint: pendingFormsCount > 0 ? t.formsPending : t.formsSubmitted,
    },
  ];

  // If a child has no attendance/homework/fees enabled, fill the 4th card with latest result if academic.
  if (kpis.length < 4 && detail.can_view_academics && latestResultLabel) {
    kpis.push({
      id: "results",
      icon: "exams",
      label: t.latestResult,
      value: latestResultLabel,
      hint: latestResultHint,
    });
  }

  const quickActions: { id: ParentSection; label: string; icon: IconName }[] = [
    { id: "leave", label: t.applyLeaveAction, icon: "staff" },
    ...(detail.can_view_fees
      ? [{ id: "fees" as const, label: t.viewChallanAction, icon: "finance" as const }]
      : []),
    { id: "forms", label: t.myForms, icon: "forms" },
    { id: "messages", label: t.navMessages, icon: "notifications" },
  ];

  return (
    <div className="space-y-5 sm:space-y-6">
      {/* Welcome hero + persistent child selector */}
      <section
        className="rounded-[var(--radius-card)] p-5 text-white shadow-card-md sm:p-6"
        style={{ background: "var(--featured-gradient)" }}
      >
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <h1 dir="auto" className="text-xl font-bold sm:text-2xl">
              {t.welcomeBack(firstName)}
            </h1>
            <p className="mt-1 text-sm text-white/90">{t.dashboardSubtitle}</p>
          </div>
          <div className="w-full sm:w-auto sm:min-w-[260px]">
            <ChildSelector
              childrenList={childrenList}
              selected={child}
              sectionLabel={detail.current_section_name}
              ariaLabel={t.switchChild}
              onSelect={onSelectChild}
            />
          </div>
        </div>
      </section>

      {/* 4 Summary KPI tiles */}
      <section className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        {kpis.slice(0, 4).map((tile) => (
          <button
            key={tile.id}
            type="button"
            onClick={() => onNavigate(tile.id)}
            className="group min-w-0 rounded-[var(--radius-card)] border border-edge bg-white p-4 text-start shadow-card-sm transition-all hover:border-sage hover:shadow-card-md sm:p-5"
          >
            <span className="flex items-center justify-between gap-2 text-xs font-medium text-ink-secondary">
              <span className="flex items-center gap-2 truncate">
                <Icon name={tile.icon} size={16} className="shrink-0 text-sage" />
                <span className="truncate">{tile.label}</span>
              </span>
              <Icon
                name={locale === "ur" ? "chevronLeft" : "chevronRight"}
                size={14}
                className="shrink-0 text-ink-muted transition-transform group-hover:translate-x-0.5"
              />
            </span>
            <span className="mt-2.5 block break-words text-xl font-bold text-ink sm:text-2xl">
              {tile.value}
            </span>
            <span className="mt-1 block truncate text-xs text-ink-secondary">{tile.hint}</span>
          </button>
        ))}
      </section>

      {/* Needs Your Attention */}
      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-card-sm sm:p-5">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-base font-semibold text-ink">
            <Icon name="bell" size={18} className="text-sage" />
            <span>{t.needsAttention}</span>
          </h2>
          {attentionItems.length > 0 ? (
            <span className="rounded-full bg-status-warning-bg px-2.5 py-0.5 text-xs font-semibold text-status-warning-text">
              {attentionItems.length}
            </span>
          ) : null}
        </div>
        {attentionItems.length === 0 ? (
          <p className="rounded-[var(--radius-button)] bg-canvas px-4 py-3 text-sm text-ink-secondary">
            {t.allCaughtUp}
          </p>
        ) : (
          <ul className="divide-y divide-edge">
            {attentionItems.slice(0, 5).map((item) => (
              <li
                key={item.id}
                className="flex flex-col gap-2 py-3 first:pt-1 last:pb-1 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span
                    aria-hidden
                    className={`h-2.5 w-2.5 shrink-0 rounded-full ${
                      item.tone === "error"
                        ? "bg-status-error"
                        : item.tone === "warning"
                          ? "bg-amber-500"
                          : "bg-sage"
                    }`}
                  />
                  <span dir="auto" className="min-w-0 break-words text-sm text-ink">
                    {item.text}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigate(item.target)}
                  className="shrink-0 self-start rounded-[var(--radius-button)] border border-edge bg-canvas px-3.5 py-1.5 text-xs font-semibold text-primary hover:bg-white sm:self-auto"
                >
                  {item.actionLabel}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Quick Actions */}
      <section>
        <h2 className="mb-2.5 text-sm font-semibold text-ink-secondary">{t.quickActions}</h2>
        <div className="grid grid-cols-2 gap-2.5 sm:flex sm:flex-wrap sm:gap-3">
          {quickActions.map((action) => (
            <button
              key={action.id}
              type="button"
              onClick={() => onNavigate(action.id)}
              className="flex min-h-11 items-center justify-center gap-2 rounded-[var(--radius-button)] border border-edge bg-white px-4 py-2.5 text-sm font-semibold text-primary shadow-card-sm transition-colors hover:border-primary hover:bg-status-success-bg/40"
            >
              <Icon name={action.icon} size={16} className="shrink-0" />
              <span className="truncate">{action.label}</span>
            </button>
          ))}
        </div>
      </section>

      {/* Max 3 Latest Announcements + Max 3 Upcoming Events */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-card-sm sm:p-5">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-semibold text-ink">
              <Icon name="communications" size={18} className="text-sage" />
              <span>{t.latestAnnouncements}</span>
            </h2>
            <button
              type="button"
              onClick={() => onNavigate("announcements")}
              className="text-xs font-semibold text-primary hover:underline"
            >
              {t.viewAll} →
            </button>
          </div>
          {latestCirculars.length === 0 ? (
            <p className="py-3 text-sm text-ink-secondary">{t.noAnnouncementsYet}</p>
          ) : (
            <ul className="divide-y divide-edge">
              {latestCirculars.slice(0, 3).map((c) => (
                <li key={c.id} className="py-2.5 first:pt-0 last:pb-0">
                  <button
                    type="button"
                    onClick={() => onNavigate("announcements")}
                    className="flex w-full items-start justify-between gap-3 text-start hover:text-primary"
                  >
                    <span dir="auto" className="min-w-0 break-words text-sm font-medium text-ink">
                      {c.title}
                    </span>
                    <span className="shrink-0 text-xs text-ink-muted">
                      {c.published_at ? formatDay(c.published_at.slice(0, 10), locale) : ""}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-card-sm sm:p-5">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-semibold text-ink">
              <Icon name="timetable" size={18} className="text-sage" />
              <span>{t.upcomingEvents}</span>
            </h2>
            <button
              type="button"
              onClick={() => onNavigate("calendar")}
              className="text-xs font-semibold text-primary hover:underline"
            >
              {t.viewAll} →
            </button>
          </div>
          {upcomingEvents.length === 0 ? (
            <p className="py-3 text-sm text-ink-secondary">{t.noUpcomingEvents}</p>
          ) : (
            <ul className="divide-y divide-edge">
              {upcomingEvents.slice(0, 3).map((ev) => (
                <li key={ev.id} className="py-2.5 first:pt-0 last:pb-0">
                  <button
                    type="button"
                    onClick={() => onNavigate("calendar")}
                    className="flex w-full items-start justify-between gap-3 text-start hover:text-primary"
                  >
                    <span dir="auto" className="min-w-0 break-words text-sm font-medium text-ink">
                      {ev.title}
                    </span>
                    <span className="shrink-0 text-xs text-ink-muted">
                      {formatDay(ev.starts_on, locale)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
