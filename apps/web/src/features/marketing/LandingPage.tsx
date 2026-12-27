import { useEffect, useState } from "react";
import { cn } from "../../shared/lib/cn";
import { useCountUp, useReveal } from "../../shared/lib/useReveal";
import { Icon, type IconName } from "../../shared/ui";

/* ------------------------------------------------------------------ data -- */

/**
 * Every claim below maps to a capability that exists in this repository.
 * Integrations that are still fake adapters (WhatsApp, SMS, email delivery,
 * JazzCash/Easypaisa, OCR) are deliberately absent from this page.
 */
const FEATURES: Array<{
  icon: IconName;
  title: string;
  body: string;
  span?: string;
}> = [
  {
    icon: "teach",
    title: "Attendance that works offline",
    body: "Teachers mark registers on a shared device with no connection. Entries queue locally and sync when the network returns, with conflicts surfaced instead of silently overwritten.",
    span: "lg:col-span-2",
  },
  {
    icon: "finance",
    title: "Fees, challans and cashbook",
    body: "Issue challans, record part-payments against open invoices, reconcile the cashbook and close the period. Over-allocation is rejected, not absorbed.",
  },
  {
    icon: "exams",
    title: "Exams and report cards",
    body: "Grading scales, mark entry, snapshot submission, approval and publish — each step gated so unapproved results never reach a parent.",
  },
  {
    icon: "admissions",
    title: "Admissions pipeline",
    body: "Enquiry through application, assessment, approval and enrolment, with the public admission form and decision history attached to each candidate.",
  },
  {
    icon: "roles",
    title: "Roles scoped to campus and section",
    body: "Five built-in roles plus custom roles, with grants that can be narrowed to a single campus, section or subject.",
  },
  {
    icon: "audit",
    title: "Audit trail on every action",
    body: "Who did what, when, and to which record — with sensitive values redacted before the event is ever written.",
    span: "lg:col-span-2",
  },
];

const MODULES: Array<{ icon: IconName; label: string }> = [
  { icon: "students", label: "Students" },
  { icon: "guardians", label: "Guardians" },
  { icon: "teach", label: "Attendance" },
  { icon: "finance", label: "Fees" },
  { icon: "payroll", label: "Payroll" },
  { icon: "exams", label: "Exams" },
  { icon: "planning", label: "Lesson Planning" },
  { icon: "documents", label: "Certificates" },
  { icon: "admissions", label: "Admissions" },
  { icon: "imports", label: "Bulk Import" },
  { icon: "operations", label: "Assets & Library" },
  { icon: "staff", label: "Staff & Cover" },
  { icon: "conduct", label: "Conduct" },
  { icon: "approvals", label: "Approvals" },
  { icon: "rollover", label: "Year Rollover" },
  { icon: "roles", label: "Access Control" },
  { icon: "audit", label: "Audit Log" },
  { icon: "forms", label: "Custom Forms" },
];

const FAQS: Array<{ q: string; a: string }> = [
  {
    q: "How is one school's data kept separate from another's?",
    a: "Separation is enforced by the database, not by application code. Every tenant table has forced row-level security, and each request runs in a transaction pinned to a single school. A second barrier — composite foreign keys that carry the school id — means a row cannot reference a parent belonging to a different school even if a query is written incorrectly.",
  },
  {
    q: "Does it work on poor or intermittent connections?",
    a: "Attendance does. Class rosters are cached on the device and marks are queued locally, so a teacher can complete a register with no connectivity and sync later. The rest of the application needs a connection.",
  },
  {
    q: "Can we run more than one campus?",
    a: "Yes. Campuses are first-class: staff grants, timetables, fee rules and reporting can all be scoped per campus, and owners get a campus comparison view.",
  },
  {
    q: "Is Urdu supported?",
    a: "The interface is built with logical layout properties throughout, so right-to-left mirroring is structural rather than retrofitted. Urdu translation coverage is still being expanded screen by screen.",
  },
  {
    q: "Can we import our existing records?",
    a: "Yes — CSV and Excel both. Imports are staged and validated first, errors come back as a downloadable report, and a batch is only committed once it is approved.",
  },
  {
    q: "Who can see sensitive student information?",
    a: "Fields such as medical notes and emergency contacts sit behind a separate permission from ordinary student data, and conduct records are restricted further still. Access is logged.",
  },
];

