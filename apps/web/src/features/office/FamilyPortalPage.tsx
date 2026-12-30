import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PORTAL_MESSAGES, type SupportedLocale } from "../../i18n/messages";
import { Icon, type IconName } from "../../shared/ui/Icon";
import { AttendanceCard, attendanceRate } from "./family/AttendanceCard";
import { CalendarCard } from "./family/CalendarCard";
import { ConductCard } from "./family/ConductCard";
import { TransportCard } from "./family/TransportCard";
import { FeesCard, isOpen } from "./family/FeesCard";
import { CombinedSiblingPaymentPanel } from "./family/CombinedSiblingPaymentPanel";
import { HomeworkCard, isToDo } from "./family/HomeworkCard";
import { MeetingsCard } from "./family/MeetingsCard";
import { MessagesCard } from "./family/MessagesCard";
import { NoticesCard, ReplyCard, type TripAnswer } from "./family/NoticesCard";
import { ResultsCard, currentReports } from "./family/ResultsCard";
import { FIELD, MAIN_BUTTON, Section, formatDay, money, today } from "./family/shared";
import {
  acknowledgeCircular,
  bookMeetingSlot,
  cancelMeetingSlot,
  getFamilyChildCalendar,
  listCirculars,
  listFamilyMeetings,
  listTripConsentForms,
  respondTripConsentForm,
  saveAttachment,
  type AttachmentOut,
  type CircularSummary,
} from "./comms/api";
import {
  applyFamilyStudentLeave,
  getFamilyChildAttendance,
  getFamilyChildConduct,
  getFamilyChildDetail,
  getFamilyChildHomework,
  getFamilyPublishedResults,
  getFamilyStudentBilling,
  listFamilyChildren,
  listFamilyMessages,
  redeemGuardianInvitation,
} from "./api";

const initials = (name: string) =>
  name
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word[0] ?? "")
    .join("")
    .toUpperCase();

