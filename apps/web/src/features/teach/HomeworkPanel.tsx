import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createHomeworkTask,
  listHomeworkCompletions,
  listHomeworkTasks,
  recordHomeworkCompletions,
  type TeacherDailyViewResponse,
} from "./api";

export function HomeworkPanel({
  schoolId,
  dailyView,
}: {
  schoolId: string;
  dailyView: TeacherDailyViewResponse | undefined;
}) {
  const queryClient = useQueryClient();
  const classes = dailyView?.assigned_classes ?? [];
  const [sectionId, setSectionId] = useState("");
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [dueDate, setDueDate] = useState(() => new Date().toISOString().slice(0, 10));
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
          due_date: dueDate,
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
        <p className="rounded bg-[var(--error-bg)] px-3 py-2 text-xs text-rose-800">{error}</p>
      ) : null}
      {feedback ? (
        <p className="rounded bg-[var(--success-bg)] px-3 py-2 text-xs text-primary">{feedback}</p>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-3">
        <select
          value={sectionId}
          onChange={(e) => setSectionId(e.target.value)}
          className="rounded-md border border-edge px-3 py-1.5 text-sm"
        >
          <option value="">Select class...</option>
          {classes.map((c) => (
            <option key={c.section_id} value={c.section_id}>
              {c.class_name} - {c.section_name}
            </option>
          ))}
        </select>
        <input
          type="text"
          placeholder="Homework title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="rounded-md border border-edge px-3 py-1.5 text-sm"
        />
        <input
          type="date"
          value={dueDate}
          onChange={(e) => setDueDate(e.target.value)}
          className="rounded-md border border-edge px-3 py-1.5 text-sm"
        />
      </div>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          type="text"
          placeholder="Instructions..."
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          className="flex-1 rounded-md border border-edge px-3 py-1.5 text-sm"
        />
        <button
          type="button"
          disabled={!sectionId || !title.trim() || !instructions.trim() || publishMutation.isPending}
          onClick={() => publishMutation.mutate()}
          className="rounded-md bg-slate-900 px-4 py-1.5 text-xs font-medium text-white disabled:opacity-50"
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
                className={`w-full rounded-lg border px-3 py-2 text-left ${
                  selectedHwId === hw.id ? "border-slate-900 bg-surface-secondary" : "border-edge"
                }`}
              >
                <div className="font-semibold text-ink">
                  {hw.title} (Due {hw.due_date})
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