/* ------------------------------------------------------------ components -- */

function Stat({ to, suffix, label }: { to: number; suffix?: string; label: string }) {
  const { ref, value } = useCountUp(to);
  return (
    <div data-reveal className="text-center">
      <p className="t-stat-value text-primary">
        <span ref={ref}>{value}</span>
        {suffix}
      </p>
      <p className="mt-1 text-xs font-medium uppercase tracking-wider text-ink-muted">
        {label}
      </p>
    </div>
  );
}

function SectionHeading({
  eyebrow,
  title,
  body,
  light,
}: {
  eyebrow: string;
  title: string;
  body?: string;
  light?: boolean;
}) {
  return (
    <div data-reveal className="mx-auto max-w-2xl text-center">
      <p
        className={cn(
          "text-xs font-semibold uppercase tracking-[0.14em]",
          light ? "text-light-sage" : "text-sage"
        )}
      >
        {eyebrow}
      </p>
      <h2
        className={cn(
          "mt-3 text-balance text-3xl font-bold tracking-tight sm:text-4xl",
          light ? "text-white" : "text-ink"
        )}
      >
        {title}
      </h2>
      {body ? (
        <p
          className={cn(
            "mt-4 text-pretty text-base leading-relaxed",
            light ? "text-light-sage" : "text-ink-secondary"
          )}
        >
          {body}
        </p>
      ) : null}
    </div>
  );
}