export function FamilyPortalPage() {
  const queryClient = useQueryClient();
  const [pickedLink, setPickedLink] = useState<string | null>(null);
  const [localeOverride, setLocaleOverride] = useState<SupportedLocale | null>(null);
  const [inviteToken, setInviteToken] = useState("");
  const [leave, setLeave] = useState(() => ({ from: today(), to: today(), reason: "" }));
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const childrenQuery = useQuery({ queryKey: ["family", "children"], queryFn: listFamilyChildren });
  const { children = [], verificationPending = false } = childrenQuery.data ?? {};
  const child = children.find((c) => c.link_id === pickedLink) ?? children[0] ?? null;

  const locale: SupportedLocale = localeOverride ?? (child?.school_locale === "ur" ? "ur" : "en");
  const t = PORTAL_MESSAGES[locale];

  // Every key names the child, so one child's data can never show under another.
  const key = (what: string) => ["family", what, child?.school_id, child?.student_id];
  const sid = child?.school_id ?? "";
  const pid = child?.student_id ?? "";
  const detailQuery = useQuery({
    queryKey: key("child-detail"),
    queryFn: () => getFamilyChildDetail(sid, pid),
    enabled: Boolean(child),
  });
  // A failed re-check hides the page: the school may have withdrawn access.
  const detail = detailQuery.isError ? null : detailQuery.data ?? null;

  const attendanceQuery = useQuery({
    queryKey: key("child-attendance"),
    queryFn: () => getFamilyChildAttendance(sid, pid),
    enabled: Boolean(detail?.can_view_attendance),
  });
  const homeworkQuery = useQuery({
    queryKey: key("child-homework"),
    queryFn: () => getFamilyChildHomework(sid, pid),
    enabled: Boolean(detail?.can_view_academics),
  });
  const resultsQuery = useQuery({
    queryKey: key("results"),
    queryFn: () => getFamilyPublishedResults(sid, pid),
    enabled: Boolean(detail?.can_view_academics),
  });
  const billingQuery = useQuery({
    queryKey: key("billing"),
    queryFn: () => getFamilyStudentBilling(sid, pid),
    enabled: Boolean(detail?.can_view_fees),
  });
  const calendarQuery = useQuery({
    queryKey: key("child-calendar"),
    queryFn: () => getFamilyChildCalendar(sid, pid),
    enabled: Boolean(detail),
  });
  const conductQuery = useQuery({
    queryKey: key("child-conduct"),
    queryFn: () => getFamilyChildConduct(sid, pid),
    enabled: Boolean(detail),
  });
  const messagesQuery = useQuery({
    queryKey: key("messages"),
    queryFn: () => listFamilyMessages(sid, pid),
    refetchInterval: 30_000,
    enabled: Boolean(detail),
  });
  const circularsQuery = useQuery({
    queryKey: key("circulars"),
    queryFn: () => listCirculars(sid, pid),
    enabled: Boolean(detail),
  });
  const tripsQuery = useQuery({
    queryKey: key("trip-consent"),
    queryFn: () => listTripConsentForms(sid, pid),
    enabled: Boolean(detail),
  });

  const meetingsQuery = useQuery({
    queryKey: key("meetings"),
    queryFn: () => listFamilyMeetings(sid, pid),
    enabled: Boolean(detail),
  });

  const fail = (err: unknown) =>
    setNotice({ ok: false, text: err instanceof Error ? err.message : t.failed });

  const redeemMutation = useMutation({
    mutationFn: () => redeemGuardianInvitation(inviteToken.trim()),
    onSuccess: (res) => {
      setInviteToken("");
      setNotice({ ok: true, text: t.linked(res.school_name) });
      void queryClient.invalidateQueries({ queryKey: ["family", "children"] });
      void queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    },
    onError: fail,
  });
  const leaveMutation = useMutation({
    mutationFn: () =>
      applyFamilyStudentLeave(sid, pid, {
        starts_on: leave.from,
        ends_on: leave.to,
        reason: leave.reason.trim(),
      }),
    onSuccess: () => {
      setLeave({ from: today(), to: today(), reason: "" });
      setNotice({ ok: true, text: t.leaveSent });
    },
    onError: fail,
  });
  const readMutation = useMutation({
    mutationFn: (id: string) => acknowledgeCircular(sid, id, pid),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["family", "circulars"] }),
    onError: fail,
  });
  const tripMutation = useMutation({
    mutationFn: ({ formId, decision, note }: TripAnswer) =>
      respondTripConsentForm(sid, formId, { student_id: pid, decision, note: note || null }),
    onSuccess: () => {
      setNotice({ ok: true, text: t.answerSaved });
      return queryClient.invalidateQueries({ queryKey: ["family", "trip-consent"] });
    },
    onError: fail,
  });
  const meetingMutation = useMutation({
    mutationFn: ({ slot, book }: { slot: string; book: boolean }) =>
      book ? bookMeetingSlot(sid, slot, pid) : cancelMeetingSlot(sid, slot),
    onSuccess: (_, { book }) => setNotice({ ok: true, text: book ? t.booked : t.bookingCancelled }),
    onError: fail,
    // Also after a refusal: someone else may just have taken that time.
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["family", "meetings"] }),
  });
  const openFile = (circular: CircularSummary, file: AttachmentOut) =>
    void saveAttachment(sid, circular.id, file, pid).catch(fail);

  const rate = attendanceRate(attendanceQuery.data);
  const toDo = homeworkQuery.data?.filter(isToDo).length;
  const latest = currentReports(resultsQuery.data)[0];
  const bill = billingQuery.data;
  const nextBill = bill?.invoices
    .filter(isOpen)
    .sort((a, b) => a.due_date.localeCompare(b.due_date))[0];
  const trips = (tripsQuery.data ?? []).filter(
    (f) => f.event_date >= today() && (f.my_decision || f.open)
  );

  const tiles: { id: string; icon: IconName; label: string; value: string; hint: string }[] = detail
    ? [
        ...(detail.can_view_attendance
          ? [
              {
                id: "family-attendance",
                icon: "approvals" as const,
                label: t.attendance,
                value: rate === null ? "–" : `${rate}%`,
                hint: attendanceQuery.data ? t.attendanceDays(attendanceQuery.data.total_sessions) : "",
              },
            ]
          : []),
        ...(detail.can_view_academics
          ? [
              {
                id: "family-homework",
                icon: "planning" as const,
                label: t.homeworkToDo,
                value: toDo === undefined ? "–" : String(toDo),
                hint: toDo === undefined ? "" : t.homeworkToDoHint(toDo),
              },
              {
                id: "family-results",
                icon: "exams" as const,
                label: t.latestResult,
                value: latest ? `${latest.percentage_text}%` : "–",
                hint: latest ? `${t.grade} ${latest.grade_label}` : "",
              },
            ]
          : []),
        ...(detail.can_view_fees
          ? [
              {
                id: "family-fees",
                icon: "finance" as const,
                label: t.feesDue,
                value: !bill ? "–" : bill.balance_due_paisa > 0 ? money(bill.balance_due_paisa) : t.feesClear,
                hint: !nextBill
                  ? ""
                  : nextBill.due_date < today()
                    ? t.feesOverdue
                    : `${t.feesNext} ${formatDay(nextBill.due_date, locale)}`,
              },
            ]
          : []),
      ]
    : [];

  function submitLeave(e: FormEvent) {
    e.preventDefault();
    leaveMutation.mutate();
  }

  const branding = detail?.branding ?? child?.branding;
  const contact = [branding?.contact_phone, branding?.contact_email].filter(Boolean).join(" • ");

  return (
    <main
      dir={locale === "ur" ? "rtl" : "ltr"}
      lang={locale}
      className={`mx-auto max-w-6xl space-y-5 px-4 py-6 sm:space-y-6 sm:py-8 ${locale === "ur" ? "leading-loose" : ""}`}
    >
      <header
        className="rounded-[var(--radius-card)] p-5 text-white shadow-card-md sm:p-7"
        style={{ background: "var(--featured-gradient)" }}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2.5">
            {branding?.logo_url ? (
              <img src={branding.logo_url} alt="" className="h-9 w-9 shrink-0 rounded-[10px] bg-white object-cover" />
            ) : (
              <Icon name="family" size={20} className="shrink-0" />
            )}
            <p dir="auto" className="min-w-0 break-words text-sm font-semibold">
              {child?.school_name ?? t.portal}
            </p>
          </div>
          <div role="group" aria-label={t.language} className="flex rounded-full bg-white/15 p-1">
            {(
              [
                ["en", "English"],
                ["ur", "اردو"],
              ] as const
            ).map(([code, label]) => (
              <button
                key={code}
                type="button"
                lang={code}
                aria-pressed={locale === code}
                onClick={() => setLocaleOverride(code)}
                className={`min-h-8 rounded-full px-3.5 text-xs font-semibold ${
                  locale === code ? "bg-white text-primary" : "text-white hover:bg-white/10"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {child ? (
          <div className="mt-6 flex items-center gap-4">
            <span
              aria-hidden
              className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-white/20 text-xl font-bold ring-2 ring-white/40"
            >
              {initials(child.full_name)}
            </span>
            <div className="min-w-0">
              <h1 dir="auto" className="break-words text-2xl font-bold sm:text-3xl">
                {child.full_name}
              </h1>
              <p className="mt-1 text-sm text-white">
                {[
                  detail?.current_section_name,
                  detail?.current_roll_no ? `${t.rollNo} ${detail.current_roll_no}` : null,
                  `${t.admissionNo} ${child.admission_no}`,
                ]
                  .filter(Boolean)
                  .join(" • ")}
              </p>
            </div>
          </div>
        ) : (
          <h1 className="mt-5 text-2xl font-bold">{t.portal}</h1>
        )}

        {children.length > 1 ? (
          <div role="group" aria-label={t.yourChildren} className="mt-5 flex flex-wrap gap-2">
            {children.map((c) => (
              <button
                key={c.link_id}
                type="button"
                aria-pressed={c === child}
                onClick={() => {
                  setPickedLink(c.link_id);
                  setLocaleOverride(null);
                  setNotice(null);
                  setLeave({ from: today(), to: today(), reason: "" });
                }}
                className={`min-h-10 rounded-full px-4 text-sm font-semibold ${
                  c === child ? "bg-white text-primary" : "bg-white/15 text-white hover:bg-white/25"
                }`}
              >
                {c.full_name}
              </button>
            ))}
          </div>
        ) : null}
      </header>

      {notice ? (
        <p
          role={notice.ok ? "status" : "alert"}
          className={`rounded-[var(--radius-button)] border px-4 py-3 text-sm ${
            notice.ok
              ? "border-light-sage bg-status-success-bg text-status-success-text"
              : "border-status-error bg-status-error-bg text-status-error-text"
          }`}
        >
          {notice.text}
        </p>
      ) : null}

      {childrenQuery.isError ? (
        <p role="alert" className="text-sm text-status-error-text">
          {t.loadFailed}
        </p>
      ) : childrenQuery.isLoading || (child && detailQuery.isLoading) ? (
        <p role="status" className="text-sm text-ink-secondary">
          {t.loading}
        </p>
      ) : !child ? (
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-8 text-center">
          <h2 className="text-lg font-semibold text-ink">{verificationPending ? t.pendingChildTitle : t.noChildrenTitle}</h2>
          <p className="mt-2 text-sm text-ink-secondary">{verificationPending ? t.pendingChildBody : t.noChildrenBody}</p>
        </div>
      ) : !detail ? (
        <p role="alert" className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-status-error-text">
          {t.accessDenied}
        </p>
      ) : (
        <>
          {tiles.length > 0 ? (
            <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
              {tiles.map((tile) => (
                <button
                  key={tile.id}
                  type="button"
                  onClick={() => document.getElementById(tile.id)?.scrollIntoView({ behavior: "smooth" })}
                  className="min-w-0 rounded-[var(--radius-card)] border border-edge bg-white p-4 text-start shadow-card-sm transition-shadow hover:shadow-card-md sm:p-5"
                >
                  <span className="flex items-center gap-2 text-xs font-medium text-ink-secondary">
                    <Icon name={tile.icon} size={16} className="shrink-0 text-sage" />
                    {tile.label}
                  </span>
                  <span className="mt-2 block break-words text-xl font-bold text-ink sm:text-2xl">{tile.value}</span>
                  <span className="mt-1 block text-xs text-ink-secondary">{tile.hint}</span>
                </button>
              ))}
            </div>
          ) : null}

          <ReplyCard
            t={t}
            locale={locale}
            circulars={(circularsQuery.data ?? []).filter((c) => c.requires_acknowledgement && !c.acknowledged_by_me)}
            trips={trips.filter((f) => !f.my_decision && f.open)}
            busy={readMutation.isPending || tripMutation.isPending}
            onRead={(id) => readMutation.mutate(id)}
            onTrip={(answer) => tripMutation.mutate(answer)}
            onFile={openFile}
          />

          <MeetingsCard
            key={`meetings-${child.link_id}`}
            query={meetingsQuery}
            busy={meetingMutation.isPending}
            onBook={(slot) => meetingMutation.mutate({ slot, book: true })}
            onCancel={(slot) => meetingMutation.mutate({ slot, book: false })}
            t={t}
            locale={locale}
          />

          <MessagesCard key={`messages-${child.link_id}`} query={messagesQuery} t={t} locale={locale} />

          <ConductCard query={conductQuery} t={t} locale={locale} />
          <TransportCard schoolId={sid} studentId={pid} enabled={Boolean(detail)} />

          <div className="grid grid-cols-1 items-start gap-5 sm:gap-6 lg:grid-cols-3">
            <div className="min-w-0 space-y-5 sm:space-y-6 lg:col-span-2">
              {detail.can_view_academics ? (
                <>
                  <HomeworkCard key={child.link_id} query={homeworkQuery} t={t} locale={locale} />
                  <ResultsCard query={resultsQuery} schoolId={sid} onError={fail} t={t} locale={locale} />
                </>
              ) : null}
              <NoticesCard
                calendar={calendarQuery}
                circulars={circularsQuery}
                answeredTrips={trips.filter((f) => f.my_decision)}
                busy={tripMutation.isPending}
                onTrip={(answer) => tripMutation.mutate(answer)}
                onFile={openFile}
                t={t}
                locale={locale}
              />
              <CalendarCard key={`calendar-${child.link_id}`} query={calendarQuery} t={t} locale={locale} />
            </div>

            <div className="min-w-0 space-y-5 sm:space-y-6">
              {detail.can_view_attendance ? (
                <AttendanceCard key={child.link_id} query={attendanceQuery} t={t} locale={locale} />
              ) : null}
              {detail.can_view_fees ? (
                <>
                  <CombinedSiblingPaymentPanel
                    schoolId={sid}
                    siblings={children.filter((c) => c.school_id === sid && c.can_view_fees)}
                    t={t}
                    onSuccess={(text) => setNotice({ ok: true, text })}
                    onError={fail}
                  />
                  <FeesCard query={billingQuery} schoolId={sid} studentId={pid} onError={fail} t={t} locale={locale} />
                </>
              ) : null}

              <Section icon="timetable" title={t.leave}>
                <form onSubmit={submitLeave} className="space-y-3">
                  <div className="grid grid-cols-2 gap-3 lg:grid-cols-1 xl:grid-cols-2">
                    <label className="min-w-0 text-xs font-medium text-ink-secondary">
                      {t.leaveFrom}
                      <input
                        type="date"
                        required
                        value={leave.from}
                        onChange={(e) => {
                          const from = e.target.value;
                          setLeave((l) => ({ ...l, from, to: l.to < from ? from : l.to }));
                        }}
                        className={FIELD}
                      />
                    </label>
                    <label className="min-w-0 text-xs font-medium text-ink-secondary">
                      {t.leaveTo}
                      <input
                        type="date"
                        required
                        min={leave.from}
                        value={leave.to}
                        onChange={(e) => setLeave((l) => ({ ...l, to: e.target.value }))}
                        className={FIELD}
                      />
                    </label>
                  </div>
                  <label className="block text-xs font-medium text-ink-secondary">
                    {t.leaveReason}
                    <input
                      type="text"
                      dir="auto"
                      required
                      minLength={2}
                      maxLength={300}
                      placeholder={t.leavePlaceholder}
                      value={leave.reason}
                      onChange={(e) => setLeave((l) => ({ ...l, reason: e.target.value }))}
                      className={FIELD}
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={leave.reason.trim().length < 2 || leaveMutation.isPending}
                    className={`${MAIN_BUTTON} w-full`}
                  >
                    {t.leaveSend}
                  </button>
                </form>
              </Section>

              <Section icon="roles" title={t.access}>
                <dl className="divide-y divide-edge text-sm">
                  {(
                    [
                      [t.attendance, detail.can_view_attendance],
                      [`${t.homework}, ${t.results}`, detail.can_view_academics],
                      [t.fees, detail.can_view_fees],
                      [t.pickup, detail.pickup_authorized],
                    ] as const
                  ).map(([label, on]) => (
                    <div key={label} className="flex justify-between gap-3 py-2.5">
                      <dt className="text-ink-secondary">{label}</dt>
                      <dd className="font-semibold text-ink">{on ? t.yes : t.no}</dd>
                    </div>
                  ))}
                </dl>
                <p className="mt-2 text-xs text-ink-muted">{t.accessNote}</p>
                {contact ? (
                  <p className="mt-3 break-words text-xs text-ink-secondary">
                    {t.schoolContact}: <bdi>{contact}</bdi>
                  </p>
                ) : null}
              </Section>
            </div>
          </div>
        </>
      )}

      {childrenQuery.isSuccess ? (
        <details
          key={child ? "linked" : "empty"}
          open={!child}
          className="rounded-[var(--radius-card)] border border-edge bg-white px-5 py-4"
        >
          <summary className="cursor-pointer text-sm font-semibold text-primary">{t.addChild}</summary>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              redeemMutation.mutate();
            }}
            className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-end"
          >
            <label className="min-w-0 flex-1 text-xs font-medium text-ink-secondary">
              {t.addChildHint}
              <input
                type="text"
                dir="ltr"
                aria-label={t.inviteToken}
                value={inviteToken}
                onChange={(e) => setInviteToken(e.target.value)}
                className={FIELD}
              />
            </label>
            <button
              type="submit"
              disabled={inviteToken.trim().length < 10 || redeemMutation.isPending}
              className={MAIN_BUTTON}
            >
              {t.addButton}
            </button>
          </form>
        </details>
      ) : null}
    </main>
  );
}
