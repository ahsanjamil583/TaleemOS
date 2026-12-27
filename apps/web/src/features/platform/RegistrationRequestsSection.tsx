import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Input, Modal, Select, StatusBadge, Textarea, type StatusTone } from "../../shared/ui";
import {
  approveRegistrationRequest,
  listRegistrationRequests,
  rejectRegistrationRequest,
  requestRegistrationInfo,
  type OwnerActivationResult,
  type RegistrationRequestSummary,
  type RegistrationStatus,
} from "../registration/api";
import type { PlanSummary } from "./api";
import { OwnerActivationNotice } from "./OwnerActivationNotice";

const STATUS: Record<RegistrationStatus, { label: string; tone: StatusTone }> = {
  pending_review: { label: "Pending review", tone: "info" },
  info_requested: { label: "Waiting for applicant", tone: "warning" },
  approved: { label: "Approved", tone: "success" },
  rejected: { label: "Rejected", tone: "error" },
  pending_verification: { label: "Not verified", tone: "neutral" },
};

type Action = "approve" | "reject" | "info";
type Outcome = { message: string; activation: OwnerActivationResult | null };

const ACTION_TITLE: Record<Action, string> = {
  approve: "Approve application",
  reject: "Reject application",
  info: "Request more information",
};

export function RegistrationRequestsSection({ plans }: { plans: PlanSummary[] }) {
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<RegistrationStatus | "">("pending_review");
  const [open, setOpen] = useState<{ row: RegistrationRequestSummary; action: Action } | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);

  const requests = useQuery({
    queryKey: ["platform", "registration-requests", filter],
    queryFn: () => listRegistrationRequests(filter || undefined),
  });
  const rows = requests.data ?? [];

  function start(row: RegistrationRequestSummary, action: Action) {
    setOutcome(null);
    setOpen({ row, action });
  }

  async function finish(result: Outcome) {
    setOpen(null);
    setOutcome(result);
    await queryClient.invalidateQueries({ queryKey: ["platform"] });
  }

  return (
    <section
      aria-labelledby="registration-requests-heading"
      className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-surface p-6 shadow-sm"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="registration-requests-heading" className="text-lg font-semibold text-ink">
            School Registration Requests
          </h2>
          <p className="mt-1 text-sm text-ink-secondary">
            A school is created only when you approve its application.
          </p>
        </div>
        <Select
          label="Show"
          id="registration-filter"
          value={filter}
          onChange={(e) => setFilter(e.target.value as RegistrationStatus | "")}
        >
          {Object.entries(STATUS).map(([value, s]) => (
            <option key={value} value={value}>
              {s.label}
            </option>
          ))}
          <option value="">All</option>
        </Select>
      </div>

      {outcome ? (
        <div className="space-y-2">
          <p role="status" className="text-sm font-medium text-ink">
            {outcome.message}
          </p>
          {outcome.activation ? <OwnerActivationNotice activation={outcome.activation} /> : null}
        </div>
      ) : null}

      {requests.isLoading ? (
        <p className="text-sm text-ink-muted">Loading applications...</p>
      ) : requests.isError ? (
        <p role="alert" className="text-sm text-status-error-text">
          {requests.error instanceof Error ? requests.error.message : "Could not load applications"}
        </p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-ink-muted">No applications in this list.</p>
      ) : (
        <ul className="space-y-3">
          {rows.map((r) => (
            <RequestRow key={r.id} row={r} onAction={(action) => start(r, action)} />
          ))}
        </ul>
      )}

      {open ? (
        <ReviewDialog
          key={`${open.row.id}:${open.action}`}
          row={open.row}
          action={open.action}
          plans={plans}
          onClose={() => setOpen(null)}
          onDone={finish}
        />
      ) : null}
    </section>
  );
}

