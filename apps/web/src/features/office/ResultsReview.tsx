import { Fragment, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ClassResultsOut, StudentResultRow } from "../../generated/schema";
import type { ClassChoice } from "../teach/classChoices";
import {
  approveResultSnapshot,
  downloadReportCardPdf,
  getClassResults,
  previewReportCard,
  publishResultSnapshot,
  rejectResultSnapshot,
  saveAssessmentWeights,
  submitResultSnapshot,
  type ExamAssessmentSummary,
  type ExamSessionSummary,
} from "./api";

const FIELD = "rounded-[var(--radius-input)] border border-edge bg-white px-2 py-1.5 text-sm text-ink";
const PRIMARY =
  "min-h-9 rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50";
const PLAIN =
  "min-h-9 rounded-[var(--radius-button)] border border-edge bg-white px-3 py-1.5 text-sm font-medium text-ink disabled:opacity-50";
const TONES = {
  good: "bg-status-success-bg text-status-success-text",
  wait: "bg-status-warning-bg text-status-warning-text",
  bad: "bg-status-error-bg text-status-error-text",
  info: "bg-status-info-bg text-status-info-text",
};

type May = (permission: string) => boolean;
const messageOf = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong");

/** Whole-number shares that total exactly 100: three papers get 34, 33 and 33. */
export function equalShares(count: number): number[] {
  const share = Math.floor(100 / count);
  return Array.from({ length: count }, (_, i) => share + (i < 100 - share * count ? 1 : 0));
}

function stateOf(row: StudentResultRow, weightsReady: boolean): [string, keyof typeof TONES] {
  const status = row.snapshot?.status;
  if (status && row.out_of_date) return ["Marks changed", "wait"];
  if (status === "submitted") return ["Waiting for approval", "wait"];
  if (status === "approved") return ["Approved, not published", "info"];
  if (status === "published") return ["Published", "good"];
  if (status === "rejected") return ["Sent back", "bad"];
  if (row.missing.length) return ["Marks missing", "wait"];
  if (!weightsReady) return ["Weights not ready", "wait"];
  return row.percentage === null ? ["Exempt from all", "info"] : ["Ready to submit", "info"];
}

