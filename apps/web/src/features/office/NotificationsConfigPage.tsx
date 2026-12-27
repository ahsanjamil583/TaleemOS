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
              Automatic absence alerts (test mode)
            </h2>
            <p className="text-xs text-ink-secondary">
              These are only recorded here for testing. Nothing is sent to parents from this list.
            </p>
          </div>
          <button
            type="button"
            disabled={dispatchMutation.isPending}
            onClick={() => dispatchMutation.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white hover:bg-primary-hover disabled:opacity-50"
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
                className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge px-3 py-2"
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
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
