import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { messageOf } from "./approvalAreas";
import { CalendarTab } from "./comms/CalendarTab";
import { CircularsTab } from "./comms/CircularsTab";
import { MeetingsTab } from "./comms/MeetingsTab";
import { TripsTab } from "./comms/TripsTab";

const TABS = {
  calendar: ["Calendar", CalendarTab],
  circulars: ["Circulars", CircularsTab],
  trips: ["Trip Consent", TripsTab],
  ptm: ["PTM", MeetingsTab],
} as const;
type Tab = keyof typeof TABS;

function tabInUrl(): Tab {
  const tab = new URLSearchParams(window.location.search).get("tab") ?? "";
  return tab in TABS ? (tab as Tab) : "calendar";
}

export function CommunicationsPage() {
  const [tab, setTab] = useState<Tab>(tabInUrl);
  const [said, setSaid] = useState<{ text: string; ok: boolean } | null>(null);
  const me = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = me.data?.active_school_id ?? null;
  const context = useQuery({
    queryKey: ["school", schoolId, me.data?.user_id, "context"],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const writes = context.data?.permissions.some((p) => p === "setup.manage" || p === "attendance.correct") ?? false;

  useEffect(() => {
    if (!said?.ok) return;
    const timer = window.setTimeout(() => setSaid(null), 8000);
    return () => window.clearTimeout(timer);
  }, [said]);

  function open(next: Tab) {
    setTab(next);
    setSaid(null);
    const url = new URL(window.location.href);
    url.searchParams.set("tab", next);
    window.history.replaceState(window.history.state, "", url);
  }

  const Shown = TABS[tab][1];
  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-ink">Calendar &amp; Circulars</h1>
        <p className="text-sm text-ink-secondary">
          {writes
            ? "Plan events, write to parents and staff, ask for trip consent and arrange parent-teacher meetings."
            : "School dates, circulars, trips of your classes and your meetings with parents."}
        </p>
      </header>
      <nav aria-label="Sections" className="flex flex-wrap gap-2">
        {(Object.keys(TABS) as Tab[]).map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={tab === key}
            onClick={() => open(key)}
            className={`min-h-10 rounded-[var(--radius-button)] px-4 py-2 text-sm font-medium ${
              tab === key ? "bg-primary text-white" : "border border-edge bg-white text-ink-secondary hover:bg-surface-hover"
            }`}
          >
            {TABS[key][0]}
          </button>
        ))}
      </nav>
      {/* On the body, so it stays above the top bar and the dialogs. */}
      {said ? createPortal(
        <div
          role={said.ok ? "status" : "alert"}
          className={`fixed inset-x-4 top-4 z-[60] mx-auto flex max-w-lg items-start justify-between gap-3 rounded-[var(--radius-button)] border px-4 py-3 text-sm shadow-card-lg ${
            said.ok
              ? "border-light-sage bg-status-success-bg text-status-success-text"
              : "border-status-error bg-status-error-bg text-status-error-text"
          }`}
        >
          {said.text}
          <button type="button" aria-label="Close message" className="font-semibold" onClick={() => setSaid(null)}>✕</button>
        </div>,
        document.body
      ) : null}
      {me.isLoading || context.isLoading ? (
        <p role="status" className="text-sm text-ink-secondary">Loading…</p>
      ) : !schoolId ? (
        <p className="rounded-[var(--radius-button)] bg-status-warning-bg p-4 text-sm text-status-warning-text">
          Select an active school first.
        </p>
      ) : context.error ? (
        <p role="alert" className="text-sm text-status-error-text">{messageOf(context.error)}</p>
      ) : (
        <Shown schoolId={schoolId} writes={writes} say={(text, ok = true) => setSaid({ text, ok })} />
      )}
    </main>
  );
}
