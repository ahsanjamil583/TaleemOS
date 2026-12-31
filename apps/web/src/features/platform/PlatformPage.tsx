import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createPlatformSchool,
  getPlatformUsage,
  listPlatformPlans,
} from "./api";
import { reissueOwnerActivation, type OwnerActivationResult } from "../registration/api";
import { OwnerActivationNotice } from "./OwnerActivationNotice";
import { RegistrationRequestsSection } from "./RegistrationRequestsSection";
import { SchoolSubscriptionsTab } from "./SchoolSubscriptionsTab";
import { SubscriptionHistoryTab } from "./SubscriptionHistoryTab";
import { UpgradeRequestsTab } from "./UpgradeRequestsTab";
import { PlatformBillingTab } from "./PlatformBillingTab";
import { PlansAndPricingTab } from "./PlansAndPricingTab";
import { PlatformAnalyticsTab } from "./PlatformAnalyticsTab";

type PlatformTab =
  | "subscriptions"
  | "plans"
  | "requests"
  | "history"
  | "billing"
  | "analytics"
  | "provisioning"
  | "usage";

export function PlatformPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<PlatformTab>("subscriptions");
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [planCode, setPlanCode] = useState("");
  const [subStatus, setSubStatus] = useState<"trial" | "active">("trial");
  const [ownerEmail, setOwnerEmail] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [reuseOwner, setReuseOwner] = useState(false);
  const [activation, setActivation] = useState<OwnerActivationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const plansQuery = useQuery({ queryKey: ["platform", "plans"], queryFn: () => listPlatformPlans(true) });
  const usageQuery = useQuery({
    queryKey: ["platform", "usage"],
    queryFn: getPlatformUsage,
    enabled: tab === "usage",
  });

  const activePlans = (plansQuery.data ?? []).filter((p) => p.is_active);
  const selectedPlanCode = planCode || activePlans[0]?.code || "";

  async function handleCreateSchool(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setFeedback(null);
    setActivation(null);
    try {
      const created = await createPlatformSchool({
        slug,
        name,
        locale: "en",
        plan_code: selectedPlanCode,
        subscription_status: subStatus,
        owner_email: ownerEmail,
        owner_name: ownerName,
        reuse_existing_user: reuseOwner,
      });
      setSlug("");
      setName("");
      setOwnerEmail("");
      setOwnerName("");
      setReuseOwner(false);
      setActivation(created.owner_activation ?? null);
      setFeedback(
        created.owner_activation
          ? "School provisioned."
          : "School provisioned. The owner signs in with their existing account."
      );
      await queryClient.invalidateQueries({ queryKey: ["platform"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create school");
    }
  }

  async function handleReissue(schoolId: string) {
    setError(null);
    setFeedback(null);
    setActivation(null);
    try {
      setActivation(await reissueOwnerActivation(schoolId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create an activation link");
    }
  }

  if (plansQuery.error) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-8">
        <div role="alert" className="rounded-[var(--radius-card)] border border-status-error bg-status-error-bg p-6 text-sm text-status-error-text">
          <p className="font-semibold">Platform Operator Access Required</p>
          <p className="mt-1">
            {plansQuery.error instanceof Error
              ? plansQuery.error.message
              : "Sign in as a platform operator."}
          </p>
        </div>
      </main>
    );
  }

  const tabs: [PlatformTab, string][] = [
    ["subscriptions", "School Subscriptions"],
    ["plans", "Plans & Pricing"],
    ["requests", "Upgrade Requests"],
    ["billing", "SaaS Billing"],
    ["history", "Subscription History"],
    ["analytics", "Analytics & Policy"],
    ["provisioning", "Provision & Registrations"],
    ["usage", "Platform Usage"],
  ];

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="space-y-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-sage">
            Platform Administration
          </p>
          <h1 className="mt-1 text-2xl font-bold text-ink">Subscriptions, Plans & Platform Billing</h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Service metadata and SaaS subscriptions only. Pupil and staff records remain isolated per school.
          </p>
        </div>
        <nav className="flex flex-wrap gap-2" aria-label="Platform Admin sections">
          {tabs.map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`rounded-[var(--radius-button)] px-3 py-1.5 text-sm font-medium ${
                tab === key
                  ? "bg-primary text-white"
                  : "border border-edge bg-white text-ink-secondary hover:bg-surface-secondary"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      {error ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-status-error-bg p-3 text-sm text-status-error-text">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] p-3 text-sm text-[var(--success-text)]">
          {feedback}
        </div>
      ) : null}
      {activation ? <OwnerActivationNotice activation={activation} /> : null}

      {tab === "subscriptions" ? (
        <SchoolSubscriptionsTab
          plans={plansQuery.data ?? []}
          onReissue={(id) => void handleReissue(id)}
          onFeedback={(msg) => setFeedback(msg)}
        />
      ) : null}

      {tab === "plans" ? (
        <PlansAndPricingTab
          plans={plansQuery.data ?? []}
          onFeedback={(msg) => setFeedback(msg)}
        />
      ) : null}

      {tab === "requests" ? (
        <UpgradeRequestsTab onFeedback={(msg) => setFeedback(msg)} />
      ) : null}

      {tab === "billing" ? (
        <PlatformBillingTab onFeedback={(msg) => setFeedback(msg)} />
      ) : null}

      {tab === "history" ? (
        <SubscriptionHistoryTab onFeedback={(msg) => setFeedback(msg)} />
      ) : null}

      {tab === "analytics" ? (
        <PlatformAnalyticsTab onFeedback={(msg) => setFeedback(msg)} />
      ) : null}

      {tab === "provisioning" ? (
        <div className="space-y-6">
          <RegistrationRequestsSection plans={plansQuery.data ?? []} />
          <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold text-ink">Provision School</h2>
            <p className="mt-1 text-sm text-ink-secondary">
              Register a school yourself. The owner gets a one-time link to choose their own password.
            </p>
            <form onSubmit={(e) => void handleCreateSchool(e)} className="mt-4 grid gap-3 sm:grid-cols-2">
              <input
                type="text"
                required
                pattern="[a-z0-9\-]+"
                value={slug}
                onChange={(e) => setSlug(e.target.value)}
                placeholder="school-c"
                aria-label="School address"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="School Name"
                aria-label="School name"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <select
                value={selectedPlanCode}
                onChange={(e) => setPlanCode(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                {activePlans.map((p) => (
                  <option key={p.id} value={p.code}>
                    {p.name} (PKR {(p.monthly_price_paisa / 100).toLocaleString()}/mo)
                  </option>
                ))}
              </select>
              <select
                value={subStatus}
                onChange={(e) => setSubStatus(e.target.value as "trial" | "active")}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              >
                <option value="trial">14-day Trial</option>
                <option value="active">Active (Issue SaaS Invoice)</option>
              </select>
              <input
                type="email"
                required
                value={ownerEmail}
                onChange={(e) => setOwnerEmail(e.target.value)}
                placeholder="owner@school.example.test"
                aria-label="Owner email"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <input
                type="text"
                required
                value={ownerName}
                onChange={(e) => setOwnerName(e.target.value)}
                placeholder="Owner Full Name"
                aria-label="Owner full name"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
              />
              <label className="flex items-center gap-2 text-sm text-ink-secondary sm:col-span-2">
                <input
                  type="checkbox"
                  checked={reuseOwner}
                  onChange={(e) => setReuseOwner(e.target.checked)}
                  className="accent-[var(--primary)]"
                />
                This owner already has a TaleemOS account
              </label>
              <div className="sm:col-span-2">
                <button
                  type="submit"
                  className="rounded-[var(--radius-button)] bg-primary px-4 py-2 text-sm font-semibold text-white hover:bg-primary-hover"
                >
                  Create & Activate School
                </button>
              </div>
            </form>
          </section>
        </div>
      ) : null}

      {tab === "usage" ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-ink">Platform Usage & SaaS Billing</h2>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-edge text-xs uppercase text-ink-muted">
                  <th className="py-2 pr-3">School</th>
                  <th className="py-2 pr-3">Plan</th>
                  <th className="py-2 pr-3">Storage</th>
                  <th className="py-2 pr-3">Messages</th>
                  <th className="py-2">SaaS Invoiced</th>
                </tr>
              </thead>
              <tbody>
                {(usageQuery.data ?? []).map((row) => (
                  <tr key={row.school_id} className="border-b border-edge-subtle">
                    <td className="py-2 pr-3 font-medium text-ink">{row.school_name}</td>
                    <td className="py-2 pr-3 text-ink-secondary">{row.plan_code ?? "—"}</td>
                    <td className="py-2 pr-3 text-ink-secondary">{row.storage_bytes.toLocaleString()} B</td>
                    <td className="py-2 pr-3 text-ink-secondary">{row.messages_sent.toLocaleString()}</td>
                    <td className="py-2 text-ink-secondary">
                      PKR {(row.saas_invoiced_paisa / 100).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </main>
  );
}
