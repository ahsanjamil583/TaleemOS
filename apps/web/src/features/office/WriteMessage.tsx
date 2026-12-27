import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getSetupState } from "../setup/api";
import { Field } from "./Field";
import {
  countMessageRecipients,
  listMessageTemplates,
  listStaffRecipients,
  listSentMessages,
  listStudents,
  retryMessageEmails,
  sendMessage,
  type SendMessageRequest,
  upsertMessageTemplate,
  type MessageTemplateSummary,
} from "./api";

const INPUT = "w-full rounded-[var(--radius-input)] border border-edge bg-white px-3 py-2 text-sm font-normal text-ink";
const SMALL = "rounded border border-edge bg-white px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:bg-surface-secondary disabled:opacity-50";
type Audience = SendMessageRequest["audience"];
/** Optional words, replaced with the real value for each person. */
const FILL_INS: [string, string][] = [
  ["student_name", "Student name"],
  ["school_name", "School name"],
  ["date", "Today's date"],
];
const parents = (n: number) => `${n} parent${n === 1 ? "" : "s"}`;
const people = (to: { parents: number; staff: number }) =>
  [to.parents ? parents(to.parents) : "", to.staff ? `${to.staff} staff member${to.staff === 1 ? "" : "s"}` : ""].filter(Boolean).join(" and ");
const when = (iso: string) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });

