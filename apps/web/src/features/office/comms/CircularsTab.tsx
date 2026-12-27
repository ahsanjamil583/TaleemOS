import { useCallback, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button, EmptyState, Modal, StatusBadge, type StatusTone } from "../../../shared/ui";
import { uploadSchoolFile } from "../api";
import { FIELD, messageOf } from "../approvalAreas";
import { Field } from "../Field";
import { fileToBase64 } from "../fileToBase64";
import {
  acknowledgeCircular,
  createCircular,
  listCircularRecipients,
  listCirculars,
  remindCircular,
  saveAttachment,
  updateCircular,
  withdrawCircular,
  type AttachmentOut,
  type CircularCreateRequest,
  type CircularSummary,
} from "./api";
import { AttachmentList, AudiencePicker, CARD, Confirm, DIALOG, Listed, count, reachOf, targetReady, useChange, type TabProps, type Target } from "./parts";

const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
/** For a date-and-time field, which works in the reader's own time. */
const forField = (iso: string) => new Date(Date.parse(iso) - new Date(iso).getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
const isAhead = (time: string) => Date.parse(time) > Date.now();
const MOST_FILES = 5;

type State = "live" | "scheduled" | "draft" | "pending_approval" | "rejected" | "cancelled";
const STATES: Record<State, [string, StatusTone]> = {
  live: ["Published", "success"],
  scheduled: ["Scheduled", "info"],
  draft: ["Draft", "neutral"],
  pending_approval: ["Waiting for approval", "warning"],
  rejected: ["Not approved", "error"],
  cancelled: ["Withdrawn", "neutral"],
};
const stateOf = (c: CircularSummary): State =>
  c.status === "published" ? (c.scheduled ? "scheduled" : "live") : (c.status as State);

function CircularForm({ schoolId, circular, busy, onSave }: {
  schoolId: string;
  circular: CircularSummary | null;
  busy: boolean;
  onSave: (body: CircularCreateRequest) => void;
}) {
  const live = circular ? stateOf(circular) === "live" : false;
  const [title, setTitle] = useState(circular?.title ?? "");
  const [body, setBody] = useState(circular?.body ?? "");
  const [locale, setLocale] = useState<"en" | "ur">((circular?.locale as "en" | "ur") ?? "en");
  const [priority, setPriority] = useState<CircularSummary["priority"]>(circular?.priority ?? "normal");
  const [confirm, setConfirm] = useState(circular?.requires_acknowledgement ?? true);
  const [files, setFiles] = useState<AttachmentOut[]>(circular?.attachments ?? []);
  const [uploading, setUploading] = useState(false);
  const [problem, setProblem] = useState("");
  const [later, setLater] = useState(circular && !live && circular.published_at ? forField(circular.published_at) : "");
  const [timing, setTiming] = useState<"now" | "later">(later ? "later" : "now");
  const [target, setTarget] = useState<Target>({
    audience: circular?.audience ?? "everyone", campus_id: circular?.campus_id ?? null,
    section_ids: circular?.section_ids ?? [],
  });
  const [reach, setReach] = useState(reachOf(target));

  async function add(list: FileList | null) {
    setProblem("");
    const chosen = [...(list ?? [])];
    if (files.length + chosen.length > MOST_FILES) return setProblem(`Attach at most ${MOST_FILES} files.`);
    setUploading(true);
    try {
      for (const file of chosen) {
        const saved = await uploadSchoolFile(schoolId, {
          filename: file.name, content_type: file.type || "application/pdf", content_base64: await fileToBase64(file),
        });
        if (saved.rejection_reason) throw new Error(`${file.name} was refused`);
        const { id, original_filename: name, size_bytes, detected_content_type: content_type } = saved;
        setFiles((f) => [...f, { id, name, size_bytes, content_type }]);
      }
    } catch (err) {
      setProblem(`${messageOf(err)}. PDF, JPG and PNG files up to 5 MB can be attached.`);
    } finally {
      setUploading(false);
    }
  }

  const past = timing === "later" && Boolean(later) && !isAhead(later);
  const ready =
    title.trim().length > 1 && body.trim().length > 1 && targetReady(reach, target) && !uploading && !busy &&
    (timing === "now" || Boolean(later));
  const save = (draft: boolean) =>
    onSave({
      ...target, title: title.trim(), body: body.trim(), locale, priority, requires_acknowledgement: confirm,
      attachment_ids: files.map((f) => f.id), draft,
      publish_at: timing === "later" && later ? new Date(later).toISOString() : null,
    });

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save(false);
      }}
    >
      {live ? (
        <p className="rounded bg-status-warning-bg px-3 py-2 text-sm text-status-warning-text">
          People already have this circular. After a change they are told, and asked to confirm it again.
        </p>
      ) : null}
      <Field label="Title">
        <input className={FIELD} required minLength={2} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
      </Field>
      <Field label="Message">
        <textarea dir="auto" rows={6} required minLength={2} maxLength={4000} className={FIELD} value={body} onChange={(e) => setBody(e.target.value)} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Priority">
          <select className={FIELD} value={priority} onChange={(e) => setPriority(e.target.value as CircularSummary["priority"])}>
            <option value="normal">Normal</option>
            <option value="important">Important</option>
            <option value="urgent">Urgent</option>
          </select>
        </Field>
        <Field label="Language of the message">
          <select className={FIELD} value={locale} onChange={(e) => setLocale(e.target.value as "en" | "ur")}>
            <option value="en">English</option>
            <option value="ur">Urdu</option>
          </select>
        </Field>
      </div>
      <AudiencePicker
        schoolId={schoolId}
        value={target}
        reach={reach}
        onChange={(value, next) => {
          setTarget(value);
          setReach(next);
        }}
      />
      <div className="space-y-2">
        <Field label="Attach files (optional)" hint="PDF, JPG or PNG, up to 5 files of 5 MB each.">
          <input
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg"
            disabled={uploading}
            className="text-sm text-ink"
            onChange={(e) => {
              const input = e.target;
              void add(input.files).then(() => (input.value = ""));
            }}
          />
        </Field>
        {uploading ? <p role="status" className="text-sm text-ink-secondary">Uploading…</p> : null}
        {problem ? <p role="alert" className="text-sm text-status-error-text">{problem}</p> : null}
        {files.map((f) => (
          <div key={f.id} className="flex items-center justify-between gap-3 rounded bg-surface-secondary px-3 py-2 text-sm">
            <span className="min-w-0 break-all">{f.name}</span>
            <Button variant="ghost" size="sm" aria-label={`Remove ${f.name}`} onClick={() => setFiles(files.filter((x) => x !== f))}>
              Remove
            </Button>
          </div>
        ))}
      </div>
      <label className="flex min-h-8 items-center gap-2 text-sm text-ink">
        <input type="checkbox" className="h-4 w-4" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
        Ask people to confirm that they have read it
      </label>
      {live ? null : (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="When?">
            <select className={FIELD} value={timing} onChange={(e) => setTiming(e.target.value as "now" | "later")}>
              <option value="now">As soon as I publish it</option>
              <option value="later">At a later time</option>
            </select>
          </Field>
          {timing === "later" ? (
            <Field label="Show it from" hint={past ? "This time has passed, so it is shown at once." : undefined}>
              <input type="datetime-local" required className={FIELD} value={later} onChange={(e) => setLater(e.target.value)} />
            </Field>
          ) : null}
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!ready}>
          {busy ? "Saving…" : live ? "Save changes" : timing === "later" ? "Schedule" : "Publish"}
        </Button>
        {circular && circular.status === "published" ? null : (
          <Button variant="secondary" disabled={!ready} onClick={() => save(true)}>Save as draft</Button>
        )}
      </div>
    </form>
  );
}