function RequestRow({
  row,
  onAction,
}: {
  row: RegistrationRequestSummary;
  onAction: (action: Action) => void;
}) {
  const reviewable = row.status === "pending_review" || row.status === "info_requested";
  const verifiedBy = row.contact_channel === "phone" ? "phone" : "email";
  const facts: Array<[string, string]> = [
    ["Owner", row.owner_full_name],
    ["Email", row.owner_email],
    ["Phone", row.owner_phone ?? "Not given"],
    ["City", row.city ?? "Not given"],
    ["Pupils", row.estimated_students?.toLocaleString() ?? "Not given"],
    ["Plan", row.plan_code],
    ["Applied", new Date(row.created_at).toLocaleDateString()],
    ["Verified", row.contact_verified_at ? `By ${verifiedBy}` : "No"],
  ];
  return (
    <li className="space-y-3 rounded-[var(--radius-button)] border border-edge p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold text-ink">
          {row.school_name}{" "}
          <span className="font-mono text-xs text-ink-muted">({row.requested_slug})</span>
        </p>
        <StatusBadge tone={STATUS[row.status].tone}>{STATUS[row.status].label}</StatusBadge>
      </div>
      <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-2 lg:grid-cols-4">
        {facts.map(([term, value]) => (
          <div key={term} className="min-w-0">
            <dt className="text-xs text-ink-muted">{term}</dt>
            <dd className="break-words text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      {row.review_note ? (
        <p className="whitespace-pre-wrap text-ink-secondary">
          <strong>Note to applicant:</strong> {row.review_note}
        </p>
      ) : null}
      {row.applicant_response ? (
        <p className="whitespace-pre-wrap text-ink-secondary">
          <strong>Applicant replied:</strong> {row.applicant_response}
        </p>
      ) : null}
      {row.status === "approved" ? (
        <p className="text-xs text-ink-muted">
          {row.activated_at ? "Owner account activated" : "Waiting for the owner to sign in"}
        </p>
      ) : null}
      {reviewable ? (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={() => onAction("approve")}>
            Approve
          </Button>
          <Button size="sm" variant="outline" onClick={() => onAction("info")}>
            Request information
          </Button>
          <Button size="sm" variant="outline" onClick={() => onAction("reject")}>
            Reject
          </Button>
        </div>
      ) : null}
    </li>
  );
}

function ReviewDialog({
  row,
  action,
  plans,
  onClose,
  onDone,
}: {
  row: RegistrationRequestSummary;
  action: Action;
  plans: PlanSummary[];
  onClose: () => void;
  onDone: (outcome: Outcome) => Promise<void>;
}) {
  const [note, setNote] = useState("");
  const [slug, setSlug] = useState(row.requested_slug);
  const [planCode, setPlanCode] = useState(row.plan_code);
  const [subscription, setSubscription] = useState<"trial" | "active">("trial");
  const [reuse, setReuse] = useState(false);

  const submit = useMutation({
    mutationFn: async (): Promise<Outcome> => {
      if (action === "approve") {
        const res = await approveRegistrationRequest(row.id, {
          slug: slug.trim(),
          plan_code: planCode,
          subscription_status: subscription,
          note: note.trim() || null,
          reuse_existing_user: reuse,
        });
        return {
          message: res.owner_activation
            ? `${row.school_name} was created.`
            : `${row.school_name} was created. The owner signs in with their existing account.`,
          activation: res.owner_activation ?? null,
        };
      }
      if (action === "reject") {
        await rejectRegistrationRequest(row.id, note.trim());
        return { message: `${row.school_name} was rejected.`, activation: null };
      }
      await requestRegistrationInfo(row.id, note.trim());
      return {
        message: `${row.school_name} will see your question on their status page.`,
        activation: null,
      };
    },
    onSuccess: onDone,
  });

  return (
    <Modal open onClose={onClose} title={ACTION_TITLE[action]}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          submit.mutate();
        }}
      >
        <p className="text-sm text-ink-secondary">{row.school_name}</p>
        {action === "approve" ? (
          <>
            <Input
              label="School address"
              required
              minLength={2}
              value={slug}
              onChange={(e) => setSlug(e.target.value.toLowerCase())}
            />
            <Select label="Plan" value={planCode} onChange={(e) => setPlanCode(e.target.value)}>
              {plans
                .filter((p) => p.is_active)
                .map((p) => (
                  <option key={p.id} value={p.code}>
                    {p.name} (PKR {(p.monthly_price_paisa / 100).toLocaleString()}/mo)
                  </option>
                ))}
            </Select>
            <Select
              label="Subscription"
              value={subscription}
              onChange={(e) => setSubscription(e.target.value as "trial" | "active")}
            >
              <option value="trial">14-day Trial</option>
              <option value="active">Active (Issue SaaS Invoice)</option>
            </Select>
            {row.existing_account ? (
              <label className="flex items-start gap-2 text-sm text-ink">
                <input
                  type="checkbox"
                  required
                  checked={reuse}
                  onChange={(e) => setReuse(e.target.checked)}
                  className="mt-1 accent-[var(--primary)]"
                />
                This contact already has a TaleemOS account. Make that account the owner. Its
                password does not change.
              </label>
            ) : null}
          </>
        ) : null}
        <Textarea
          label={action === "approve" ? "Note to applicant (optional)" : "Message to applicant"}
          required={action !== "approve"}
          minLength={2}
          maxLength={2000}
          rows={3}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        {submit.error ? (
          <p role="alert" className="text-sm text-status-error-text">
            {submit.error instanceof Error ? submit.error.message : "Request failed"}
          </p>
        ) : null}
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            variant={action === "reject" ? "danger" : "primary"}
            loading={submit.isPending}
          >
            {action === "approve" ? "Approve and create school" : ACTION_TITLE[action]}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
