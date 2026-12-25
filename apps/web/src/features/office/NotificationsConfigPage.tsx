import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  dispatchNotificationOutbox,
  listMessageTemplates,
  listNotificationDeliveries,
  previewMessageTemplate,
  publishMessageTemplate,
  reconcileNotificationDelivery,
  retryNotificationDelivery,
  upsertMessageTemplate,
  type TemplatePreviewResponse,
} from "./api";

export function NotificationsConfigPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [templateKey, setTemplateKey] = useState("attendance.absence");
  const [locale, setLocale] = useState<"en" | "ur">("en");
  const [channel, setChannel] = useState<"portal" | "email" | "whatsapp" | "sms">("sms");
  const [subject, setSubject] = useState("Attendance Notice");
  const [body, setBody] = useState(
    "Dear parent, {school_name} recorded an attendance update for {student_name} on {date}. Please check {portal_url}."
  );
  const [concealSensitive, setConcealSensitive] = useState(true);
  const [previewResult, setPreviewResult] = useState<TemplatePreviewResponse | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const templatesQuery = useQuery({
    queryKey: ["office", "notification-templates", schoolId],
    queryFn: () => listMessageTemplates(schoolId!),
    enabled: Boolean(schoolId),
  });

  const deliveriesQuery = useQuery({
    queryKey: ["office", "notification-deliveries", schoolId],
    queryFn: () => listNotificationDeliveries(schoolId!),
    enabled: Boolean(schoolId),
  });

  const dispatchMutation = useMutation({
    mutationFn: () => dispatchNotificationOutbox(schoolId!),
    onSuccess: (res) => {
      setError(null);
      setFeedback(
        `Dispatched ${res.processed_events} outbox event(s): ${res.deliveries_accepted} accepted, ${res.deliveries_cancelled} cancelled, ${res.corrections_queued} correction(s).`
      );
      void queryClient.invalidateQueries({
        queryKey: ["office", "notification-deliveries", schoolId],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Dispatch failed"),
  });

  const reconcileMutation = useMutation({
    mutationFn: (input: { id: string; status: "delivered" | "failed" }) =>
      reconcileNotificationDelivery(schoolId!, input.id, {
        resolved_status: input.status,
        note: "Operator reconciled",
      }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({
        queryKey: ["office", "notification-deliveries", schoolId],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Reconcile failed"),
  });

  const retryMutation = useMutation({
    mutationFn: (deliveryId: string) => retryNotificationDelivery(schoolId!, deliveryId),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({
        queryKey: ["office", "notification-deliveries", schoolId],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Retry failed"),
  });

  const saveMutation = useMutation({
    mutationFn: () =>
      upsertMessageTemplate(schoolId!, {
        template_key: templateKey,
        locale,
        channel,
        subject: subject || null,
        body,
        required_placeholders: ["school_name", "date"],
        conceal_sensitive: concealSensitive,
      }),
    onSuccess: (tpl) => {
      setError(null);
      setFeedback(`Saved draft template ${tpl.template_key} (${tpl.locale}/${tpl.channel}).`);
      void queryClient.invalidateQueries({
        queryKey: ["office", "notification-templates", schoolId],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to save template"),
  });

  const publishMutation = useMutation({
    mutationFn: (templateId: string) => publishMessageTemplate(schoolId!, templateId),
    onSuccess: (tpl) => {
      setError(null);
      setFeedback(`Published ${tpl.template_key} (${tpl.locale}) v${tpl.version}.`);
      void queryClient.invalidateQueries({
        queryKey: ["office", "notification-templates", schoolId],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Publish failed"),
  });

  const previewMutation = useMutation({
    mutationFn: (templateId: string) =>
      previewMessageTemplate(schoolId!, templateId, {
        simulated_recipient: "TEST_CONTACT_01",
        variables: {
          school_name: "TaleemOS Model School",
          student_name: "Amina Tariq",
          date: "2026-12-24",
          portal_url: "https://portal.taleemos.test",
          section_name: "7-A",
          status: "A",
        },
      }),
    onSuccess: (res) => {
      setError(null);
      setPreviewResult(res);
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Preview failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-lg border border-amber-200 bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]">
          Select an active school first to manage notification templates.
        </p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-ink">
          Notifications, Consent &amp; Bilingual Templates
        </h1>
        <p className="text-sm text-ink-secondary">
          Author English and Urdu message templates, validate placeholders before publishing, and preview with simulated recipients and quiet-hours checks.
        </p>
      </header>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-[var(--error-bg)] px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-[var(--success-bg)] px-4 py-3 text-sm text-primary">
          {feedback}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
        <h2 className="text-base font-semibold text-ink">Author Template Draft</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          <input
            type="text"
            value={templateKey}
            onChange={(e) => setTemplateKey(e.target.value)}
            placeholder="Template key"
            className="rounded-md border border-edge px-3 py-2 text-sm"
          />
          <select
            value={locale}
            onChange={(e) => setLocale(e.target.value as "en" | "ur")}
            className="rounded-md border border-edge px-3 py-2 text-sm"
          >
            <option value="en">English (en)</option>
            <option value="ur">Urdu (ur)</option>
          </select>
          <select
            value={channel}
            onChange={(e) =>
              setChannel(e.target.value as "portal" | "email" | "whatsapp" | "sms")
            }
            className="rounded-md border border-edge px-3 py-2 text-sm"
          >
            <option value="portal">Web Portal</option>
            <option value="sms">SMS</option>
            <option value="whatsapp">WhatsApp</option>
            <option value="email">Email</option>
          </select>
        </div>
        <input
          type="text"
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          placeholder="Subject"
          className="w-full rounded-md border border-edge px-3 py-2 text-sm"
        />
        <textarea
          rows={3}
          dir={locale === "ur" ? "rtl" : "ltr"}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          className="w-full rounded-md border border-edge px-3 py-2 text-sm"
        />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={concealSensitive}
              onChange={(e) => setConcealSensitive(e.target.checked)}
            />
            Conceal sensitive fields on shared/lock screens
          </label>
          <button
            type="button"
            disabled={saveMutation.isPending}
            onClick={() => saveMutation.mutate()}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover disabled:opacity-50"
          >
            Save Draft
          </button>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Templates</h2>
          {(templatesQuery.data ?? []).length === 0 ? (
            <p className="mt-3 text-sm text-ink-muted">No templates saved yet.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {(templatesQuery.data ?? []).map((tpl) => (
                <li
                  key={tpl.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-edge px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-ink">{tpl.template_key}</span> (
                    {tpl.locale}/{tpl.channel}) •{" "}
                    <span className="uppercase font-semibold">{tpl.status}</span> v{tpl.version}
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => previewMutation.mutate(tpl.id)}
                      className="rounded border border-edge px-2.5 py-1 font-medium text-ink-secondary hover:bg-surface-secondary"
                    >
                      Preview
                    </button>
                    {tpl.status === "draft" ? (
                      <button
                        type="button"
                        onClick={() => publishMutation.mutate(tpl.id)}
                        className="rounded bg-primary px-2.5 py-1 font-medium text-white hover:bg-primary-hover"
                      >
                        Publish
                      </button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Simulated Preview</h2>
          {!previewResult ? (
            <p className="mt-3 text-sm text-ink-muted">
              Click Preview on a template to inspect rendered text, quiet hours, and channel eligibility.
            </p>
          ) : (
            <div
              dir={previewResult.locale === "ur" ? "rtl" : "ltr"}
              className="mt-3 space-y-2 rounded-lg border border-edge bg-surface-secondary p-4 text-xs"
            >
              <div>
                Recipient: <strong>{previewResult.simulated_recipient}</strong> • Dispatch:{" "}
                <strong>{previewResult.dispatch_allowed ? "Allowed" : "Suppressed"}</strong>
                {previewResult.suppression_reason ? ` (${previewResult.suppression_reason})` : ""}
              </div>
              <div>
                Quiet Hours: <strong>{previewResult.in_quiet_hours ? "Active" : "Inactive"}</strong>{" "}
                • Sensitive Concealed:{" "}
                <strong>{previewResult.concealed_sensitive_fields ? "Yes" : "No"}</strong>
              </div>
              {previewResult.rendered_subject ? (
                <div className="font-semibold text-ink">{previewResult.rendered_subject}</div>
              ) : null}
              <p className="whitespace-pre-wrap text-ink">{previewResult.rendered_body}</p>
            </div>
          )}
        </section>
      </div>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-ink">
              Delivery Operator Queue (Sandbox)
            </h2>
            <p className="text-xs text-ink-secondary">
              Dispatch confirmed attendance alerts, reconcile uncertain statuses, and retry failed deliveries.
            </p>
          </div>
          <button
            type="button"
            disabled={dispatchMutation.isPending}
            onClick={() => dispatchMutation.mutate()}
            className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-hover disabled:opacity-50"
          >
            {dispatchMutation.isPending ? "Dispatching..." : "Dispatch Outbox"}
          </button>
        </div>

        {(deliveriesQuery.data ?? []).length === 0 ? (
          <p className="text-sm text-ink-muted">No deliveries queued yet.</p>
        ) : (
          <ul className="space-y-2 text-xs">
            {(deliveriesQuery.data ?? []).map((del) => (
              <li
                key={del.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-edge px-3 py-2"
              >
                <div>
                  <span className="font-semibold text-ink">{del.purpose}</span> ({del.channel}/
                  {del.locale}) •{" "}
                  <span className="uppercase font-semibold">{del.status}</span> • Attempts:{" "}
                  {del.attempts}/{del.max_attempts}
                  {del.last_error ? ` • ${del.last_error}` : ""}
                </div>
                <div className="flex gap-2">
                  {del.status === "unknown" ? (
                    <>
                      <button
                        type="button"
                        onClick={() =>
                          reconcileMutation.mutate({ id: del.id, status: "delivered" })
                        }
                        className="rounded bg-primary px-2 py-1 text-white"
                      >
                        Mark Delivered
                      </button>
                      <button
                        type="button"
                        onClick={() => reconcileMutation.mutate({ id: del.id, status: "failed" })}
                        className="rounded bg-amber-600 px-2 py-1 text-white"
                      >
                        Mark Failed
                      </button>
                    </>
                  ) : null}
                  {del.status === "failed" || del.status === "operator_review" ? (
                    <button
                      type="button"
                      onClick={() => retryMutation.mutate(del.id)}
                      className="rounded border border-edge px-2 py-1 text-ink-secondary"
                    >
                      Retry
                    </button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