function Recipients({ schoolId, circular, say }: { schoolId: string; circular: CircularSummary; say: TabProps["say"] }) {
  const people = useQuery({
    queryKey: ["comm", "circular-recipients", schoolId, circular.id],
    queryFn: () => listCircularRecipients(schoolId, circular.id),
  });
  const remind = useChange(
    say,
    () => remindCircular(schoolId, circular.id),
    (r) => (r.reminded ? `A reminder was sent to ${count(r.reminded, "person", "people")}.` : "Nobody is left to remind.")
  );
  const waiting = people.data?.filter((p) => !p.acknowledged_at).length ?? 0;
  const asks = circular.requires_acknowledgement && stateOf(circular) === "live";
  return (
    <div className="space-y-4">
      <Listed query={people} empty={<EmptyState title="Nobody yet" description="No verified parent or staff login is in this group." />}>
        {(rows) => (
          <>
            {asks ? (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-ink-secondary">
                  {rows.length - waiting} of {rows.length} confirmed, {waiting} not yet.
                </p>
                {waiting ? (
                  <Button size="sm" disabled={remind.isPending} onClick={() => remind.mutate(undefined)}>
                    Remind the {waiting} not yet confirmed
                  </Button>
                ) : null}
              </div>
            ) : null}
            <ul className="divide-y divide-edge">
              {rows.map((p, i) => (
                <li key={i} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                  <span className="min-w-0">
                    <strong className="font-medium text-ink">{p.name}</strong>
                    <span className="block text-xs text-ink-secondary">
                      {p.kind === "parent" ? `Parent of ${p.detail}` : p.detail}
                      {p.has_login ? "" : " • has not joined the portal yet"}
                    </span>
                  </span>
                  {asks ? (
                    <StatusBadge tone={p.acknowledged_at ? "success" : "warning"}>
                      {p.acknowledged_at ? `Confirmed ${when(p.acknowledged_at)}` : "Not yet"}
                    </StatusBadge>
                  ) : null}
                </li>
              ))}
            </ul>
          </>
        )}
      </Listed>
    </div>
  );
}

