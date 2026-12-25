import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { getSetupState } from "../setup/api";
import {
  approveResultSnapshot,
  createExamAssessment,
  createExamSession,
  createGradingScale,
  downloadMarkRegisterCsv,
  downloadReportCardPdf,
  listExamAssessments,
  listExamSessions,
  listGradingScales,
  listResultSnapshots,
  listStudents,
  publishResultSnapshot,
  submitResultSnapshot,
  upsertExamScores,
} from "./api";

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
        assessment_type: "midterm",
        exam_date: new Date().toISOString().slice(0, 10),
        theory_max_marks: 100,
        practical_max_marks: 0,
        weight_percent: 100,
      }),
    onSuccess: (a) => {
      setAssessTitle("");
      setSelectedAssessmentId(a.id);
      setBanner(`Assessment "${a.title}" created.`);
      void queryClient.invalidateQueries({ queryKey: ["exams", "assessments", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to create assessment"),
  });

  const [selectedAssessmentId, setSelectedAssessmentId] = useState("");
  const [scoreStudentId, setScoreStudentId] = useState("");
  const [scoreStatus, setScoreStatus] = useState<"scored" | "absent" | "missing" | "exempt">("scored");
  const [theoryMarks, setTheoryMarks] = useState("0");

  const [submitSessionId, setSubmitSessionId] = useState("");
  const [submitStudentId, setSubmitStudentId] = useState("");
  const [teacherComment, setTeacherComment] = useState("");
  const [banner, setBanner] = useState<string | null>(null);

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
  const snapshotsQuery = useQuery({
    queryKey: ["exams", "results", schoolId],
    queryFn: () => listResultSnapshots(schoolId!),
    enabled: Boolean(schoolId),
  });
  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId],
    queryFn: () => listStudents(schoolId!),
    enabled: Boolean(schoolId),
  });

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
      setBanner(`Grading scale "${s.name}" v${s.version} saved.`);
      void queryClient.invalidateQueries({ queryKey: ["exams", "scales", schoolId] });
    },
  });

  const createSessionMut = useMutation({
    mutationFn: () =>
      createExamSession(schoolId!, {
        name: sessionName,
        term: sessionTerm,
        grading_scale_id: selectedScaleId,
        require_approval: true,
      }),
    onSuccess: (es) => {
      setSessionName("");
      setSubmitSessionId(es.id);
      setBanner(`Exam session "${es.name}" created.`);
      void queryClient.invalidateQueries({ queryKey: ["exams", "sessions", schoolId] });
    },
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
    onSuccess: () => setBanner("Mark saved."),
    onError: (err) => setBanner(err instanceof Error ? err.message : "Failed to save mark"),
  });

  const submitMut = useMutation({
    mutationFn: () =>
      submitResultSnapshot(schoolId!, {
        exam_session_id: submitSessionId,
        student_id: submitStudentId,
        teacher_comment: teacherComment,
      }),
    onSuccess: (snap) => {
      setBanner(`Submitted result snapshot v${snap.snapshot_version} (${snap.percentage_text}% • ${snap.grade_label}).`);
      void queryClient.invalidateQueries({ queryKey: ["exams", "results", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Submit failed"),
  });

  const approveMut = useMutation({
    mutationFn: (id: string) => approveResultSnapshot(schoolId!, id),
    onSuccess: () => {
      setBanner("Result snapshot approved.");
      void queryClient.invalidateQueries({ queryKey: ["exams", "results", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Approval failed"),
  });

  const publishMut = useMutation({
    mutationFn: (id: string) => publishResultSnapshot(schoolId!, id),
    onSuccess: () => {
      setBanner("Report card published to family portal.");
      void queryClient.invalidateQueries({ queryKey: ["exams", "results", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Publication failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-slate-600">Select an active school context to manage Exams &amp; Results.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">Exams, Marks &amp; Report Cards</h1>
        <p className="text-sm text-slate-600">
          Schedule assessments, record marks (keeping scored 0, absent, missing, and exempt distinct), and publish approved snapshots.
        </p>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Grading Scales &amp; Exam Sessions</h2>
          <div className="flex gap-2">
            <input
              value={scaleName}
              onChange={(e) => setScaleName(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <button
              type="button"
              onClick={() => createDefaultScaleMut.mutate()}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium"
            >
              Create 0-100 Scale
            </button>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <input
              value={sessionName}
              onChange={(e) => setSessionName(e.target.value)}
              placeholder="Exam session name"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <input
              value={sessionTerm}
              onChange={(e) => setSessionTerm(e.target.value)}
              placeholder="Term"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <select
              value={selectedScaleId}
              onChange={(e) => setSelectedScaleId(e.target.value)}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
            >
              <option value="">Select scale...</option>
              {(scalesQuery.data ?? []).map((sc) => (
                <option key={sc.id} value={sc.id}>
                  {sc.name} (v{sc.version})
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            disabled={!sessionName || !selectedScaleId}
            onClick={() => createSessionMut.mutate()}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            Create Exam Session
          </button>
          <div className="grid grid-cols-1 gap-2 border-t border-slate-100 pt-3 sm:grid-cols-2">
            <select value={assessSessionId} onChange={(e) => setAssessSessionId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Session for assessment...</option>
              {(sessionsQuery.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <input value={assessTitle} onChange={(e) => setAssessTitle(e.target.value)} placeholder="Assessment title (e.g. Math Midterm)" className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <select value={assessSectionId} onChange={(e) => setAssessSectionId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Section...</option>
              {(setupQuery.data?.sections ?? []).map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <select value={assessSubjectId} onChange={(e) => setAssessSubjectId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Subject...</option>
              {(setupQuery.data?.subjects ?? []).map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <button type="button" disabled={!assessSessionId || !assessSectionId || !assessSubjectId || !assessTitle} onClick={() => createAssessmentMut.mutate()} className="sm:col-span-2 rounded bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Create Assessment
            </button>
          </div>
        </section>

        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Marks Entry &amp; Register Export</h2>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <select
              value={selectedAssessmentId}
              onChange={(e) => setSelectedAssessmentId(e.target.value)}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm sm:col-span-2"
            >
              <option value="">Select assessment...</option>
              {(assessmentsQuery.data ?? []).map((a) => (
                <option key={a.id} value={a.id}>
                  {a.title} ({a.assessment_type} • {a.exam_date})
                </option>
              ))}
            </select>
            <select
              value={scoreStudentId}
              onChange={(e) => setScoreStudentId(e.target.value)}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
            >
              <option value="">Select student...</option>
              {(studentsQuery.data?.items ?? []).map((st) => (
                <option key={st.id} value={st.id}>
                  {st.full_name}
                </option>
              ))}
            </select>
            <select
              value={scoreStatus}
              onChange={(e) => setScoreStatus(e.target.value as typeof scoreStatus)}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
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
                placeholder="Theory marks"
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              />
            ) : null}
            <div className="flex gap-2">
              <button
                type="button"
                disabled={!selectedAssessmentId || !scoreStudentId}
                onClick={() => scoreMut.mutate()}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
              >
                Save Mark
              </button>
              {selectedAssessmentId ? (
                <button
                  type="button"
                  onClick={() => void downloadMarkRegisterCsv(schoolId, selectedAssessmentId)}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium"
                >
                  Export Register CSV
                </button>
              ) : null}
            </div>
          </div>
        </section>
      </div>

      <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Result Snapshots &amp; Publication</h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
          <select
            value={submitSessionId}
            onChange={(e) => setSubmitSessionId(e.target.value)}
            className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
          >
            <option value="">Exam session...</option>
            {(sessionsQuery.data ?? []).map((es) => (
              <option key={es.id} value={es.id}>
                {es.name}
              </option>
            ))}
          </select>
          <select
            value={submitStudentId}
            onChange={(e) => setSubmitStudentId(e.target.value)}
            className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
          >
            <option value="">Select student...</option>
            {(studentsQuery.data?.items ?? []).map((st) => (
              <option key={st.id} value={st.id}>
                {st.full_name}
              </option>
            ))}
          </select>
          <input
            value={teacherComment}
            onChange={(e) => setTeacherComment(e.target.value)}
            placeholder="Teacher comment"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
          <button
            type="button"
            disabled={!submitSessionId || !submitStudentId}
            onClick={() => submitMut.mutate()}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            Submit Snapshot
          </button>
        </div>

        <div className="space-y-2">
          {(snapshotsQuery.data ?? []).map((snap) => (
            <div key={snap.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-50 px-3 py-2 text-xs">
              <div>
                <strong>v{snap.snapshot_version}</strong> • {snap.percentage_text}% ({snap.grade_label}) •{" "}
                <span className="uppercase font-semibold">{snap.status}</span>
              </div>
              <div className="flex gap-1.5">
                {snap.status === "submitted" ? (
                  <button
                    type="button"
                    onClick={() => approveMut.mutate(snap.id)}
                    className="rounded bg-emerald-700 px-2.5 py-1 text-white"
                  >
                    Approve
                  </button>
                ) : null}
                {snap.status === "approved" ? (
                  <button
                    type="button"
                    onClick={() => publishMut.mutate(snap.id)}
                    className="rounded bg-slate-900 px-2.5 py-1 text-white"
                  >
                    Publish Report Card
                  </button>
                ) : null}
                {snap.status === "published" ? (
                  <button
                    type="button"
                    onClick={() => void downloadReportCardPdf(schoolId, snap.id)}
                    className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium"
                  >
                    Report Card PDF
                  </button>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
