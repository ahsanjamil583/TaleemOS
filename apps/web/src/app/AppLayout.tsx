import { useEffect, useState, type ReactNode } from "react";
import { cn } from "../shared/lib/cn";
import { Button } from "../shared/ui";

export interface NavItem {
  key: string;
  label: string;
  path: string;
}

interface AppLayoutProps {
  schoolName: string;
  logoUrl?: string | null;
  schoolAccent?: string | null;
  activePath: string;
  menuItems: NavItem[];
  isSignedIn: boolean;
  isGuardian: boolean;
  userEmail?: string | null;
  contextLabel?: string | null;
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
  isGuardian,
  userEmail,
  contextLabel,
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

  const navItems: NavItem[] = [
    ...(!isSignedIn
      ? [
          { key: "health", label: "System Health", path: "/" },
          { key: "login", label: "Sign In", path: "/login" },
        ]
      : []),
    ...(!isGuardian ? [{ key: "platform", label: "Platform", path: "/platform" }] : []),
    ...menuItems,
    ...(isSignedIn || menuItems.length === 0
      ? [{ key: "context", label: "School Context", path: "/choose-school" }]
      : []),
  ];

  const activeLabel = navItems.find((n) => n.path === activePath)?.label ?? schoolName;

  function handleSelect(path: string) {
    onNavigate(path);
    setMobileOpen(false);
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-sidebar text-sidebar-text">
      <div className="space-y-5 p-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 overflow-hidden">
            {logoUrl ? (
              <img
                src={logoUrl}
                alt={schoolName}
                className="h-8 w-8 shrink-0 rounded-lg object-cover ring-1 ring-white/20"
              />
            ) : (
              <div
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sidebar-secondary text-xs font-bold text-white"
                style={schoolAccent ? { backgroundColor: schoolAccent } : undefined}
              >
                T
              </div>
            )}
            {!collapsed ? (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-white">{schoolName}</p>
                <p className="truncate text-[11px] text-sidebar-muted">TaleemOS</p>
              </div>
            ) : null}
          </div>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            className="hidden lg:inline-flex rounded-lg p-1.5 text-sidebar-muted hover:bg-sidebar-secondary hover:text-white"
          >
            {collapsed ? "»" : "«"}
          </button>
        </div>

        <nav aria-label="Primary navigation" className="space-y-1">
          {navItems.map((item) => {
            const isActive = activePath === item.path;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => handleSelect(item.path)}
                aria-current={isActive ? "page" : undefined}
                title={collapsed ? item.label : undefined}
                className={cn(
                  "flex w-full items-center gap-3 rounded-[var(--radius-sidebar-item)] px-3 py-2 text-left text-sm font-medium transition-colors",
                  isActive
                    ? "bg-sidebar-secondary text-white shadow-card-sm"
                    : "text-sidebar-text hover:bg-sidebar-secondary/60 hover:text-white"
                )}
              >
                <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-light-sage/80" />
                {!collapsed ? <span className="truncate">{item.label}</span> : null}
              </button>
            );
          })}
        </nav>
      </div>

      {!collapsed ? (
        <div className="border-t border-white/10 p-4">
          <div className="rounded-[14px] bg-sidebar-secondary/70 p-3 text-xs">
            <p className="truncate font-medium text-white">
              {userEmail ?? "Guest Session"}
            </p>
            <p className="mt-0.5 truncate text-[11px] text-sidebar-muted">
              {contextLabel ?? "No active school context"}
            </p>
          </div>
        </div>
      ) : null}
    </div>
  );

  return (
    <div
      className="min-h-screen bg-canvas text-ink"
      style={schoolAccent ? ({ "--school-accent": schoolAccent } as React.CSSProperties) : undefined}
    >
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white"
      >
        Skip to main content
      </a>

      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-30 hidden lg:block transition-all duration-150",
          collapsed ? "w-[78px]" : "w-[264px]"
        )}
      >
        {sidebarContent}
      </aside>

      {/* Mobile & Tablet Slide-out Drawer */}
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

      {/* Main Content Wrapper */}
      <div
        className={cn(
          "flex min-h-screen flex-col transition-all duration-150",
          collapsed ? "lg:pl-[78px]" : "lg:pl-[264px]"
        )}
      >
        <header className="sticky top-0 z-20 border-b border-edge bg-surface/95 backdrop-blur-sm">
          <div className="flex items-center justify-between gap-3 px-4 py-3 md:px-6">
            <div className="flex items-center gap-3 min-w-0">
              <Button
                variant="outline"
                size="sm"
                className="lg:hidden"
                aria-label="Open navigation menu"
                aria-expanded={mobileOpen}
                onClick={() => setMobileOpen(true)}
              >
                Menu
              </Button>
              <div className="min-w-0">
                <p className="truncate text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                  {schoolName}
                </p>
                <h1 className="truncate text-sm font-semibold text-ink md:text-base">
                  {activeLabel}
                </h1>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {isSignedIn ? (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => handleSelect("/choose-school")}
                >
                  Switch Context
                </Button>
              ) : (
                <Button variant="primary" size="sm" onClick={() => handleSelect("/login")}>
                  Sign In
                </Button>
              )}
            </div>
          </div>
        </header>

        <main id="main-content" className="flex-1 p-4 md:p-6 lg:p-8">
          {children}
        </main>
      </div>
    </div>
  );
}