/** A miniature of the real dashboard, built from the same tokens. */
function HeroPreview() {
  return (
    <div
      className="t-hero-in overflow-hidden rounded-[22px] border border-edge bg-surface shadow-card-lg"
      style={{ ["--hero-delay" as string]: "260ms" }}
      aria-hidden="true"
    >
      <div className="flex">
        {/* Mini sidebar */}
        <div className="hidden w-[132px] shrink-0 flex-col gap-3 bg-sidebar p-3 sm:flex">
          <div className="flex items-center gap-2">
            <div className="flex h-6 w-6 items-center justify-center rounded-lg bg-white/15 text-[10px] font-bold text-white">
              A
            </div>
            <div className="h-1.5 w-12 rounded-full bg-white/25" />
          </div>
          <div className="mt-1 space-y-1.5">
            {["dashboard", "students", "teach", "finance", "exams"].map((n, i) => (
              <div
                key={n}
                className={cn(
                  "flex items-center gap-2 rounded-lg px-1.5 py-1.5",
                  i === 0 ? "bg-white/14" : ""
                )}
              >
                <Icon
                  name={n as IconName}
                  size={11}
                  className={i === 0 ? "text-white" : "text-sidebar-muted"}
                />
                <div
                  className={cn(
                    "h-1 rounded-full",
                    i === 0 ? "w-10 bg-white/70" : "w-8 bg-white/25"
                  )}
                />
              </div>
            ))}
          </div>
        </div>

        {/* Mini content */}
        <div className="min-w-0 flex-1 space-y-2.5 bg-canvas p-3">
          <div className="flex items-center justify-between">
            <div className="h-2 w-24 rounded-full bg-ink/15" />
            <div className="h-5 w-14 rounded-full border border-edge bg-surface" />
          </div>
          <div className="grid grid-cols-4 gap-2">
            <div
              className="col-span-2 rounded-xl p-2.5"
              style={{ background: "var(--featured-gradient)" }}
            >
              <div className="h-1.5 w-10 rounded-full bg-white/50" />
              <div className="mt-2 h-3 w-20 rounded bg-white/85" />
              <div className="mt-1.5 h-1 w-14 rounded-full bg-white/40" />
            </div>
            {[0, 1].map((i) => (
              <div key={i} className="rounded-xl border border-edge bg-surface p-2.5">
                <div className="h-1.5 w-8 rounded-full bg-ink/15" />
                <div className="mt-2 h-3 w-10 rounded bg-primary/70" />
              </div>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2">
            {[0, 1].map((i) => (
              <div
                key={i}
                className="space-y-1.5 rounded-xl border border-edge bg-surface p-2.5"
              >
                <div className="h-1.5 w-14 rounded-full bg-ink/15" />
                {[0, 1, 2].map((r) => (
                  <div key={r} className="flex items-center gap-1.5">
                    <div className="h-4 w-4 rounded-full bg-light-sage" />
                    <div className="h-1 flex-1 rounded-full bg-ink/10" />
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function Faq() {
  const [open, setOpen] = useState<number | null>(0);
  return (
    <div className="mx-auto mt-12 max-w-3xl space-y-3">
      {FAQS.map((item, i) => {
        const isOpen = open === i;
        return (
          <div
            key={item.q}
            data-reveal
            style={{ ["--reveal-delay" as string]: `${i * 40}ms` }}
            className="overflow-hidden rounded-[var(--radius-card)] border border-edge bg-surface shadow-card-sm"
          >
            <h3>
              <button
                type="button"
                onClick={() => setOpen(isOpen ? null : i)}
                aria-expanded={isOpen}
                aria-controls={`faq-panel-${i}`}
                id={`faq-trigger-${i}`}
                className="flex w-full items-center justify-between gap-4 px-5 py-4 text-start text-sm font-semibold text-ink transition-colors hover:bg-soft-accent"
              >
                {item.q}
                <Icon
                  name="chevronDown"
                  size={17}
                  className={cn(
                    "shrink-0 text-sage transition-transform duration-200",
                    isOpen && "rotate-180"
                  )}
                />
              </button>
            </h3>
            <div
              className="t-accordion-panel"
              data-open={isOpen}
              id={`faq-panel-${i}`}
              role="region"
              aria-labelledby={`faq-trigger-${i}`}
            >
              <div>
                <p className="px-5 pb-5 text-sm leading-relaxed text-ink-secondary">
                  {item.a}
                </p>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ page -- */

const NAV_LINKS = [
  { href: "#features", label: "Features" },
  { href: "#security", label: "Security" },
  { href: "#modules", label: "Modules" },
  { href: "#pricing", label: "Pricing" },
  { href: "#faq", label: "FAQ" },
];

export function LandingPage({ onNavigate }: { onNavigate: (path: string) => void }) {
  const revealRef = useReveal<HTMLDivElement>();
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <div ref={revealRef} className="min-h-screen bg-canvas text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white"
      >
        Skip to main content
      </a>

      {/* Header */}
      <header
        className={cn(
          "fixed inset-x-0 top-0 z-50 transition-colors duration-200",
          scrolled ? "border-b border-edge bg-canvas/90 backdrop-blur-md" : "bg-transparent"
        )}
      >
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
          <a href="#main" className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-[12px] bg-primary text-sm font-bold text-white">
              T
            </span>
            <span className="text-base font-bold tracking-tight text-ink">TaleemOS</span>
          </a>

          <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
            {NAV_LINKS.map((l) => (
              <a
                key={l.href}
                href={l.href}
                className="rounded-[10px] px-3 py-2 text-sm font-medium text-ink-secondary transition-colors hover:bg-soft-accent hover:text-primary"
              >
                {l.label}
              </a>
            ))}
          </nav>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => onNavigate("/login")}
              className="hidden rounded-[var(--radius-button)] px-3.5 py-2 text-sm font-medium text-ink-secondary transition-colors hover:bg-soft-accent hover:text-primary sm:block"
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => onNavigate("/register-school")}
              className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white shadow-card-sm transition-colors hover:bg-primary-hover"
            >
              Register Your School
            </button>
            <span className="md:hidden">
              <button
                type="button"
                className="t-circle-btn"
                aria-label={menuOpen ? "Close menu" : "Open menu"}
                aria-expanded={menuOpen}
                onClick={() => setMenuOpen((v) => !v)}
              >
                <Icon name={menuOpen ? "chevronDown" : "menu"} size={17} />
              </button>
            </span>
          </div>
        </div>

        {menuOpen ? (
          <div className="border-t border-edge bg-canvas px-4 py-3 md:hidden">
            <nav aria-label="Mobile" className="flex flex-col">
              {NAV_LINKS.map((l) => (
                <a
                  key={l.href}
                  href={l.href}
                  onClick={() => setMenuOpen(false)}
                  className="rounded-[10px] px-3 py-2.5 text-sm font-medium text-ink-secondary hover:bg-soft-accent"
                >
                  {l.label}
                </a>
              ))}
              <button
                type="button"
                onClick={() => onNavigate("/login")}
                className="mt-1 rounded-[10px] px-3 py-2.5 text-start text-sm font-medium text-primary hover:bg-soft-accent"
              >
                Sign In
              </button>
            </nav>
          </div>
        ) : null}
      </header>

      <main id="main">
        {/* Hero */}
        <section className="t-hero-wash relative overflow-hidden pt-28 pb-16 sm:pt-36 sm:pb-24">
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10">
            <div className="t-orb absolute -right-24 top-10 h-80 w-80 rounded-full bg-light-sage/30 blur-3xl" />
            <div
              className="t-orb absolute -left-28 top-48 h-72 w-72 rounded-full bg-sage/20 blur-3xl"
              style={{ animationDelay: "4s" }}
            />
          </div>

          <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 sm:px-6 lg:grid-cols-2">
            <div>
              <p
                className="t-hero-in inline-flex items-center gap-2 rounded-full border border-light-sage bg-surface px-3 py-1.5 text-xs font-semibold text-primary shadow-card-sm"
                style={{ ["--hero-delay" as string]: "0ms" }}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-status-success" />
                Built for schools in Pakistan
              </p>

              <h1
                className="t-hero-in mt-5 text-balance text-4xl font-bold leading-[1.1] tracking-tight text-ink sm:text-5xl lg:text-[3.4rem]"
                style={{ ["--hero-delay" as string]: "80ms" }}
              >
                Run your whole school from{" "}
                <span className="text-sage">one calm dashboard</span>
              </h1>

              <p
                className="t-hero-in mt-5 max-w-xl text-pretty text-base leading-relaxed text-ink-secondary sm:text-lg"
                style={{ ["--hero-delay" as string]: "160ms" }}
              >
                Admissions, attendance, fees, exams and staff — in a single system
                where every school's data is sealed off at the database layer, and
                teachers can still take the register when the internet drops.
              </p>

              <div
                className="t-hero-in mt-8 flex flex-wrap items-center gap-3"
                style={{ ["--hero-delay" as string]: "240ms" }}
              >
                <button
                  type="button"
                  onClick={() => onNavigate("/register-school")}
                  className="inline-flex items-center gap-2 rounded-[var(--radius-button)] bg-primary px-5 py-3 text-sm font-semibold text-white shadow-card-md transition-colors hover:bg-primary-hover"
                >
                  Register Your School
                  <Icon name="chevronRight" size={16} />
                </button>
                <a
                  href="#contact"
                  className="inline-flex items-center gap-2 rounded-[var(--radius-button)] border border-edge bg-surface px-5 py-3 text-sm font-semibold text-primary transition-colors hover:bg-soft-accent"
                >
                  Book a demo
                </a>
                <button
                  type="button"
                  onClick={() => onNavigate("/login")}
                  className="inline-flex items-center gap-2 rounded-[var(--radius-button)] border border-edge bg-surface px-5 py-3 text-sm font-semibold text-primary transition-colors hover:bg-soft-accent"
                >
                  <Icon name="login" size={16} />
                  Sign in
                </button>
              </div>

              <p
                className="t-hero-in mt-5 text-xs text-ink-muted"
                style={{ ["--hero-delay" as string]: "320ms" }}
              >
                Multi-campus ready · Works offline for attendance · English &amp; Urdu
              </p>
            </div>

            <HeroPreview />
          </div>
        </section>

        {/* Capability strip */}
        <section aria-label="At a glance" className="border-y border-edge bg-surface">
          <div className="mx-auto grid max-w-5xl grid-cols-2 gap-8 px-4 py-10 sm:px-6 lg:grid-cols-4">
            <Stat to={30} suffix="+" label="Integrated modules" />
            <Stat to={9} label="Role types" />
            <Stat to={20} label="Granular permissions" />
            <Stat to={2} label="Isolation barriers" />
          </div>
        </section>

        {/* Features */}
        <section id="features" className="scroll-mt-20 py-20 sm:py-28">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <SectionHeading
              eyebrow="What you get"
              title="The work a school actually does, not a generic CRM"
              body="Each module was built against how Pakistani schools run day to day — shared devices, cash fee collection, multi-campus trusts and term-based reporting."
            />

            <div className="mt-14 grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map((f, i) => (
                <article
                  key={f.title}
                  data-reveal
                  style={{ ["--reveal-delay" as string]: `${i * 60}ms` }}
                  className={cn(
                    "t-hover-lift rounded-[var(--radius-card)] border border-edge bg-surface p-6 shadow-card-sm",
                    f.span
                  )}
                >
                  <span className="t-icon-chip">
                    <Icon name={f.icon} size={18} />
                  </span>
                  <h3 className="mt-4 text-base font-semibold text-ink">{f.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-ink-secondary">
                    {f.body}
                  </p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Security — the real differentiator */}
        <section id="security" className="scroll-mt-20 bg-sidebar py-20 sm:py-28">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <SectionHeading
              light
              eyebrow="Isolation"
              title="One school can never read another school's data"
              body="Most multi-school systems rely on a WHERE clause being written correctly every single time. TaleemOS does not."
            />

            <div className="mt-14 grid gap-5 md:grid-cols-3">
              {[
                {
                  icon: "roles" as IconName,
                  title: "Enforced by the database",
                  body: "Tenant tables carry forced row-level security. Every request runs in a transaction pinned to one school, so a query with no tenant filter returns nothing rather than everything.",
                },
                {
                  icon: "approvals" as IconName,
                  title: "A second, independent barrier",
                  body: "Composite foreign keys carry the school id alongside the row id, so a record cannot point at a parent in another school even if application code gets it wrong.",
                },
                {
                  icon: "audit" as IconName,
                  title: "Recorded, with secrets stripped",
                  body: "Actions are written to an audit log with passwords, tokens and codes redacted before the event is stored.",
                },
              ].map((c, i) => (
                <article
                  key={c.title}
                  data-reveal
                  style={{ ["--reveal-delay" as string]: `${i * 70}ms` }}
                  className="rounded-[var(--radius-card)] bg-sidebar-secondary/60 p-6 ring-1 ring-white/10"
                >
                  <span className="t-icon-chip t-icon-chip-on-dark">
                    <Icon name={c.icon} size={18} />
                  </span>
                  <h3 className="mt-4 text-base font-semibold text-white">{c.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-light-sage">{c.body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Modules */}
        <section id="modules" className="scroll-mt-20 py-20 sm:py-28">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <SectionHeading
              eyebrow="Coverage"
              title="Everything in one place"
              body="No separate systems to reconcile at the end of term."
            />
            <div className="mt-12 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {MODULES.map((m, i) => (
                <div
                  key={m.label}
                  data-reveal
                  style={{ ["--reveal-delay" as string]: `${i * 25}ms` }}
                  className="t-hover-lift flex flex-col items-center gap-2.5 rounded-[var(--radius-card)] border border-edge bg-surface p-4 text-center shadow-card-sm"
                >
                  <span className="t-icon-chip">
                    <Icon name={m.icon} size={17} />
                  </span>
                  <span className="text-xs font-medium text-ink-secondary">
                    {m.label}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Pricing */}
        <section id="pricing" className="scroll-mt-20 bg-surface-secondary py-20 sm:py-28">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <SectionHeading
              eyebrow="Pricing"
              title="Priced per school, not per headache"
              body="Plans scale with campuses and enrolment. Talk to us and we will size it against your actual roll."
            />
            <div className="mt-14 grid gap-5 md:grid-cols-3">
              {[
                {
                  name: "Starter",
                  for: "Single campus, up to a few hundred pupils",
                  items: [
                    "Students, guardians & attendance",
                    "Fees, challans & receipts",
                    "Exams & report cards",
                    "Standard roles",
                  ],
                  featured: false,
                },
                {
                  name: "Growth",
                  for: "Multi-campus schools and small trusts",
                  items: [
                    "Everything in Starter",
                    "Multiple campuses & comparison",
                    "Custom roles & scoped grants",
                    "Bulk import & year rollover",
                    "Approvals workflow",
                  ],
                  featured: true,
                },
                {
                  name: "Institution",
                  for: "Large trusts with governance needs",
                  items: [
                    "Everything in Growth",
                    "Full audit & file governance",
                    "Custom forms & safe reports",
                    "Payroll & asset registers",
                    "Priority support",
                  ],
                  featured: false,
                },
              ].map((p, i) => (
                <article
                  key={p.name}
                  data-reveal
                  className={cn(
                    "flex flex-col rounded-[var(--radius-card)] p-6",
                    p.featured
                      ? "text-white shadow-card-lg"
                      : "border border-edge bg-surface shadow-card-sm"
                  )}
                  style={{
                    ["--reveal-delay" as string]: `${i * 70}ms`,
                    ...(p.featured
                      ? { background: "var(--featured-gradient)" }
                      : {}),
                  }}
                >
                  {p.featured ? (
                    <span className="mb-3 inline-flex w-fit rounded-full bg-white/18 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-white">
                      Most chosen
                    </span>
                  ) : null}
                  <h3
                    className={cn(
                      "text-lg font-bold",
                      p.featured ? "text-white" : "text-ink"
                    )}
                  >
                    {p.name}
                  </h3>
                  <p
                    className={cn(
                      "mt-1 text-sm",
                      p.featured ? "text-white" : "text-ink-secondary"
                    )}
                  >
                    {p.for}
                  </p>
                  <ul className="mt-5 flex-1 space-y-2.5">
                    {p.items.map((it) => (
                      <li key={it} className="flex items-start gap-2 text-sm">
                        <Icon
                          name="approvals"
                          size={15}
                          className={cn(
                            "mt-0.5 shrink-0",
                            p.featured ? "text-white" : "text-sage"
                          )}
                        />
                        <span className={p.featured ? "text-white" : "text-ink-secondary"}>
                          {it}
                        </span>
                      </li>
                    ))}
                  </ul>
                  <a
                    href="#contact"
                    className={cn(
                      "mt-6 inline-flex items-center justify-center gap-2 rounded-[var(--radius-button)] px-4 py-2.5 text-sm font-semibold transition-colors",
                      p.featured
                        ? "bg-white text-primary hover:bg-light-sage"
                        : "bg-primary text-white hover:bg-primary-hover"
                    )}
                  >
                    Talk to us
                  </a>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* FAQ */}
        <section id="faq" className="scroll-mt-20 py-20 sm:py-28">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <SectionHeading eyebrow="Questions" title="Things schools ask us first" />
            <Faq />
          </div>
        </section>

        {/* Final CTA */}
        <section id="contact" className="scroll-mt-20 px-4 pb-20 sm:px-6 sm:pb-28">
          <div
            data-reveal
            className="relative mx-auto max-w-5xl overflow-hidden rounded-[26px] p-10 text-center shadow-card-lg sm:p-16"
            style={{ background: "var(--featured-gradient)" }}
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 200 200"
              className="pointer-events-none absolute -right-10 -top-16 h-64 w-64 text-white opacity-10"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
            >
              <circle cx="100" cy="100" r="46" />
              <circle cx="100" cy="100" r="68" />
              <circle cx="100" cy="100" r="90" />
            </svg>
            <h2 className="relative text-balance text-3xl font-bold tracking-tight text-white sm:text-4xl">
              See it with your own school's data
            </h2>
            <p className="relative mx-auto mt-4 max-w-xl text-pretty text-base leading-relaxed text-white">
              We will walk one of your campuses through admission, attendance and a
              fee cycle, so you can judge it on your own records rather than a demo set.
            </p>
            <div className="relative mt-8 flex flex-wrap justify-center gap-3">
              <a
                href="mailto:hello@taleemos.pk"
                className="inline-flex items-center gap-2 rounded-[var(--radius-button)] bg-white px-5 py-3 text-sm font-semibold text-primary transition-colors hover:bg-light-sage"
              >
                Book a demo
                <Icon name="chevronRight" size={16} />
              </a>
              <button
                type="button"
                onClick={() => onNavigate("/login")}
                className="inline-flex items-center gap-2 rounded-[var(--radius-button)] bg-white/15 px-5 py-3 text-sm font-semibold text-white ring-1 ring-white/30 transition-colors hover:bg-white/25"
              >
                Sign in
              </button>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t border-edge bg-surface">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-4 py-8 sm:flex-row sm:px-6">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-[11px] bg-primary text-xs font-bold text-white">
              T
            </span>
            <span className="text-sm font-semibold text-ink">TaleemOS</span>
          </div>
          <p className="text-xs text-ink-muted">
            © {new Date().getFullYear()} TaleemOS · School management for Pakistan
          </p>
          <button
            type="button"
            onClick={() => onNavigate("/registration-status")}
            className="text-xs font-medium text-ink-muted transition-colors hover:text-primary"
          >
            Track a school application
          </button>
        </div>
      </footer>
    </div>
  );
}
