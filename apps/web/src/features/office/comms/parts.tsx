import { useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "../../../shared/ui";
import { fetchSchoolCampuses } from "../../auth/api";
import { getSetupState } from "../../setup/api";
import { FIELD, messageOf } from "../approvalAreas";
import { Field } from "../Field";
import type { AttachmentOut } from "./api";

export interface TabProps {
  schoolId: string;
  /** May plan and publish. Everyone else on the staff reads. */
  writes: boolean;
  say: (text: string, ok?: boolean) => void;
}

/** Runs a change, says how it went, and reloads this page's lists. */
export function useChange<T, R>(
  say: TabProps["say"],
  run: (input: T) => Promise<R>,
  done: (result: R, input: T) => string
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: (result, input) => say(done(result, input)),
    onError: (err) => say(messageOf(err), false),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["comm"] }),
  });
}

/** Asks once more before something that cannot be taken back. */
export function Confirm({
  children,
  question,
  busy,
  onYes,
}: {
  children: ReactNode;
  question: string;
  busy?: boolean;
  onYes: () => void;
}) {
  const [asked, setAsked] = useState(false);
  if (!asked) {
    return (
      <Button variant="outline" size="sm" disabled={busy} onClick={() => setAsked(true)}>
        {children}
      </Button>
    );
  }
  return (
    <span className="flex flex-wrap items-center gap-2 text-sm text-ink">
      {question}
      <Button variant="danger" size="sm" disabled={busy} onClick={() => { setAsked(false); onYes(); }}>Yes</Button>
      <Button variant="secondary" size="sm" onClick={() => setAsked(false)}>No</Button>
    </span>
  );
}

export function usePlaces(schoolId: string) {
  const setup = useQuery({ queryKey: ["setup", schoolId], queryFn: () => getSetupState(schoolId) });
  const campuses = useQuery({ queryKey: ["school", schoolId, "campuses"], queryFn: () => fetchSchoolCampuses(schoolId) });
  const classes = [...(setup.data?.classes ?? [])]
    .sort((a, b) => a.sort_order - b.sort_order)
    .map((level) => ({
      ...level,
      sections: (setup.data?.sections ?? []).filter((s) => s.class_level_id === level.id),
    }))
    .filter((level) => level.sections.length > 0);
  return { classes, campuses: campuses.data ?? [], loading: setup.isLoading };
}

/** Tick the classes something is for. */
export function ClassPicker({
  schoolId,
  value,
  onChange,
}: {
  schoolId: string;
  value: string[];
  onChange: (ids: string[]) => void;
}) {
  const { classes, loading } = usePlaces(schoolId);
  const all = classes.flatMap((c) => c.sections.map((s) => s.id));
  return (
    <fieldset className="rounded-[var(--radius-input)] border border-edge p-3">
      <legend className="px-1 text-xs font-medium text-ink-secondary">Classes ({value.length} chosen)</legend>
      {loading ? <p className="text-sm text-ink-secondary">Loading classes…</p> : null}
      {!loading && !all.length ? <p className="text-sm text-ink-secondary">Add classes in Guided Setup first.</p> : null}
      {all.length > 1 ? (
        <Button variant="ghost" size="sm" onClick={() => onChange(value.length === all.length ? [] : all)}>
          {value.length === all.length ? "Choose none" : "Choose all"}
        </Button>
      ) : null}
      <div className="grid max-h-48 gap-x-4 gap-y-1 overflow-y-auto sm:grid-cols-2">
        {classes.flatMap((level) =>
          level.sections.map((s) => (
            <label key={s.id} className="flex min-h-8 items-center gap-2 text-sm text-ink">
              <input
                type="checkbox"
                className="h-4 w-4 accent-[var(--primary)]"
                checked={value.includes(s.id)}
                onChange={(e) => onChange(e.target.checked ? [...value, s.id] : value.filter((id) => id !== s.id))}
              />
              {level.name} - {s.name}
            </label>
          ))
        )}
      </div>
    </fieldset>
  );
}