function CircularCard({ c, schoolId, say, onEdit, onPeople }: {
  c: CircularSummary;
  schoolId: string;
  say: TabProps["say"];
  onEdit: () => void;
  onPeople: () => void;
}) {
  const read = useChange(say, () => acknowledgeCircular(schoolId, c.id), () => "Thank you. The school can see that you have read it.");
  const withdraw = useChange(say, () => withdrawCircular(schoolId, c.id), () => "The circular was withdrawn.");
  const publish = useChange(
    say,
    () => updateCircular(schoolId, c.id, { draft: false }),
    (r) => published(r)
  );
  const state = stateOf(c);
  const [label, tone] = STATES[state];
  const total = c.recipient_count ?? 0;
  const done = c.acknowledgement_count ?? 0;
  return (
    <li className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 dir="auto" className="min-w-0 break-words text-base font-semibold text-ink">{c.title}</h3>
        <span className="flex flex-wrap gap-2">
          {c.priority !== "normal" ? (
            <StatusBadge tone={c.priority === "urgent" ? "error" : "warning"}>{c.priority === "urgent" ? "Urgent" : "Important"}</StatusBadge>
          ) : null}
          {c.can_manage || state !== "live" ? <StatusBadge tone={tone}>{label}</StatusBadge> : null}
        </span>
      </div>
      <p className="mt-1 text-xs text-ink-secondary">
        {c.goes_to}
        {c.published_at ? ` • ${state === "scheduled" ? "to be shown from" : ""} ${when(c.published_at)}` : ""}
        {c.version > 1 ? ` • changed ${count(c.version - 1, "time")}` : ""}
      </p>
      <p dir="auto" className="mt-3 whitespace-pre-line break-words text-sm text-ink">{c.body}</p>
      <AttachmentList
        files={c.attachments}
        label="Attached files"
        onOpen={(f) => saveAttachment(schoolId, c.id, f).catch((err) => say(messageOf(err), false))}
      />
      {c.change_waiting ? (
        <p className="mt-3 text-sm text-status-warning-text">A change is waiting for approval. People still see this wording.</p>
      ) : null}
      {state === "rejected" ? (
        <p className="mt-3 text-sm text-status-error-text">The reason is on the Approvals page. Edit it to send it again.</p>
      ) : null}
      {c.can_manage && c.requires_acknowledgement && state === "live" ? (
        <div className="mt-4">
          <div className="h-2 overflow-hidden rounded-full bg-surface-secondary">
            <div className="h-full rounded-full bg-primary" style={{ width: `${total ? Math.round((done / total) * 100) : 0}%` }} />
          </div>
          <p className="mt-1 text-xs text-ink-secondary">{done} of {total} confirmed</p>
        </div>
      ) : null}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {c.for_me && c.requires_acknowledgement ? (
          c.acknowledged_by_me ? (
            <StatusBadge tone="success">You confirmed this</StatusBadge>
          ) : (
            <Button size="sm" disabled={read.isPending} onClick={() => read.mutate(undefined)}>I have read this</Button>
          )
        ) : null}
        {c.can_manage && state !== "cancelled" ? (
          <>
            {state === "draft" ? (
              <Button size="sm" disabled={publish.isPending} onClick={() => publish.mutate(undefined)}>
                {c.published_at && isAhead(c.published_at) ? "Schedule" : "Publish"}
              </Button>
            ) : null}
            <Button variant="secondary" size="sm" onClick={onPeople}>
              {state === "live" ? `See who (${total})` : `Who gets it (${total})`}
            </Button>
            {c.change_waiting ? null : <Button variant="outline" size="sm" onClick={onEdit}>Edit</Button>}
            <Confirm question={state === "draft" ? "Discard this draft?" : "Take it away from everyone?"} busy={withdraw.isPending} onYes={() => withdraw.mutate(undefined)}>
              {state === "draft" ? "Discard" : "Withdraw"}
            </Confirm>
          </>
        ) : null}
      </div>
    </li>
  );
}

