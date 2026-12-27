import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  addConductAction,
  createConductCase,
  listConductCases,
  listStudents,
  setConductGuardianMessage,
  type ConductCaseSummary,
} from "./api";

/** What the parent sees for one saved case, and the way to change it. */
function ParentMessage({
  item,
  busy,
  onSave,
}: {
  item: ConductCaseSummary;
  busy: boolean;
  onSave: (text: string, share: boolean, done: () => void) => void;
}) {
  const [text, setText] = useState<string | null>(null);
  const shared = item.share_with_guardian && item.guardian_summary !== "";
  const close = () => setText(null);
  return (
    <div className="mt-2 space-y-2">
      <p className={shared ? "text-status-success-text" : "text-ink-secondary"}>
        {shared ? `Parent sees: ${item.guardian_summary}` : "Not shared with the parent."}
      </p>
      {text === null ? (
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => setText(item.guardian_summary)}
            className="font-semibold text-primary underline"
          >
            {shared ? "Edit message to parent" : "Write message to parent"}
          </button>
          {shared ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => onSave(item.guardian_summary, false, close)}
              className="font-semibold text-primary underline disabled:opacity-50"
            >
              Stop sharing
            </button>
          ) : null}
        </div>
      ) : (
        <>
          <textarea
            aria-label={`Message to parent of ${item.student_name}`}
            value={text}
            maxLength={2000}
            onChange={(e) => setText(e.target.value)}
            className="w-full rounded border border-edge bg-white px-2 py-1 text-sm"
            rows={2}
          />
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy || !text.trim()}
              onClick={() => onSave(text, true, close)}
              className="rounded bg-primary px-2.5 py-1 text-white disabled:opacity-50"
            >
              Share with parent
            </button>
            <button type="button" onClick={close} className="rounded border border-edge bg-white px-2.5 py-1">
              Cancel
            </button>
          </div>
        </>
      )}
    </div>
  );
}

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
      setShareWithGuardian(false);
      setBanner("Restricted conduct case recorded.");
      void queryClient.invalidateQueries({ queryKey: ["conduct", "cases", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to record conduct case"),
  });

  const actionMut = useMutation({
    mutationFn: (input: { caseId: string; notes: string }) =>
      addConductAction(schoolId!, input.caseId, {
        action_taken: input.notes.trim(),
      }),
    onSuccess: (_, input) => {
      setActionNotes((prev) => ({ ...prev, [input.caseId]: "" }));
      setBanner("Follow-up action recorded.");
      void queryClient.invalidateQueries({ queryKey: ["conduct", "cases", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to add action"),
  });

  const messageMut = useMutation({
    mutationFn: (input: { caseId: string; text: string; share: boolean; done: () => void }) =>
      setConductGuardianMessage(schoolId!, input.caseId, {
        guardian_summary: input.text,
        share_with_guardian: input.share,
      }),
    onSuccess: (_, input) => {
      input.done();
      setBanner(input.share ? "Message shared with the parent." : "The parent can no longer see this message.");
      void queryClient.invalidateQueries({ queryKey: ["conduct", "cases", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to save the message"),
  });
  const messageMissing = shareWithGuardian && !guardianSummary.trim();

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
        <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}

      <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Record Conduct Case</h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <select
            value={studentId}
            onChange={(e) => setStudentId(e.target.value)}
            className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm"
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
            className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
          />
          <textarea
            value={privateNarrative}
            onChange={(e) => setPrivateNarrative(e.target.value)}
            aria-label="Private staff note"
            placeholder="Private staff note (parents never see this)"
            className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm sm:col-span-2"
            rows={2}
          />
          <textarea
            value={guardianSummary}
            onChange={(e) => setGuardianSummary(e.target.value)}
            aria-label="Message to parent"
            placeholder="Message to parent (write here what the parent should read)"
            className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm sm:col-span-2"
            rows={2}
          />
        </div>
        <label className="flex items-center gap-2 text-xs text-ink-secondary">
          <input
            type="checkbox"
            checked={shareWithGuardian}
            onChange={(e) => setShareWithGuardian(e.target.checked)}
          />
          Share the message with verified guardians
        </label>
        {messageMissing ? (
          <p role="alert" className="text-xs text-status-error-text">
            Write the message to the parent above. The private note is not sent to them.
          </p>
        ) : null}
        <button
          type="button"
          disabled={!studentId || !privateNarrative.trim() || messageMissing || createMut.isPending}
          onClick={() => createMut.mutate()}
          className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
        >
          Save Restricted Case
        </button>
      </section>

      <section className="space-y-2 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Restricted Cases</h2>
        {(casesQuery.data ?? []).map((c) => (
          <div key={c.id} className="rounded bg-surface-secondary px-3 py-2 text-xs">
            <div className="font-semibold">
              {c.student_name} • {c.incident_date} • {c.category} ({c.status})
            </div>
            <div className="mt-1 text-ink-secondary">Private: {c.private_narrative}</div>
            <ParentMessage
              item={c}
              busy={messageMut.isPending}
              onSave={(text, share, done) => messageMut.mutate({ caseId: c.id, text, share, done })}
            />
            {c.actions.length > 0 ? (
              <ul className="mt-2 list-disc space-y-0.5 ps-4 text-ink-secondary">
                {c.actions.map((a) => (
                  <li key={a.id}>
                    {a.created_at.slice(0, 10)}: {a.action_taken}
                  </li>
                ))}
              </ul>
            ) : null}
            <div className="mt-2 flex gap-2">
              <input
                value={actionNotes[c.id] ?? ""}
                onChange={(e) => setActionNotes((prev) => ({ ...prev, [c.id]: e.target.value }))}
                maxLength={300}
                placeholder="Add follow-up action note (staff only)..."
                className="flex-1 rounded border border-edge bg-white px-2 py-1 text-xs"
              />
              <button
                type="button"
                disabled={(actionNotes[c.id] ?? "").trim().length < 3 || actionMut.isPending}
                onClick={() => actionMut.mutate({ caseId: c.id, notes: actionNotes[c.id] ?? "" })}
                className="rounded bg-primary px-2.5 py-1 text-white disabled:opacity-50"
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
