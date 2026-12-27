import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { getSetupState } from "../setup/api";
import { classChoices } from "../teach/classChoices";
import { ResultsReview } from "./ResultsReview";
import {
  createExamAssessment,
  createExamSession,
  createGradingScale,
  downloadMarkRegisterCsv,
  getClassResults,
  listExamAssessments,
  listExamScores,
  listExamSessions,
  listGradingScales,
  upsertExamScores,
} from "./api";

const PAPER_TYPES = [
  ["midterm", "Midterm"],
  ["final", "Final"],
  ["class_test", "Class test"],
  ["quiz", "Quiz"],
  ["practical", "Practical"],
] as const;

const total = (papers: { weight_percent: string }[]) =>
  Math.round(papers.reduce((sum, a) => sum + Number(a.weight_percent), 0) * 100) / 100;

export function ExamsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [scaleName, setScaleName] = useState("Standard Scale");
  const [sessionName, setSessionName] = useState("");
  const [sessionTerm, setSessionTerm] = useState("Term 1");
  const [selectedScaleId, setSelectedScaleId] = useState("");
  const [assessSessionId, setAssessSessionId] = useState("");
  const [assessSectionId, setAssessSectionId] = useState("");
  const [assessSubjectId, setAssessSubjectId] = useState("");
  const [assessTitle, setAssessTitle] = useState("");
  const [assessType, setAssessType] = useState<(typeof PAPER_TYPES)[number][0]>("midterm");
  const [assessDate, setAssessDate] = useState(() => new Date().toLocaleDateString("en-CA"));
  const [assessMarks, setAssessMarks] = useState("100");
  const [assessWeight, setAssessWeight] = useState("");
  const [needsApproval, setNeedsApproval] = useState(true);
  const [banner, setBanner] = useState<{ text: string; bad?: boolean } | null>(null);
  const said = (text: string) => setBanner({ text });
  const failed = (fallback: string) => (err: unknown) =>
    setBanner({ text: err instanceof Error ? err.message : fallback, bad: true });

  const contextQuery = useQuery({
    queryKey: ["school", "context", schoolId],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const may = (permission: string) => Boolean(contextQuery.data?.permissions.includes(permission));

  const setupQuery = useQuery({
    queryKey: ["setup", "state", schoolId],
    queryFn: () => getSetupState(schoolId!),
    enabled: Boolean(schoolId),
  });

  const createAssessmentMut = useMutation({
    mutationFn: () =>
      createExamAssessment(schoolId!, {
        exam_session_id: assessSessionId,
        section_id: assessSectionId,
        subject_id: assessSubjectId,
        title: assessTitle,
        assessment_type: assessType,
        exam_date: assessDate,
        theory_max_marks: Number(assessMarks),
        practical_max_marks: 0,
        weight_percent: Number(weight),
      }),
    onSuccess: (a) => {
      setAssessTitle("");
      setAssessWeight("");
      setSelectedAssessmentId(a.id);
      setScoreStudentId("");
      said(`Assessment "${a.title}" created.`);
      void queryClient.invalidateQueries({ queryKey: ["exams"] });
    },
    onError: failed("Failed to create assessment"),
  });

  const [selectedAssessmentId, setSelectedAssessmentId] = useState("");
  const [scoreStudentId, setScoreStudentId] = useState("");
  const [scoreStatus, setScoreStatus] = useState<"scored" | "absent" | "missing" | "exempt">("scored");
  const [theoryMarks, setTheoryMarks] = useState("");


  const scalesQuery = useQuery({
    queryKey: ["exams", "scales", schoolId],
    queryFn: () => listGradingScales(schoolId!),
    enabled: Boolean(schoolId),
  });
  const sessionsQuery = useQuery({
    queryKey: ["exams", "sessions", schoolId],
    queryFn: () => listExamSessions(schoolId!),
    enabled: Boolean(schoolId),
  });
  const assessmentsQuery = useQuery({
    queryKey: ["exams", "assessments", schoolId],
    queryFn: () => listExamAssessments(schoolId!),
    enabled: Boolean(schoolId),
  });
  const assessments = assessmentsQuery.data ?? [];
  const sameClass = assessments.filter(
    (a) => a.exam_session_id === assessSessionId && a.section_id === assessSectionId
  );
  const used = total(sameClass);
  const weight = assessWeight || String(used < 100 ? 100 - used : 100);
  const classes = classChoices(undefined, setupQuery.data);

  const paper = assessments.find((a) => a.id === selectedAssessmentId);
  const rosterQuery = useQuery({
    queryKey: ["exams", "class", schoolId, paper?.exam_session_id, paper?.section_id],
    queryFn: () => getClassResults(schoolId!, paper!.exam_session_id, paper!.section_id),
    enabled: Boolean(schoolId && paper),
  });
  const scoresQuery = useQuery({
    queryKey: ["exams", "scores", schoolId, paper?.id],
    queryFn: () => listExamScores(schoolId!, paper!.id),
    enabled: Boolean(schoolId && paper),
  });
  const scores = new Map((scoresQuery.data ?? []).map((e) => [e.student_id, e]));
  const marked = (studentId: string) => {
    const entry = scores.get(studentId);
    if (!entry || entry.status === "missing") return "not marked";
    return entry.status === "scored" ? String(Number(entry.theory_marks)) : entry.status;
  };

  const createDefaultScaleMut = useMutation({
    mutationFn: () =>
      createGradingScale(schoolId!, {
        name: scaleName || "Standard Scale",
        rounding_decimals: 1,
        bands: [
          { label: "F", min_percent: 0, max_percent: 50 },
          { label: "C", min_percent: 50, max_percent: 70 },
          { label: "B", min_percent: 70, max_percent: 80 },
          { label: "A", min_percent: 80, max_percent: 100 },
        ],
      }),
    onSuccess: (s) => {
      setSelectedScaleId(s.id);
      said(`Grading scale "${s.name}" v${s.version} saved.`);
      void queryClient.invalidateQueries({ queryKey: ["exams", "scales", schoolId] });
    },
    onError: failed("Failed to save the grading scale"),
  });

  const createSessionMut = useMutation({
    mutationFn: () =>
      createExamSession(schoolId!, {
        name: sessionName,
        term: sessionTerm,
        grading_scale_id: selectedScaleId,
        require_approval: needsApproval,
      }),
    onSuccess: (es) => {
      setSessionName("");
      setAssessSessionId(es.id);
      said(`Exam session "${es.name}" created.`);
      void queryClient.invalidateQueries({ queryKey: ["exams", "sessions", schoolId] });
    },
    onError: failed("Failed to create the exam session"),
  });

  const scoreMut = useMutation({
    mutationFn: () =>
      upsertExamScores(schoolId!, selectedAssessmentId, [
        {
          student_id: scoreStudentId,
          status: scoreStatus,
          theory_marks: scoreStatus === "scored" ? Number(theoryMarks) : null,
          practical_marks: scoreStatus === "scored" ? 0 : null,
        },
      ]),
    onSuccess: () => {
      said("Mark saved.");
      void queryClient.invalidateQueries({ queryKey: ["exams"] });
    },
    onError: failed("Failed to save mark"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage Exams &amp; Results.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-ink">Exams, Marks &amp; Report Cards</h1>
        <p className="text-sm text-ink-secondary">
          Schedule assessments, record marks (keeping scored 0, absent, missing, and exempt distinct), and publish approved results.
        </p>
      </header>

      {banner ? (
        <div
          role={banner.bad ? "alert" : "status"}
          className={`rounded-[var(--radius-button)] border px-4 py-2.5 text-sm ${banner.bad ? "border-status-error bg-status-error-bg text-status-error-text" : "border-status-info bg-status-info-bg text-status-info-text"}`}
        >
          {banner.text}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {may("setup.manage") ? (
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Grading Scales &amp; Exam Sessions</h2>
          <div className="flex gap-2">
            <input
              value={scaleName}
              onChange={(e) => setScaleName(e.target.value)}
              className="flex-1 rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() => createDefaultScaleMut.mutate()}
              className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs font-medium"
            >
              Create 0-100 Scale
            </button>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <input
              value={sessionName}
              onChange={(e) => setSessionName(e.target.value)}
              placeholder="Exam session name"
              className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <input
              value={sessionTerm}
              onChange={(e) => setSessionTerm(e.target.value)}
              placeholder="Term"
              className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <select
              value={selectedScaleId}
              onChange={(e) => setSelectedScaleId(e.target.value)}
              className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm"
            >
              <option value="">Select scale...</option>
              {(scalesQuery.data ?? []).map((sc) => (
                <option key={sc.id} value={sc.id}>
                  {sc.name} (v{sc.version})
                </option>
              ))}
            </select>
          </div>
          <label className="flex items-start gap-2 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={needsApproval}
              onChange={(e) => setNeedsApproval(e.target.checked)}
              className="mt-0.5"
            />
            Each result must be approved before it is published. Who approves is set on the Approvals page.
          </label>
          <button
            type="button"
            disabled={!sessionName || !selectedScaleId || createSessionMut.isPending}
            onClick={() => createSessionMut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            Create Exam Session
          </button>
          <div className="grid grid-cols-1 gap-2 border-t border-edge pt-3 sm:grid-cols-2">
            <select value={assessSessionId} onChange={(e) => setAssessSessionId(e.target.value)} className="rounded border border-edge px-2 py-1.5 text-xs">
              <option value="">Session for assessment...</option>
              {(sessionsQuery.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <input value={assessTitle} onChange={(e) => setAssessTitle(e.target.value)} placeholder="Assessment title (e.g. Math Midterm)" className="rounded border border-edge px-2.5 py-1.5 text-xs" />
            <select value={assessSectionId} onChange={(e) => setAssessSectionId(e.target.value)} className="rounded border border-edge px-2 py-1.5 text-xs">
              <option value="">Section...</option>
              {classes.map((c) => (
                <option key={c.section_id} value={c.section_id}>{c.label}</option>
              ))}
            </select>
            <select value={assessSubjectId} onChange={(e) => setAssessSubjectId(e.target.value)} className="rounded border border-edge px-2 py-1.5 text-xs">
              <option value="">Subject...</option>
              {(setupQuery.data?.subjects ?? []).map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <label className="text-xs text-ink-secondary">
              Type
              <select value={assessType} onChange={(e) => setAssessType(e.target.value as typeof assessType)} className="mt-1 w-full rounded border border-edge px-2 py-1.5 text-xs text-ink">
                {PAPER_TYPES.map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </label>
            <label className="text-xs text-ink-secondary">
              Exam date
              <input type="date" value={assessDate} onChange={(e) => setAssessDate(e.target.value)} className="mt-1 w-full rounded border border-edge px-2 py-1.5 text-xs text-ink" />
            </label>
            <label className="text-xs text-ink-secondary">
              Total marks
              <input type="number" min={1} value={assessMarks} onChange={(e) => setAssessMarks(e.target.value)} className="mt-1 w-full rounded border border-edge px-2 py-1.5 text-xs text-ink" />
            </label>
            <label className="text-xs text-ink-secondary">
              Weight in final result (%)
              <input type="number" min={1} max={100} value={weight} onChange={(e) => setAssessWeight(e.target.value)} className="mt-1 w-full rounded border border-edge px-2 py-1.5 text-xs text-ink" />
            </label>
            {used + Number(weight) > 100 ? (
              <p className="text-xs text-status-warning-text sm:col-span-2">
                This class&apos;s papers will add up to {used + Number(weight)}%. After adding the paper, share the weights
                out under Results below so that they total 100%.
              </p>
            ) : null}
            <button type="button" disabled={createAssessmentMut.isPending || !assessSessionId || !assessSectionId || !assessSubjectId || !assessTitle || !assessDate || !(Number(assessMarks) > 0) || !(Number(weight) > 0)} onClick={() => createAssessmentMut.mutate()} className="sm:col-span-2 rounded bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Create Assessment
            </button>
          </div>
        </section>
        ) : null}

        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Marks Entry &amp; Register Export</h2>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <select
              value={selectedAssessmentId}
              aria-label="Assessment"
              onChange={(e) => {
                setSelectedAssessmentId(e.target.value);
                setScoreStudentId("");
              }}
              className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm sm:col-span-2"
            >
              <option value="">Select assessment...</option>
              {assessments.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.title}, {classes.find((c) => c.section_id === a.section_id)?.label ?? "class"} ({a.exam_date})
                </option>
              ))}
            </select>
            <select
              value={scoreStudentId}
              aria-label="Student"
              onChange={(e) => {
                const entry = scores.get(e.target.value);
                setScoreStudentId(e.target.value);
                setScoreStatus((entry?.status as typeof scoreStatus) ?? "scored");
                setTheoryMarks(entry?.theory_marks != null ? String(Number(entry.theory_marks)) : "");
              }}
              className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm"
            >
              <option value="">{paper ? "Select student..." : "Choose an assessment first"}</option>
              {(rosterQuery.data?.students ?? []).map((st) => (
                <option key={st.student_id} value={st.student_id}>
                  {st.full_name} ({marked(st.student_id)})
                </option>
              ))}
            </select>
            <select
              value={scoreStatus}
              onChange={(e) => setScoreStatus(e.target.value as typeof scoreStatus)}
              className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm"
            >
              <option value="scored">Scored</option>
              <option value="absent">Absent</option>
              <option value="missing">Missing</option>
              <option value="exempt">Exempt</option>
            </select>
            {scoreStatus === "scored" ? (
              <input
                value={theoryMarks}
                onChange={(e) => setTheoryMarks(e.target.value)}
                type="number"
                min={0}
                max={paper ? Number(paper.theory_max_marks) : undefined}
                aria-label="Marks"
                placeholder={paper ? `Marks out of ${Number(paper.theory_max_marks)}` : "Marks"}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
              />
            ) : null}
            <div className="flex gap-2">
              <button
                type="button"
                disabled={
                  scoreMut.isPending || !paper || !scoreStudentId || !may("attendance.submit") ||
                  (scoreStatus === "scored" && theoryMarks.trim() === "")
                }
                onClick={() => scoreMut.mutate()}
                className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
              >
                Save Mark
              </button>
              {selectedAssessmentId && may("records.export") ? (
                <button
                  type="button"
                  onClick={() => void downloadMarkRegisterCsv(schoolId, selectedAssessmentId).catch(failed("Download failed"))}
                  className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs font-medium"
                >
                  Export Register CSV
                </button>
              ) : null}
            </div>
          </div>
        </section>
      </div>

      {sessionsQuery.data && assessmentsQuery.data ? (
        <ResultsReview
          schoolId={schoolId}
          sessions={sessionsQuery.data}
          assessments={assessmentsQuery.data}
          classes={classes}
          may={may}
        />
      ) : null}
    </main>
  );
}