function published(c: CircularSummary): string {
  if (c.change_waiting) return "The change was sent for approval. People see the old wording until then.";
  if (c.status === "pending_approval") return "Sent for approval. People see it once it is approved.";
  if (c.status === "draft") return "Saved as a draft. Nobody else can see it.";
  if (c.scheduled) return `It will be shown from ${when(c.published_at!)}.`;
  return `Published to ${count(c.recipient_count ?? 0, "person", "people")}.`;
}

export function CircularsTab({ schoolId, writes, say }: TabProps) {
  const [show, setShow] = useState<State | "">("");
  const [editing, setEditing] = useState<CircularSummary | "new" | null>(null);
  const [people, setPeople] = useState<CircularSummary | null>(null);
  const circulars = useQuery({ queryKey: ["comm", "circulars", schoolId], queryFn: () => listCirculars(schoolId) });
  const open = editing === "new" ? null : editing;
  const closeForm = useCallback(() => setEditing(null), []);
  const closePeople = useCallback(() => setPeople(null), []);
  const save = useChange(
    say,
    (body: CircularCreateRequest) => (open ? updateCircular(schoolId, open.id, body) : createCircular(schoolId, body)),
    (c) => {
      setEditing(null);
      return published(c);
    }
  );
  const shown = (rows: CircularSummary[]) =>
    rows.filter((c) => (show ? stateOf(c) === show : stateOf(c) !== "cancelled"));
  return (
    <section aria-label="Circulars" className="space-y-4">
      {writes ? (
        <div className="flex flex-wrap items-end justify-between gap-3">
          <Field label="Show" className="w-48">
            <select className={FIELD} value={show} onChange={(e) => setShow(e.target.value as State | "")}>
              <option value="">All in use</option>
              {Object.entries(STATES).map(([key, [name]]) => (
                <option key={key} value={key}>{name}</option>
              ))}
            </select>
          </Field>
          <Button onClick={() => setEditing("new")}>Write a circular</Button>
        </div>
      ) : null}
      <Listed query={circulars} empty={<EmptyState title="No circulars yet" />}>
        {(rows) =>
          shown(rows).length ? (
            <ul className="space-y-4">
              {shown(rows).map((c) => (
                <CircularCard key={c.id} c={c} schoolId={schoolId} say={say} onEdit={() => setEditing(c)} onPeople={() => setPeople(c)} />
              ))}
            </ul>
          ) : (
            <EmptyState title="Nothing here" />
          )
        }
      </Listed>
      <Modal open={editing !== null} onClose={closeForm} title={open ? "Edit circular" : "Write a circular"} className={DIALOG}>
        <CircularForm key={open?.id ?? "new"} schoolId={schoolId} circular={open} busy={save.isPending} onSave={(body) => save.mutate(body)} />
      </Modal>
      <Modal open={people !== null} onClose={closePeople} title={people?.title ?? ""} className={DIALOG}>
        {people ? <Recipients schoolId={schoolId} circular={people} say={say} /> : null}
      </Modal>
    </section>
  );
}
