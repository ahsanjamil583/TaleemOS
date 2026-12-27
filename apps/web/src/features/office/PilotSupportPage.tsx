import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  createServiceNotice,
  createSupportCase,
  getPilotScorecard,
  listFeatureRequests,
  listServiceNotices,
  listSupportCases,
  resetRehearsalData,
  resolveSupportCase,
  runExtensionRolloutGate,
  runFullProductHandoffGate,
  runOperationsGate,
  runSchoolCoreGate,
  seedRehearsalData,
  updatePilotGate,
  voteFeatureRequest,
} from "./api";

export function PilotSupportPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [caseSubject, setCaseSubject] = useState("");
  const [caseDesc, setCaseDesc] = useState("");
  const [noticeTitle, setNoticeTitle] = useState("");
  const [noticeBody, setNoticeBody] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const scorecardQuery = useQuery({
    queryKey: ["pilot", "scorecard", schoolId],
    queryFn: () => getPilotScorecard(schoolId!),
    enabled: Boolean(schoolId),
  });

  const casesQuery = useQuery({
    queryKey: ["pilot", "cases", schoolId],
    queryFn: () => listSupportCases(schoolId!),
    enabled: Boolean(schoolId),
  });

  const noticesQuery = useQuery({
    queryKey: ["pilot", "notices", schoolId],
    queryFn: () => listServiceNotices(schoolId!),
    enabled: Boolean(schoolId),
  });

  const featureRequestsQuery = useQuery({
    queryKey: ["pilot", "feature-requests", schoolId],
    queryFn: () => listFeatureRequests(schoolId!),
    enabled: Boolean(schoolId),
  });

  const voteFeatureMut = useMutation({
    mutationFn: (requestId: string) => voteFeatureRequest(schoolId!, requestId),
    onSuccess: () => {
      setFeedback("Vote recorded.");
      void queryClient.invalidateQueries({ queryKey: ["pilot", "feature-requests", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Vote failed"),
  });

  const seedMutation = useMutation({
    mutationFn: () => seedRehearsalData(schoolId!),
    onSuccess: (res) => {
      setError(null);
      setFeedback(
        `Seeded ${res.seeded_students} training pupil(s) in ${res.section_code} (no external messages).`
      );
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Seed failed"),
  });

  const resetMutation = useMutation({
    mutationFn: () => resetRehearsalData(schoolId!),
    onSuccess: (res) => {
      setError(null);
      setFeedback(`Reset ${res.removed_students} training pupil(s).`);
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Reset failed"),
  });

  const gateMutation = useMutation({
    mutationFn: (input: { real: boolean; channels: boolean; review: boolean }) =>
      updatePilotGate(schoolId!, {
        real_data_approved: input.real,
        contact_channels_approved: input.channels,
        pilot_review_approved: input.review,
      }),
    onSuccess: (g) => {
      setError(null);
      setFeedback(
        g.ready_for_live_rollout ? "Live pilot gate approved." : "Pilot gate checklist updated."
      );
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Gate update failed"),
  });

  const createCaseMutation = useMutation({
    mutationFn: () =>
      createSupportCase(schoolId!, {
        category: "onboarding",
        subject: caseSubject,
        description: caseDesc,
      }),
    onSuccess: () => {
      setCaseSubject("");
      setCaseDesc("");
      setError(null);
      setFeedback("Support case submitted.");
      void queryClient.invalidateQueries({ queryKey: ["pilot", "cases", schoolId] });
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to submit case"),
  });

  const resolveCaseMutation = useMutation({
    mutationFn: (caseId: string) =>
      resolveSupportCase(schoolId!, caseId, "Resolved via support desk"),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({ queryKey: ["pilot", "cases", schoolId] });
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Resolve failed"),
  });

  const createNoticeMutation = useMutation({
    mutationFn: () =>
      createServiceNotice(schoolId!, {
        title: noticeTitle,
        body: noticeBody,
        severity: "maintenance",
      }),
    onSuccess: () => {
      setNoticeTitle("");
      setNoticeBody("");
      setError(null);
      setFeedback("Service notice published.");
      void queryClient.invalidateQueries({ queryKey: ["pilot", "notices", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Notice failed"),
  });

  const coreGateMutation = useMutation({
    mutationFn: () => runSchoolCoreGate(schoolId!),
    onSuccess: (res) => {
      setError(null);
      setFeedback(
        res.passed
          ? `R2 School Core Gate PASSED (${res.checks.length} checks verified).`
          : "R2 School Core Gate reported failing checks."
      );
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Core gate check failed"),
  });

  const opsGateMutation = useMutation({
    mutationFn: () => runOperationsGate(schoolId!),
    onSuccess: (res) => {
      setError(null);
      setFeedback(
        res.passed
          ? `R3 Operations Gate PASSED (${res.checks.length} checks verified).`
          : "R3 Operations Gate reported failing checks."
      );
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Operations gate check failed"),
  });

  const extGateMutation = useMutation({
    mutationFn: () => runExtensionRolloutGate(schoolId!),
    onSuccess: (res) => {
      setError(null);
      setFeedback(
        res.passed
          ? `R4 Extension Rollout Gate PASSED (${res.extensions.length} extensions assessed; deferred: ${res.deferred_extensions.join(", ")}).`
          : "R4 Extension Rollout Gate reported failing checks."
      );
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Extension gate check failed"),
  });

  const handoffGateMutation = useMutation({
    mutationFn: () => runFullProductHandoffGate(schoolId!),
    onSuccess: (res) => {
      setError(null);
      setFeedback(
        res.passed
          ? `R4 Full Product Handoff Gate PASSED (${res.checks.length} checks verified).`
          : "Full Product Handoff Gate reported failing checks."
      );
      void queryClient.invalidateQueries({ queryKey: ["pilot", "scorecard", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Handoff gate check failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        <p className="rounded-[var(--radius-button)] border border-status-warning bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]">
          Select an active school first to access Pilot &amp; Support.
        </p>
      </main>
    );
  }

  const sc = scorecardQuery.data;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-ink">
            School Rehearsal, Pilot Gate &amp; Support
          </h1>
          <p className="text-sm text-ink-secondary">
            Run resettable training rehearsals, review pilot readiness, and manage support cases &amp; service notices.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={seedMutation.isPending}
            onClick={() => seedMutation.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-2 text-xs font-medium text-white hover:bg-primary-hover"
          >
            Seed Training Data (7-R)
          </button>
          <button
            type="button"
            disabled={coreGateMutation.isPending}
            onClick={() => coreGateMutation.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-2 text-xs font-medium text-white hover:bg-primary-hover"
          >
            Run R2 School Core Gate
          </button>
          <button
            type="button"
            disabled={opsGateMutation.isPending}
            onClick={() => opsGateMutation.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-2 text-xs font-medium text-white hover:bg-status-info"
          >
            Run R3 Operations Gate
          </button>
          <button
            type="button"
            disabled={extGateMutation.isPending}
            onClick={() => extGateMutation.mutate()}
            className="rounded-[var(--radius-button)] bg-status-info px-3 py-2 text-xs font-medium text-white hover:bg-status-info"
          >
            Run R4 Extension Gate
          </button>
          <button
            type="button"
            disabled={handoffGateMutation.isPending}
            onClick={() => handoffGateMutation.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-2 text-xs font-medium text-white hover:bg-primary-hover"
          >
            Run Full Handoff Gate
          </button>
          <button
            type="button"
            disabled={resetMutation.isPending}
            onClick={() => resetMutation.mutate()}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-2 text-xs font-medium text-ink hover:bg-surface-secondary"
          >
            Reset Training Data
          </button>
        </div>
      </header>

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

      {sc ? (
        <section className="grid gap-4 sm:grid-cols-5">
          <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 text-xs">
            <div className="text-ink-muted">Students</div>
            <div className="mt-1 text-xl font-semibold">{sc.students_count}</div>
          </div>
          <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 text-xs">
            <div className="text-ink-muted">Verified Links</div>
            <div className="mt-1 text-xl font-semibold">{sc.verified_guardian_links_count}</div>
          </div>
          <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 text-xs">
            <div className="text-ink-muted">Confirmed Registers</div>
            <div className="mt-1 text-xl font-semibold">{sc.confirmed_registers_count}</div>
          </div>
          <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 text-xs">
            <div className="text-ink-muted">Failed Deliveries</div>
            <div className="mt-1 text-xl font-semibold">{sc.failed_deliveries_count}</div>
          </div>
          <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 text-xs">
            <div className="text-ink-muted">Live Rollout Gate</div>
            <div className="mt-1 text-sm font-semibold">
              {sc.gate.ready_for_live_rollout ? "APPROVED" : "PENDING"}
            </div>
          </div>
        </section>
      ) : null}

      {sc ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
            <h2 className="text-base font-semibold text-ink">Live-Pilot Checklist</h2>
            <div className="space-y-2 text-xs">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={sc.gate.real_data_approved}
                  onChange={(e) =>
                    gateMutation.mutate({
                      real: e.target.checked,
                      channels: sc.gate.contact_channels_approved,
                      review: sc.gate.pilot_review_approved,
                    })
                  }
                />
                School approved real student &amp; guardian data import
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={sc.gate.contact_channels_approved}
                  onChange={(e) =>
                    gateMutation.mutate({
                      real: sc.gate.real_data_approved,
                      channels: e.target.checked,
                      review: sc.gate.pilot_review_approved,
                    })
                  }
                />
                School approved live contact channels &amp; templates
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={sc.gate.pilot_review_approved}
                  onChange={(e) =>
                    gateMutation.mutate({
                      real: sc.gate.real_data_approved,
                      channels: sc.gate.contact_channels_approved,
                      review: e.target.checked,
                    })
                  }
                />
                Pilot cycle reviewed &amp; signed off
              </label>
            </div>
            <p className="text-xs text-ink-secondary">
              Rollback procedure: <code className="rounded bg-surface-hover px-1.5 py-0.5">{sc.rollback_command}</code>
            </p>
          </section>

          <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-2">
            <h2 className="text-base font-semibold text-ink">Training Guide</h2>
            <ul className="space-y-1 text-xs text-ink-secondary">
              {sc.training_guide_steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ul>
          </section>
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Support Cases</h2>
          <div className="space-y-2">
            <input
              type="text"
              placeholder="Subject"
              value={caseSubject}
              onChange={(e) => setCaseSubject(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <textarea
              rows={2}
              placeholder="Describe issue (no pupil lists required)..."
              value={caseDesc}
              onChange={(e) => setCaseDesc(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              disabled={!caseSubject.trim() || !caseDesc.trim()}
              onClick={() => createCaseMutation.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
            >
              Submit Support Case
            </button>
          </div>
          <ul className="space-y-2 text-xs">
            {(casesQuery.data ?? []).map((c) => (
              <li
                key={c.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge px-3 py-2"
              >
                <div>
                  <strong>{c.subject}</strong> • <span className="uppercase">{c.status}</span>
                </div>
                {c.status !== "resolved" ? (
                  <button
                    type="button"
                    onClick={() => resolveCaseMutation.mutate(c.id)}
                    className="rounded bg-primary px-2 py-1 text-white"
                  >
                    Resolve
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-ink">Service Notices</h2>
          <div className="space-y-2">
            <input
              type="text"
              placeholder="Notice title"
              value={noticeTitle}
              onChange={(e) => setNoticeTitle(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <textarea
              rows={2}
              placeholder="Maintenance or operational notice..."
              value={noticeBody}
              onChange={(e) => setNoticeBody(e.target.value)}
              className="w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              disabled={!noticeTitle.trim() || !noticeBody.trim()}
              onClick={() => createNoticeMutation.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
            >
              Publish Notice
            </button>
          </div>
          <ul className="space-y-2 text-xs">
            {(noticesQuery.data ?? []).map((n) => (
              <li key={n.id} className="rounded border border-edge bg-surface-secondary px-3 py-2">
                <div className="font-semibold text-ink">
                  [{n.severity.toUpperCase()}] {n.title}
                </div>
                <div className="mt-0.5 text-ink-secondary">{n.body}</div>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-ink">Feature Requests &amp; Voting</h2>
        <ul className="space-y-2 text-xs">
          {(featureRequestsQuery.data ?? []).map((fr) => (
            <li key={fr.id} className="flex items-center justify-between rounded border border-edge px-3 py-2">
              <div>
                <strong>{fr.title}</strong> ({fr.status}) — {fr.vote_count} vote(s)
              </div>
              <button
                type="button"
                onClick={() => voteFeatureMut.mutate(fr.id)}
                className="rounded border border-edge px-2.5 py-1 font-medium"
              >
                Vote
              </button>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