export type Audience = "everyone" | "parents" | "staff" | "teachers";
export interface Target {
  audience: Audience;
  campus_id: string | null;
  section_ids: string[];
}
type Reach = "school" | "campus" | "classes";

export const reachOf = (to: Target): Reach => (to.section_ids.length ? "classes" : to.campus_id ? "campus" : "school");
/** False while "one campus" or "some classes" was picked without saying which. */
export const targetReady = (reach: Reach, to: Target) => reach === "school" || reachOf(to) === reach;

/** Which people, and for the whole school, one campus or some classes. */
export function AudiencePicker({
  schoolId,
  value,
  reach,
  fixedAudience = false,
  onChange,
}: {
  schoolId: string;
  value: Target;
  reach: Reach;
  fixedAudience?: boolean;
  onChange: (value: Target, reach: Reach) => void;
}) {
  const { campuses } = usePlaces(schoolId);
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Who is it for?" hint={fixedAudience ? "A holiday is always for everyone." : undefined}>
          <select
            className={FIELD}
            disabled={fixedAudience}
            value={fixedAudience ? "everyone" : value.audience}
            onChange={(e) => onChange({ ...value, audience: e.target.value as Audience }, reach)}
          >
            <option value="everyone">Parents and staff</option>
            <option value="parents">Parents only</option>
            <option value="staff">All staff only</option>
            <option value="teachers">Teachers only</option>
          </select>
        </Field>
        <Field label="Where?">
          <select
            className={FIELD}
            value={reach}
            onChange={(e) => {
              const next = e.target.value as Reach;
              const campus_id = next === "campus" ? (campuses[0]?.id ?? null) : null;
              onChange({ ...value, campus_id, section_ids: [] }, next);
            }}
          >
            <option value="school">Whole school</option>
            {campuses.length > 1 || reach === "campus" ? <option value="campus">One campus</option> : null}
            <option value="classes">Chosen classes</option>
          </select>
        </Field>
      </div>
      {reach === "campus" ? (
        <Field label="Campus">
          <select
            className={FIELD}
            value={value.campus_id ?? ""}
            onChange={(e) => onChange({ ...value, campus_id: e.target.value }, reach)}
          >
            {campuses.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </Field>
      ) : null}
      {reach === "classes" ? (
        <ClassPicker
          schoolId={schoolId}
          value={value.section_ids}
          onChange={(section_ids) => onChange({ ...value, section_ids }, reach)}
        />
      ) : null}
    </div>
  );
}

const size = (bytes: number) => (bytes < 1_000_000 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`);

export function AttachmentList({
  files,
  label,
  onOpen,
}: {
  files: AttachmentOut[];
  label: string;
  onOpen: (file: AttachmentOut) => void;
}) {
  if (!files.length) return null;
  return (
    <ul aria-label={label} className="mt-3 flex flex-wrap gap-2">
      {files.map((f) => (
        <li key={f.id} className="min-w-0">
          <button
            type="button"
            onClick={() => onOpen(f)}
            className="min-h-9 max-w-full break-all rounded-[var(--radius-input)] border border-edge bg-white px-3 py-1.5 text-start text-xs font-semibold text-primary hover:bg-surface-secondary"
          >
            {f.name} <span className="font-normal text-ink-secondary">({size(f.size_bytes)})</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** Loading, failure and nothing-yet, the same in every tab. */
export function Listed<T>({
  query,
  empty,
  children,
}: {
  query: { data?: T[]; error: unknown; isLoading: boolean };
  empty: ReactNode;
  children: (rows: T[]) => ReactNode;
}) {
  if (query.data) return <>{query.data.length ? children(query.data) : empty}</>;
  if (query.error) return <p role="alert" className="text-sm text-status-error-text">{messageOf(query.error)}</p>;
  return <p role="status" className="text-sm text-ink-secondary">Loading…</p>;
}

// Short enough to stay clear of the top bar.
export const DIALOG = "max-h-[82vh] max-w-2xl! overflow-y-auto";
export const CARD = "rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-card-sm";
export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
