import { useEffect, useState, type ReactNode } from "react";
import type { PortalMessages, SupportedLocale } from "../../i18n/messages";
import { Icon, type IconName } from "../../shared/ui/Icon";
import {
  buildParentNavGroups,
  type ParentAccessFlags,
  type ParentNavBadges,
  type ParentSection,
} from "./parentNav";

interface ParentLayoutProps {
  schoolName: string;
  logoUrl?: string | null;
  parentName?: string | null;
  parentEmail?: string | null;
  avatarUrl?: string | null;
  locale: SupportedLocale;
  onLocaleChange: (locale: SupportedLocale) => void;
  activeSection: ParentSection;
  onSelectSection: (section: ParentSection) => void;
  onNavigateExternal: (path: string) => void;
  badges: ParentNavBadges;
  access: ParentAccessFlags;
  totalAttentionCount: number;
  t: PortalMessages;
  children: ReactNode;
}

export function ParentLayout({
  schoolName,
  logoUrl,
  parentName,
  parentEmail,
  avatarUrl,
  locale,
  onLocaleChange,
  activeSection,
  onSelectSection,
  onNavigateExternal,
  badges,
  access,
  totalAttentionCount,
  t,
  children,
}: ParentLayoutProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  const groups = buildParentNavGroups(t, badges, access);
  const allItems = groups.flatMap((g) => g.items);
  const activeItem = allItems.find((item) => item.id === activeSection);
  const isRtl = locale === "ur";

  function handleNav(id: ParentSection | "profile") {
    setDrawerOpen(false);
    if (id === "profile") {
      onNavigateExternal("/profile");
      return;
    }
    onSelectSection(id);
  }

  const initials = (parentName ?? "P")
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0] ?? "")
    .join("")
    .toUpperCase();

  const renderSidebarBody = () => (
    <div className="flex h-full flex-col justify-between bg-sidebar text-sidebar-text">
      <div className="flex-1 overflow-y-auto px-3 py-4">
        <div className="mb-5 flex items-center justify-between gap-2 px-2">
          <div className="flex min-w-0 items-center gap-2.5">
            {logoUrl ? (
              <img
                src={logoUrl}
                alt=""
                className="h-9 w-9 shrink-0 rounded-[10px] bg-white object-cover"
              />
            ) : (
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-white/15 text-white">
                <Icon name="family" size={18} />
              </span>
            )}
            <div className="min-w-0">
              <p dir="auto" className="truncate text-sm font-bold text-white">
                {schoolName}
              </p>
              <p className="truncate text-[11px] text-white/75">{t.portal}</p>
            </div>
          </div>
          <button
            type="button"
            aria-label={t.navClose}
            onClick={() => setDrawerOpen(false)}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-white/80 hover:bg-white/10 lg:hidden"
          >
            ✕
          </button>
        </div>

        <nav aria-label={t.portal} className="space-y-5">
          {groups.map((group) => (
            <div key={group.key}>
              <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-wider text-white/60">
                {group.label}
              </p>
              <ul className="space-y-0.5">
                {group.items.map((item) => {
                  const active = item.id === activeSection;
                  return (
                    <li key={item.id}>
                      <button
                        type="button"
                        aria-current={active ? "page" : undefined}
                        onClick={() => handleNav(item.id)}
                        className={`flex w-full min-h-10 items-center justify-between gap-2 rounded-[var(--radius-button)] px-3 py-2 text-sm font-medium transition-colors ${
                          active
                            ? "bg-white/18 text-white shadow-sm"
                            : "text-white/85 hover:bg-white/10 hover:text-white"
                        }`}
                      >
                        <span className="flex min-w-0 items-center gap-2.5">
                          <Icon name={item.icon} size={17} className="shrink-0" />
                          <span className="truncate">{item.label}</span>
                        </span>
                        {item.badge && item.badge > 0 ? (
                          <span className="shrink-0 rounded-full bg-white px-2 py-0.5 text-[11px] font-bold text-primary">
                            {item.badge > 99 ? "99+" : item.badge}
                          </span>
                        ) : null}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
      </div>

      <div className="border-t border-white/10 p-3">
        <button
          type="button"
          onClick={() => onNavigateExternal("/profile")}
          className="flex w-full items-center gap-2.5 rounded-[var(--radius-card)] bg-white/10 p-2.5 text-start transition-colors hover:bg-white/15"
        >
          {avatarUrl ? (
            <img
              src={avatarUrl}
              alt=""
              className="h-9 w-9 shrink-0 rounded-full object-cover ring-1 ring-white/30"
            />
          ) : (
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/20 text-xs font-bold text-white">
              {initials}
            </span>
          )}
          <span className="min-w-0 flex-1">
            <span dir="auto" className="block truncate text-xs font-semibold text-white">
              {parentName || t.navProfile}
            </span>
            {parentEmail ? (
              <span className="block truncate text-[11px] text-white/75">{parentEmail}</span>
            ) : null}
          </span>
        </button>
        <button
          type="button"
          onClick={() => onNavigateExternal("/choose-school")}
          className="mt-2 flex w-full items-center justify-center gap-2 rounded-[var(--radius-button)] border border-white/20 px-3 py-2 text-xs font-semibold text-white/90 hover:bg-white/10"
        >
          <Icon name="switch" size={14} />
          <span>{t.navSwitchContext}</span>
        </button>
      </div>
    </div>
  );

  const studyTarget: ParentSection = access.canViewAcademics
    ? "homework"
    : access.canViewAttendance
      ? "attendance"
      : "calendar";

  const bottomItems: {
    id: ParentSection | "more";
    label: string;
    icon: IconName;
    badge?: number;
  }[] = [
    { id: "dashboard", label: t.navBottomHome, icon: "dashboard" },
    { id: studyTarget, label: t.navBottomStudy, icon: "planning", badge: badges.homework },
    ...(access.canViewFees
      ? [{ id: "fees" as const, label: t.navBottomFees, icon: "finance" as const, badge: badges.fees }]
      : [{ id: "forms" as const, label: t.myForms, icon: "forms" as const, badge: badges.forms }]),
    {
      id: "messages",
      label: t.navBottomChat,
      icon: "notifications",
      badge: (badges.messages ?? 0) + (badges.announcements ?? 0) || undefined,
    },
    { id: "more", label: t.navBottomMore, icon: "menu" },
  ];

  return (
    <div
      dir={isRtl ? "rtl" : "ltr"}
      lang={locale}
      className={`flex min-h-screen w-full overflow-x-hidden bg-canvas text-ink ${
        isRtl ? "leading-loose" : ""
      }`}
    >
      {/* Desktop persistent sidebar */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:start-0 lg:flex lg:w-64 lg:flex-col">
        {renderSidebarBody()}
      </aside>

      {/* Mobile slide-over drawer */}
      {drawerOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <button
            type="button"
            aria-label={t.navClose}
            onClick={() => setDrawerOpen(false)}
            className="fixed inset-0 bg-black/45"
          />
          <aside className="relative z-10 flex w-72 max-w-[85vw] flex-col shadow-xl">
            {renderSidebarBody()}
          </aside>
        </div>
      ) : null}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col lg:ps-64">
        {/* Top bar */}
        <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between gap-2 border-b border-edge bg-white/95 px-4 backdrop-blur sm:px-6">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              aria-label={t.navMenu}
              onClick={() => setDrawerOpen(true)}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[var(--radius-button)] border border-edge bg-white text-ink hover:bg-canvas lg:hidden"
            >
              <Icon name="menu" size={18} />
            </button>
            <div className="min-w-0">
              <p dir="auto" className="truncate text-sm font-bold text-ink sm:text-base">
                {activeItem?.label ?? schoolName}
              </p>
              <p className="hidden truncate text-xs text-ink-secondary sm:block">{schoolName}</p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {/* Attention bell */}
            <button
              type="button"
              aria-label={t.needsAttention}
              onClick={() => onSelectSection("dashboard")}
              className="relative flex h-9 w-9 items-center justify-center rounded-full border border-edge bg-white text-ink-secondary hover:bg-canvas hover:text-ink"
            >
              <Icon name="bell" size={17} />
              {totalAttentionCount > 0 ? (
                <span className="absolute -end-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-status-error px-1 text-[10px] font-bold text-white">
                  {totalAttentionCount > 9 ? "9+" : totalAttentionCount}
                </span>
              ) : null}
            </button>

            {/* Language switcher */}
            <div
              role="group"
              aria-label={t.language}
              className="flex rounded-full border border-edge bg-canvas p-0.5"
            >
              {(
                [
                  ["en", "EN"],
                  ["ur", "اردو"],
                ] as const
              ).map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  lang={code}
                  aria-pressed={locale === code}
                  onClick={() => onLocaleChange(code)}
                  className={`min-h-8 rounded-full px-2.5 text-xs font-semibold transition-colors ${
                    locale === code
                      ? "bg-primary text-white"
                      : "text-ink-secondary hover:text-ink"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* Profile button (desktop) */}
            <button
              type="button"
              aria-label={t.navProfile}
              onClick={() => onNavigateExternal("/profile")}
              className="hidden h-9 items-center gap-2 rounded-full border border-edge bg-white px-2.5 text-xs font-semibold text-ink hover:bg-canvas sm:flex"
            >
              {avatarUrl ? (
                <img src={avatarUrl} alt="" className="h-6 w-6 rounded-full object-cover" />
              ) : (
                <Icon name="user" size={15} />
              )}
              <span className="hidden md:inline">{t.navProfile}</span>
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-5 pb-24 sm:px-6 sm:py-6 lg:pb-8">
          {children}
        </main>
      </div>

      {/* Fixed mobile bottom navigation */}
      <nav
        aria-label={t.portal}
        className="fixed inset-x-0 bottom-0 z-30 border-t border-edge bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden"
      >
        <div className="grid grid-cols-5">
          {bottomItems.map((item) => {
            const active =
              item.id !== "more" &&
              (item.id === activeSection ||
                (item.id === studyTarget &&
                  ["attendance", "homework", "results", "calendar"].includes(activeSection)));
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => (item.id === "more" ? setDrawerOpen(true) : onSelectSection(item.id))}
                className={`relative flex min-h-14 flex-col items-center justify-center gap-0.5 px-1 py-1.5 text-[11px] font-medium transition-colors ${
                  active ? "text-primary" : "text-ink-secondary hover:text-ink"
                }`}
              >
                <span className="relative">
                  <Icon name={item.icon} size={19} />
                  {item.badge && item.badge > 0 ? (
                    <span className="absolute -end-2 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-status-error px-1 text-[9px] font-bold text-white">
                      {item.badge > 9 ? "9+" : item.badge}
                    </span>
                  ) : null}
                </span>
                <span className="truncate max-w-full">{item.label}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