export function WriteMessage({ schoolId }: { schoolId: string }) {
  const queryClient = useQueryClient();
  const [audience, setAudience] = useState<Audience>("everyone");
  const [sectionId, setSectionId] = useState("");
  const [search, setSearch] = useState("");
  const [studentId, setStudentId] = useState("");
  const [memberId, setMemberId] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [byEmail, setByEmail] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [opened, setOpened] = useState<MessageTemplateSummary | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const fail = (err: unknown) => setNote({ ok: false, text: err instanceof Error ? err.message : "That did not work" });

  const setupQuery = useQuery({ queryKey: ["setup", schoolId], queryFn: () => getSetupState(schoolId) });
  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId, search],
    queryFn: () => listStudents(schoolId, search),
    enabled: audience === "student",
  });
  const staffQuery = useQuery({
    queryKey: ["office", "staff-recipients", schoolId],
    queryFn: () => listStaffRecipients(schoolId),
    enabled: audience === "staff_member",
  });
  const to = {
    audience,
    ...(audience === "section" ? { section_id: sectionId } : {}),
    ...(audience === "student" ? { student_id: studentId } : {}),
    ...(audience === "staff_member" ? { membership_id: memberId } : {}),
  };
  const picked = { section: sectionId, student: studentId, staff_member: memberId } as Partial<Record<Audience, string>>;
  const chosen = picked[audience] !== "";
  const staffOnly = audience === "staff" || audience === "teachers" || audience === "staff_member";
  const countQuery = useQuery({
    queryKey: ["office", "message-recipients", schoolId, to],
    queryFn: () => countMessageRecipients(schoolId, to),
    enabled: chosen,
  });
  const count = chosen ? countQuery.data : undefined;
  const sentQuery = useQuery({
    queryKey: ["office", "sent-messages", schoolId],
    queryFn: () => listSentMessages(schoolId),
    refetchInterval: (query) => (query.state.data?.some((m) => m.emails_waiting > 0 && !m.emails_can_retry) ? 3000 : false),
  });
  const savedQuery = useQuery({
    queryKey: ["office", "notification-templates", schoolId],
    queryFn: () => listMessageTemplates(schoolId),
  });
  const refreshSent = () => queryClient.invalidateQueries({ queryKey: ["office", "sent-messages", schoolId] });

  const sendMut = useMutation({
    mutationFn: () => sendMessage(schoolId, { ...to, subject: subject.trim() || null, body, by_email: byEmail }),
    onSuccess: (m) => {
      setNote({
        ok: true,
        text: `Sent to ${people(m)}.${m.emails_waiting ? ` ${m.emails_waiting} email(s) are being sent now; see the result under Sent messages.` : ""}`,
      });
      setSubject("");
      setBody("");
      setOpened(null);
      void refreshSent();
    },
    onError: fail,
  });
  const retryMut = useMutation({
    mutationFn: (id: string) => retryMessageEmails(schoolId, id),
    onSuccess: () => {
      setNote({ ok: true, text: "Sending the failed emails again." });
      void refreshSent();
    },
    onError: fail,
  });
  const saveMut = useMutation({
    mutationFn: () => {
      const name = saveName.trim();
      const same = opened?.template_key === name ? opened : null;
      return upsertMessageTemplate(schoolId, {
        template_key: name,
        // Saving under the same name changes that message instead of adding another.
        locale: same?.locale ?? "en",
        channel: same?.channel ?? "portal",
        subject: subject.trim() || null,
        body,
        required_placeholders: [],
        conceal_sensitive: false,
      });
    },
    onSuccess: (tpl) => {
      setNote({ ok: true, text: `Saved as "${tpl.template_key}". It has not been sent.` });
      setSaveName("");
      void queryClient.invalidateQueries({ queryKey: ["office", "notification-templates", schoolId] });
    },
    onError: fail,
  });

  return (
    <>
      {note ? (
        <p
          role={note.ok ? "status" : "alert"}
          className={`rounded-[var(--radius-button)] border px-4 py-3 text-sm ${
            note.ok
              ? "border-light-sage bg-status-success-bg text-status-success-text"
              : "border-status-error bg-status-error-bg text-status-error-text"
          }`}
        >
          {note.text}
        </p>
      ) : null}

      <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-ink">Write a message</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Field label="Send to">
            <select value={audience} onChange={(e) => setAudience(e.target.value as Audience)} className={INPUT}>
              <option value="everyone">Everyone (parents and staff)</option>
              <optgroup label="Parents">
                <option value="all">All parents</option>
                <option value="section">Parents of one class</option>
                <option value="student">Parents of one student</option>
              </optgroup>
              <optgroup label="Staff">
                <option value="staff">All staff</option>
                <option value="teachers">All teachers</option>
                <option value="staff_member">One staff member</option>
              </optgroup>
            </select>
          </Field>
          {audience === "section" ? (
            <Field label="Class">
              <select value={sectionId} onChange={(e) => setSectionId(e.target.value)} className={INPUT}>
                <option value="">Select class...</option>
                {(setupQuery.data?.sections ?? []).map((sec) => (
                  <option key={sec.id} value={sec.id}>
                    {sec.name} ({sec.code})
                  </option>
                ))}
              </select>
            </Field>
          ) : null}
          {audience === "student" ? (
            <>
              <Field label="Find student">
                <input
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setStudentId("");
                  }}
                  placeholder="Name or admission no."
                  className={INPUT}
                />
              </Field>
              <Field label="Student">
                <select value={studentId} onChange={(e) => setStudentId(e.target.value)} className={INPUT}>
                  <option value="">Select student...</option>
                  {(studentsQuery.data?.items ?? []).map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.full_name} ({st.admission_no})
                    </option>
                  ))}
                </select>
              </Field>
            </>
          ) : null}
          {audience === "staff_member" ? (
            <Field label="Staff member">
              <select value={memberId} onChange={(e) => setMemberId(e.target.value)} className={INPUT}>
                <option value="">Select staff member...</option>
                {(staffQuery.data ?? []).map((p) => (
                  <option key={p.membership_id} value={p.membership_id}>
                    {p.full_name}{p.job ? ` (${p.job})` : ""}
                  </option>
                ))}
              </select>
            </Field>
          ) : null}
        </div>
        <Field label="Subject (optional)">
          <input dir="auto" value={subject} maxLength={200} onChange={(e) => setSubject(e.target.value)} className={INPUT} />
        </Field>
        <Field label="Message">
          <textarea
            dir="auto"
            rows={6}
            value={body}
            maxLength={10000}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Write anything you want, in English or Urdu."
            className={INPUT}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-2 text-xs text-ink-secondary">
          <span>Optional, filled in for you:</span>
          {FILL_INS.filter(([name]) => name !== "student_name" || !(staffOnly || audience === "everyone")).map(([name, label]) => (
            <button
              key={name}
              type="button"
              onClick={() => setBody((text) => `${text}${text && !/\s$/.test(text) ? " " : ""}{${name}}`)}
              className={SMALL}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="space-y-2 border-t border-edge pt-4 text-sm text-ink-secondary">
          <p>
            {staffOnly
              ? "Staff read it in My Messages when they sign in."
              : audience === "everyone"
                ? "Parents read it in the parent portal. Staff read it in My Messages."
                : "Always shown in the parent portal."}
          </p>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={byEmail}
              disabled={count ? !count.email_available : false}
              onChange={(e) => setByEmail(e.target.checked)}
            />
            Also send by email
          </label>
          <p className="text-xs text-ink-muted">SMS and WhatsApp are not connected yet, so messages cannot go there.</p>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="min-w-0 text-sm text-ink-secondary">
            {countQuery.isError ? (
              <span className="text-status-error-text">Could not count the people. Refresh the page.</span>
            ) : !count ? (
              chosen ? "Counting..." : "Choose who to send it to."
            ) : !people(count) ? (
              <span className="text-status-warning-text">
                {staffOnly
                  ? "No one here to send to yet. Invite staff first, so that they have a login."
                  : "No verified parent is linked here yet. Link and verify one on the Guardians page."}
              </span>
            ) : (
              <>
                Goes to <strong className="text-ink">{people(count)}</strong>.
                {count.parents
                  ? ` ${parents(count.with_login)} can open the parent portal now${count.with_login < count.parents ? "; the others will see it after they join" : ""}.`
                  : ""}
                {byEmail ? ` ${count.with_email} will get an email.` : ""}
              </>
            )}
          </p>
          <button
            type="button"
            disabled={!body.trim() || !count || !people(count) || sendMut.isPending}
            onClick={() => sendMut.mutate()}
            className="rounded-[var(--radius-button)] bg-primary px-5 py-2 text-sm font-medium text-white hover:bg-primary-hover disabled:opacity-50"
          >
            {sendMut.isPending ? "Sending..." : "Send message"}
          </button>
        </div>
      </section>

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <section className="min-w-0 space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Sent messages</h2>
          {(sentQuery.data ?? []).map((m) => (
            <details key={m.id} className="rounded-[var(--radius-input)] bg-surface-secondary px-3 py-2 text-sm">
              <summary className="cursor-pointer break-words">
                <span dir="auto" className="font-medium text-ink">{m.subject ?? m.body.slice(0, 60)}</span>
                <span className="block text-xs text-ink-secondary">
                  {when(m.sent_at)} • {m.sent_to} • {people(m)}
                  {m.staff ? ` • Read by ${m.staff_read} of ${m.staff} staff` : ""}
                  {m.by_email ? ` • Emails: ${m.emails_sent} sent` : ""}
                  {m.emails_waiting ? `, ${m.emails_waiting} waiting` : ""}
                  {m.emails_failed ? `, ${m.emails_failed} failed` : ""}
                </span>
              </summary>
              <p dir="auto" className="mt-2 whitespace-pre-line break-words text-ink-secondary">{m.body}</p>
              {m.emails_can_retry ? (
                <button type="button" disabled={retryMut.isPending} onClick={() => retryMut.mutate(m.id)} className={`${SMALL} mt-2`}>
                  Send failed emails again
                </button>
              ) : null}
            </details>
          ))}
          {sentQuery.data?.length === 0 ? <p className="text-sm text-ink-muted">Nothing sent yet.</p> : null}
        </section>

        <section className="min-w-0 space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Saved messages</h2>
          <p className="text-xs text-ink-secondary">Keep a message you send often. Press Use to put it in the box above.</p>
          <div className="flex items-end gap-2">
            <Field label="Save the message above as" className="flex-1">
              <input
                value={saveName}
                maxLength={64}
                onChange={(e) => setSaveName(e.target.value)}
                placeholder="For example: Fee reminder"
                className={INPUT}
              />
            </Field>
            <button
              type="button"
              disabled={saveName.trim().length < 2 || !body.trim() || saveMut.isPending}
              onClick={() => saveMut.mutate()}
              className={`${SMALL} py-2.5`}
            >
              Save
            </button>
          </div>
          {(savedQuery.data ?? []).map((tpl) => (
            <div key={tpl.id} className="flex items-center justify-between gap-3 rounded-[var(--radius-input)] bg-surface-secondary px-3 py-2 text-sm">
              <span className="min-w-0">
                <span className="block break-words font-medium text-ink">{tpl.template_key}</span>
                <span dir="auto" className="block truncate text-xs text-ink-secondary">{tpl.body}</span>
              </span>
              <button
                type="button"
                aria-label={`Use ${tpl.template_key}`}
                onClick={() => {
                  setSubject(tpl.subject ?? "");
                  setBody(tpl.body);
                  setSaveName(tpl.template_key);
                  setOpened(tpl);
                  setNote(null);
                }}
                className={SMALL}
              >
                Use
              </button>
            </div>
          ))}
          {savedQuery.data?.length === 0 ? <p className="text-sm text-ink-muted">No saved messages yet.</p> : null}
        </section>
      </div>
    </>
  );
}
