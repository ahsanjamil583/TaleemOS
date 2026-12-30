import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { MyMessagesList } from "../teach/MyMessagesPage";
import { WriteMessage } from "./WriteMessage";
import {
  dispatchNotificationOutbox,
  listNotificationDeliveries,
  reconcileNotificationDelivery,
  retryNotificationDelivery,
} from "./api";

export function NotificationsConfigPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setErrorText] = useState<string | null>(null);
  // An old success message must not stay beside a new error.
  const setError = (message: string | null) => {
    setErrorText(message);
    if (message) setFeedback(null);
  };

  const deliveriesQuery = useQuery({
    queryKey: ["office", "notification-deliveries", schoolId, meQuery.data?.user_id],
    queryFn: () => listNotificationDeliveries(schoolId!),
    enabled: Boolean(schoolId),
    refetchInterval: 30_000,
  });

  const dispatchMutation = useMutation({
    mutationFn: () => dispatchNotificationOutbox(schoolId!),
    onSuccess: (res) => {
      setError(null);
      setFeedback(
        `Processed ${res.processed_events} legacy test event(s): ${res.deliveries_accepted} accepted, ${res.deliveries_cancelled} cancelled, ${res.corrections_queued} correction(s).`
      );
      void queryClient.invalidateQueries({
        queryKey: ["office", "notification-deliveries", schoolId, meQuery.data?.user_id],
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
        queryKey: ["office", "notification-deliveries", schoolId, meQuery.data?.user_id],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Reconcile failed"),
  });

  const retryMutation = useMutation({
    mutationFn: (deliveryId: string) => retryNotificationDelivery(schoolId!, deliveryId),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({
        queryKey: ["office", "notification-deliveries", schoolId, meQuery.data?.user_id],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Retry failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-[var(--radius-button)] border border-status-warning bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]">
          Select an active school first to send messages.
        </p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-ink">
          Messages
        </h1>
        <p className="text-sm text-ink-secondary">
          Write in your own words to parents, teachers and other staff, all from here.
        </p>
      </header>

      <WriteMessage key={schoolId} schoolId={schoolId} />

      <MyMessagesList quiet />

      {error ? (
        <div className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-3 text-sm text-status-error-text">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-3 text-sm text-primary">
          {feedback}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-ink">
              Automatic absence alerts
            </h2>
            <p className="text-xs text-ink-secondary">
              Eligible guardians receive confirmed absences and corrections in their portal inbox. Alerts recorded during quiet hours appear when those hours end.
              No SMS, WhatsApp or email is sent.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void deliveriesQuery.refetch()}
            disabled={deliveriesQuery.isFetching}
            className="rounded-[var(--radius-button)] border border-edge px-3 py-1.5 text-xs font-medium"
          >
            Refresh alerts
          </button>
        </div>

        {deliveriesQuery.isError ? (
          <p role="alert">Could not load absence alerts. Try refreshing.</p>
        ) : deliveriesQuery.isLoading ? (
          <p>Loading alerts…</p>
        ) : !deliveriesQuery.data?.length ? (
          <p className="text-sm text-ink-muted">No absence alerts recorded yet.</p>
        ) : (
          <ul className="space-y-2 text-xs">
            {deliveriesQuery.data.map((del) => {
              if (del.purpose === "attendance.portal_absence" || del.purpose === "attendance.portal_correction") {
                const time = new Date(del.cancelled_at ?? del.created_at);
                const label = del.status === "cancelled" ? "Cancelled before delivery"
                  : time.getTime() > deliveriesQuery.dataUpdatedAt ? "Scheduled" : "Delivered to portal";
                return (
                  <li key={del.id} className="space-y-1 rounded-[var(--radius-input)] border border-edge p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <strong>{del.purpose === "attendance.portal_absence" ? "Absence alert" : "Attendance correction"}</strong>
                      <span>{label} · {time.toLocaleString()}</span>
                    </div>
                    <p dir="auto" className="text-ink-secondary">{del.rendered_body}</p>
                  </li>
                );
              }
              return (
                <li
                  key={del.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge px-3 py-2"
                >
                  <div>
                    <span className="font-semibold text-ink">Test record · {del.purpose}</span> ({del.channel}/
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
                          className="rounded bg-status-warning px-2 py-1 text-white"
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
              );
            })}
          </ul>
        )}
        <details className="text-xs text-ink-secondary">
          <summary className="cursor-pointer">Legacy test outbox</summary>
          <p className="my-2">Only processes older test events. These records never reach guardians.</p>
          <button type="button" disabled={dispatchMutation.isPending} onClick={() => dispatchMutation.mutate()}
            className="rounded border border-edge px-3 py-1.5">
            {dispatchMutation.isPending ? "Processing..." : "Process test events"}
          </button>
        </details>
      </section>
    </main>
  );
}
