import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createHomeworkTask,
  listHomeworkCompletions,
  listHomeworkTasks,
  recordHomeworkCompletions,
} from "./api";
import type { ClassChoice } from "./classChoices";

export function HomeworkPanel({
  schoolId,
  classes,
}: {
  schoolId: string;
  classes: ClassChoice[];
}) {
  const queryClient = useQueryClient();
  const [sectionId, setSectionId] = useState("");
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  // The school's own calendar day; toISOString would give yesterday early in the morning.
  const [startDate, setStartDate] = useState(() => new Date().toLocaleDateString("en-CA"));
  const [endDate, setEndDate] = useState(() => new Date().toLocaleDateString("en-CA"));
  const datesBackwards = Boolean(startDate && endDate && endDate < startDate);
  const [selectedHwId, setSelectedHwId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sectionId && classes.length > 0) {
      setSectionId(classes[0].section_id);
    }
  }, [sectionId, classes]);

  const homeworkQuery = useQuery({
    queryKey: ["teach", "homework", schoolId],
    queryFn: () => listHomeworkTasks(schoolId),
  });

  const completionsQuery = useQuery({
    queryKey: ["teach", "homework-completions", schoolId, selectedHwId],
    queryFn: () => listHomeworkCompletions(schoolId, selectedHwId!),
    enabled: Boolean(selectedHwId),
  });

  const publishMutation = useMutation({
    mutationFn: () =>
      createHomeworkTask(
        schoolId,
        {
          section_id: sectionId,
          title,
          instructions,
          starts_on: startDate,
          due_date: endDate,
          locale: "en",
          publish_now: true,
        },
        crypto.randomUUID()
      ),
    onSuccess: (hw) => {
      setTitle("");
      setInstructions("");
      setSelectedHwId(hw.id);
      setError(null);
      setFeedback(`Published homework to ${hw.frozen_recipient_count} enrolled pupil(s).`);
      void queryClient.invalidateQueries({ queryKey: ["teach", "homework", schoolId] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to publish homework"),
  });

  const markMutation = useMutation({
    mutationFn: (input: {
      enrolmentId: string;
      status: "unreviewed" | "completed" | "late" | "incomplete" | "exempt";
    }) =>
      recordHomeworkCompletions(schoolId, selectedHwId!, {
        items: [{ enrolment_id: input.enrolmentId, completion_status: input.status }],
      }),
    onSuccess: () => {
      setError(null);
      void queryClient.invalidateQueries({
        queryKey: ["teach", "homework-completions", schoolId, selectedHwId],
      });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Update failed"),
  });

  return (
    <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
      <div>
        <h2 className="text-base font-semibold text-ink">Homework Diary &amp; Completion</h2>
        <p className="text-xs text-ink-secondary">
          Publish tasks to frozen class rosters (including absent pupils) and track physical notebook outcomes.
        </p>
      </div>

      {error ? (
        <p className="rounded bg-[var(--error-bg)] px-3 py-2 text-xs text-status-error-text">{error}</p>
      ) : null}
      {feedback ? (
        <p className="rounded bg-[var(--success-bg)] px-3 py-2 text-xs text-primary">{feedback}</p>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <select
          aria-label="Homework section"
          value={sectionId}
          onChange={(e) => setSectionId(e.target.value)}
          className="min-w-0 self-end rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
        >
          <option value="">Select class...</option>
          {classes.map((c) => (
            <option key={c.section_id} value={c.section_id}>
              {c.label}
            </option>
          ))}
        </select>
        <input
          type="text"
          placeholder="Homework title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="min-w-0 self-end rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
        />
        <label className="space-y-1 text-xs font-medium text-ink-secondary">
          <span>Start date</span>
          <input
            type="date"
            value={startDate}
            onChange={(e) => {
              const next = e.target.value;
              setStartDate(next);
              if (next && endDate < next) setEndDate(next);
            }}
            className="block w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm text-ink"
          />
        </label>
        <label className="space-y-1 text-xs font-medium text-ink-secondary">
          <span>End date (due)</span>
          <input
            type="date"
            min={startDate}
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="block w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm text-ink"
          />
        </label>
      </div>
      {datesBackwards ? (
        <p role="alert" className="text-xs text-status-error-text">
          The end date must be on or after the start date.
        </p>
      ) : null}
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          type="text"
          placeholder="Instructions..."
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          className="flex-1 rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
        />
        <button
          type="button"
          disabled={
            !sectionId ||
            !title.trim() ||
            !instructions.trim() ||
            !startDate ||
            !endDate ||
            datesBackwards ||
            publishMutation.isPending
          }
          onClick={() => publishMutation.mutate()}
          className="rounded-[var(--radius-button)] bg-primary px-4 py-1.5 text-xs font-medium text-white disabled:opacity-50"
        >
          Publish Homework
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ul className="space-y-2 text-xs">
          {(homeworkQuery.data ?? []).map((hw) => (
            <li key={hw.id}>
              <button
                type="button"
                onClick={() => setSelectedHwId(hw.id)}
                className={`w-full rounded-[var(--radius-button)] border px-3 py-2 text-left ${
                  selectedHwId === hw.id ? "border-primary bg-surface-secondary" : "border-edge"
                }`}
              >
                <div className="font-semibold text-ink">
                  {hw.title}
                </div>
                <div className="text-ink-secondary">
                  {hw.starts_on ? `Starts ${hw.starts_on} • ` : ""}Due {hw.due_date}
                </div>
                <div className="text-ink-secondary">
                  {hw.status} • v{hw.version} • {hw.frozen_recipient_count} pupils
                </div>
              </button>
            </li>
          ))}
        </ul>

        <div className="space-y-2 text-xs">
          {!selectedHwId ? (
            <p className="text-ink-muted">Select a homework task to review notebook completion.</p>
          ) : (completionsQuery.data ?? []).length === 0 ? (
            <p className="text-ink-muted">No frozen recipients.</p>
          ) : (
            (completionsQuery.data ?? []).map((row) => (
              <div
                key={row.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge px-3 py-2"
              >
                <span>
                  #{row.roll_no} <strong>{row.student_name}</strong> ({row.completion_status})
                </span>
                <div className="flex gap-1">
                  {(["completed", "late", "incomplete", "exempt"] as const).map((st) => (
                    <button
                      key={st}
                      type="button"
                      onClick={() => markMutation.mutate({ enrolmentId: row.enrolment_id, status: st })}
                      className={`rounded px-2 py-0.5 capitalize ${
                        row.completion_status === st
                          ? "bg-primary text-white"
                          : "border border-edge text-ink-secondary"
                      }`}
                    >
                      {st}
                    </button>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </section>
  );
}
