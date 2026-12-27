import { useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createPlatformSchool,
  getPlatformUsage,
  listPlatformPlans,
  listPlatformSchools,
  updatePlatformSubscription,
} from "./api";
import { reissueOwnerActivation, type OwnerActivationResult } from "../registration/api";
import { OwnerActivationNotice } from "./OwnerActivationNotice";
import { RegistrationRequestsSection } from "./RegistrationRequestsSection";

export function PlatformPage() {
  const queryClient = useQueryClient();
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [planCode, setPlanCode] = useState("starter");
  const [subStatus, setSubStatus] = useState<"trial" | "active">("trial");
  const [ownerEmail, setOwnerEmail] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [reuseOwner, setReuseOwner] = useState(false);
  const [activation, setActivation] = useState<OwnerActivationResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const plansQuery = useQuery({ queryKey: ["platform", "plans"], queryFn: listPlatformPlans });
  const schoolsQuery = useQuery({
    queryKey: ["platform", "schools"],
    queryFn: listPlatformSchools,
  });
  const usageQuery = useQuery({ queryKey: ["platform", "usage"], queryFn: getPlatformUsage });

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
        plan_code: planCode,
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

  async function handleStatusChange(
    subscriptionId: string,
    nextStatus: "trial" | "active" | "suspended" | "cancelled"
  ) {
    setError(null);
    setFeedback(null);
    setActivation(null);
    try {
      await updatePlatformSubscription(subscriptionId, {
        status: nextStatus,
        issue_invoice: nextStatus === "active",
      });
      setFeedback(`Subscription updated to ${nextStatus}.`);
      await queryClient.invalidateQueries({ queryKey: ["platform"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update subscription");
    }
  }

  if (schoolsQuery.error) {
    return (
      <main className="mx-auto max-w-4xl px-4 py-8">
        <div role="alert" className="rounded-[var(--radius-card)] border border-status-error bg-status-error-bg p-6 text-sm text-status-error-text">
          <p className="font-semibold">Platform Operator Access Required</p>
          <p className="mt-1">
            {schoolsQuery.error instanceof Error
              ? schoolsQuery.error.message
              : "Sign in as a platform operator (e.g. platform.op@example.test)."}
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-4xl space-y-6 px-4 py-8">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wider text-sage">
          Platform Administration
        </p>
        <h1 className="mt-1 text-2xl font-bold text-ink">Schools, Plans & Usage</h1>
        <p className="mt-1 text-sm text-ink-secondary">
          Service metadata and SaaS subscriptions only. Pupil and staff records remain isolated per school.
        </p>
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
            value={planCode}
            onChange={(e) => setPlanCode(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-sm"
          >
            {(plansQuery.data ?? []).map((p) => (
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

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">School Subscriptions</h2>
        <div className="mt-4 space-y-3">
          {(schoolsQuery.data ?? []).map((s) => (
            <div
              key={s.school_id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-[var(--radius-button)] border border-edge p-4 text-sm"
            >
              <div>
                <p className="font-semibold text-ink">
                  {s.name} <span className="font-mono text-xs text-ink-muted">({s.slug})</span>
                </p>
                <p className="text-xs text-ink-secondary">
                  Plan: <strong>{s.plan_code ?? "none"}</strong> • Status:{" "}
                  <strong>{s.subscription_status ?? "unassigned"}</strong>
                </p>
              </div>
              {s.subscription_id ? (
                <div className="flex flex-wrap gap-2 text-xs">
                  {s.owner_activation_pending ? (
                    <button
                      type="button"
                      onClick={() => void handleReissue(s.school_id)}
                      className="rounded border border-edge px-2.5 py-1 font-medium text-ink-secondary hover:bg-surface-hover"
                    >
                      New activation link
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => void handleStatusChange(s.subscription_id!, "active")}
                    className="rounded border border-primary px-2.5 py-1 font-medium text-primary hover:bg-[var(--success-bg)]"
                  >
                    Activate
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleStatusChange(s.subscription_id!, "suspended")}
                    className="rounded border border-status-warning px-2.5 py-1 font-medium text-status-warning-text hover:bg-[var(--warning-bg)]"
                  >
                    Suspend
                  </button>
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-ink">Platform Usage & SaaS Billing</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-edge text-ink-muted">
              <tr>
                <th className="py-2 pr-4">School</th>
                <th className="py-2 pr-4">Plan</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2 pr-4">Storage (bytes)</th>
                <th className="py-2 pr-4">Messages</th>
                <th className="py-2">SaaS Invoiced (PKR)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-edge">
              {(usageQuery.data ?? []).map((row) => (
                <tr key={row.school_id}>
                  <td className="py-2 pr-4 font-medium text-ink">{row.school_name}</td>
                  <td className="py-2 pr-4 font-mono">{row.plan_code ?? "-"}</td>
                  <td className="py-2 pr-4">{row.subscription_status ?? "-"}</td>
                  <td className="py-2 pr-4 font-mono">{row.storage_bytes}</td>
                  <td className="py-2 pr-4 font-mono">{row.messages_sent}</td>
                  <td className="py-2 font-mono">
                    {(row.saas_invoiced_paisa / 100).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
