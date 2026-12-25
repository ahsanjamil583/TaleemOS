import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PORTAL_MESSAGES, type SupportedLocale } from "../../i18n/messages";
import {
  acknowledgeCircular,
  applyFamilyStudentLeave,
  downloadReceiptPdf,
  downloadReportCardPdf,
  getFamilyChildAttendance,
  getFamilyChildCalendar,
  getFamilyChildDetail,
  getFamilyChildHomework,
  getFamilyPublishedResults,
  getFamilyStudentBilling,
  listCirculars,
  listFamilyChildren,
  listTripConsentForms,
  redeemGuardianInvitation,
  respondTripConsentForm,
  type FamilyChildSummary,
} from "./api";

export function FamilyPortalPage() {
  const queryClient = useQueryClient();
  const [inviteToken, setInviteToken] = useState("");
  const [selectedChild, setSelectedChild] = useState<{
    schoolId: string;
    studentId: string;
  } | null>(null);
  const [localeOverride, setLocaleOverride] = useState<SupportedLocale | null>(null);
  const [leaveReason, setLeaveReason] = useState("");
  const [leaveDate, setLeaveDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const childrenQuery = useQuery({
    queryKey: ["family", "children"],
    queryFn: listFamilyChildren,
  });

  const childrenList = childrenQuery.data ?? [];

  useEffect(() => {
    if (!selectedChild && childrenList.length > 0) {
      setSelectedChild({
        schoolId: childrenList[0].school_id,
        studentId: childrenList[0].student_id,
      });
    }
  }, [selectedChild, childrenList]);

  const activeChildSummary: FamilyChildSummary | null = selectedChild
    ? childrenList.find(
        (c) =>
          c.school_id === selectedChild.schoolId && c.student_id === selectedChild.studentId
      ) ?? null
    : null;

  const schoolLocale: SupportedLocale =
    activeChildSummary?.school_locale === "ur" ? "ur" : "en";
  const locale: SupportedLocale = localeOverride ?? schoolLocale;
  const t = PORTAL_MESSAGES[locale];
  const isRtl = locale === "ur";

  const detailQuery = useQuery({
    queryKey: ["family", "child-detail", selectedChild?.schoolId, selectedChild?.studentId],
    queryFn: () => getFamilyChildDetail(selectedChild!.schoolId, selectedChild!.studentId),
    enabled: Boolean(selectedChild),
    placeholderData: undefined,
  });

  const redeemMutation = useMutation({
    mutationFn: () => redeemGuardianInvitation(inviteToken.trim()),
    onSuccess: (res) => {
      setInviteToken("");
      setError(null);
      setFeedback(`Linked to ${res.school_name}.`);
      void queryClient.invalidateQueries({ queryKey: ["family", "children"] });
      void queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Redemption failed"),
  });

  function handleSelectChild(child: FamilyChildSummary) {
    setSelectedChild({ schoolId: child.school_id, studentId: child.student_id });
    setLocaleOverride(null);
  }

  // Strictly guard against stale child data flashing during rapid sibling/school switching
  const verifiedDetail =
    selectedChild &&
    !detailQuery.isFetching &&
    detailQuery.data &&
    detailQuery.data.student_id === selectedChild.studentId &&
    detailQuery.data.school_id === selectedChild.schoolId
      ? detailQuery.data
      : null;

  const attendanceQuery = useQuery({
    queryKey: ["family", "child-attendance", selectedChild?.schoolId, selectedChild?.studentId],
    queryFn: () => getFamilyChildAttendance(selectedChild!.schoolId, selectedChild!.studentId),
    enabled: Boolean(verifiedDetail?.can_view_attendance),
    placeholderData: undefined,
  });

  const liveAttendance =
    verifiedDetail &&
    attendanceQuery.data &&
    attendanceQuery.data.student_id === verifiedDetail.student_id
      ? attendanceQuery.data
      : null;

  const homeworkQuery = useQuery({
    queryKey: ["family", "child-homework", selectedChild?.schoolId, selectedChild?.studentId],
    queryFn: () => getFamilyChildHomework(selectedChild!.schoolId, selectedChild!.studentId),
    enabled: Boolean(verifiedDetail?.can_view_academics),
    placeholderData: undefined,
  });

  const calendarQuery = useQuery({
    queryKey: ["family", "child-calendar", selectedChild?.schoolId, selectedChild?.studentId],
    queryFn: () => getFamilyChildCalendar(selectedChild!.schoolId, selectedChild!.studentId),
    enabled: Boolean(verifiedDetail),
    placeholderData: undefined,
  });

  const circularsQuery = useQuery({
    queryKey: ["family", "circulars", selectedChild?.schoolId],
    queryFn: () => listCirculars(selectedChild!.schoolId),
    enabled: Boolean(verifiedDetail),
  });

  const consentQuery = useQuery({
    queryKey: ["family", "trip-consent", selectedChild?.schoolId, selectedChild?.studentId],
    queryFn: () => listTripConsentForms(selectedChild!.schoolId, selectedChild!.studentId),
    enabled: Boolean(verifiedDetail),
  });

  const leaveMutation = useMutation({
    mutationFn: () =>
      applyFamilyStudentLeave(verifiedDetail!.school_id, verifiedDetail!.student_id, {
        starts_on: leaveDate,
        ends_on: leaveDate,
        reason: leaveReason.trim(),
      }),
    onSuccess: () => {
      setLeaveReason("");
      setError(null);
      setFeedback("Leave request submitted for school approval.");
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Leave submission failed"),
  });

  const ackMutation = useMutation({
    mutationFn: (circularId: string) => acknowledgeCircular(verifiedDetail!.school_id, circularId),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["family", "circulars", selectedChild?.schoolId],
      });
    },
  });

  const billingQuery = useQuery({
    queryKey: ["family", "billing", selectedChild?.schoolId, selectedChild?.studentId],
    queryFn: () => getFamilyStudentBilling(selectedChild!.schoolId, selectedChild!.studentId),
    enabled: Boolean(
      selectedChild &&
        verifiedDetail?.student_id === selectedChild.studentId &&
        verifiedDetail.can_view_fees
    ),
  });

  const resultsQuery = useQuery({
    queryKey: ["family", "results", selectedChild?.schoolId, selectedChild?.studentId],
    queryFn: () => getFamilyPublishedResults(selectedChild!.schoolId, selectedChild!.studentId),
    enabled: Boolean(
      selectedChild &&
        verifiedDetail?.student_id === selectedChild.studentId &&
        verifiedDetail.can_view_academics
    ),
  });

  const consentMutation = useMutation({
    mutationFn: (input: { formId: string; decision: "approved" | "declined" }) =>
      respondTripConsentForm(verifiedDetail!.school_id, input.formId, {
        student_id: verifiedDetail!.student_id,
        decision: input.decision,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["family", "trip-consent", selectedChild?.schoolId, selectedChild?.studentId],
      });
    },
  });

  const branding = verifiedDetail?.branding ?? activeChildSummary?.branding;
  const primaryColor = branding?.primary_color ?? "#0f172a";
  const accentColor = branding?.accent_color ?? "#0284c7";

  return (
    <main
      dir={isRtl ? "rtl" : "ltr"}
      lang={locale}
      className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8"
    >
      <header
        className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm"
        style={{ borderTopWidth: "4px", borderTopColor: primaryColor }}
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            {branding?.logo_url ? (
              <img
                src={branding.logo_url}
                alt={activeChildSummary?.school_name ?? "School logo"}
                className="h-11 w-11 rounded-lg border border-edge object-cover"
              />
            ) : (
              <div
                className="flex h-11 w-11 items-center justify-center rounded-lg text-sm font-bold text-white"
                style={{ backgroundColor: accentColor }}
              >
                {(activeChildSummary?.school_name ?? "TO").slice(0, 2).toUpperCase()}
              </div>
            )}
            <div>
              <h1 className="text-xl font-semibold text-ink sm:text-2xl">
                {activeChildSummary?.school_name ?? t.familyPortalTitle}
              </h1>
              <p className="text-xs text-ink-secondary sm:text-sm">
                {branding?.document_header ?? t.familyPortalSubtitle}
              </p>
              {branding?.contact_phone || branding?.contact_email ? (
                <p className="mt-1 text-xs text-ink-muted">
                  {t.contactLabel}:{" "}
                  {[branding.contact_phone, branding.contact_email].filter(Boolean).join(" • ")}
                </p>
              ) : null}
            </div>
          </div>

          <div className="flex items-center gap-2" role="group" aria-label={t.languageLabel}>
            <button
              type="button"
              onClick={() => setLocaleOverride("en")}
              className={`rounded-md px-3 py-1.5 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 ${
                locale === "en"
                  ? "bg-primary text-white"
                  : "border border-edge bg-white text-ink-secondary hover:bg-surface-secondary"
              }`}
            >
              English
            </button>
            <button
              type="button"
              onClick={() => setLocaleOverride("ur")}
              className={`rounded-md px-3 py-1.5 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 ${
                locale === "ur"
                  ? "bg-primary text-white"
                  : "border border-edge bg-white text-ink-secondary hover:bg-surface-secondary"
              }`}
            >
              اردو
            </button>
          </div>
        </div>
      </header>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-[var(--error-bg)] px-4 py-3 text-sm text-rose-800">
          {error}
        </div>
      ) : null}
      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-[var(--success-bg)] px-4 py-3 text-sm text-primary">
          {feedback}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-ink">{t.redeemTitle}</h2>
        <div className="mt-3 flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            placeholder={t.redeemPlaceholder}
            value={inviteToken}
            onChange={(e) => setInviteToken(e.target.value)}
            className="flex-1 rounded-md border border-edge px-3 py-2 text-sm font-mono focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900"
          />
          <button
            type="button"
            disabled={!inviteToken.trim() || redeemMutation.isPending}
            onClick={() => redeemMutation.mutate()}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 disabled:opacity-50"
          >
            {redeemMutation.isPending ? t.redeemingButton : t.redeemButton}
          </button>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">{t.childrenHeading}</h2>
          {childrenQuery.isLoading ? (
            <p className="mt-3 text-sm text-ink-muted">{t.loadingChildren}</p>
          ) : childrenList.length === 0 ? (
            <p className="mt-3 text-sm text-ink-muted">{t.noChildren}</p>
          ) : (
            <div role="tablist" aria-label={t.childrenHeading} className="mt-3 space-y-2">
              {childrenList.map((child) => {
                const isSelected =
                  selectedChild?.studentId === child.student_id &&
                  selectedChild?.schoolId === child.school_id;
                return (
                  <button
                    key={child.link_id}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    onClick={() => handleSelectChild(child)}
                    className={`w-full rounded-lg border px-3 py-2.5 text-start text-sm transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 ${
                      isSelected
                        ? "border-slate-900 bg-surface-secondary shadow-sm"
                        : "border-edge hover:bg-surface-secondary"
                    }`}
                  >
                    <div className="font-semibold text-ink">
                      {child.full_name} ({child.admission_no})
                    </div>
                    <div className="mt-0.5 text-xs text-ink-secondary">
                      {child.school_name} • {child.relationship_type}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>

        <section
          key={selectedChild ? `${selectedChild.schoolId}:${selectedChild.studentId}` : "none"}
          className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm lg:col-span-2"
        >
          {!selectedChild ? (
            <p className="text-sm text-ink-muted">{t.selectChildPrompt}</p>
          ) : detailQuery.isFetching ? (
            <p className="text-sm text-ink-muted">{t.loadingChildDetail}</p>
          ) : detailQuery.isError || !verifiedDetail ? (
            <p className="text-sm text-rose-700">{t.accessDeniedChild}</p>
          ) : (
            <>
              <div className="border-b border-edge pb-4">
                <h2 className="text-lg font-semibold text-ink">{verifiedDetail.full_name}</h2>
                <p className="mt-1 text-xs text-ink-secondary">
                  {verifiedDetail.school_name} • {t.admissionLabel}: {verifiedDetail.admission_no} •{" "}
                  {t.relationshipLabel}: {verifiedDetail.relationship_type}
                </p>
                {verifiedDetail.current_section_name ? (
                  <p className="mt-1 text-xs font-medium text-ink-secondary">
                    {t.sectionLabel}: {verifiedDetail.current_section_name}
                    {verifiedDetail.current_roll_no
                      ? ` (${t.rollNoLabel}: ${verifiedDetail.current_roll_no})`
                      : ""}
                  </p>
                ) : null}
              </div>

              <div>
                <h3 className="text-sm font-semibold text-ink">{t.permissionsHeading}</h3>
                <div className="mt-2 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                  <div className="rounded-lg bg-surface-secondary p-2.5">
                    <div className="text-ink-muted">{t.attendanceRight}</div>
                    <div className="mt-0.5 font-semibold text-ink">
                      {verifiedDetail.can_view_attendance ? t.allowed : t.restricted}
                    </div>
                  </div>
                  <div className="rounded-lg bg-surface-secondary p-2.5">
                    <div className="text-ink-muted">{t.academicsRight}</div>
                    <div className="mt-0.5 font-semibold text-ink">
                      {verifiedDetail.can_view_academics ? t.allowed : t.restricted}
                    </div>
                  </div>
                  <div className="rounded-lg bg-surface-secondary p-2.5">
                    <div className="text-ink-muted">{t.feesRight}</div>
                    <div className="mt-0.5 font-semibold text-ink">
                      {verifiedDetail.can_view_fees ? t.allowed : t.restricted}
                    </div>
                  </div>
                  <div className="rounded-lg bg-surface-secondary p-2.5">
                    <div className="text-ink-muted">{t.pickupRight}</div>
                    <div className="mt-0.5 font-semibold text-ink">
                      {verifiedDetail.pickup_authorized ? t.authorized : t.notAuthorized}
                    </div>
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-edge bg-surface-secondary p-4">
                <h3 className="text-sm font-semibold text-ink">{t.attendancePanelTitle}</h3>
                {!verifiedDetail.can_view_attendance ? (
                  <p className="mt-2 text-xs text-ink-secondary">{t.attendanceRestricted}</p>
                ) : !liveAttendance || liveAttendance.total_sessions === 0 ? (
                  <div className="mt-2">
                    <p className="text-sm font-medium text-ink">{t.attendanceEmptyTitle}</p>
                    <p className="mt-1 text-xs text-ink-secondary">{t.attendanceEmptyBody}</p>
                  </div>
                ) : (
                  <div className="mt-3 space-y-3">
                    <div className="flex flex-wrap gap-2 text-xs">
                      {Object.entries(liveAttendance.counts).map(([code, count]) => (
                        <span
                          key={code}
                          className="rounded bg-white px-2.5 py-1 font-medium text-ink shadow-sm"
                        >
                          {code}: {String(count ?? 0)}
                        </span>
                      ))}
                    </div>
                    <ul className="space-y-1 text-xs text-ink-secondary">
                      {liveAttendance.entries.slice(0, 10).map((entry) => (
                        <li
                          key={entry.register_id}
                          className="flex items-center justify-between rounded bg-white px-3 py-1.5"
                        >
                          <span>
                            {entry.date} • {entry.section_name}
                          </span>
                          <span className="font-mono font-semibold">{entry.status}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {verifiedDetail.can_view_fees ? (
                <div className="space-y-2 rounded-lg border border-edge p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-ink">Billing &amp; Receipts</h3>
                    {billingQuery.data ? (
                      <span className="text-xs font-semibold text-ink-secondary">
                        Balance Due: PKR {(billingQuery.data.balance_due_paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2 })}
                      </span>
                    ) : null}
                  </div>
                  {(billingQuery.data?.invoices ?? []).slice(0, 4).map((inv) => (
                    <div key={inv.id} className="flex justify-between rounded bg-surface-secondary px-2.5 py-1.5 text-xs">
                      <span>{inv.invoice_number} ({inv.period_key}) • Due {inv.due_date}</span>
                      <span className="font-semibold">
                        PKR {(inv.net_amount_paisa / 100).toLocaleString("en-PK", { minimumFractionDigits: 2 })} ({inv.status})
                      </span>
                    </div>
                  ))}
                  {(billingQuery.data?.payments ?? []).slice(0, 4).map((p) => (
                    <div key={p.id} className="flex items-center justify-between rounded bg-[var(--success-bg)] px-2.5 py-1.5 text-xs text-[var(--success-text)]">
                      <span>Receipt {p.receipt_number} • {p.payment_date}</span>
                      <button
                        type="button"
                        onClick={() => void downloadReceiptPdf(verifiedDetail.school_id, p.id)}
                        className="rounded border border-emerald-300 bg-white px-2 py-0.5 font-medium text-[var(--success-text)]"
                      >
                        Download Receipt PDF
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}

              {verifiedDetail.can_view_academics ? (
                <div className="rounded-lg border border-edge bg-white p-4 space-y-2">
                  <h3 className="text-sm font-semibold text-ink">
                    {t.academicsPanelTitle}
                  </h3>
                  {(resultsQuery.data ?? []).map((res) => (
                    <div key={res.id} className="flex items-center justify-between rounded bg-[var(--success-bg)] px-3 py-2 text-xs text-[var(--success-text)]">
                      <span>
                        <strong>Report Card v{res.snapshot_version}</strong> • {res.percentage_text}% ({res.grade_label})
                      </span>
                      <button
                        type="button"
                        onClick={() => void downloadReportCardPdf(verifiedDetail.school_id, res.id)}
                        className="rounded border border-emerald-300 bg-white px-2 py-0.5 font-medium text-[var(--success-text)]"
                      >
                        Download Report Card PDF
                      </button>
                    </div>
                  ))}
                  {(homeworkQuery.data ?? []).length === 0 ? (
                    <p className="text-xs text-ink-secondary">{t.academicsEmptyBody}</p>
                  ) : (
                    <ul className="space-y-1.5 text-xs">
                      {(homeworkQuery.data ?? []).map((hw) => (
                        <li
                          key={hw.homework_id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2"
                        >
                          <span>
                            <strong>{hw.title}</strong> (Due {hw.due_date}) • {hw.status}
                          </span>
                          <span className="font-medium capitalize">{hw.completion_status}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              ) : null}

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-lg border border-edge bg-white p-4 space-y-2">
                  <h3 className="text-sm font-semibold text-ink">Calendar &amp; Circulars</h3>
                  {(calendarQuery.data ?? []).slice(0, 4).map((ev) => (
                    <div key={ev.id} className="text-xs text-ink-secondary">
                      {ev.starts_on} • <strong>{ev.title}</strong>
                    </div>
                  ))}
                  {(circularsQuery.data ?? []).slice(0, 3).map((c) => (
                    <div
                      key={c.id}
                      className="flex items-center justify-between gap-2 rounded bg-surface-secondary px-2.5 py-1.5 text-xs"
                    >
                      <span>
                        {c.title} (v{c.version})
                      </span>
                      {c.requires_acknowledgement && !c.acknowledged_by_me ? (
                        <button
                          type="button"
                          onClick={() => ackMutation.mutate(c.id)}
                          className="rounded bg-slate-900 px-2 py-0.5 text-white"
                        >
                          Acknowledge
                        </button>
                      ) : (
                        <span className="text-sage">Acknowledged</span>
                      )}
                    </div>
                  ))}
                </div>

                <div className="rounded-lg border border-edge bg-white p-4 space-y-2">
                  <h3 className="text-sm font-semibold text-ink">Leave &amp; Trip Consent</h3>
                  <div className="flex gap-2">
                    <input
                      type="date"
                      value={leaveDate}
                      onChange={(e) => setLeaveDate(e.target.value)}
                      className="rounded border border-edge px-2 py-1 text-xs"
                    />
                    <input
                      type="text"
                      placeholder="Leave reason..."
                      value={leaveReason}
                      onChange={(e) => setLeaveReason(e.target.value)}
                      className="flex-1 rounded border border-edge px-2 py-1 text-xs"
                    />
                    <button
                      type="button"
                      disabled={!leaveReason.trim()}
                      onClick={() => leaveMutation.mutate()}
                      className="rounded bg-slate-900 px-2.5 py-1 text-xs text-white disabled:opacity-50"
                    >
                      Apply
                    </button>
                  </div>
                  {(consentQuery.data ?? []).slice(0, 3).map((f) => (
                    <div
                      key={f.id}
                      className="flex items-center justify-between gap-2 rounded bg-surface-secondary px-2.5 py-1.5 text-xs"
                    >
                      <span>
                        {f.title} (v{f.version})
                      </span>
                      {f.my_decision ? (
                        <span className="uppercase font-semibold">{f.my_decision}</span>
                      ) : (
                        <div className="flex gap-1">
                          <button
                            type="button"
                            onClick={() =>
                              consentMutation.mutate({ formId: f.id, decision: "approved" })
                            }
                            className="rounded bg-primary px-2 py-0.5 text-white"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              consentMutation.mutate({ formId: f.id, decision: "declined" })
                            }
                            className="rounded bg-rose-700 px-2 py-0.5 text-white"
                          >
                            Decline
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </section>
      </div>
    </main>
  );
}
