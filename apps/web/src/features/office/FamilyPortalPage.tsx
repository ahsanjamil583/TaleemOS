import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { getMyProfile } from "../auth/profileApi";
import { PORTAL_MESSAGES, type SupportedLocale } from "../../i18n/messages";
import { AttendanceCard, attendanceRate } from "./family/AttendanceCard";
import { CalendarCard } from "./family/CalendarCard";
import { ConductCard } from "./family/ConductCard";
import { TransportCard } from "./family/TransportCard";
import { FeesCard, isOpen } from "./family/FeesCard";
import { MyFormsCard } from "./family/MyFormsCard";
import { listMyForms } from "./forms/formsApi";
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
  type FamilyChildSummary,
} from "./api";
import { ParentLayout } from "../parent/ParentLayout";
import { ParentDashboard, type AttentionItem } from "../parent/ParentDashboard";
import { ChildSelector } from "../parent/ChildSelector";
import { parseParentSection, type ParentSection } from "../parent/parentNav";

function navigateApp(path: string) {
  if (window.location.pathname + window.location.search !== path) {
    window.history.pushState({}, "", path);
    window.scrollTo(0, 0);
  }
  window.dispatchEvent(new PopStateEvent("popstate"));
}

function setSectionUrl(section: ParentSection) {
  const params = new URLSearchParams(window.location.search);
  if (section === "dashboard") {
    params.delete("tab");
  } else {
    params.set("tab", section);
  }
  const qs = params.toString();
  const next = `/family${qs ? `?${qs}` : ""}`;
  if (window.location.pathname + window.location.search !== next) {
    window.history.pushState({}, "", next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

export function FamilyPortalPage() {
  const queryClient = useQueryClient();
  const [pickedLink, setPickedLink] = useState<string | null>(null);
  const [localeOverride, setLocaleOverride] = useState<SupportedLocale | null>(null);
  const [section, setSection] = useState<ParentSection>(() =>
    parseParentSection(window.location.search)
  );
  const [inviteToken, setInviteToken] = useState("");
  const [leave, setLeave] = useState(() => ({ from: today(), to: today(), reason: "" }));
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    const sync = () => setSection(parseParentSection(window.location.search));
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);

  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const currentUserId = meQuery.data?.user_id ?? "anon";

  const profileQuery = useQuery({
    queryKey: ["auth", "profile"],
    queryFn: getMyProfile,
    enabled: Boolean(meQuery.data?.user_id),
  });
  const avatarUrl = profileQuery.data?.avatar_url
    ? `${import.meta.env.VITE_API_ORIGIN ?? ""}${profileQuery.data.avatar_url}`
    : null;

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

  const needAttendance =
    Boolean(detail?.can_view_attendance) &&
    (section === "dashboard" || section === "attendance");
  const needHomework =
    Boolean(detail?.can_view_academics) && (section === "dashboard" || section === "homework");
  const needResults =
    Boolean(detail?.can_view_academics) && (section === "dashboard" || section === "results");
  const needFees =
    Boolean(detail?.can_view_fees) && (section === "dashboard" || section === "fees");
  const needCalendar =
    Boolean(detail) &&
    (section === "dashboard" || section === "calendar" || section === "announcements");
  const needCirculars =
    Boolean(detail) && (section === "dashboard" || section === "announcements");
  const needTrips = Boolean(detail) && (section === "dashboard" || section === "announcements");
  const needMessages = Boolean(detail) && (section === "dashboard" || section === "messages");
  const needMeetings = Boolean(detail) && section === "meetings";
  const needConduct = Boolean(detail) && section === "conduct";
  const needForms =
    Boolean(detail && meQuery.data?.user_id) && (section === "dashboard" || section === "forms");

  const attendanceQuery = useQuery({
    queryKey: key("child-attendance"),
    queryFn: () => getFamilyChildAttendance(sid, pid),
    enabled: needAttendance,
  });
  const homeworkQuery = useQuery({
    queryKey: key("child-homework"),
    queryFn: () => getFamilyChildHomework(sid, pid),
    enabled: needHomework,
  });
  const resultsQuery = useQuery({
    queryKey: key("results"),
    queryFn: () => getFamilyPublishedResults(sid, pid),
    enabled: needResults,
  });
  const billingQuery = useQuery({
    queryKey: key("billing"),
    queryFn: () => getFamilyStudentBilling(sid, pid),
    enabled: needFees,
  });
  const calendarQuery = useQuery({
    queryKey: key("child-calendar"),
    queryFn: () => getFamilyChildCalendar(sid, pid),
    enabled: needCalendar,
  });
  const conductQuery = useQuery({
    queryKey: key("child-conduct"),
    queryFn: () => getFamilyChildConduct(sid, pid),
    enabled: needConduct,
  });
  const messagesQuery = useQuery({
    queryKey: key("messages"),
    queryFn: () => listFamilyMessages(sid, pid),
    refetchInterval: 30_000,
    enabled: needMessages,
  });
  const circularsQuery = useQuery({
    queryKey: key("circulars"),
    queryFn: () => listCirculars(sid, pid),
    enabled: needCirculars,
  });
  const tripsQuery = useQuery({
    queryKey: key("trip-consent"),
    queryFn: () => listTripConsentForms(sid, pid),
    enabled: needTrips,
  });
  const meetingsQuery = useQuery({
    queryKey: key("meetings"),
    queryFn: () => listFamilyMeetings(sid, pid),
    enabled: needMeetings,
  });
  const myFormsQuery = useQuery({
    queryKey: ["family", "my-forms", currentUserId, sid, pid],
    queryFn: () => listMyForms(sid, { studentId: pid }),
    refetchInterval: 60_000,
    enabled: needForms,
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
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["family", "meetings"] }),
  });

  const openFile = (circular: CircularSummary, file: AttachmentOut) =>
    void saveAttachment(sid, circular.id, file, pid).catch(fail);

  function selectSection(next: ParentSection) {
    setSection(next);
    setSectionUrl(next);
    setNotice(null);
  }

  function handleSelectChild(next: FamilyChildSummary) {
    setPickedLink(next.link_id);
    setLocaleOverride(null);
    setNotice(null);
    setLeave({ from: today(), to: today(), reason: "" });
  }

  function submitLeave(e: FormEvent) {
    e.preventDefault();
    leaveMutation.mutate();
  }

  const nowStr = today();
  const rate = attendanceRate(attendanceQuery.data);
  const toDoHomework = (homeworkQuery.data ?? []).filter(isToDo);
  const homeworkDueToday = toDoHomework.filter((h) => h.due_date === nowStr).length;
  const latest = currentReports(resultsQuery.data)[0];
  const bill = billingQuery.data;
  const nextBill = bill?.invoices
    .filter(isOpen)
    .sort((a, b) => a.due_date.localeCompare(b.due_date))[0];
  const unackCirculars = (circularsQuery.data ?? []).filter(
    (c) => c.requires_acknowledgement && !c.acknowledged_by_me
  );
  const trips = (tripsQuery.data ?? []).filter(
    (f) => f.event_date >= nowStr && (f.my_decision || f.open)
  );
  const pendingTrips = trips.filter((f) => !f.my_decision && f.open);
  const pendingFormsCount = (myFormsQuery.data ?? []).filter(
    (f) => f.portal_status === "pending" || f.portal_status === "closing_soon"
  ).length;
  const unreadAnnouncements = unackCirculars.length + pendingTrips.length;

  const attentionItems: AttentionItem[] = [];
  if (bill && bill.balance_due_paisa > 0 && nextBill) {
    const isOverdue = nextBill.due_date < nowStr;
    attentionItems.push({
      id: "fee-due",
      text: isOverdue
        ? t.feeOverdueAlert(money(bill.balance_due_paisa))
        : t.feeDueAlert(money(bill.balance_due_paisa), formatDay(nextBill.due_date, locale)),
      actionLabel: t.viewFee,
      target: "fees",
      tone: isOverdue ? "error" : "warning",
    });
  }
  if (pendingFormsCount > 0) {
    attentionItems.push({
      id: "forms-pending",
      text: t.formsPendingAlert(pendingFormsCount),
      actionLabel: t.fillForm,
      target: "forms",
      tone: "warning",
    });
  }
  if (homeworkDueToday > 0) {
    attentionItems.push({
      id: "hw-today",
      text: t.homeworkDueTodayAlert(homeworkDueToday),
      actionLabel: t.navBottomStudy,
      target: "homework",
      tone: "info",
    });
  }
  for (const c of unackCirculars.slice(0, 2)) {
    attentionItems.push({
      id: `circ-${c.id}`,
      text: t.circularAlert(c.title),
      actionLabel: t.gotIt,
      target: "announcements",
      tone: "info",
    });
  }
  for (const tr of pendingTrips.slice(0, 2)) {
    attentionItems.push({
      id: `trip-${tr.id}`,
      text: t.tripAlert(tr.title),
      actionLabel: t.seeDetails,
      target: "announcements",
      tone: "warning",
    });
  }

  const upcomingEvents = (calendarQuery.data ?? [])
    .filter((ev) => ev.starts_on >= nowStr)
    .sort((a, b) => a.starts_on.localeCompare(b.starts_on))
    .slice(0, 3);
  const latestCirculars = [...(circularsQuery.data ?? [])]
    .sort((a, b) => (b.published_at ?? "").localeCompare(a.published_at ?? ""))
    .slice(0, 3);

  const branding = detail?.branding ?? child?.branding;
  const contact = [branding?.contact_phone, branding?.contact_email].filter(Boolean).join(" • ");

  const access = {
    canViewAttendance: Boolean(detail?.can_view_attendance),
    canViewAcademics: Boolean(detail?.can_view_academics),
    canViewFees: Boolean(detail?.can_view_fees),
  };

  const badges = {
    homework: toDoHomework.length || undefined,
    fees: bill && bill.balance_due_paisa > 0 ? 1 : undefined,
    announcements: unreadAnnouncements || undefined,
    forms: pendingFormsCount || undefined,
  };

  const noAccessBox = (
    <div className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-center">
      <p className="text-sm text-ink-secondary">{t.noAccessSection}</p>
      <button
        type="button"
        onClick={() => selectSection("dashboard")}
        className={`${MAIN_BUTTON} mt-4`}
      >
        {t.backToDashboard}
      </button>
    </div>
  );

  const addChildPanel = childrenQuery.isSuccess ? (
    <details
      key={child ? "linked" : "empty"}
      open={!child}
      className="rounded-[var(--radius-card)] border border-edge bg-white px-5 py-4 shadow-card-sm"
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
  ) : null;

  return (
    <ParentLayout
      schoolName={child?.school_name ?? t.portal}
      logoUrl={branding?.logo_url}
      parentName={meQuery.data?.full_name}
      parentEmail={meQuery.data?.email ?? meQuery.data?.phone}
      avatarUrl={avatarUrl}
      locale={locale}
      onLocaleChange={setLocaleOverride}
      activeSection={section}
      onSelectSection={selectSection}
      onNavigateExternal={navigateApp}
      badges={badges}
      access={access}
      totalAttentionCount={attentionItems.length}
      t={t}
    >
      <div className="space-y-5">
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
          <div className="space-y-5">
            <div className="rounded-[var(--radius-card)] border border-edge bg-white p-8 text-center">
              <h2 className="text-lg font-semibold text-ink">
                {verificationPending ? t.pendingChildTitle : t.noChildrenTitle}
              </h2>
              <p className="mt-2 text-sm text-ink-secondary">
                {verificationPending ? t.pendingChildBody : t.noChildrenBody}
              </p>
            </div>
            {addChildPanel}
          </div>
        ) : !detail ? (
          <p
            role="alert"
            className="rounded-[var(--radius-card)] border border-edge bg-white p-6 text-sm text-status-error-text"
          >
            {t.accessDenied}
          </p>
        ) : (
          <>
            {/* Compact persistent child bar on non-dashboard pages */}
            {section !== "dashboard" && section !== "children" && children.length > 1 ? (
              <div
                className="flex flex-col gap-2 rounded-[var(--radius-card)] p-3 text-white shadow-card-sm sm:flex-row sm:items-center sm:justify-between"
                style={{ background: "var(--featured-gradient)" }}
              >
                <span className="text-xs font-medium text-white/90">{t.switchChild}</span>
                <div className="w-full sm:w-auto sm:min-w-[260px]">
                  <ChildSelector
                    childrenList={children}
                    selected={child}
                    sectionLabel={detail.current_section_name}
                    ariaLabel={t.switchChild}
                    onSelect={handleSelectChild}
                    compact
                  />
                </div>
              </div>
            ) : null}

            {section === "dashboard" ? (
              <ParentDashboard
                parentName={meQuery.data?.full_name}
                childrenList={children}
                child={child}
                detail={detail}
                attendanceRateValue={rate}
                attendanceSessions={attendanceQuery.data?.total_sessions ?? null}
                homeworkPendingCount={homeworkQuery.data ? toDoHomework.length : undefined}
                feesSummary={bill}
                nextFeeDueDate={nextBill?.due_date ?? null}
                pendingFormsCount={pendingFormsCount}
                latestResultLabel={latest ? `${latest.percentage_text}%` : null}
                latestResultHint={latest ? `${t.grade} ${latest.grade_label}` : ""}
                attentionItems={attentionItems}
                latestCirculars={latestCirculars}
                upcomingEvents={upcomingEvents}
                onSelectChild={handleSelectChild}
                onNavigate={selectSection}
                t={t}
                locale={locale}
              />
            ) : null}

            {section === "attendance"
              ? detail.can_view_attendance
                ? <AttendanceCard key={child.link_id} query={attendanceQuery} t={t} locale={locale} />
                : noAccessBox
              : null}

            {section === "homework"
              ? detail.can_view_academics
                ? <HomeworkCard key={child.link_id} query={homeworkQuery} t={t} locale={locale} />
                : noAccessBox
              : null}

            {section === "results"
              ? detail.can_view_academics
                ? <ResultsCard query={resultsQuery} schoolId={sid} onError={fail} t={t} locale={locale} />
                : noAccessBox
              : null}

            {section === "calendar" ? (
              <CalendarCard key={`calendar-${child.link_id}`} query={calendarQuery} t={t} locale={locale} />
            ) : null}

            {section === "fees"
              ? detail.can_view_fees
                ? (
                  <div className="space-y-5">
                    <CombinedSiblingPaymentPanel
                      schoolId={sid}
                      siblings={children.filter((c) => c.school_id === sid && c.can_view_fees)}
                      t={t}
                      onSuccess={(text) => setNotice({ ok: true, text })}
                      onError={fail}
                    />
                    <FeesCard query={billingQuery} schoolId={sid} studentId={pid} onError={fail} t={t} locale={locale} />
                  </div>
                )
                : noAccessBox
              : null}

            {section === "announcements" ? (
              <div className="space-y-5">
                <ReplyCard
                  t={t}
                  locale={locale}
                  circulars={unackCirculars}
                  trips={pendingTrips}
                  busy={readMutation.isPending || tripMutation.isPending}
                  onRead={(id) => readMutation.mutate(id)}
                  onTrip={(answer) => tripMutation.mutate(answer)}
                  onFile={openFile}
                />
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
              </div>
            ) : null}

            {section === "messages" ? (
              <MessagesCard key={`messages-${child.link_id}`} query={messagesQuery} t={t} locale={locale} />
            ) : null}

            {section === "meetings" ? (
              <MeetingsCard
                key={`meetings-${child.link_id}`}
                query={meetingsQuery}
                busy={meetingMutation.isPending}
                onBook={(slot) => meetingMutation.mutate({ slot, book: true })}
                onCancel={(slot) => meetingMutation.mutate({ slot, book: false })}
                t={t}
                locale={locale}
              />
            ) : null}

            {section === "forms" ? (
              <MyFormsCard
                key={`forms-${child.link_id}`}
                schoolId={sid}
                studentId={pid}
                studentName={child.full_name}
                sectionName={detail.current_section_name}
                query={myFormsQuery}
                t={t}
                locale={locale}
              />
            ) : null}

            {section === "leave" ? (
              <Section icon="timetable" title={t.leave}>
                <form onSubmit={submitLeave} className="space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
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
                    className={MAIN_BUTTON}
                  >
                    {t.leaveSend}
                  </button>
                </form>
              </Section>
            ) : null}

            {section === "transport" ? (
              <TransportCard schoolId={sid} studentId={pid} enabled={Boolean(detail)} />
            ) : null}

            {section === "conduct" ? (
              <ConductCard query={conductQuery} t={t} locale={locale} />
            ) : null}

            {section === "children" ? (
              <div className="space-y-5">
                <Section icon="family" title={t.yourChildren}>
                  <ul className="divide-y divide-edge">
                    {children.map((c) => {
                      const active = c.link_id === child.link_id;
                      return (
                        <li
                          key={c.link_id}
                          className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between"
                        >
                          <div className="min-w-0">
                            <p dir="auto" className="text-sm font-semibold text-ink">
                              {c.full_name}
                            </p>
                            <p className="text-xs text-ink-secondary">
                              {[c.school_name, `${t.admissionNo} ${c.admission_no}`]
                                .filter(Boolean)
                                .join(" • ")}
                            </p>
                          </div>
                          <button
                            type="button"
                            onClick={() => {
                              handleSelectChild(c);
                              selectSection("dashboard");
                            }}
                            className={`self-start rounded-[var(--radius-button)] px-3.5 py-1.5 text-xs font-semibold sm:self-auto ${
                              active
                                ? "bg-status-success-bg text-status-success-text"
                                : "border border-edge bg-white text-primary hover:bg-canvas"
                            }`}
                          >
                            {active ? "✓ Active" : t.switchChild}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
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

                {addChildPanel}
              </div>
            ) : null}
          </>
        )}
      </div>
    </ParentLayout>
  );
}
