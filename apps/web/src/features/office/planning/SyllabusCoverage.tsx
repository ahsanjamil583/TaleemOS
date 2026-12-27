import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { SyllabusTopicOut } from "../../../generated/schema";
import { createSyllabusTopic, deleteSyllabusTopic, updateSyllabusProgress } from "../api";
import { PercentBar } from "../family/shared";
import { overallCoverage, type Place } from "./plans";
import { CARD, FIELD, LABEL, PLAIN, PRIMARY, Problem } from "./ui";

export function SyllabusCoverage({
  schoolId, place, topics, canAdd, canUpdate,
}: {
  schoolId: string;
  place: Place;
  topics: SyllabusTopicOut[];
  canAdd: boolean;
  canUpdate: boolean;
}) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["planning", "syllabus", schoolId] });
  const [title, setTitle] = useState("");
  const [blank, setBlank] = useState(false);
  const add = useMutation({
    mutationFn: () => createSyllabusTopic(schoolId, { ...place, title: title.trim() }),
    onSuccess: () => {
      setTitle("");
      return refresh();
    },
  });
  const overall = overallCoverage(topics);

  return (
    <section aria-labelledby="syllabus-title" className={`space-y-4 ${CARD}`}>
      <h2 id="syllabus-title" className="text-base font-semibold text-ink">
        Syllabus coverage
      </h2>
      {topics.length ? (
        <PercentBar
          label="Overall progress"
          percent={overall}
          value={`${overall}%`}
          note={`Average of ${topics.length} ${topics.length > 1 ? "topics" : "topic"}, ${topics.filter((t) => t.coverage_percent === 100).length} fully covered`}
        />
      ) : (
        <p className="text-sm text-ink-secondary">No topics yet. Topics you add to a week appear here when you save.</p>
      )}
      <ul className="divide-y divide-edge">
        {topics.map((t) => (
          <TopicRow key={`${t.id}-${t.coverage_percent}`} schoolId={schoolId} topic={t} canUpdate={canUpdate} canDelete={canAdd} onSaved={refresh} />
        ))}
      </ul>
      {canAdd ? (
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            setBlank(title.trim().length < 2);
            if (title.trim().length >= 2) add.mutate();
          }}
          className="flex items-end gap-2 border-t border-edge pt-4"
        >
          <label className={`min-w-0 flex-1 ${LABEL}`}>
            New syllabus topic
            <input
              dir="auto"
              value={title}
              maxLength={160}
              aria-invalid={blank || add.isError ? true : undefined}
              onChange={(e) => {
                setTitle(e.target.value);
                setBlank(false);
                add.reset();
              }}
              className={FIELD}
            />
            {blank ? <Problem>Write the topic&apos;s title</Problem> : add.isError ? <Problem>{add.error.message}</Problem> : null}
          </label>
          <button type="submit" disabled={add.isPending} className={`shrink-0 self-start mt-5 ${PRIMARY}`}>
            Add to syllabus
          </button>
        </form>
      ) : null}
    </section>
  );
}

function TopicRow({
  schoolId, topic, canUpdate, canDelete, onSaved,
}: {
  schoolId: string;
  topic: SyllabusTopicOut;
  canUpdate: boolean;
  canDelete: boolean;
  onSaved: () => Promise<void>;
}) {
  const [value, setValue] = useState(String(topic.coverage_percent));
  const number = Number(value);
  const valid = value.trim() !== "" && Number.isInteger(number) && number >= 0 && number <= 100;
  const save = useMutation({ mutationFn: () => updateSyllabusProgress(schoolId, topic.id, number), onSuccess: onSaved });
  const drop = useMutation({ mutationFn: () => deleteSyllabusTopic(schoolId, topic.id), onSuccess: onSaved });
  const problem = !valid ? "Use a whole number from 0 to 100" : (save.error ?? drop.error)?.message;

  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <span dir="auto" className="min-w-40 flex-1 break-words text-sm font-medium text-ink">
          {topic.title}
        </span>
        <input
          type="range"
          min={0}
          max={100}
          step={5}
          disabled={!canUpdate}
          value={valid ? number : 0}
          aria-label={`${topic.title} coverage`}
          onChange={(e) => setValue(e.target.value)}
          className="w-36 accent-primary sm:w-48"
        />
        <label className="flex items-center gap-1 text-sm text-ink-secondary">
          <span className="sr-only">{topic.title} percent covered</span>
          <input
            type="number"
            min={0}
            max={100}
            disabled={!canUpdate}
            value={value}
            aria-invalid={valid ? undefined : true}
            onChange={(e) => setValue(e.target.value)}
            className={`${FIELD} mt-0 !w-20`}
          />
          %
        </label>
        {canUpdate ? (
          <button
            type="button"
            aria-label={`Save coverage of ${topic.title}`}
            disabled={!valid || number === topic.coverage_percent || save.isPending}
            onClick={() => save.mutate()}
            className={PLAIN}
          >
            Save
          </button>
        ) : null}
        {canDelete ? (
          <button
            type="button"
            aria-label={`Delete topic ${topic.title}`}
            disabled={drop.isPending}
            onClick={() => {
              if (window.confirm(`Delete "${topic.title}" from the syllabus?`)) drop.mutate();
            }}
            className={PLAIN}
          >
            Delete
          </button>
        ) : null}
      </div>
      {problem ? <Problem>{problem}</Problem> : null}
    </li>
  );
}