export function ResultsReview({
  schoolId,
  sessions,
  assessments,
  classes,
  may,
}: {
  schoolId: string;
  sessions: ExamSessionSummary[];
  assessments: ExamAssessmentSummary[];
  classes: ClassChoice[];
  may: May;
}) {
  const [chosenSession, setChosenSession] = useState("");
  const [chosenSection, setChosenSection] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);

  const sessionId = chosenSession || sessions[0]?.id || "";
  const taking = new Set(assessments.filter((a) => a.exam_session_id === sessionId).map((a) => a.section_id));
  const choices = classes.filter((c) => taking.has(c.section_id));
  const sectionId = taking.has(chosenSection) ? chosenSection : (choices[0]?.section_id ?? "");

  const resultsQuery = useQuery({
    queryKey: ["exams", "class", schoolId, sessionId, sectionId],
    queryFn: () => getClassResults(schoolId, sessionId, sectionId),
    enabled: Boolean(sessionId && sectionId),
  });
  const data = resultsQuery.data;
  const weightsReady = Number(data?.total_weight) === 100;
  const count = (status: string) => data?.students.filter((r) => r.snapshot?.status === status).length ?? 0;

  return (
    <section
      aria-labelledby="results-title"
      className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm"
    >
      <div>
        <h2 id="results-title" className="text-base font-semibold text-ink">
          Results: Review, Approve &amp; Publish
        </h2>
        <p className="text-sm text-ink-secondary">
          Submit a student&apos;s result, have it approved, then publish it. Parents see it only after it is published.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-ink-secondary">
          Exam session
          <select
            value={sessionId}
            onChange={(e) => {
              setChosenSession(e.target.value);
              setOpenId(null);
            }}
            className={`mt-1 w-full ${FIELD}`}
          >
            {sessions.length ? null : <option value="">No exam sessions yet</option>}
            {sessions.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-ink-secondary">
          Class
          <select
            value={sectionId}
            onChange={(e) => {
              setChosenSection(e.target.value);
              setOpenId(null);
            }}
            className={`mt-1 w-full ${FIELD}`}
          >
            {choices.length ? null : <option value="">No class has an assessment in this exam</option>}
            {choices.map((c) => (
              <option key={c.section_id} value={c.section_id}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {resultsQuery.isError ? (
        <p role="alert" className={`rounded px-3 py-2 text-sm ${TONES.bad}`}>
          {messageOf(resultsQuery.error)}
        </p>
      ) : null}
      {resultsQuery.isLoading ? <p className="text-sm text-ink-secondary">Loading results…</p> : null}

      {data ? (
        <>
          <Weights
            key={`${sessionId}-${sectionId}-${data.assessments.map((a) => a.id + a.weight_percent).join()}`}
            schoolId={schoolId}
            data={data}
            canEdit={may("setup.manage")}
          />
          <p className="text-sm text-ink-secondary">
            {data.students.length} students: {count("submitted")} waiting for approval, {count("approved")} approved,{" "}
            {count("published")} published.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-edge text-xs text-ink-secondary">
                <tr>
                  <th className="py-2 pr-3 font-medium">Student</th>
                  <th className="px-3 py-2 font-medium">Result</th>
                  <th className="hidden px-3 py-2 font-medium sm:table-cell">Status</th>
                  <th className="py-2 pl-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-edge">
                {data.students.map((row) => {
                  const [label, tone] = stateOf(row, weightsReady);
                  const shown = row.snapshot && !row.out_of_date ? row.snapshot : null;
                  const percentage = shown?.percentage_text ?? row.percentage;
                  const open = openId === row.student_id;
                  const badge = (
                    <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>
                      {label}
                    </span>
                  );
                  return (
                    <Fragment key={row.student_id}>
                      <tr>
                        <td className="py-2.5 pr-3">
                          <span className="font-medium text-ink">{row.full_name}</span>
                          <span className="block text-xs text-ink-secondary">
                            Roll {row.roll_no}, {row.admission_no}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 text-ink">
                          {percentage ? `${percentage}% (${shown?.grade_label ?? row.grade_label})` : "Not ready"}
                          <span className="mt-1 block sm:hidden">{badge}</span>
                        </td>
                        <td className="hidden px-3 py-2.5 sm:table-cell">{badge}</td>
                        <td className="py-2.5 pl-3 text-right">
                          <button
                            type="button"
                            aria-expanded={open}
                            aria-label={`${open ? "Close" : "Review"} ${row.full_name}`}
                            onClick={() => setOpenId(open ? null : row.student_id)}
                            className={PLAIN}
                          >
                            {open ? "Close" : "Review"}
                          </button>
                        </td>
                      </tr>
                      {open ? (
                        <tr>
                          <td colSpan={4} className="pb-4">
                            <Review
                              schoolId={schoolId}
                              sessionId={sessionId}
                              row={row}
                              data={data}
                              weightsReady={weightsReady}
                              may={may}
                            />
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
          {data.students.length ? null : (
            <p className="text-sm text-ink-secondary">No active students are enrolled in this class.</p>
          )}
        </>
      ) : null}
    </section>
  );
}

function Weights({ schoolId, data, canEdit }: { schoolId: string; data: ClassResultsOut; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const ready = Number(data.total_weight) === 100;
  const [editing, setEditing] = useState(!ready);
  const [values, setValues] = useState(() =>
    Object.fromEntries(data.assessments.map((a) => [a.id, String(Number(a.weight_percent))]))
  );
  const sum = Math.round(data.assessments.reduce((n, a) => n + Number(values[a.id]), 0) * 100) / 100;
  const save = useMutation({
    mutationFn: () =>
      saveAssessmentWeights(
        schoolId,
        data.exam_session_id,
        data.section_id,
        data.assessments.map((a) => ({ assessment_id: a.id, weight_percent: Number(values[a.id]) }))
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["exams"] }),
  });

  if (ready && !editing) {
    return (
      <p className="flex flex-wrap items-center gap-3 text-sm text-ink-secondary">
        Weights: {data.assessments.map((a) => `${a.title} ${Number(a.weight_percent)}%`).join(", ")}
        {canEdit ? (
          <button type="button" onClick={() => setEditing(true)} className="font-medium text-primary underline">
            Change weights
          </button>
        ) : null}
      </p>
    );
  }
  return (
    <div className={`space-y-3 rounded-[var(--radius-button)] p-4 text-sm ${ready ? "bg-surface-secondary text-ink" : TONES.wait}`}>
      <p>
        {ready
          ? "Weights say how much each paper counts towards the final result. They must total 100%."
          : `This class's papers add up to ${Number(data.total_weight)}%. They must total 100% before a result can be submitted.`}
        {canEdit ? "" : " Ask the principal or owner to correct them."}
      </p>
      {canEdit ? (
        <>
          <div className="flex flex-wrap gap-3">
            {data.assessments.map((a) => (
              <label key={a.id} className="text-xs">
                {a.title} (%)
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={values[a.id]}
                  onChange={(e) => setValues({ ...values, [a.id]: e.target.value })}
                  className={`mt-1 block w-32 ${FIELD}`}
                />
              </label>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => {
                const shares = equalShares(data.assessments.length);
                setValues(Object.fromEntries(data.assessments.map((a, i) => [a.id, String(shares[i])])));
              }}
              className={PLAIN}
            >
              Share equally
            </button>
            <button
              type="button"
              disabled={sum !== 100 || save.isPending}
              onClick={() => save.mutate()}
              className={PRIMARY}
            >
              Save weights
            </button>
            {ready ? (
              <button type="button" onClick={() => setEditing(false)} className={PLAIN}>
                Cancel
              </button>
            ) : null}
            <span>Total: {Number.isFinite(sum) ? sum : 0}%</span>
          </div>
          {save.isError ? <p role="alert">{messageOf(save.error)}</p> : null}
        </>
      ) : null}
    </div>
  );
}

function Review({
  schoolId,
  sessionId,
  row,
  data,
  weightsReady,
  may,
}: {
  schoolId: string;
  sessionId: string;
  row: StudentResultRow;
  data: ClassResultsOut;
  weightsReady: boolean;
  may: May;
}) {
  const queryClient = useQueryClient();
  const snap = row.snapshot;
  const status = snap?.status;
  const [comment, setComment] = useState(snap?.teacher_comment ?? "");
  const [reason, setReason] = useState<string | null>(null);
  const [done, setDone] = useState("");
  const [card, setCard] = useState<{ of: string; url: string } | null>(null);
  useEffect(() => () => void (card && URL.revokeObjectURL(card.url)), [card]);

  const act = useMutation({
    mutationFn: async ({ run }: { run: () => Promise<{ status: string }>; said: string }) => {
      setDone("");
      return run();
    },
    onSuccess: (snapshot, { said }) => {
      setDone(
        said.startsWith("Approved") && snapshot.status === "submitted"
          ? "Your approval is recorded. It now waits for the final approver on the Approvals page."
          : said
      );
      setReason(null);
      return queryClient.invalidateQueries({ queryKey: ["exams"] });
    },
  });
  const preview = useMutation({
    mutationFn: (id: string) => previewReportCard(schoolId, id),
    onSuccess: (blob, id) => setCard({ of: `${id}-${status}`, url: URL.createObjectURL(blob) }),
  });
  const download = useMutation({ mutationFn: (id: string) => downloadReportCardPdf(schoolId, id) });
  const busy = act.isPending;
  const failure = act.error ?? preview.error ?? download.error;

  const approver = may("results.approve");
  const mine = status === "submitted" && row.submitted_by_me;
  const canSubmit =
    may("attendance.submit") &&
    weightsReady &&
    row.percentage !== null &&
    (!snap || status === "rejected" || row.out_of_date || (status === "submitted" && !mine && !approver));
  const canApprove = approver && status === "submitted" && !mine && !row.out_of_date;
  const canPublish = approver && status === "approved" && !row.out_of_date;
  const canReject = approver && (status === "submitted" || status === "approved");
  const showsNow = !snap || row.out_of_date || status === "rejected";
  const components = (showsNow ? row.components : (snap.payload_json.components as typeof row.components)) ?? [];

  const notes = [
    row.missing.length ? `Marks are missing for: ${row.missing.join(", ")}. Enter them above first.` : "",
    !row.missing.length && !weightsReady ? "Set this class's weights to a total of 100% first." : "",
    status === "rejected" && snap?.review_comment ? `Sent back: ${snap.review_comment}` : "",
    row.out_of_date && status === "published"
      ? "Marks or weights changed after publishing. Parents still see the old result until a new one is published."
      : "",
    row.out_of_date && status !== "published" && status !== "rejected"
      ? "Marks or weights changed after this was submitted. Submit the result again."
      : "",
    mine && !row.out_of_date
      ? "You submitted this result. The school's approver decides it on the Approvals page. You can approve it there yourself only if the approval rule allows it."
      : "",
    status === "submitted" && !approver ? "Waiting for approval. The request is on the Approvals page of the school's approver." : "",
    status === "published" && !row.parents_with_access
      ? "No parent can see this yet. Link a verified guardian with academic access and send them an invitation from the Guardians page."
      : "",
  ].filter(Boolean);

  return (
    <div className="space-y-4 rounded-[var(--radius-button)] bg-surface-secondary p-4">
      {notes.map((note) => (
        <p key={note} className={`rounded px-3 py-2 text-sm ${TONES.wait}`}>
          {note}
        </p>
      ))}
      {components.length ? (
        <table className="w-full max-w-xl text-sm">
          <thead className="text-xs text-ink-secondary">
            <tr>
              <th className="py-1 text-left font-medium">Paper</th>
              <th className="py-1 text-right font-medium">Marks</th>
              <th className="py-1 text-right font-medium">Weight</th>
            </tr>
          </thead>
          <tbody>
            {components.map((c) => (
              <tr key={String(c.assessment_id)} className="border-t border-edge">
                <td className="py-1.5 text-ink">{String(c.title)}</td>
                <td className="py-1.5 text-right text-ink">
                  {c.status === "scored"
                    ? `${Number(c.obtained)} / ${Number(c.max_marks)}`
                    : String(c.obtained).toLowerCase()}
                </td>
                <td className="py-1.5 text-right text-ink-secondary">{Number(c.weight_percent)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      {snap ? (
        <p className="text-sm text-ink-secondary">
          Submitted by {row.submitted_by ?? "a former user"}
          {snap.teacher_comment ? `. Comment: “${snap.teacher_comment}”` : ""}
        </p>
      ) : null}
      {status === "published" && row.parents_with_access ? (
        <p className="text-sm text-ink-secondary">
          {row.parents_with_access} parent account{row.parents_with_access > 1 ? "s" : ""} can see this in the family portal.
        </p>
      ) : null}

      {canSubmit ? (
        <label className="block text-xs text-ink-secondary">
          Teacher comment (printed on the report card)
          <input
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            maxLength={300}
            className={`mt-1 w-full max-w-xl ${FIELD}`}
          />
        </label>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {canSubmit ? (
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              act.mutate({
                run: () =>
                  submitResultSnapshot(schoolId, {
                    exam_session_id: sessionId,
                    student_id: row.student_id,
                    teacher_comment: comment.trim(),
                  }),
                said: data.require_approval
                  ? "Submitted. It now waits for approval."
                  : "Submitted. This exam needs no approval, so it can be published now.",
              })
            }
            className={PRIMARY}
          >
            {snap ? "Submit again" : "Submit result"}
          </button>
        ) : null}
        {canApprove && snap ? (
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              act.mutate({ run: () => approveResultSnapshot(schoolId, snap.id), said: "Approved. You can publish it now." })
            }
            className={PRIMARY}
          >
            Approve
          </button>
        ) : null}
        {canPublish && snap ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => act.mutate({ run: () => publishResultSnapshot(schoolId, snap.id), said: "Published." })}
            className={PRIMARY}
          >
            Publish to parents
          </button>
        ) : null}
        {snap ? (
          <>
            <button type="button" disabled={preview.isPending} onClick={() => preview.mutate(snap.id)} className={PLAIN}>
              {preview.isPending ? "Drawing…" : "Preview report card"}
            </button>
            <button type="button" disabled={download.isPending} onClick={() => download.mutate(snap.id)} className={PLAIN}>
              {status === "published" ? "Download PDF" : "Download draft PDF"}
            </button>
          </>
        ) : null}
        {canReject && reason === null ? (
          <button type="button" onClick={() => setReason("")} className={PLAIN}>
            Send back
          </button>
        ) : null}
      </div>
      {canReject && snap && reason !== null ? (
        <div className="flex flex-wrap items-end gap-2">
          <label className="min-w-60 flex-1 text-xs text-ink-secondary">
            Reason for sending it back
            <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} className={`mt-1 w-full ${FIELD}`} />
          </label>
          <button
            type="button"
            disabled={!reason.trim() || busy}
            onClick={() =>
              act.mutate({ run: () => rejectResultSnapshot(schoolId, snap.id, reason.trim()), said: "Sent back." })
            }
            className={PRIMARY}
          >
            Confirm
          </button>
          <button type="button" onClick={() => setReason(null)} className={PLAIN}>
            Cancel
          </button>
        </div>
      ) : null}
      {failure ? (
        <p role="alert" className={`rounded px-3 py-2 text-sm ${TONES.bad}`}>
          {messageOf(failure)}
        </p>
      ) : done ? (
        <p role="status" className={`rounded px-3 py-2 text-sm ${TONES.good}`}>
          {done}
        </p>
      ) : null}
      {snap && card?.of === `${snap.id}-${status}` ? (
        <img
          src={card.url}
          alt={`Report card for ${row.full_name}`}
          className="w-full max-w-2xl rounded border border-edge bg-white shadow-sm"
        />
      ) : null}
    </div>
  );
}
