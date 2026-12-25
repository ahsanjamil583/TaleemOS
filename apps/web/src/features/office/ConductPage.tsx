import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { addConductAction, createConductCase, listConductCases, listStudents } from "./api";

export function ConductPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [studentId, setStudentId] = useState("");
  const [category, setCategory] = useState("behaviour");
  const [privateNarrative, setPrivateNarrative] = useState("");
  const [guardianSummary, setGuardianSummary] = useState("");
  const [shareWithGuardian, setShareWithGuardian] = useState(false);
  const [actionNotes, setActionNotes] = useState<Record<string, string>>({});
  const [banner, setBanner] = useState<string | null>(null);

  const casesQuery = useQuery({
    queryKey: ["conduct", "cases", schoolId],
    queryFn: () => listConductCases(schoolId!),
    enabled: Boolean(schoolId),
  });

  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId],
    queryFn: () => listStudents(schoolId!),
    enabled: Boolean(schoolId),
  });

  const createMut = useMutation({
    mutationFn: () =>
      createConductCase(schoolId!, {
        student_id: studentId,
        incident_date: new Date().toISOString().slice(0, 10),
        category,
        private_narrative: privateNarrative,
        guardian_summary: guardianSummary,
        share_with_guardian: shareWithGuardian,
      }),
    onSuccess: () => {
      setPrivateNarrative("");
      setGuardianSummary("");
      setBanner("Restricted conduct case recorded.");
      void queryClient.invalidateQueries({ queryKey: ["conduct", "cases", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to record conduct case"),
  });

  const actionMut = useMutation({
    mutationFn: (input: { caseId: string; notes: string }) =>
      addConductAction(schoolId!, input.caseId, {
        action_type: "follow_up",
        notes: input.notes,
      }),
    onSuccess: () => {
      setBanner("Follow-up action recorded.");
      void queryClient.invalidateQueries({ queryKey: ["conduct", "cases", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to add action"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to view Conduct &amp; Wellbeing.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-ink">Restricted Conduct &amp; Wellbeing</h1>
        <p className="text-sm text-ink-secondary">
          Private incident narratives stay isolated from general report cards, exports, and unauthorized staff.
        </p>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Record Conduct Case</h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <select
            value={studentId}
            onChange={(e) => setStudentId(e.target.value)}
            className="rounded-lg border border-edge px-2 py-1.5 text-sm"
          >
            <option value="">Select student...</option>
            {(studentsQuery.data?.items ?? []).map((st) => (
              <option key={st.id} value={st.id}>
                {st.full_name} ({st.admission_no})
              </option>
            ))}
          </select>
          <input
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            placeholder="Category"
            className="rounded-lg border border-edge px-3 py-1.5 text-sm"
          />
          <textarea
            value={privateNarrative}
            onChange={(e) => setPrivateNarrative(e.target.value)}
            placeholder="Private staff narrative (never shown on report cards)"
            className="rounded-lg border border-edge px-3 py-1.5 text-sm sm:col-span-2"
            rows={2}
          />
          <textarea
            value={guardianSummary}
            onChange={(e) => setGuardianSummary(e.target.value)}
            placeholder="Optional guardian-facing summary"
            className="rounded-lg border border-edge px-3 py-1.5 text-sm sm:col-span-2"
            rows={2}
          />
        </div>
        <label className="flex items-center gap-2 text-xs text-ink-secondary">
          <input
            type="checkbox"
            checked={shareWithGuardian}
            onChange={(e) => setShareWithGuardian(e.target.checked)}
          />
          Share guardian-facing summary with verified guardians
        </label>
        <button
          type="button"
          disabled={!studentId || !privateNarrative}
          onClick={() => createMut.mutate()}
          className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
        >
          Save Restricted Case
        </button>
      </section>

      <section className="space-y-2 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Restricted Cases</h2>
        {(casesQuery.data ?? []).map((c) => (
          <div key={c.id} className="rounded bg-surface-secondary px-3 py-2 text-xs">
            <div className="font-semibold">
              {c.incident_date} • {c.category} ({c.status})
            </div>
            <div className="mt-1 text-ink-secondary">Private: {c.private_narrative}</div>
            <div className="mt-2 flex gap-2">
              <input
                value={actionNotes[c.id] ?? ""}
                onChange={(e) => setActionNotes((prev) => ({ ...prev, [c.id]: e.target.value }))}
                placeholder="Add follow-up action note..."
                className="flex-1 rounded border border-edge bg-white px-2 py-1 text-xs"
              />
              <button
                type="button"
                disabled={!(actionNotes[c.id] ?? "").trim()}
                onClick={() => actionMut.mutate({ caseId: c.id, notes: actionNotes[c.id] ?? "" })}
                className="rounded bg-slate-900 px-2.5 py-1 text-white disabled:opacity-50"
              >
                Add Action
              </button>
            </div>
          </div>
        ))}
        {(casesQuery.data ?? []).length === 0 ? (
          <p className="text-xs text-ink-muted">No conduct cases recorded.</p>
        ) : null}
      </section>
    </main>
  );
}
