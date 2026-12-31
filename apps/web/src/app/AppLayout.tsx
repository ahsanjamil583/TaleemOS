import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { cn } from "../shared/lib/cn";
import { Button, DecorativeBackground, Icon } from "../shared/ui";
import {
  NAV_GROUP_LABELS,
  groupNavItems,
  navMetaFor,
  type NavItem,
} from "./navModel";

export type { NavItem };

interface AppLayoutProps {
  schoolName: string;
  logoUrl?: string | null;
  schoolAccent?: string | null;
  activePath: string;
  menuItems: NavItem[];
  isSignedIn: boolean;
  /** Signed in through the operator page; only then is Platform reachable. */
  isPlatformSession?: boolean;
  userEmail?: string | null;
  userName?: string | null;
  avatarUrl?: string | null;
  /** The person's role in the current school, in words. */
  roleLabel?: string | null;
  onNavigate: (path: string) => void;
  children: ReactNode;
}

export function AppLayout({
  schoolName,
  logoUrl,
  schoolAccent,
  activePath,
  menuItems,
  isSignedIn,
  isPlatformSession = false,
  userEmail,
  userName,
  avatarUrl,
  roleLabel,
  onNavigate,
  children,
}: AppLayoutProps) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen]);

  // Server-owned authorization: menuItems decides what exists. The extra
  // entries below are session-level routes that are not school-scoped.
  const navItems: NavItem[] = [
    ...(!isSignedIn ? [{ key: "login", label: "Sign In", path: "/login" }] : []),
    ...(isPlatformSession
      ? [{ key: "platform", label: "Platform", path: "/platform" }]
      : []),
    ...(isSignedIn ? menuItems : []),
    ...(isSignedIn && !menuItems.some((item) => item.path === "/choose-school")
      ? [{ key: "context", label: "School Context", path: "/choose-school" }]
      : []),
  ];

  const groups = groupNavItems(navItems);
  const activeItem = navItems.find((n) => n.path === activePath);
  const activeLabel = activeItem?.label ?? schoolName;
  const activeGroupLabel = activeItem
    ? NAV_GROUP_LABELS[navMetaFor(activeItem.path).group]
    : null;

  function handleSelect(path: string) {
    onNavigate(path);
    setMobileOpen(false);
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-sidebar text-sidebar-text">
      <div className="flex-1 overflow-y-auto">
        {/* Brand */}
        <div className="flex items-center gap-2.5 p-4">
          {logoUrl ? (
            <img
              src={logoUrl}
              alt=""
              className="h-10 w-10 shrink-0 rounded-[14px] object-cover ring-1 ring-white/20"
            />
          ) : (
            <div
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[14px] bg-white/12 text-sm font-bold text-white ring-1 ring-white/15"
              style={schoolAccent ? { backgroundColor: schoolAccent } : undefined}
            >
              {schoolName.trim().charAt(0).toUpperCase() || "T"}
            </div>
          )}
          {!collapsed ? (
            <div className="min-w-0">
              <p className="truncate text-sm font-bold text-white">{schoolName}</p>
              <p className="truncate text-[11px] text-sidebar-muted">
                School Management
              </p>
            </div>
          ) : null}
        </div>

        {/* Grouped navigation */}
        <nav aria-label="Primary navigation" className="space-y-5 px-3 pb-4">
          {groups.map((group) => (
            <div key={group.key} className="space-y-1">
              {!collapsed ? (
                <p className="t-nav-group-label mb-1.5">{group.label}</p>
              ) : (
                <div className="mx-3 mb-1.5 h-px bg-white/10" aria-hidden="true" />
              )}
              {group.items.map((item) => {
                const isActive = activePath === item.path;
                const { icon } = navMetaFor(item.path);
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => handleSelect(item.path)}
                    aria-current={isActive ? "page" : undefined}
                    title={collapsed ? item.label : undefined}
                    className={cn("t-nav-item", collapsed && "justify-center px-0")}
                  >
                    <Icon name={icon} size={18} className="shrink-0" />
                    {!collapsed ? <span className="truncate">{item.label}</span> : null}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>
      </div>

      {/* Profile card with decorative concentric rings — click to open My Profile */}
      {!collapsed ? (
        <div className="p-3">
          <button
            type="button"
            disabled={!isSignedIn}
            onClick={() => onNavigate("/profile")}
            title={isSignedIn ? "View & edit your profile" : undefined}
            className={`relative block w-full overflow-hidden rounded-[16px] bg-sidebar-secondary/70 p-3.5 text-left ring-1 ring-white/10 transition ${
              isSignedIn ? "cursor-pointer hover:bg-sidebar-secondary hover:ring-white/25" : "cursor-default"
            }`}
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 120 120"
              className="pointer-events-none absolute -right-7 -top-8 h-28 w-28 text-white opacity-[0.07]"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <circle cx="60" cy="60" r="22" />
              <circle cx="60" cy="60" r="36" />
              <circle cx="60" cy="60" r="50" />
            </svg>
            <div className="relative flex items-center gap-2.5">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center overflow-hidden rounded-full bg-white/14 text-white">
                {avatarUrl ? (
                  <img src={avatarUrl} alt="" className="h-full w-full object-cover" />
                ) : (
                  <Icon name="user" size={15} />
                )}
              </span>
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-white">
                  {userName ?? userEmail ?? "Guest Session"}
                </p>
                <p className="truncate text-[11px] font-semibold text-light-sage" title={roleLabel ?? undefined}>
                  {roleLabel ?? "No active school"}
                </p>
                {userName && userEmail ? (
                  <p className="truncate text-[11px] text-sidebar-muted" title={userEmail}>
                    {userEmail}
                  </p>
                ) : null}
              </div>
            </div>
          </button>
        </div>
      ) : null}
    </div>
  );

  return (
    <div
      className="min-h-screen bg-canvas text-ink"
      style={
        schoolAccent
          ? ({ "--school-accent": schoolAccent } as CSSProperties)
          : undefined
      }
    >
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white"
      >
        Skip to main content
      </a>

      {/* Desktop sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 start-0 z-30 hidden lg:block transition-[width] duration-200",
          collapsed ? "w-[78px]" : "w-[264px]"
        )}
      >
        {sidebarContent}
      </aside>

      {/* Mobile / tablet slide-out drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/45"
            aria-hidden="true"
            onClick={() => setMobileOpen(false)}
          />
          <aside
            role="dialog"
            aria-modal="true"
            aria-label="Navigation menu"
            className="relative z-10 h-full w-[264px] max-w-[85vw] shadow-card-lg"
          >
            {sidebarContent}
          </aside>
        </div>
      ) : null}

      {/* Main column */}
      <div
        className={cn(
          "flex min-h-screen flex-col transition-[padding] duration-200",
          collapsed ? "lg:ps-[78px]" : "lg:ps-[264px]"
        )}
      >
        <header className="sticky top-0 z-20 border-b border-edge bg-canvas/85 backdrop-blur-sm">
          <div className="flex items-center justify-between gap-3 px-4 py-3 md:px-6 lg:px-8">
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                className="t-circle-btn lg:hidden"
                aria-label="Open navigation menu"
                aria-expanded={mobileOpen}
                onClick={() => setMobileOpen(true)}
              >
                <Icon name="menu" size={17} />
              </button>
              <button
                type="button"
                className="t-circle-btn hidden lg:inline-flex"
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                aria-expanded={!collapsed}
                onClick={() => setCollapsed((c) => !c)}
              >
                <Icon name={collapsed ? "chevronRight" : "chevronLeft"} size={17} />
              </button>

              {/* Breadcrumbs */}
              <nav aria-label="Breadcrumb" className="min-w-0">
                <ol className="flex items-center gap-1.5 text-xs text-ink-muted">
                  <li className="truncate font-medium">{schoolName}</li>
                  {activeGroupLabel ? (
                    <>
                      <li aria-hidden="true" className="text-ink-muted/60">
                        /
                      </li>
                      <li className="hidden truncate sm:block">{activeGroupLabel}</li>
                    </>
                  ) : null}
                  <li aria-hidden="true" className="text-ink-muted/60">
                    /
                  </li>
                  <li
                    aria-current="page"
                    className="truncate font-semibold text-ink"
                  >
                    {activeLabel}
                  </li>
                </ol>
              </nav>
            </div>

            <div className="flex shrink-0 items-center gap-2">
              {isSignedIn ? (
                <>
                  {roleLabel ? (
                    <span className="t-pill" title={`Your role: ${roleLabel}`}>
                      <span
                        className="h-1.5 w-1.5 shrink-0 rounded-full bg-status-success"
                        aria-hidden="true"
                      />
                      <span className="sr-only">Your role: </span>
                      <span className="max-w-24 truncate sm:max-w-48">{roleLabel}</span>
                    </span>
                  ) : null}
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleSelect("/choose-school")}
                  >
                    <Icon name="switch" size={15} />
                    <span className="hidden md:inline">Switch Context</span>
                  </Button>
                </>
              ) : (
                <Button variant="primary" size="sm" onClick={() => handleSelect("/login")}>
                  <Icon name="login" size={15} />
                  Sign In
                </Button>
              )}
            </div>
          </div>
        </header>

        <main
          id="main-content"
          className="relative isolate flex-1 p-4 md:p-6 lg:p-8"
        >
          <DecorativeBackground />
          <div className="relative">{children}</div>
        </main>
      </div>
    </div>
  );
}
