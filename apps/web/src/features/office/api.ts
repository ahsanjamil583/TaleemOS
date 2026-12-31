import type {
  VerificationSection,
  PaymentQRCode,
  LessonPlanOut,
  LessonPlanSave,
  SyllabusTopicCreate,
  SyllabusTopicOut,
  AssessmentOut,
  ClassResultsOut,
  ApprovalDecisionInput,
  ApprovalSetupOut,
  MyLeaveCreate,
  MyLeaveOut,
  CoverAssignmentOut,
  CoverAssignRequest,
  CoverDayOut,
  CoverRow,
  StaffAttendanceBulk,
  StaffAttendanceCorrectRequest,
  StaffAttendanceOut,
  StaffBalancesRow,
  StaffDayOut,
  StaffLeaveRow,
  ApproverRole,
  ApprovalPolicyCreateRequest,
  ApprovalPolicySummary,
  ApprovalRequestSummary,
  DeliveryReconcileRequest,
  DispatchBatchResponse,
  EnrolmentCreateRequest,
  EnrolmentSummary,
  FamilyChildAttendanceResponse,
  FamilyChildDetailResponse,
  FamilyChildSummary,
  FamilyHomeworkItem,
  FamilyLeaveApplyRequest,
  StudentLeaveSummary,
  GuardianCreateRequest,
  GuardianInvitationAcceptRequest,
  GuardianInvitationAcceptResponse,
  GuardianInvitationPreview,
  GuardianInvitationCreatedResponse,
  GuardianInvitationCreateRequest,
  GuardianInvitationRedeemResponse,
  GuardianInvitationSendResponse,
  GuardianPreferenceSummary,
  GuardianPreferenceUpdateRequest,
  GuardianSummary,
  ImportBatchCreateRequest,
  ImportBatchDetailResponse,
  ImportBatchSummary,
  ImportCommitResponse,
  ImportMappingRequest,
  ImportRowPreview,
  MessageTemplateSummary,
  MessageTemplateUpsertRequest,
  MessageRecipientsOut,
  SendMessageRequest,
  SentMessageOut,
  MyMessageOut,
  StaffRecipientOut,
  FamilyMessageOut,
  NotificationDeliverySummary,
  OcrBatchCreateRequest,
  OcrBatchOut,
  OcrOverview,
  OcrRecord,
  OcrRowVerifyRequest,
  PilotGateSummary,
  PilotGateUpdateRequest,
  PilotScorecardResponse,
  RehearsalActionResponse,
  ServiceNoticeCreateRequest,
  ServiceNoticeSummary,
  StudentCreateRequest,
  StudentDetailResponse,
  StudentGuardianLinkCreateRequest,
  StudentGuardianLinkSummary,
  StudentSearchResponse,
  StudentSummary,
  SupportCaseCreateRequest,
  SupportCaseSummary,
  TemplatePreviewRequest,
  TemplatePreviewResponse,
  TeacherDashboardOut,
} from "../../generated/schema";
import { apiRequest, readCsrfCookie } from "../auth/api";

export type {
  TeacherDashboardOut,
  ApproverRole,
  ApprovalPolicySummary,
  ApprovalRequestSummary,
  DispatchBatchResponse,
  EnrolmentSummary,
  FamilyChildAttendanceResponse,
  FamilyChildDetailResponse,
  FamilyChildSummary,
  FamilyHomeworkItem,
  StudentLeaveSummary,
  GuardianInvitationCreatedResponse,
  GuardianInvitationRedeemResponse,
  GuardianInvitationSendResponse,
  GuardianPreferenceSummary,
  GuardianSummary,
  ImportBatchDetailResponse,
  ImportBatchSummary,
  ImportCommitResponse,
  ImportRowPreview,
  MessageTemplateSummary,
  NotificationDeliverySummary,
  PilotGateSummary,
  PilotScorecardResponse,
  RehearsalActionResponse,
  ServiceNoticeSummary,
  StudentDetailResponse,
  StudentGuardianLinkSummary,
  StudentSearchResponse,
  StudentSummary,
  SupportCaseSummary,
  TemplatePreviewResponse,
  SendMessageRequest,
  MyMessageOut,
  StaffRecipientOut,
  FamilyMessageOut,
  SentMessageOut,
};

export function listStudents(schoolId: string, q?: string): Promise<StudentSearchResponse> {
  const params = new URLSearchParams();
  if (q && q.trim()) params.set("q", q.trim());
  const qs = params.toString();
  return apiRequest<StudentSearchResponse>(`/schools/${schoolId}/students${qs ? `?${qs}` : ""}`);
}

export function createStudent(
  schoolId: string,
  payload: StudentCreateRequest
): Promise<StudentSummary> {
  return apiRequest<StudentSummary>(`/schools/${schoolId}/students`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getStudentDetail(
  schoolId: string,
  studentId: string
): Promise<StudentDetailResponse> {
  return apiRequest<StudentDetailResponse>(`/schools/${schoolId}/students/${studentId}`);
}

export function createEnrolment(
  schoolId: string,
  payload: EnrolmentCreateRequest,
  idempotencyKey?: string
): Promise<EnrolmentSummary> {
  return apiRequest<EnrolmentSummary>(`/schools/${schoolId}/enrolments`, {
    method: "POST",
    headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
    body: JSON.stringify(payload),
  });
}

export function listImportBatches(schoolId: string): Promise<ImportBatchSummary[]> {
  return apiRequest<ImportBatchSummary[]>(`/schools/${schoolId}/imports`);
}

export function createImportBatch(
  schoolId: string,
  payload: ImportBatchCreateRequest,
  idempotencyKey?: string
): Promise<ImportBatchDetailResponse> {
  return apiRequest<ImportBatchDetailResponse>(`/schools/${schoolId}/imports`, {
    method: "POST",
    headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
    body: JSON.stringify(payload),
  });
}

export function getImportBatch(
  schoolId: string,
  batchId: string
): Promise<ImportBatchDetailResponse> {
  return apiRequest<ImportBatchDetailResponse>(`/schools/${schoolId}/imports/${batchId}`);
}

export function mapImportBatch(
  schoolId: string,
  batchId: string,
  payload: ImportMappingRequest
): Promise<ImportBatchDetailResponse> {
  return apiRequest<ImportBatchDetailResponse>(`/schools/${schoolId}/imports/${batchId}/map`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function approveImportBatch(
  schoolId: string,
  batchId: string
): Promise<ImportBatchSummary> {
  return apiRequest<ImportBatchSummary>(`/schools/${schoolId}/imports/${batchId}/approve`, {
    method: "POST",
  });
}

export function commitImportBatch(
  schoolId: string,
  batchId: string,
  idempotencyKey?: string
): Promise<ImportCommitResponse> {
  return apiRequest<ImportCommitResponse>(`/schools/${schoolId}/imports/${batchId}/commit`, {
    method: "POST",
    headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
  });
}

export async function downloadImportErrorsCsv(
  schoolId: string,
  batchId: string
): Promise<void> {
  await downloadFile(
    `/schools/${schoolId}/imports/${batchId}/errors.csv`,
    `import-${batchId}-errors.csv`,
    "Error export failed"
  );
}

export async function downloadImportSampleCsv(
  schoolId: string,
  importType: "students" | "staff"
): Promise<void> {
  await downloadFile(
    `/schools/${schoolId}/imports/sample.csv?import_type=${importType}`,
    `sample-${importType}-import.csv`,
    "Sample download failed"
  );
}

export async function downloadFile(path: string, filename: string, failure: string): Promise<void> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const response = await fetch(`${origin}/api/v1${path}`, { credentials: "include" });
  if (!response.ok) {
    throw new Error(`${failure} (${response.status})`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function listGuardians(schoolId: string): Promise<GuardianSummary[]> {
  return apiRequest<GuardianSummary[]>(`/schools/${schoolId}/guardians`);
}

export function createGuardian(
  schoolId: string,
  payload: GuardianCreateRequest
): Promise<GuardianSummary> {
  return apiRequest<GuardianSummary>(`/schools/${schoolId}/guardians`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createGuardianLink(
  schoolId: string,
  guardianId: string,
  payload: StudentGuardianLinkCreateRequest
): Promise<StudentGuardianLinkSummary> {
  return apiRequest<StudentGuardianLinkSummary>(
    `/schools/${schoolId}/guardians/${guardianId}/links`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function verifyGuardianLink(
  schoolId: string,
  linkId: string
): Promise<StudentGuardianLinkSummary> {
  return apiRequest<StudentGuardianLinkSummary>(
    `/schools/${schoolId}/guardian-links/${linkId}/verify`,
    { method: "POST" }
  );
}

export function revokeGuardianLink(
  schoolId: string,
  linkId: string,
  reason: string
): Promise<StudentGuardianLinkSummary> {
  return apiRequest<StudentGuardianLinkSummary>(
    `/schools/${schoolId}/guardian-links/${linkId}/revoke`,
    {
      method: "POST",
      body: JSON.stringify({ reason }),
    }
  );
}

export function createGuardianInvitation(
  schoolId: string,
  guardianId: string,
  payload: GuardianInvitationCreateRequest = {}
): Promise<GuardianInvitationCreatedResponse> {
  return apiRequest<GuardianInvitationCreatedResponse>(
    `/schools/${schoolId}/guardians/${guardianId}/invitations`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function updateGuardianEmail(
  schoolId: string,
  guardianId: string,
  email: string
): Promise<GuardianSummary> {
  return apiRequest<GuardianSummary>(
    `/schools/${schoolId}/guardians/${guardianId}/email`,
    {
      method: "PATCH",
      body: JSON.stringify({ email }),
    }
  );
}

export function sendGuardianInvitation(
  schoolId: string,
  guardianId: string,
  payload: GuardianInvitationCreateRequest = {}
): Promise<GuardianInvitationSendResponse> {
  return apiRequest<GuardianInvitationSendResponse>(
    `/schools/${schoolId}/guardians/${guardianId}/invitations/send`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function revokeGuardianInvitation(
  schoolId: string,
  guardianId: string
): Promise<void> {
  return apiRequest<void>(
    `/schools/${schoolId}/guardians/${guardianId}/invitations/revoke`,
    {
      method: "POST",
    }
  );
}

export function previewGuardianInvitation(token: string): Promise<GuardianInvitationPreview> {
  return apiRequest<GuardianInvitationPreview>("/guardian-invitations/preview", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export function acceptGuardianInvitation(
  payload: GuardianInvitationAcceptRequest
): Promise<GuardianInvitationAcceptResponse> {
  return apiRequest<GuardianInvitationAcceptResponse>("/guardian-invitations/accept", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function redeemGuardianInvitation(
  token: string
): Promise<GuardianInvitationRedeemResponse> {
  return apiRequest<GuardianInvitationRedeemResponse>("/guardian-invitations/redeem", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export async function listFamilyChildren() {
  let verificationPending = false;
  const children = await apiRequest<FamilyChildSummary[]>("/family/children", {}, (headers) => {
    verificationPending = headers.get("X-Family-Verification-Pending") === "true";
  });
  return { children, verificationPending };
}

export function getFamilyChildDetail(
  schoolId: string,
  studentId: string
): Promise<FamilyChildDetailResponse> {
  return apiRequest<FamilyChildDetailResponse>(
    `/schools/${schoolId}/family/children/${studentId}`
  );
}

export function getFamilyChildAttendance(
  schoolId: string,
  studentId: string
): Promise<FamilyChildAttendanceResponse> {
  return apiRequest<FamilyChildAttendanceResponse>(
    `/schools/${schoolId}/family/children/${studentId}/attendance`
  );
}

export function listMessageTemplates(schoolId: string): Promise<MessageTemplateSummary[]> {
  return apiRequest<MessageTemplateSummary[]>(`/schools/${schoolId}/notification-templates`);
}

type MessageTarget = Pick<SendMessageRequest, "audience" | "section_id" | "student_id" | "membership_id">;

export function countMessageRecipients(schoolId: string, to: MessageTarget): Promise<MessageRecipientsOut> {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(to)) if (value) params.set(name, value);
  return apiRequest<MessageRecipientsOut>(`/schools/${schoolId}/messages/recipients?${params}`);
}

export function sendMessage(schoolId: string, payload: SendMessageRequest): Promise<SentMessageOut> {
  return apiRequest<SentMessageOut>(`/schools/${schoolId}/messages`, { method: "POST", body: JSON.stringify(payload) });
}

export function listSentMessages(schoolId: string): Promise<SentMessageOut[]> {
  return apiRequest<SentMessageOut[]>(`/schools/${schoolId}/messages`);
}

export function retryMessageEmails(schoolId: string, messageId: string): Promise<SentMessageOut> {
  return apiRequest<SentMessageOut>(`/schools/${schoolId}/messages/${messageId}/retry-emails`, { method: "POST" });
}

export function listStaffRecipients(schoolId: string): Promise<StaffRecipientOut[]> {
  return apiRequest<StaffRecipientOut[]>(`/schools/${schoolId}/messages/staff`);
}

export function listMyMessages(schoolId: string): Promise<MyMessageOut[]> {
  return apiRequest<MyMessageOut[]>(`/schools/${schoolId}/messages/mine`);
}

export function markMyMessagesRead(schoolId: string, ids: string[]): Promise<void> {
  return apiRequest<void>(`/schools/${schoolId}/messages/mine/read`, { method: "POST", body: JSON.stringify({ ids }) });
}

export function listFamilyMessages(schoolId: string, studentId: string): Promise<FamilyMessageOut[]> {
  return apiRequest<FamilyMessageOut[]>(`/schools/${schoolId}/family/messages?student_id=${encodeURIComponent(studentId)}`);
}

export function upsertMessageTemplate(
  schoolId: string,
  payload: MessageTemplateUpsertRequest
): Promise<MessageTemplateSummary> {
  return apiRequest<MessageTemplateSummary>(`/schools/${schoolId}/notification-templates`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function publishMessageTemplate(
  schoolId: string,
  templateId: string
): Promise<MessageTemplateSummary> {
  return apiRequest<MessageTemplateSummary>(
    `/schools/${schoolId}/notification-templates/${templateId}/publish`,
    { method: "POST" }
  );
}

export function previewMessageTemplate(
  schoolId: string,
  templateId: string,
  payload: TemplatePreviewRequest
): Promise<TemplatePreviewResponse> {
  return apiRequest<TemplatePreviewResponse>(
    `/schools/${schoolId}/notification-templates/${templateId}/preview`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function getGuardianPreferences(
  schoolId: string,
  guardianId: string
): Promise<GuardianPreferenceSummary> {
  return apiRequest<GuardianPreferenceSummary>(
    `/schools/${schoolId}/guardians/${guardianId}/preferences`
  );
}

export function updateGuardianPreferences(
  schoolId: string,
  guardianId: string,
  payload: GuardianPreferenceUpdateRequest
): Promise<GuardianPreferenceSummary> {
  return apiRequest<GuardianPreferenceSummary>(
    `/schools/${schoolId}/guardians/${guardianId}/preferences`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}

export function dispatchNotificationOutbox(schoolId: string): Promise<DispatchBatchResponse> {
  return apiRequest<DispatchBatchResponse>(`/schools/${schoolId}/notifications/dispatch`, {
    method: "POST",
  });
}

export function listNotificationDeliveries(
  schoolId: string
): Promise<NotificationDeliverySummary[]> {
  return apiRequest<NotificationDeliverySummary[]>(`/schools/${schoolId}/notifications/deliveries`);
}

export function reconcileNotificationDelivery(
  schoolId: string,
  deliveryId: string,
  payload: DeliveryReconcileRequest
): Promise<NotificationDeliverySummary> {
  return apiRequest<NotificationDeliverySummary>(
    `/schools/${schoolId}/notifications/deliveries/${deliveryId}/reconcile`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function retryNotificationDelivery(
  schoolId: string,
  deliveryId: string
): Promise<NotificationDeliverySummary> {
  return apiRequest<NotificationDeliverySummary>(
    `/schools/${schoolId}/notifications/deliveries/${deliveryId}/retry`,
    { method: "POST" }
  );
}

export function seedRehearsalData(schoolId: string): Promise<RehearsalActionResponse> {
  return apiRequest<RehearsalActionResponse>(`/schools/${schoolId}/rehearsal/seed`, {
    method: "POST",
  });
}

export function resetRehearsalData(schoolId: string): Promise<RehearsalActionResponse> {
  return apiRequest<RehearsalActionResponse>(`/schools/${schoolId}/rehearsal/reset`, {
    method: "POST",
  });
}

export function getPilotScorecard(schoolId: string): Promise<PilotScorecardResponse> {
  return apiRequest<PilotScorecardResponse>(`/schools/${schoolId}/pilot/scorecard`);
}

export function updatePilotGate(
  schoolId: string,
  payload: PilotGateUpdateRequest
): Promise<PilotGateSummary> {
  return apiRequest<PilotGateSummary>(`/schools/${schoolId}/pilot/gate`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function listSupportCases(schoolId: string): Promise<SupportCaseSummary[]> {
  return apiRequest<SupportCaseSummary[]>(`/schools/${schoolId}/support-cases`);
}

export function createSupportCase(
  schoolId: string,
  payload: SupportCaseCreateRequest
): Promise<SupportCaseSummary> {
  return apiRequest<SupportCaseSummary>(`/schools/${schoolId}/support-cases`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function resolveSupportCase(
  schoolId: string,
  caseId: string,
  resolutionNote: string
): Promise<SupportCaseSummary> {
  return apiRequest<SupportCaseSummary>(`/schools/${schoolId}/support-cases/${caseId}/resolve`, {
    method: "POST",
    body: JSON.stringify({ resolution_note: resolutionNote }),
  });
}

export function listServiceNotices(schoolId: string): Promise<ServiceNoticeSummary[]> {
  return apiRequest<ServiceNoticeSummary[]>(`/schools/${schoolId}/service-notices`);
}

export function createServiceNotice(
  schoolId: string,
  payload: ServiceNoticeCreateRequest
): Promise<ServiceNoticeSummary> {
  return apiRequest<ServiceNoticeSummary>(`/schools/${schoolId}/service-notices`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listApprovalPolicies(schoolId: string): Promise<ApprovalPolicySummary[]> {
  return apiRequest<ApprovalPolicySummary[]>(`/schools/${schoolId}/approval-policies`);
}

export function createApprovalPolicy(
  schoolId: string,
  payload: ApprovalPolicyCreateRequest
): Promise<ApprovalPolicySummary> {
  return apiRequest<ApprovalPolicySummary>(`/schools/${schoolId}/approval-policies`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listApprovalRequests(schoolId: string): Promise<ApprovalRequestSummary[]> {
  return apiRequest<ApprovalRequestSummary[]>(`/schools/${schoolId}/approval-requests`);
}

export function getApprovalSetup(schoolId: string): Promise<ApprovalSetupOut> {
  return apiRequest<ApprovalSetupOut>(`/schools/${schoolId}/approval-setup`);
}

export function turnOffApprovalPolicy(schoolId: string, policyId: string): Promise<ApprovalPolicySummary> {
  return apiRequest<ApprovalPolicySummary>(`/schools/${schoolId}/approval-policies/${policyId}/turn-off`, {
    method: "POST",
  });
}

export function resubmitApprovalRequest(schoolId: string, requestId: string): Promise<ApprovalRequestSummary> {
  return apiRequest<ApprovalRequestSummary>(`/schools/${schoolId}/approval-requests/${requestId}/resubmit`, {
    method: "POST",
  });
}

export type ConcessionType = "sibling" | "scholarship" | "concession";

export interface ConcessionSummary {
  id: string;
  student_id: string;
  fee_rule_id: string | null;
  concession_type: string;
  amount_paisa: number;
  reason: string;
  status: string;
}

export function listConcessions(schoolId: string): Promise<ConcessionSummary[]> {
  return apiRequest<ConcessionSummary[]>(`/schools/${schoolId}/finance/concessions`);
}

export function createConcession(
  schoolId: string,
  payload: {
    student_id: string;
    fee_rule_id: string | null;
    concession_type: ConcessionType;
    amount_paisa: number;
    reason: string;
  }
): Promise<ConcessionSummary> {
  return apiRequest<ConcessionSummary>(`/schools/${schoolId}/finance/concessions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function decideApprovalRequest(
  schoolId: string,
  requestId: string,
  payload: ApprovalDecisionInput,
  idempotencyKey: string
): Promise<ApprovalRequestSummary> {
  return apiRequest<ApprovalRequestSummary>(
    `/schools/${schoolId}/approval-requests/${requestId}/decide`,
    {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(payload),
    }
  );
}

export function getFamilyChildHomework(
  schoolId: string,
  studentId: string
): Promise<FamilyHomeworkItem[]> {
  return apiRequest<FamilyHomeworkItem[]>(
    `/schools/${schoolId}/family/children/${studentId}/homework`
  );
}

export function applyFamilyStudentLeave(
  schoolId: string,
  studentId: string,
  payload: FamilyLeaveApplyRequest
): Promise<StudentLeaveSummary> {
  return apiRequest<StudentLeaveSummary>(
    `/schools/${schoolId}/family/children/${studentId}/leave-requests`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

// --- Finance (T32, T33, T34) ---

export interface FeeRuleSummary {
  id: string;
  school_id: string;
  name: string;
  category: string;
  billing_frequency: string;
  class_level_id: string | null;
  class_level_name?: string | null;
  student_id: string | null;
  student_name?: string | null;
  amount_paisa: number;
  late_fee_paisa: number;
  effective_from: string;
  effective_to: string | null;
  is_active: boolean;
  reference_count?: number;
  can_delete?: boolean;
  overlap_warnings?: string[];
}

export interface FeeRuleCreatePayload {
  name: string;
  category: "tuition" | "transport" | "computer" | "laboratory" | "examination" | "admission" | "other";
  billing_frequency: "monthly" | "quarterly" | "annual" | "one_off";
  amount_paisa: number;
  late_fee_paisa?: number;
  effective_from: string;
  effective_to?: string | null;
}

export interface FeeRuleUpdatePayload {
  name?: string;
  category?: "tuition" | "transport" | "computer" | "laboratory" | "examination" | "admission" | "other";
  billing_frequency?: "monthly" | "quarterly" | "annual" | "one_off";
  amount_paisa?: number;
  late_fee_paisa?: number;
  effective_from?: string;
  effective_to?: string | null;
  clear_effective_to?: boolean;
}

export interface FeeInvoiceLineSummary {
  id: string;
  fee_rule_id: string;
  description: string;
  gross_paisa: number;
  discount_paisa: number;
  net_paisa: number;
  paid_paisa: number;
}

export interface FeeInvoiceSummary {
  id: string;
  school_id: string;
  student_id: string;
  student_name?: string;
  admission_no?: string;
  class_name?: string;
  section_name?: string;
  enrolment_id: string;
  invoice_number: string;
  period_key: string;
  due_date: string;
  subtotal_paisa: number;
  discount_paisa: number;
  net_amount_paisa: number;
  paid_paisa: number;
  prior_arrears_paisa: number;
  status: string;
  lines: FeeInvoiceLineSummary[];
}

export interface BillingRunPayload {
  reminder_days_before?: number;
  reminder_days_after?: number;
  period_key: string;
  due_date: string;
  dry_run: boolean;
}

export interface BillingPreviewLineItem {
  fee_rule_id: string;
  description: string;
  gross_paisa: number;
  discount_paisa: number;
  net_paisa: number;
}

export interface BillingPreviewItemSummary {
  student_id: string;
  student_name: string;
  enrolment_id: string;
  class_name?: string;
  section_name?: string;
  subtotal_paisa: number;
  discount_paisa: number;
  net_amount_paisa: number;
  prior_arrears_paisa: number;
  total_payable_paisa: number;
  already_billed: boolean;
  skip_reason?: string | null;
  lines?: BillingPreviewLineItem[];
}

export interface BillingRunResponseSummary {
  period_key: string;
  dry_run: boolean;
  invoices_created: number;
  invoices_skipped: number;
  total_subtotal_paisa?: number;
  total_discount_paisa?: number;
  total_net_paisa: number;
  total_prior_arrears_paisa?: number;
  total_payable_paisa?: number;
  message?: string;
  items: BillingPreviewItemSummary[];
}

export interface FeeReminderSummary {
  invoice_id: string;
  invoice_number: string;
  student_id: string;
  student_name: string;
  period_key: string;
  due_date: string;
  balance_due_paisa: number;
  days_overdue: number;
}

export interface FeeAllocationSummary {
  id: string;
  invoice_line_id: string;
  amount_paisa: number;
  reversed_at: string | null;
}

export interface FeePaymentSummary {
  id: string;
  school_id: string;
  student_id: string;
  receipt_number: string;
  payment_method: string;
  amount_paisa: number;
  payment_date: string;
  reference: string | null;
  status: string;
  created_at: string;
  allocations: FeeAllocationSummary[];
}

export interface FamilyBillingSummary {
  student_id: string;
  total_billed_paisa: number;
  total_paid_paisa: number;
  balance_due_paisa: number;
  invoices: FeeInvoiceSummary[];
  payments: FeePaymentSummary[];
}

export interface CashbookEntrySummary {
  id: string;
  school_id: string;
  campus_id: string | null;
  financial_account_id?: string | null;
  entry_date: string;
  entry_type: string;
  category: string;
  amount_paisa: number;
  description: string;
  source_payment_id: string | null;
  status: string;
  created_at: string;
}

export interface DailyCashbookSummary {
  period_key: string;
  opening_balance_paisa: number;
  total_receipts_paisa: number;
  total_other_income_paisa: number;
  total_contributions_paisa?: number;
  total_expenses_paisa: number;
  total_salaries_paid_paisa?: number;
  total_other_expenses_paisa?: number;
  total_refunds_paisa: number;
  pending_expenses_paisa: number;
  outstanding_salaries_paisa?: number;
  projected_balance_after_salaries_paisa?: number;
  closing_balance_paisa: number;
  status: string;
  entries: CashbookEntrySummary[];
}

export interface BankSettlementSummary {
  receipt_numbers?: string[];
  receiving_account_id?: string | null;
  id: string;
  school_id: string;
  settlement_date: string;
  reference: string;
  amount_paisa: number;
  matched_payment_id: string | null;
  match_status: string;
}

export interface FinancePeriodSummary {
  id: string;
  period_key: string;
  opening_balance_paisa: number;
  closing_balance_paisa: number | null;
  status: string;
}

export function listFeeRules(
  schoolId: string,
  status: "all" | "active" | "inactive" = "all"
): Promise<FeeRuleSummary[]> {
  return apiRequest<FeeRuleSummary[]>(`/schools/${schoolId}/finance/rules?status=${status}`);
}

export function createFeeRule(
  schoolId: string,
  payload: FeeRuleCreatePayload
): Promise<FeeRuleSummary> {
  return apiRequest<FeeRuleSummary>(`/schools/${schoolId}/finance/rules`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateFeeRule(
  schoolId: string,
  ruleId: string,
  payload: FeeRuleUpdatePayload
): Promise<FeeRuleSummary> {
  return apiRequest<FeeRuleSummary>(`/schools/${schoolId}/finance/rules/${ruleId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function setFeeRuleStatus(
  schoolId: string,
  ruleId: string,
  is_active: boolean
): Promise<FeeRuleSummary> {
  return apiRequest<FeeRuleSummary>(`/schools/${schoolId}/finance/rules/${ruleId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ is_active }),
  });
}

export function deleteFeeRule(schoolId: string, ruleId: string): Promise<void> {
  return apiRequest<void>(`/schools/${schoolId}/finance/rules/${ruleId}`, {
    method: "DELETE",
  });
}

export function runBilling(
  schoolId: string,
  payload: BillingRunPayload
): Promise<BillingRunResponseSummary> {
  return apiRequest<BillingRunResponseSummary>(`/schools/${schoolId}/finance/billing-runs`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listFeeInvoices(
  schoolId: string,
  opts: { periodKey?: string; status?: string; q?: string } = {}
): Promise<FeeInvoiceSummary[]> {
  const params = new URLSearchParams();
  if (opts.periodKey) params.set("period_key", opts.periodKey);
  if (opts.status && opts.status !== "all") params.set("status", opts.status);
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  const qs = params.toString();
  return apiRequest<FeeInvoiceSummary[]>(`/schools/${schoolId}/finance/invoices${qs ? `?${qs}` : ""}`);
}

export function listFeeReminders(schoolId: string): Promise<FeeReminderSummary[]> {
  return apiRequest<FeeReminderSummary[]>(`/schools/${schoolId}/finance/reminders`);
}

export interface FinanceStudentSearchItem {
  id: string;
  admission_no: string;
  full_name: string;
  section_name?: string | null;
  roll_no?: string | null;
}

export interface SchoolPaymentAccountSummary {
  id: string;
  school_id: string;
  campus_id?: string | null;
  method_type: "bank_transfer" | "bank_deposit" | "jazzcash" | "easypaisa" | "raast" | "other";
  label: string;
  account_title: string;
  bank_name?: string | null;
  account_number?: string | null;
  iban?: string | null;
  mobile_number?: string | null;
  instructions_en?: string | null;
  instructions_ur?: string | null;
  qr_file_id?: string | null;
  is_default: boolean;
  is_active: boolean;
  created_at: string;
}

export interface FinancialSequenceSummary {
  seq_type: "receipt" | "challan" | "payment_ref";
  period_year: number;
  prefix: string;
  last_value: number;
}

export async function searchFinanceStudents(
  schoolId: string,
  q = "",
  limit = 50
): Promise<FinanceStudentSearchItem[]> {
  const params = new URLSearchParams({ q, limit: String(limit) });
  const res = await apiRequest<FinanceStudentSearchItem[] | { items: FinanceStudentSearchItem[] }>(
    `/schools/${schoolId}/finance/students/search?${params.toString()}`
  );
  return Array.isArray(res) ? res : (res?.items ?? []);
}

export function verificationSections(schoolId: string) {
  return apiRequest<VerificationSection[]>("/schools/" + schoolId + "/finance/verification-sections");
}

export function paymentQRUrl(schoolId: string, accountId: string) {
  return (import.meta.env.VITE_API_ORIGIN ?? "") + "/api/v1/schools/" + schoolId + "/finance/payment-accounts/" + accountId + "/qr";
}

export function updatePaymentQR(schoolId: string, accountId: string, image: PaymentQRCode | null) {
  return apiRequest<SchoolPaymentAccountSummary>(
    "/schools/" + schoolId + "/finance/payment-accounts/" + accountId + "/qr",
    { method: "PUT", body: JSON.stringify(image) },
  );
}

export function downloadFeeReport(schoolId: string, period: string, kind: string, fmt: "pdf" | "csv") {
  return downloadFinanceBlob(
    "/schools/" + schoolId + "/finance/reports/fees/" + kind + "." + fmt + "?period_key=" + encodeURIComponent(period),
    kind + "-" + period + "." + fmt,
  );
}

export function listPaymentAccounts(
  schoolId: string,
  activeOnly = false
): Promise<SchoolPaymentAccountSummary[]> {
  return apiRequest<SchoolPaymentAccountSummary[]>(
    `/schools/${schoolId}/finance/payment-accounts?active_only=${String(activeOnly)}`
  );
}

export function createPaymentAccount(
  schoolId: string,
  payload: Omit<SchoolPaymentAccountSummary, "id" | "school_id" | "created_at">
): Promise<SchoolPaymentAccountSummary> {
  return apiRequest<SchoolPaymentAccountSummary>(`/schools/${schoolId}/finance/payment-accounts`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updatePaymentAccount(
  schoolId: string,
  accountId: string,
  payload: Partial<Omit<SchoolPaymentAccountSummary, "id" | "school_id" | "method_type" | "created_at">>
): Promise<SchoolPaymentAccountSummary> {
  return apiRequest<SchoolPaymentAccountSummary>(
    `/schools/${schoolId}/finance/payment-accounts/${accountId}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export function listFinancialSequences(schoolId: string): Promise<FinancialSequenceSummary[]> {
  return apiRequest<FinancialSequenceSummary[]>(`/schools/${schoolId}/finance/number-sequences`);
}

export function updateFinancialSequence(
  schoolId: string,
  payload: { seq_type: "receipt" | "challan" | "payment_ref"; prefix: string; period_year?: number }
): Promise<FinancialSequenceSummary> {
  return apiRequest<FinancialSequenceSummary>(`/schools/${schoolId}/finance/number-sequences`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function collectFeePayment(
  schoolId: string,
  payload: {
    student_id: string;
    receipt_number?: string;
    payment_method:
      | "cash"
      | "bank_transfer"
      | "bank_deposit"
      | "jazzcash"
      | "easypaisa"
      | "raast"
      | "cheque"
      | "online";
    amount_paisa: number;
    payment_date: string;
    reference?: string;
    receiving_account_id?: string;
    cheque_number?: string;
    cheque_date?: string;
    bank_name?: string;
    clearance_status?: "confirmed" | "pending_clearance";
    invoice_ids?: string[];
  }
): Promise<FeePaymentSummary> {
  return apiRequest<FeePaymentSummary>(`/schools/${schoolId}/finance/payments`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function clearPendingFeePayment(
  schoolId: string,
  paymentId: string
): Promise<FeePaymentSummary> {
  return apiRequest<FeePaymentSummary>(
    `/schools/${schoolId}/finance/payments/${paymentId}/clear`,
    { method: "POST" }
  );
}

export interface PaymentSubmissionPayload {
  payment_method: "bank_transfer" | "bank_deposit" | "jazzcash" | "easypaisa" | "raast" | "other";
  receiving_account_id?: string | null;
  amount_paisa: number;
  payment_date: string;
  transaction_reference?: string | null;
  notes?: string | null;
  filename: string;
  content_type: "application/pdf" | "image/png" | "image/jpeg";
  content_base64: string;
  allocations: Array<{ student_id: string; invoice_id: string; amount_paisa: number }>;
}

export interface PaymentSubmissionSummary {
  id: string;
  school_id: string;
  guardian_id: string;
  guardian_name: string;
  payment_method: string;
  receiving_account_id?: string | null;
  receiving_account_label?: string | null;
  amount_paisa: number;
  payment_date: string;
  transaction_reference?: string | null;
  notes?: string | null;
  proof_file_id?: string | null;
  proof_filename?: string | null;
  status: "pending" | "approved" | "rejected" | "withdrawn" | "superseded";
  rejection_reason?: string | null;
  review_notes?: string | null;
  reviewed_at?: string | null;
  approved_payment_id?: string | null;
  superseded_by_id?: string | null;
  created_at: string;
  allocations: Array<{
    id: string;
    student_id: string;
    student_name: string;
    invoice_id: string;
    invoice_number: string;
    period_key: string;
    amount_paisa: number;
  }>;
  history: Array<{
    id: string;
    action: string;
    reason?: string | null;
    notes?: string | null;
    created_at: string;
  }>;
}

export function createGuardianSubmission(
  schoolId: string,
  payload: PaymentSubmissionPayload
): Promise<PaymentSubmissionSummary> {
  return apiRequest<PaymentSubmissionSummary>(`/schools/${schoolId}/finance/submissions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listMySubmissions(schoolId: string): Promise<PaymentSubmissionSummary[]> {
  return apiRequest<PaymentSubmissionSummary[]>(`/schools/${schoolId}/finance/submissions/mine`);
}

export function withdrawGuardianSubmission(
  schoolId: string,
  submissionId: string
): Promise<PaymentSubmissionSummary> {
  return apiRequest<PaymentSubmissionSummary>(
    `/schools/${schoolId}/finance/submissions/${submissionId}/withdraw`,
    { method: "POST" }
  );
}

export function resubmitGuardianSubmission(
  schoolId: string,
  submissionId: string,
  payload: PaymentSubmissionPayload
): Promise<PaymentSubmissionSummary> {
  return apiRequest<PaymentSubmissionSummary>(
    `/schools/${schoolId}/finance/submissions/${submissionId}/resubmit`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function fetchPaymentProof(schoolId: string, submissionId: string, signal: AbortSignal) {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const response = await fetch(
    `${origin}/api/v1/schools/${schoolId}/finance/submissions/${submissionId}/proof`,
    { credentials: "include", cache: "no-store", signal }
  );
  if (!response.ok) throw new Error(String(response.status));
  const file = await response.blob();
  if (!["image/png", "image/jpeg", "application/pdf"].includes(file.type)) {
    throw new Error("Unexpected proof format");
  }
  return file;
}

export interface PaymentVerificationQueueResponse {
  summary: {
    pending_count: number;
    pending_amount_paisa: number;
    approved_today_count: number;
    rejected_today_count: number;
    possible_duplicates_count: number;
  };
  items: Array<PaymentSubmissionSummary & { possible_duplicate?: boolean }>;
}

export function listPaymentVerificationQueue(
  schoolId: string,
  filters: {
    status?: string;
    payment_method?: string;
    receiving_account_id?: string;
    campus_id?: string;
    class_id?: string;
    section_id?: string;
    min_amount_paisa?: number;
    max_amount_paisa?: number;
    date_from?: string;
    date_to?: string;
    q?: string;
  } = {}
): Promise<PaymentVerificationQueueResponse> {
  const params = new URLSearchParams();
  if (filters.status) params.set("status", filters.status);
  if (filters.payment_method) params.set("payment_method", filters.payment_method);
  if (filters.receiving_account_id) params.set("receiving_account_id", filters.receiving_account_id);
  if (filters.class_id) params.set("class_id", filters.class_id);
  if (filters.section_id) params.set("section_id", filters.section_id);
  if (filters.campus_id) params.set("campus_id", filters.campus_id);
  if (filters.min_amount_paisa !== undefined) params.set("min_amount_paisa", String(filters.min_amount_paisa));
  if (filters.max_amount_paisa !== undefined) params.set("max_amount_paisa", String(filters.max_amount_paisa));
  if (filters.date_from) params.set("date_from", filters.date_from);
  if (filters.date_to) params.set("date_to", filters.date_to);
  if (filters.q) params.set("q", filters.q);
  return apiRequest<PaymentVerificationQueueResponse>(
    `/schools/${schoolId}/finance/submissions?${params.toString()}`
  );
}

export function approvePaymentSubmission(
  schoolId: string,
  submissionId: string,
  notes?: string
): Promise<PaymentSubmissionSummary> {
  return apiRequest<PaymentSubmissionSummary>(
    `/schools/${schoolId}/finance/submissions/${submissionId}/approve`,
    {
      method: "POST",
      body: JSON.stringify({ notes: notes || null }),
    }
  );
}

export function rejectPaymentSubmission(
  schoolId: string,
  submissionId: string,
  reason: string,
  notes?: string
): Promise<PaymentSubmissionSummary> {
  return apiRequest<PaymentSubmissionSummary>(
    `/schools/${schoolId}/finance/submissions/${submissionId}/reject`,
    {
      method: "POST",
      body: JSON.stringify({ reason, notes: notes || null }),
    }
  );
}

export interface FinanceAnalyticsResponse {
  summary: {
    period_key: string;
    total_billed_paisa: number;
    confirmed_collection_paisa: number;
    outstanding_fees_paisa: number;
    pending_verification_paisa: number;
    overdue_fees_paisa: number;
    collection_rate_pct: number;
    fully_paid_students: number;
    partially_paid_students: number;
    unpaid_students: number;
    today_collections_paisa: number;
    pending_cheque_clearance_paisa: number;
    unmatched_bank_lines: number;
  };
  method_breakdown: Array<{ payment_method: string; count: number; amount_paisa: number }>;
  monthly_trend: Array<{ period_key: string; billed_paisa: number; collected_paisa: number }>;
  class_collection: Array<{
    class_name: string;
    billed_paisa: number;
    collected_paisa: number;
    outstanding_paisa: number;
  }>;
  aging: {
    current_paisa: number;
    days_1_30_paisa: number;
    days_31_60_paisa: number;
    days_60_plus_paisa: number;
  };
}

export function getFinanceAnalytics(
  schoolId: string,
  periodKey: string
): Promise<FinanceAnalyticsResponse> {
  return apiRequest<FinanceAnalyticsResponse>(
    `/schools/${schoolId}/finance/analytics?period_key=${encodeURIComponent(periodKey)}`
  );
}

export interface BankStatementImportResult {
  dry_run: boolean;
  total_rows: number;
  imported_count: number;
  matched_count: number;
  unmatched_count: number;
  duplicate_count: number;
  rows: Array<{
    row_number: number;
    settlement_date: string;
    reference: string;
    amount_paisa: number;
    status: "matched" | "unmatched" | "ambiguous" | "duplicate";
    matched_payment_id?: string | null;
    matched_receipt_number?: string | null;
  }>;
}

export function importBankStatementCsv(
  schoolId: string,
  payload: {
    receiving_account_id?: string;
    csv_text: string;
    date_col: string;
    ref_col: string;
    amount_col: string;
    amount_in_rupees: boolean;
    dry_run: boolean;
  }
): Promise<BankStatementImportResult> {
  return apiRequest<BankStatementImportResult>(
    `/schools/${schoolId}/finance/settlements/import-csv`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function manuallyMatchBankSettlement(
  schoolId: string,
  lineId: string,
  paymentId: string,
  exceptionReason?: string
): Promise<BankSettlementSummary> {
  return apiRequest<BankSettlementSummary>(
    `/schools/${schoolId}/finance/settlements/${lineId}/match`,
    {
      method: "POST",
      body: JSON.stringify({
        payment_id: paymentId,
        ...(exceptionReason ? { exception_reason: exceptionReason } : {}),
      }),
    }
  );
}

export function listFeePayments(schoolId: string): Promise<FeePaymentSummary[]> {
  return apiRequest<FeePaymentSummary[]>(`/schools/${schoolId}/finance/payments`);
}

export function refundFeePayment(
  schoolId: string,
  paymentId: string,
  payload: { refund_date: string; reason: string; financial_account_id?: string }
): Promise<FeePaymentSummary> {
  return apiRequest<FeePaymentSummary>(`/schools/${schoolId}/finance/payments/${paymentId}/refund`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getFamilyStudentBilling(
  schoolId: string,
  studentId: string
): Promise<FamilyBillingSummary> {
  return apiRequest<FamilyBillingSummary>(`/schools/${schoolId}/finance/students/${studentId}/billing`);
}

export function getCashbookSummary(
  schoolId: string,
  periodKey: string
): Promise<DailyCashbookSummary> {
  return apiRequest<DailyCashbookSummary>(
    `/schools/${schoolId}/finance/cashbook?period_key=${encodeURIComponent(periodKey)}`
  );
}

export function createCashbookEntry(
  schoolId: string,
  payload: {
    financial_account_id: string;
    entry_date: string;
    entry_type: "other_income" | "expense";
    category: string;
    amount_paisa: number;
    description: string;
  }
): Promise<CashbookEntrySummary> {
  return apiRequest<CashbookEntrySummary>(`/schools/${schoolId}/finance/cashbook`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function approveCashbookExpense(
  schoolId: string,
  entryId: string
): Promise<CashbookEntrySummary> {
  return apiRequest<CashbookEntrySummary>(`/schools/${schoolId}/finance/cashbook/${entryId}/approve`, {
    method: "POST",
  });
}

export function listBankSettlements(schoolId: string): Promise<BankSettlementSummary[]> {
  return apiRequest<BankSettlementSummary[]>(`/schools/${schoolId}/finance/settlements`);
}

export function createBankSettlement(
  schoolId: string,
  payload: { receiving_account_id?: string; settlement_date: string; reference: string; amount_paisa: number }
): Promise<BankSettlementSummary> {
  return apiRequest<BankSettlementSummary>(`/schools/${schoolId}/finance/settlements`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function closeFinancePeriod(
  schoolId: string,
  periodKey: string
): Promise<FinancePeriodSummary> {
  return apiRequest<FinancePeriodSummary>(`/schools/${schoolId}/finance/periods/close`, {
    method: "POST",
    body: JSON.stringify({ period_key: periodKey }),
  });
}

export function reopenFinancePeriod(
  schoolId: string,
  periodKey: string,
  reason: string
): Promise<FinancePeriodSummary> {
  return apiRequest<FinancePeriodSummary>(`/schools/${schoolId}/finance/periods/reopen`, {
    method: "POST",
    body: JSON.stringify({ period_key: periodKey, reason }),
  });
}

async function downloadFinanceBlob(path: string, filename: string): Promise<void> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const response = await fetch(`${origin}/api/v1${path}`, { credentials: "include" });
  if (!response.ok) {
    throw new Error(`Download failed (${response.status})`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function downloadChallanPdf(schoolId: string, invoiceId: string): Promise<void> {
  return downloadFinanceBlob(
    `/schools/${schoolId}/finance/invoices/${invoiceId}/challan.pdf`,
    `challan-${invoiceId}.pdf`
  );
}

export function downloadReceiptPdf(schoolId: string, paymentId: string): Promise<void> {
  return downloadFinanceBlob(
    `/schools/${schoolId}/finance/payments/${paymentId}/receipt.pdf`,
    `receipt-${paymentId}.pdf`
  );
}

export function downloadFinanceCsv(schoolId: string, periodKey: string): Promise<void> {
  return downloadFinanceBlob(
    `/schools/${schoolId}/finance/reports/export.csv?period_key=${encodeURIComponent(periodKey)}`,
    `finance-${periodKey}.csv`
  );
}

// --- Documents & Print Templates (T35) ---

export interface PrintTemplateSummary {
  id: string;
  school_id: string;
  doc_type: string;
  name: string;
  version: number;
  logo_url: string | null;
  header_text: string;
  body_wording: string;
  signature_label: string;
  authorized_signer_name: string | null;
  is_active: boolean;
  created_at: string;
}

export interface IssuedDocumentSummary {
  id: string;
  school_id: string;
  template_id: string | null;
  template_version: number;
  doc_type: string;
  document_number: string;
  subject_type: string;
  subject_id: string;
  subject_name: string;
  logo_snapshot_url: string | null;
  header_snapshot: string;
  signature_snapshot: string;
  status: string;
  issued_at: string;
}

export function listPrintTemplates(schoolId: string): Promise<PrintTemplateSummary[]> {
  return apiRequest<PrintTemplateSummary[]>(`/schools/${schoolId}/documents/templates`);
}

export function createPrintTemplate(
  schoolId: string,
  payload: {
    doc_type:
      | "id_card"
      | "admission_letter"
      | "leaving_certificate"
      | "character_certificate"
      | "achievement_award"
      | "staff_experience"
      | "exam_slip"
      | "challan"
      | "report_card";
    name: string;
    logo_url?: string;
    header_text: string;
    body_wording?: string;
    signature_label?: string;
    authorized_signer_name?: string;
  }
): Promise<PrintTemplateSummary> {
  return apiRequest<PrintTemplateSummary>(`/schools/${schoolId}/documents/templates`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function issueIdCardBatch(
  schoolId: string,
  payload: { subject_type: "student" | "staff"; section_id?: string }
): Promise<IssuedDocumentSummary[]> {
  return apiRequest<IssuedDocumentSummary[]>(`/schools/${schoolId}/documents/id-cards/batch`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function issueCertificate(
  schoolId: string,
  payload: {
    doc_type:
      | "admission_letter"
      | "leaving_certificate"
      | "character_certificate"
      | "achievement_award"
      | "staff_experience";
    subject_type: "student" | "staff";
    subject_id: string;
    remarks?: string;
  }
): Promise<IssuedDocumentSummary> {
  return apiRequest<IssuedDocumentSummary>(`/schools/${schoolId}/documents/certificates`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listIssuedDocuments(schoolId: string): Promise<IssuedDocumentSummary[]> {
  return apiRequest<IssuedDocumentSummary[]>(`/schools/${schoolId}/documents/issued`);
}

export async function previewPrintTemplate(
  schoolId: string,
  payload: {
    doc_type: string;
    header_text: string;
    body_wording: string;
    authorized_signer_name: string;
    logo_url?: string;
  }
): Promise<Blob> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const res = await fetch(`${origin}/api/v1/schools/${schoolId}/documents/templates/preview`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": readCsrfCookie() },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Preview failed (${res.status})`);
  return res.blob();
}

export function downloadIssuedDocumentPdf(
  schoolId: string,
  docId: string,
  docNumber: string
): Promise<void> {
  return downloadFinanceBlob(
    `/schools/${schoolId}/documents/issued/${docId}/pdf`,
    `${docNumber}.pdf`
  );
}

// --- Exams, Marks & Published Results (T36, T37) ---

export interface GradingScaleSummary {
  id: string;
  name: string;
  version: number;
  bands_json: Array<{ label: string; min_percent: string; max_percent: string }>;
  rounding_decimals: number;
}

export interface ExamSessionSummary {
  id: string;
  name: string;
  term: string;
  grading_scale_id: string;
  require_approval: boolean;
  status: string;
}

export interface ExamAssessmentSummary {
  id: string;
  exam_session_id: string;
  section_id: string;
  subject_id: string;
  title: string;
  assessment_type: string;
  exam_date: string;
  room: string | null;
  theory_max_marks: string;
  practical_max_marks: string;
  weight_percent: string;
  revision: number;
}

export interface ScoreEntrySummary {
  id: string;
  assessment_id: string;
  student_id: string;
  status: string;
  theory_marks: string | null;
  practical_marks: string | null;
  remarks: string | null;
}

export interface ResultSnapshotSummary {
  id: string;
  exam_session_id: string;
  student_id: string;
  snapshot_version: number;
  marks_version_hash: string;
  status: string;
  percentage_text: string;
  grade_label: string;
  teacher_comment: string;
  review_comment: string | null;
  published_at: string | null;
  payload_json?: {
    components?: {
      assessment_id: string;
      title: string;
      status: string;
      obtained: string;
      max_marks: string;
    }[];
  };
}

export function listGradingScales(schoolId: string): Promise<GradingScaleSummary[]> {
  return apiRequest<GradingScaleSummary[]>(`/schools/${schoolId}/exams/grading-scales`);
}

export function createGradingScale(
  schoolId: string,
  payload: {
    name: string;
    rounding_decimals: number;
    bands: Array<{ label: string; min_percent: number; max_percent: number }>;
  }
): Promise<GradingScaleSummary> {
  return apiRequest<GradingScaleSummary>(`/schools/${schoolId}/exams/grading-scales`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listExamSessions(schoolId: string): Promise<ExamSessionSummary[]> {
  return apiRequest<ExamSessionSummary[]>(`/schools/${schoolId}/exams/sessions`);
}

export function createExamSession(
  schoolId: string,
  payload: { name: string; term: string; grading_scale_id: string; require_approval: boolean }
): Promise<ExamSessionSummary> {
  return apiRequest<ExamSessionSummary>(`/schools/${schoolId}/exams/sessions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listExamAssessments(schoolId: string): Promise<ExamAssessmentSummary[]> {
  return apiRequest<ExamAssessmentSummary[]>(`/schools/${schoolId}/exams/assessments`);
}

export function createExamAssessment(
  schoolId: string,
  payload: {
    exam_session_id: string;
    section_id: string;
    subject_id: string;
    title: string;
    assessment_type: "quiz" | "class_test" | "practical" | "midterm" | "final";
    exam_date: string;
    room?: string;
    theory_max_marks: number;
    practical_max_marks: number;
    weight_percent: number;
  }
): Promise<ExamAssessmentSummary> {
  return apiRequest<ExamAssessmentSummary>(`/schools/${schoolId}/exams/assessments`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function upsertExamScores(
  schoolId: string,
  assessmentId: string,
  entries: Array<{
    student_id: string;
    status: "scored" | "absent" | "missing" | "exempt";
    theory_marks?: number | null;
    practical_marks?: number | null;
  }>
): Promise<ScoreEntrySummary[]> {
  return apiRequest<ScoreEntrySummary[]>(`/schools/${schoolId}/exams/assessments/${assessmentId}/scores`, {
    method: "PUT",
    body: JSON.stringify({ entries }),
  });
}

export function listExamScores(schoolId: string, assessmentId: string): Promise<ScoreEntrySummary[]> {
  return apiRequest<ScoreEntrySummary[]>(`/schools/${schoolId}/exams/assessments/${assessmentId}/scores`);
}

export function getClassResults(
  schoolId: string,
  sessionId: string,
  sectionId: string
): Promise<ClassResultsOut> {
  return apiRequest<ClassResultsOut>(
    `/schools/${schoolId}/exams/sessions/${sessionId}/sections/${sectionId}/results`
  );
}

export function saveAssessmentWeights(
  schoolId: string,
  sessionId: string,
  sectionId: string,
  weights: { assessment_id: string; weight_percent: number }[]
): Promise<AssessmentOut[]> {
  return apiRequest<AssessmentOut[]>(
    `/schools/${schoolId}/exams/sessions/${sessionId}/sections/${sectionId}/weights`,
    { method: "PUT", body: JSON.stringify({ weights }) }
  );
}

export function submitResultSnapshot(
  schoolId: string,
  payload: { exam_session_id: string; student_id: string; teacher_comment: string }
): Promise<ResultSnapshotSummary> {
  return apiRequest<ResultSnapshotSummary>(`/schools/${schoolId}/results/submit`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function approveResultSnapshot(
  schoolId: string,
  snapshotId: string,
  comment = "Approved"
): Promise<ResultSnapshotSummary> {
  return apiRequest<ResultSnapshotSummary>(`/schools/${schoolId}/results/${snapshotId}/approve`, {
    method: "POST",
    body: JSON.stringify({ comment }),
  });
}

export function rejectResultSnapshot(
  schoolId: string,
  snapshotId: string,
  comment: string
): Promise<ResultSnapshotSummary> {
  return apiRequest<ResultSnapshotSummary>(`/schools/${schoolId}/results/${snapshotId}/reject`, {
    method: "POST",
    body: JSON.stringify({ comment }),
  });
}

export async function previewReportCard(schoolId: string, snapshotId: string): Promise<Blob> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const res = await fetch(`${origin}/api/v1/schools/${schoolId}/results/${snapshotId}/report-card/preview`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`The report card could not be shown (${res.status})`);
  return res.blob();
}

export function publishResultSnapshot(
  schoolId: string,
  snapshotId: string
): Promise<ResultSnapshotSummary> {
  return apiRequest<ResultSnapshotSummary>(`/schools/${schoolId}/results/${snapshotId}/publish`, {
    method: "POST",
  });
}

export function getFamilyPublishedResults(
  schoolId: string,
  studentId: string
): Promise<ResultSnapshotSummary[]> {
  return apiRequest<ResultSnapshotSummary[]>(
    `/schools/${schoolId}/family/children/${studentId}/results`
  );
}

export function downloadMarkRegisterCsv(schoolId: string, assessmentId: string): Promise<void> {
  return downloadFinanceBlob(
    `/schools/${schoolId}/exams/assessments/${assessmentId}/register.csv`,
    `mark-register-${assessmentId}.csv`
  );
}

export function downloadReportCardPdf(schoolId: string, snapshotId: string): Promise<void> {
  return downloadFinanceBlob(
    `/schools/${schoolId}/results/${snapshotId}/report-card.pdf`,
    `report-card-${snapshotId}.pdf`
  );
}

// --- Academic History & Trends (T38) ---

export interface HistoricEnrolmentResultSummary {
  enrolment_id: string;
  section_id: string;
  section_name: string;
  school_year_name: string;
  starts_on: string;
  ends_on: string | null;
  published_results: ResultSnapshotSummary[];
}

export function getStudentAcademicHistory(
  schoolId: string,
  studentId: string
): Promise<HistoricEnrolmentResultSummary[]> {
  return apiRequest<HistoricEnrolmentResultSummary[]>(
    `/schools/${schoolId}/exams/students/${studentId}/academic-history`
  );
}

// --- Owner & Office Dashboards (T39) ---

export interface CampusFinancialRowSummary {
  campus_id: string | null;
  campus_name: string;
  receipts_paisa: number;
  other_income_paisa: number;
  expenses_paisa: number;
  refunds_paisa: number;
  net_paisa: number;
}

export interface OwnerOverviewSummary {
  period_key: string;
  campus_id: string | null;
  active_enrolments: number;
  attendance_present_today: number;
  pending_admissions: number;
  outstanding_dues_paisa: number;
  receipts_paisa: number;
  other_income_paisa: number;
  expenses_paisa: number;
  refunds_paisa: number;
  net_paisa: number;
  campus_breakdown: CampusFinancialRowSummary[];
  total_available_funds_paisa?: number;
  account_balances?: {
    id: string;
    name: string;
    account_type: string;
    available_balance_paisa: number;
  }[];
  salaries_paid_paisa?: number;
  outstanding_salaries_paisa?: number;
  pending_payroll_approval_count?: number;
  insufficient_funds_alert?: boolean;
}

export interface ReceptionQueueSummary {
  open_enquiries: number;
  pending_admissions: number;
  issued_documents_count: number;
  active_students_count?: number;
  pending_guardian_verifications?: number;
}

export interface AccountsQueueSummary {
  period_key: string;
  total_collections_paisa: number;
  outstanding_dues_paisa: number;
  pending_expense_approvals: number;
  unmatched_bank_settlements: number;
}

export function getOwnerOverview(
  schoolId: string,
  periodKey: string,
  campusId?: string
): Promise<OwnerOverviewSummary> {
  const params = new URLSearchParams({ period_key: periodKey });
  if (campusId) params.set("campus_id", campusId);
  return apiRequest<OwnerOverviewSummary>(`/schools/${schoolId}/dashboards/owner?${params.toString()}`);
}

export function getReceptionQueue(schoolId: string): Promise<ReceptionQueueSummary> {
  return apiRequest<ReceptionQueueSummary>(`/schools/${schoolId}/dashboards/reception`);
}

export function getAccountsQueue(
  schoolId: string,
  periodKey: string
): Promise<AccountsQueueSummary> {
  return apiRequest<AccountsQueueSummary>(
    `/schools/${schoolId}/dashboards/accounts?period_key=${encodeURIComponent(periodKey)}`
  );
}

export function getTeacherDashboard(schoolId: string): Promise<TeacherDashboardOut> {
  return apiRequest<TeacherDashboardOut>(`/schools/${schoolId}/dashboards/teacher`);
}

// --- School Core Gate (T40) ---

export interface SchoolCoreGateResponse {
  passed: boolean;
  checks: Array<{ key: string; passed: boolean; detail: string }>;
  training_guide_steps: string[];
}

export function runSchoolCoreGate(schoolId: string): Promise<SchoolCoreGateResponse> {
  return apiRequest<SchoolCoreGateResponse>(`/schools/${schoolId}/rehearsal/school-core-gate`, {
    method: "POST",
  });
}

// --- Staff Ops, Timetable & Cover (T41, T42) ---

export interface StaffLeaveRequestSummary {
  id: string;
  staff_id: string;
  leave_type: string;
  start_date: string;
  end_date: string;
  days_count: number;
  reason: string;
  status: string;
}

export interface TimetableSlotSummary {
  id: string;
  day_of_week: number;
  period_id: string;
  section_id: string;
  subject_id: string;
  staff_id: string;
  room_id: string;
  effective_from: string;
  status: string;
}

export function getStaffDay(schoolId: string, day: string): Promise<StaffDayOut> {
  return apiRequest<StaffDayOut>(`/schools/${schoolId}/staff-ops/attendance/day?attendance_date=${day}`);
}

export function markStaffAttendance(schoolId: string, payload: StaffAttendanceBulk): Promise<StaffAttendanceOut[]> {
  return apiRequest<StaffAttendanceOut[]>(`/schools/${schoolId}/staff-ops/attendance/bulk`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function correctStaffAttendance(
  schoolId: string,
  recordId: string,
  payload: StaffAttendanceCorrectRequest
): Promise<StaffAttendanceOut> {
  return apiRequest<StaffAttendanceOut>(`/schools/${schoolId}/staff-ops/attendance/${recordId}/correct`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listStaffLeaveRequests(schoolId: string): Promise<StaffLeaveRow[]> {
  return apiRequest<StaffLeaveRow[]>(`/schools/${schoolId}/staff-ops/leave-requests`);
}

export function listStaffBalances(schoolId: string, year: number): Promise<StaffBalancesRow[]> {
  return apiRequest<StaffBalancesRow[]>(`/schools/${schoolId}/staff-ops/leave-balances/all?year=${year}`);
}

export type LeaveType = MyLeaveCreate["leave_type"] & string;

export function getMyLeave(schoolId: string, year: number): Promise<MyLeaveOut> {
  return apiRequest<MyLeaveOut>(`/schools/${schoolId}/staff-ops/my-leave?year=${year}`);
}

export function requestMyLeave(schoolId: string, payload: MyLeaveCreate): Promise<StaffLeaveRequestSummary> {
  return apiRequest<StaffLeaveRequestSummary>(`/schools/${schoolId}/staff-ops/my-leave`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function withdrawMyLeave(schoolId: string, requestId: string): Promise<StaffLeaveRequestSummary> {
  return apiRequest<StaffLeaveRequestSummary>(`/schools/${schoolId}/staff-ops/my-leave/${requestId}/withdraw`, {
    method: "POST",
  });
}

export function listTimetableSlots(schoolId: string): Promise<TimetableSlotSummary[]> {
  return apiRequest<TimetableSlotSummary[]>(`/schools/${schoolId}/timetable/slots`);
}

export function getCoverDay(schoolId: string, day: string): Promise<CoverDayOut> {
  return apiRequest<CoverDayOut>(`/schools/${schoolId}/timetable/covers/day?cover_date=${day}`);
}

export function listCovers(schoolId: string, from: string): Promise<CoverRow[]> {
  return apiRequest<CoverRow[]>(`/schools/${schoolId}/timetable/covers?from_date=${from}`);
}

export function assignCover(schoolId: string, payload: CoverAssignRequest): Promise<CoverAssignmentOut> {
  return apiRequest<CoverAssignmentOut>(`/schools/${schoolId}/timetable/covers`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelCoverAssignment(schoolId: string, coverId: string): Promise<CoverAssignmentOut> {
  return apiRequest<CoverAssignmentOut>(`/schools/${schoolId}/timetable/covers/${coverId}/cancel`, {
    method: "POST",
  });
}

// --- Planning, Syllabus & Early Support Flags (T43) ---

export interface EarlySupportFlagHistoryItem {
  status: string;
  decision_note: string;
  actor_user_id: string;
  actor_name: string;
  decided_at: string;
}

export interface EarlySupportFlagSummary {
  can_dismiss?: boolean;
  id: string;
  school_id?: string;
  student_id: string;
  student_name?: string;
  admission_no?: string;
  class_name?: string;
  section_name?: string;
  source_type: string;
  origin?: string;
  raised_by_name?: string;
  reason: string;
  evidence_json?: Record<string, unknown>;
  status: string;
  decision_note: string | null;
  decided_by_name?: string | null;
  decided_at?: string | null;
  history_json?: EarlySupportFlagHistoryItem[];
  created_at?: string;
}

export interface SupportFlagStudentOption {
  student_id: string;
  student_name: string;
  admission_no: string;
  class_name: string;
  section_id: string;
  section_name: string;
}

export interface SupportFlagThresholds {
  flag_failed_result: boolean;
  flag_failed_subjects: boolean;
  flag_consistently_low: boolean;
  low_score_pct: number;
  low_score_count: number;
  repeated_absences_days: number;
  falling_scores_drop_pct: number;
  unfinished_work_count: number;
}

export function getLessonReviewPolicy(schoolId: string) {
  return apiRequest<import("../../generated/schema").LessonReviewPolicy>(`/schools/${schoolId}/planning/review-policy`);
}

export function listLessonPlans(schoolId: string): Promise<LessonPlanOut[]> {
  return apiRequest<LessonPlanOut[]>(`/schools/${schoolId}/planning/lesson-plans`);
}

export function saveLessonPlans(schoolId: string, payload: LessonPlanSave): Promise<LessonPlanOut[]> {
  return apiRequest<LessonPlanOut[]>(`/schools/${schoolId}/planning/lesson-plans`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listLessonPlanHistory(schoolId: string, weekKey: string): Promise<LessonPlanOut[]> {
  return apiRequest<LessonPlanOut[]>(`/schools/${schoolId}/planning/lesson-plans/${weekKey}/history`);
}

export function reviewLessonPlan(
  schoolId: string,
  planId: string,
  payload: { decision: "reviewed" | "returned"; comment: string }
): Promise<LessonPlanOut> {
  return apiRequest<LessonPlanOut>(`/schools/${schoolId}/planning/lesson-plans/${planId}/review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listSyllabusTopics(schoolId: string): Promise<SyllabusTopicOut[]> {
  return apiRequest<SyllabusTopicOut[]>(`/schools/${schoolId}/planning/syllabus`);
}

export function createSyllabusTopic(
  schoolId: string,
  payload: SyllabusTopicCreate
): Promise<SyllabusTopicOut> {
  return apiRequest<SyllabusTopicOut>(`/schools/${schoolId}/planning/syllabus`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateSyllabusProgress(
  schoolId: string,
  topicId: string,
  coveragePercent: number
): Promise<SyllabusTopicOut> {
  return apiRequest<SyllabusTopicOut>(`/schools/${schoolId}/planning/syllabus/${topicId}/progress`, {
    method: "PATCH",
    body: JSON.stringify({ coverage_percent: coveragePercent }),
  });
}

export function deleteSyllabusTopic(schoolId: string, topicId: string): Promise<void> {
  return apiRequest<void>(`/schools/${schoolId}/planning/syllabus/${topicId}`, { method: "DELETE" });
}

export function listEarlySupportFlags(
  schoolId: string,
  status?: string
): Promise<EarlySupportFlagSummary[]> {
  const qs = status && status !== "all" ? `?status=${encodeURIComponent(status)}` : "";
  return apiRequest<EarlySupportFlagSummary[]>(`/schools/${schoolId}/planning/support-flags${qs}`);
}

export function createEarlySupportFlag(
  schoolId: string,
  payload: {
    student_id: string;
    source_type: "repeated_absences" | "falling_scores" | "unfinished_work";
    reason: string;
    evidence_note?: string | null;
  }
): Promise<EarlySupportFlagSummary> {
  return apiRequest<EarlySupportFlagSummary>(`/schools/${schoolId}/planning/support-flags`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function scanEarlySupportFlags(
  schoolId: string
): Promise<{ created_count: number; skipped_duplicates: number }> {
  return apiRequest(`/schools/${schoolId}/planning/support-flags/scan`, {
    method: "POST",
  });
}

export function listSupportFlagStudents(schoolId: string): Promise<SupportFlagStudentOption[]> {
  return apiRequest<SupportFlagStudentOption[]>(
    `/schools/${schoolId}/planning/support-flags/students`
  );
}

export function getSupportFlagThresholds(schoolId: string): Promise<SupportFlagThresholds> {
  return apiRequest<SupportFlagThresholds>(
    `/schools/${schoolId}/planning/support-flags/thresholds`
  );
}

export function updateSupportFlagThresholds(
  schoolId: string,
  payload: SupportFlagThresholds
): Promise<SupportFlagThresholds> {
  return apiRequest<SupportFlagThresholds>(
    `/schools/${schoolId}/planning/support-flags/thresholds`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}

export function decideEarlySupportFlag(
  schoolId: string,
  flagId: string,
  payload: { status: "reviewed" | "family_contacted" | "dismissed"; decision_note: string }
): Promise<EarlySupportFlagSummary> {
  return apiRequest<EarlySupportFlagSummary>(
    `/schools/${schoolId}/planning/support-flags/${flagId}/decide`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

// --- Payroll (T45) ---

export interface PayslipSummary {
  id: string;
  staff_id: string;
  base_salary_paisa: number;
  allowances_paisa: number;
  deductions_paisa: number;
  unpaid_leave_days: number;
  leave_deduction_paisa: number;
  net_pay_paisa: number;
  paid_paisa?: number;
  outstanding_paisa?: number;
  payment_status?: string;
}

export interface PayrollRunSummary {
  needs_recalculation: boolean;
  revision: string | null;
  missing_staff_ids: string[];
  id: string;
  period_key: string;
  status: string;
  total_net_paisa: number;
  paid_paisa?: number;
  outstanding_paisa?: number;
  payment_status?: string;
  legacy_review_required?: boolean;
  legacy_entries?: { id: string; entry_date: string; amount_paisa: number; reversed: boolean }[];
  /** How much of this month is already in the cashbook as an expense. */
  cashbook_paisa: number;
  approved_at?: string | null;
  posted_at: string | null;
  payslips: PayslipSummary[];
}

export interface SalaryPaymentSummary {
  id: string;
  school_id: string;
  payroll_run_id: string;
  payslip_id: string;
  staff_id: string;
  financial_account_id: string;
  account_name: string;
  payment_method: "cash" | "bank_transfer" | "easypaisa" | "jazzcash" | "other";
  amount_paisa: number;
  payment_date: string;
  reference: string;
  transaction_reference: string | null;
  notes: string | null;
  status: string;
  created_at: string;
}

export function listPayrollRuns(schoolId: string): Promise<PayrollRunSummary[]> {
  return apiRequest<PayrollRunSummary[]>(`/schools/${schoolId}/payroll/runs`);
}

export interface MyPayslip extends PayslipSummary {
  period_key: string;
  run_status?: string;
  posted_at: string | null;
  approved_at?: string | null;
  payments?: SalaryPaymentSummary[];
}

export interface SalarySummary {
  effective_from: string;
  id: string;
  staff_id: string;
  base_salary_paisa: number;
  allowances_paisa: number;
  deductions_paisa: number;
}

export function listMyPayslips(schoolId: string): Promise<MyPayslip[]> {
  return apiRequest<MyPayslip[]>(`/schools/${schoolId}/payroll/my-payslips`);
}

export function listSalaries(schoolId: string, month?: string): Promise<SalarySummary[]> {
  const query = month ? `?period_key=${encodeURIComponent(month)}` : "";
  return apiRequest<SalarySummary[]>(`/schools/${schoolId}/payroll/salaries${query}`);
}

export function addMissingPayslips(schoolId: string, runId: string, paidOn: string, accountId: string): Promise<PayrollRunSummary> {
  return apiRequest<PayrollRunSummary>(`/schools/${schoolId}/payroll/runs/${runId}/add-missing`, {
    method: "POST",
    body: JSON.stringify({ paid_on: paidOn, financial_account_id: accountId }),
  });
}

/** For a month posted before salaries went into the cashbook by themselves. */
export function recordSalariesPaid(schoolId: string, runId: string, paidOn: string, accountId: string): Promise<PayrollRunSummary> {
  return apiRequest<PayrollRunSummary>(`/schools/${schoolId}/payroll/runs/${runId}/record-paid`, {
    method: "POST",
    body: JSON.stringify({ paid_on: paidOn, financial_account_id: accountId }),
  });
}

export function downloadPayslipPdf(schoolId: string, payslipId: string, month: string): Promise<void> {
  return downloadFinanceBlob(`/schools/${schoolId}/payroll/payslips/${payslipId}/pdf`, `payslip-${month}.pdf`);
}

/** "2026-12" reads as "December 2026"; anything else is shown as it is. */
export function monthName(periodKey: string): string {
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(periodKey)) return periodKey;
  return new Date(`${periodKey}-01T00:00:00Z`).toLocaleDateString("en-GB", {
    timeZone: "UTC",
    month: "long",
    year: "numeric",
  });
}

export function preparePayrollRun(
  schoolId: string,
  periodKey: string
): Promise<PayrollRunSummary> {
  return apiRequest<PayrollRunSummary>(`/schools/${schoolId}/payroll/runs/prepare`, {
    method: "POST",
    body: JSON.stringify({ period_key: periodKey }),
  });
}

export function postPayrollRun(
  schoolId: string,
  runId: string,
  paidOn: string,
  revision: string | null
): Promise<PayrollRunSummary> {
  return apiRequest<PayrollRunSummary>(`/schools/${schoolId}/payroll/runs/${runId}/post`, {
    method: "POST",
    body: JSON.stringify({ paid_on: paidOn, reviewed_revision: revision }),
  });
}

export function approvePayrollRun(
  schoolId: string,
  runId: string,
  revision: string | null
): Promise<PayrollRunSummary> {
  return apiRequest<PayrollRunSummary>(`/schools/${schoolId}/payroll/runs/${runId}/approve`, {
    method: "POST",
    body: JSON.stringify({ reviewed_revision: revision }),
  });
}

export function reverseLegacySalary(schoolId: string, runId: string, entryId: string, reason: string, date: string) {
  return apiRequest<void>(`/schools/${schoolId}/payroll/runs/${runId}/legacy/${entryId}/reverse`, {
    method: "POST",
    body: JSON.stringify({ reason, reversal_date: date, confirmed_error_or_recovery: true }),
  });
}

export function reopenPayrollRun(
  schoolId: string,
  runId: string,
  reason: string
): Promise<PayrollRunSummary> {
  return apiRequest<PayrollRunSummary>(`/schools/${schoolId}/payroll/runs/${runId}/reopen`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function payIndividualPayslip(
  schoolId: string,
  runId: string,
  payslipId: string,
  payload: {
    financial_account_id: string;
    payment_method: SalaryPaymentSummary["payment_method"];
    amount_paisa: number;
    payment_date: string;
    transaction_reference?: string | null;
    notes?: string | null;
  },
  idempotencyKey: string
): Promise<SalaryPaymentSummary> {
  return apiRequest<SalaryPaymentSummary>(
    `/schools/${schoolId}/payroll/runs/${runId}/payslips/${payslipId}/pay`,
    {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(payload),
    }
  );
}

export function payBulkSalaries(
  schoolId: string,
  runId: string,
  payload: {
    financial_account_id: string;
    payment_method: SalaryPaymentSummary["payment_method"];
    payment_date: string;
    transaction_reference?: string | null;
    notes?: string | null;
    payslip_ids?: string[] | null;
  },
  idempotencyKey: string
): Promise<PayrollRunSummary> {
  return apiRequest<PayrollRunSummary>(`/schools/${schoolId}/payroll/runs/${runId}/pay-all`, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(payload),
  });
}

export function listRunSalaryPayments(
  schoolId: string,
  runId: string
): Promise<SalaryPaymentSummary[]> {
  return apiRequest<SalaryPaymentSummary[]>(`/schools/${schoolId}/payroll/runs/${runId}/payments`);
}

export function reverseSalaryPayment(
  schoolId: string,
  paymentId: string,
  reason: string,
  reversalDate?: string
): Promise<{ id: string; amount_paisa: number; reversal_date: string; reason: string }> {
  return apiRequest(`/schools/${schoolId}/payroll/payments/${paymentId}/reverse`, {
    method: "POST",
    body: JSON.stringify({ reason, reversal_date: reversalDate ?? null }),
  });
}

export async function downloadSalaryPaymentReceiptPdf(
  schoolId: string,
  paymentId: string,
  reference: string
): Promise<void> {
  return downloadFinanceBlob(
    `/schools/${schoolId}/payroll/payments/${paymentId}/receipt.pdf`,
    `salary-receipt-${reference}.pdf`
  );
}

// --- Library, Stock & Assets (T46) ---

export interface LibraryCopySummary {
  id: string;
  title_id: string;
  barcode: string;
  status: string;
}

export interface StockItemSummary {
  id: string;
  category: string;
  name: string;
  total_quantity: number;
}

export interface SchoolAssetSummary {
  id: string;
  asset_tag: string;
  name: string;
  status: string;
  maintenance_logs: Array<{ id: string; issue: string; resolution: string | null }>;
}

export function listLibraryCopies(schoolId: string): Promise<LibraryCopySummary[]> {
  return apiRequest<LibraryCopySummary[]>(`/schools/${schoolId}/operations/library/copies`);
}

export function listStockItems(schoolId: string): Promise<StockItemSummary[]> {
  return apiRequest<StockItemSummary[]>(`/schools/${schoolId}/operations/stock/items`);
}

export function listSchoolAssets(schoolId: string): Promise<SchoolAssetSummary[]> {
  return apiRequest<SchoolAssetSummary[]>(`/schools/${schoolId}/operations/assets`);
}

// --- Transport, Visitors, Conduct & Bulk Batches (T47, T48, T49) ---

export interface TransportRouteSummary {
  id: string;
  route_name: string;
  vehicle_no: string;
  driver_name: string;
}

export interface VisitorLogSummary {
  id: string;
  visitor_name: string;
  purpose: string;
  checked_in_at: string;
  checked_out_at: string | null;
}

export interface ConductCaseSummary {
  id: string;
  student_id: string;
  incident_date: string;
  category: string;
  private_narrative: string;
  guardian_summary: string;
  share_with_guardian: boolean;
  status: string;
  student_name: string;
  actions: { id: string; action_taken: string; created_at: string }[];
}

/** What a verified guardian sees: never the private narrative or the staff's follow-ups. */
export interface FamilyConductMessage {
  id: string;
  incident_date: string;
  category: string;
  guardian_summary: string;
}

export function getFamilyChildConduct(schoolId: string, studentId: string): Promise<FamilyConductMessage[]> {
  return apiRequest<FamilyConductMessage[]>(`/schools/${schoolId}/family/children/${studentId}/conduct`);
}

export function setConductGuardianMessage(
  schoolId: string,
  caseId: string,
  payload: { guardian_summary: string; share_with_guardian: boolean }
): Promise<void> {
  return apiRequest<void>(`/schools/${schoolId}/conduct/cases/${caseId}/guardian-message`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export interface BulkDocumentBatchOutSummary {
  id: string;
  batch_key: string;
  doc_type: string;
  total_count: number;
  processed_count: number;
  newly_issued_count: number;
  status: string;
}

export function listTransportRoutes(schoolId: string): Promise<TransportRouteSummary[]> {
  return apiRequest<TransportRouteSummary[]>(`/schools/${schoolId}/operations/transport/routes`);
}

export function listVisitors(schoolId: string): Promise<VisitorLogSummary[]> {
  return apiRequest<VisitorLogSummary[]>(`/schools/${schoolId}/operations/visitors`);
}

export function listConductCases(schoolId: string): Promise<ConductCaseSummary[]> {
  return apiRequest<ConductCaseSummary[]>(`/schools/${schoolId}/conduct/cases`);
}

export function createConductCase(
  schoolId: string,
  payload: {
    student_id: string;
    incident_date: string;
    category: string;
    private_narrative: string;
    guardian_summary?: string;
    share_with_guardian?: boolean;
  }
): Promise<ConductCaseSummary> {
  return apiRequest<ConductCaseSummary>(`/schools/${schoolId}/conduct/cases`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function runBulkDocumentBatch(
  schoolId: string,
  payload: { batch_key: string; doc_type: "id_card" | "character_certificate" | "exam_slip" }
): Promise<BulkDocumentBatchOutSummary> {
  return apiRequest<BulkDocumentBatchOutSummary>(`/schools/${schoolId}/documents/bulk-batches`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --- Year-End Rollover, Feature Requests & Operations Gate (T50, T51, T52) ---

export interface RolloverBatchSummary {
  id: string;
  batch_key: string;
  version: number;
  status: string;
  exceptions_json: Array<{ student_id: string; error: string }>;
  items: Array<{ id: string; student_id: string; decision: string }>;
}

export interface FeatureRequestSummary {
  id: string;
  title: string;
  description: string;
  visibility: string;
  is_bespoke_estimate: boolean;
  status: string;
  vote_count: number;
  is_own_school: boolean;
}

export interface RolloverCandidate {
  student_id: string;
  admission_no: string;
  full_name: string;
  source_enrolment_id: string;
  section_id: string;
  section_name: string;
  class_name: string;
  roll_no: string;
}

export interface RolloverSection {
  id: string;
  code: string;
  name: string;
  class_name: string;
  campus_name?: string | null;
}

export interface RolloverItemInput {
  student_id: string;
  source_enrolment_id: string;
  decision: "promote" | "retain" | "graduate" | "transfer" | "withdraw";
  target_section_id?: string | null;
  target_roll_no?: string | null;
}

export function listRolloverCandidates(
  schoolId: string,
  fromYearId: string
): Promise<RolloverCandidate[]> {
  return apiRequest<RolloverCandidate[]>(
    `/schools/${schoolId}/rollovers/candidates?from_year_id=${encodeURIComponent(fromYearId)}`
  );
}

export function listRolloverSections(
  schoolId: string,
  yearId: string
): Promise<RolloverSection[]> {
  return apiRequest<RolloverSection[]>(
    `/schools/${schoolId}/rollovers/sections?year_id=${encodeURIComponent(yearId)}`
  );
}

export function deleteRolloverDraft(schoolId: string, batchId: string): Promise<void> {
  return apiRequest<void>(`/schools/${schoolId}/rollovers/${batchId}`, { method: "DELETE" });
}

export function listRolloverBatches(schoolId: string): Promise<RolloverBatchSummary[]> {
  return apiRequest<RolloverBatchSummary[]>(`/schools/${schoolId}/rollovers`);
}

export function commitRolloverBatch(
  schoolId: string,
  batchId: string
): Promise<RolloverBatchSummary> {
  return apiRequest<RolloverBatchSummary>(`/schools/${schoolId}/rollovers/${batchId}/commit`, {
    method: "POST",
  });
}

export function reverseRolloverBatch(
  schoolId: string,
  batchId: string
): Promise<RolloverBatchSummary> {
  return apiRequest<RolloverBatchSummary>(`/schools/${schoolId}/rollovers/${batchId}/reverse`, {
    method: "POST",
  });
}

export function listFeatureRequests(schoolId: string): Promise<FeatureRequestSummary[]> {
  return apiRequest<FeatureRequestSummary[]>(`/schools/${schoolId}/feature-requests`);
}

export function voteFeatureRequest(
  schoolId: string,
  requestId: string
): Promise<FeatureRequestSummary> {
  return apiRequest<FeatureRequestSummary>(`/schools/${schoolId}/feature-requests/${requestId}/vote`, {
    method: "POST",
  });
}

export function runOperationsGate(schoolId: string): Promise<SchoolCoreGateResponse> {
  return apiRequest<SchoolCoreGateResponse>(`/schools/${schoolId}/rehearsal/operations-gate`, {
    method: "POST",
  });
}

export interface ExtensionAssessmentItem {
  extension_key: string;
  title: string;
  status: "approved" | "disabled" | "deferred";
  adoption_ready: boolean;
  cost_impact: string;
  data_sharing_scope: string;
  quality_gate: string;
  rollback_action: string;
  support_owner: string;
  off_switch_verified: boolean;
  manual_fallback: string;
}

export interface ExtensionRolloutGateResponse {
  passed: boolean;
  checks: { key: string; passed: boolean; detail: string }[];
  extensions: ExtensionAssessmentItem[];
  deferred_extensions: string[];
  training_guide_steps: string[];
}

export interface FullHandoffGateResponse {
  passed: boolean;
  checks: { key: string; passed: boolean; detail: string }[];
  approved_scope_summary: string[];
  deferred_scope: string[];
  export_runbook_commands: string[];
  training_guide_steps: string[];
}

export function runExtensionRolloutGate(
  schoolId: string,
  deferredExtensions?: string[]
): Promise<ExtensionRolloutGateResponse> {
  return apiRequest<ExtensionRolloutGateResponse>(`/schools/${schoolId}/rehearsal/extension-gate`, {
    method: "POST",
    body: deferredExtensions ? JSON.stringify({ deferred_extensions: deferredExtensions }) : undefined,
  });
}

export function runFullProductHandoffGate(schoolId: string): Promise<FullHandoffGateResponse> {
  return apiRequest<FullHandoffGateResponse>(
    `/schools/${schoolId}/rehearsal/full-handoff-gate`,
    { method: "POST" }
  );
}

// --- Online Payment Providers & OCR Register Intake (T53, T54, T55) ---

export interface ProviderBindingSummary {
  id: string;
  provider_code: string;
  account_ref: string;
  sandbox_mode: boolean;
  is_enabled: boolean;
}

export interface OnlineIntentSummary {
  id: string;
  intent_ref: string;
  provider_code: string;
  amount_paisa: number;
  status: string;
}

export function listProviderBindings(schoolId: string): Promise<ProviderBindingSummary[]> {
  return apiRequest<ProviderBindingSummary[]>(`/schools/${schoolId}/finance/providers`);
}

export function createOnlinePaymentIntent(
  schoolId: string,
  payload: {
    student_id: string;
    invoice_id?: string;
    provider_code: "jazzcash" | "easypaisa" | "bank_sandbox";
    amount_paisa: number;
  }
): Promise<OnlineIntentSummary> {
  return apiRequest<OnlineIntentSummary>(`/schools/${schoolId}/finance/online/intents`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

const ocrBase = (schoolId: string) => `/schools/${schoolId}/imports/ocr`;

export const getOcrOverview = (schoolId: string) => apiRequest<OcrOverview>(ocrBase(schoolId));

export const uploadOcrRegister = (schoolId: string, payload: OcrBatchCreateRequest) =>
  apiRequest<OcrBatchOut>(ocrBase(schoolId), { method: "POST", body: JSON.stringify(payload) });

export const getOcrRegister = (schoolId: string, batchId: string) =>
  apiRequest<OcrBatchOut>(`${ocrBase(schoolId)}/${batchId}`);

export const discardOcrRegister = (schoolId: string, batchId: string) =>
  apiRequest<void>(`${ocrBase(schoolId)}/${batchId}`, { method: "DELETE" });

export const readOcrPage = (schoolId: string, batchId: string, page: number) =>
  apiRequest<OcrBatchOut>(`${ocrBase(schoolId)}/${batchId}/pages/${page}/read`, { method: "POST" });

export async function fetchOcrPage(
  schoolId: string,
  batchId: string,
  page: number
): Promise<Blob> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const response = await fetch(`${origin}/api/v1${ocrBase(schoolId)}/${batchId}/pages/${page}`, {
    credentials: "include",
  });
  if (!response.ok) {
    throw new Error(`The page could not be loaded (${response.status})`);
  }
  return response.blob();
}

export const addOcrRow = (
  schoolId: string,
  batchId: string,
  page: number,
  record: Partial<OcrRecord>
) =>
  apiRequest<OcrBatchOut>(`${ocrBase(schoolId)}/${batchId}/pages/${page}/rows`, {
    method: "POST",
    body: JSON.stringify(record),
  });

export const saveOcrRow = (schoolId: string, rowId: string, payload: OcrRowVerifyRequest) =>
  apiRequest<OcrBatchOut>(`${ocrBase(schoolId)}/rows/${rowId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const deleteOcrRow = (schoolId: string, rowId: string) =>
  apiRequest<OcrBatchOut>(`${ocrBase(schoolId)}/rows/${rowId}`, { method: "DELETE" });

export const approveOcrRegister = (schoolId: string, batchId: string) =>
  apiRequest<OcrBatchOut>(`${ocrBase(schoolId)}/${batchId}/approve`, { method: "POST" });

export const commitOcrRegister = (schoolId: string, batchId: string) =>
  apiRequest<OcrBatchOut>(`${ocrBase(schoolId)}/${batchId}/commit`, { method: "POST" });

// --- Weekly Summaries, Scheduling Assistant & Custom Forms/Reports (T56, T57, T58) ---

export interface CustomFormSummary {
  id: string;
  form_key: string;
  title: string;
  version: number;
  fields_json: Array<{ key: string; label: string; field_type: string; required: boolean }>;
  is_active: boolean;
}

export interface SafeReportOutSummary {
  dataset: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
}

export function listCustomForms(schoolId: string): Promise<CustomFormSummary[]> {
  return apiRequest<CustomFormSummary[]>(`/schools/${schoolId}/forms/definitions`);
}

export function createCustomFormVersion(
  schoolId: string,
  payload: {
    form_key: string;
    title: string;
    fields: Array<{ key: string; label: string; field_type: "text" | "number" | "date" | "select" | "boolean"; required: boolean }>;
  }
): Promise<CustomFormSummary> {
  return apiRequest<CustomFormSummary>(`/schools/${schoolId}/forms/definitions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function runSafeCustomReport(
  schoolId: string,
  payload: { dataset: "students" | "fee_invoices" | "exam_results"; columns: string[] }
): Promise<SafeReportOutSummary> {
  return apiRequest<SafeReportOutSummary>(`/schools/${schoolId}/forms/reports/run`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --- Phase 3 Governance, Audit, Files, Operations & Missing Creators ---

export interface AuditEventItem {
  id: string;
  actor_user_id: string | null;
  actor_context: string;
  action: string;
  target_type: string;
  target_id: string;
  metadata_json: Record<string, unknown>;
  occurred_at: string;
}

export interface AuditEventPage {
  items: Array<AuditEventItem & { actor_name?: string | null; reason?: string | null }>;
  total: number;
  page: number;
  page_size: number;
}

export function listAuditEvents(schoolId: string, action?: string): Promise<AuditEventItem[]> {
  const qs = action ? `?action=${encodeURIComponent(action)}` : "";
  return apiRequest<AuditEventItem[]>(`/schools/${schoolId}/audit-events${qs}`);
}

export function browseAuditEvents(
  schoolId: string,
  params: {
    search?: string;
    target_type?: string;
    from_date?: string;
    to_date?: string;
    page?: number;
    page_size?: number;
  }
): Promise<AuditEventPage> {
  const qs = new URLSearchParams();
  if (params.search?.trim()) qs.set("search", params.search.trim());
  if (params.target_type) qs.set("target_type", params.target_type);
  if (params.from_date) qs.set("from_date", params.from_date);
  if (params.to_date) qs.set("to_date", params.to_date);
  qs.set("page", String(params.page ?? 1));
  qs.set("page_size", String(params.page_size ?? 25));
  return apiRequest<AuditEventPage>(`/schools/${schoolId}/audit-events/browse?${qs.toString()}`);
}

export interface StoredFileItem {
  id: string;
  original_filename: string;
  detected_content_type: string;
  size_bytes: number;
  scan_status: string;
  rejection_reason: string | null;
  created_at: string;
}

export interface ExportJobItem {
  id: string;
  export_type: string;
  status: string;
  row_counts?: Record<string, number>;
  created_by_name?: string | null;
  file_size_bytes?: number | null;
  expires_at?: string;
  revoked_at: string | null;
  created_at: string;
}

export interface RetentionPolicyItem {
  id: string;
  category: string;
  retention_days: number;
}

export function listSchoolFiles(schoolId: string): Promise<StoredFileItem[]> {
  return apiRequest<StoredFileItem[]>(`/schools/${schoolId}/files`);
}

export function uploadSchoolFile(
  schoolId: string,
  payload: { filename: string; content_type: string; content_base64: string }
): Promise<StoredFileItem> {
  return apiRequest<StoredFileItem>(`/schools/${schoolId}/files`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

async function readBlobError(res: Response, fallback: string): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: unknown };
    if (typeof data?.detail === "string" && data.detail.trim()) {
      return data.detail.trim();
    }
  } catch {
    // Ignore non-JSON bodies
  }
  if (res.status === 403) return "You do not have permission to download this item.";
  if (res.status === 404) return "The requested file or export could not be found.";
  if (res.status === 410) return "This export download link has expired or been revoked.";
  return `${fallback} (HTTP ${res.status})`;
}

export async function downloadSchoolFileBlob(schoolId: string, fileId: string): Promise<Blob> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const res = await fetch(`${origin}/api/v1/schools/${schoolId}/files/${fileId}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(await readBlobError(res, "File download failed"));
  return res.blob();
}

export function listSchoolExports(schoolId: string): Promise<ExportJobItem[]> {
  return apiRequest<ExportJobItem[]>(`/schools/${schoolId}/exports`);
}

export function createSchoolExport(
  schoolId: string,
  idempotencyKey?: string
): Promise<ExportJobItem> {
  const key =
    idempotencyKey?.trim() ||
    (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `exp-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
  return apiRequest<ExportJobItem>(`/schools/${schoolId}/exports`, {
    method: "POST",
    headers: { "Idempotency-Key": key },
  });
}

export async function downloadSchoolExportBlob(schoolId: string, exportId: string): Promise<Blob> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const res = await fetch(`${origin}/api/v1/schools/${schoolId}/exports/${exportId}/download`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(await readBlobError(res, "Export download failed"));
  return res.blob();
}

export function listTimetableRooms(
  schoolId: string
): Promise<Array<{ id: string; name: string; capacity: number }>> {
  return apiRequest(`/schools/${schoolId}/timetable/rooms`);
}

export function listStaffOptions(
  schoolId: string
): Promise<Array<{ id: string; full_name: string }>> {
  return apiRequest(`/schools/${schoolId}/staff`);
}

export interface RolloverYear {
  id: string;
  code: string;
  name: string;
  starts_on: string;
  ends_on: string;
  is_current: boolean;
}

export function listSchoolYears(
  schoolId: string
): Promise<RolloverYear[]> {
  return apiRequest<RolloverYear[]>(`/schools/${schoolId}/rollovers/years`);
}

export function revokeSchoolExport(schoolId: string, exportId: string): Promise<ExportJobItem> {
  return apiRequest<ExportJobItem>(`/schools/${schoolId}/exports/${exportId}/revoke`, { method: "POST" });
}

export function listRetentionPolicies(schoolId: string): Promise<RetentionPolicyItem[]> {
  return apiRequest<RetentionPolicyItem[]>(`/schools/${schoolId}/retention`);
}

export function updateRetentionPolicy(
  schoolId: string,
  category: "audit_events" | "stored_files" | "export_jobs",
  retentionDays: number
): Promise<RetentionPolicyItem> {
  return apiRequest<RetentionPolicyItem>(`/schools/${schoolId}/retention/${category}`, {
    method: "PUT",
    body: JSON.stringify({ retention_days: retentionDays }),
  });
}

export function previewRolloverBatch(
  schoolId: string,
  payload: {
    batch_key: string;
    from_year_id: string;
    to_year_id: string;
    items: RolloverItemInput[];
  }
): Promise<RolloverBatchSummary> {
  return apiRequest<RolloverBatchSummary>(`/schools/${schoolId}/rollovers/preview`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function upsertSalaryStructure(
  schoolId: string,
  payload: {
    staff_id: string;
    base_salary_paisa: number;
    allowances_paisa: number;
    deductions_paisa: number;
    effective_from: string;
  }
): Promise<unknown> {
  return apiRequest(`/schools/${schoolId}/payroll/salaries`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitCustomForm(
  schoolId: string,
  definitionId: string,
  answersJson: Record<string, unknown>
): Promise<unknown> {
  return apiRequest(`/schools/${schoolId}/forms/definitions/${definitionId}/submit`, {
    method: "POST",
    body: JSON.stringify({ answers_json: answersJson }),
  });
}

export function addConductAction(
  schoolId: string,
  caseId: string,
  payload: { action_taken: string; follow_up_date?: string | null }
): Promise<unknown> {
  return apiRequest(`/schools/${schoolId}/conduct/cases/${caseId}/actions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitStaffLeaveRequest(
  schoolId: string,
  payload: { staff_id: string; leave_type: string; start_date: string; end_date: string; reason: string }
): Promise<StaffLeaveRequestSummary> {
  return apiRequest<StaffLeaveRequestSummary>(`/schools/${schoolId}/staff-ops/leave-requests`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --- Operations Module Write Helpers (BUG-01) ---

export function createLibraryTitle(
  schoolId: string,
  payload: { title: string; author: string; isbn?: string }
): Promise<{ id: string; title: string; author: string }> {
  return apiRequest(`/schools/${schoolId}/operations/library/titles`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createLibraryCopy(
  schoolId: string,
  payload: { title_id: string; barcode: string }
): Promise<{ id: string; barcode: string; status: string }> {
  return apiRequest(`/schools/${schoolId}/operations/library/copies`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function issueLibraryLoan(
  schoolId: string,
  payload: { copy_id: string; borrower_type: "student" | "staff"; borrower_id: string; due_on: string }
): Promise<{ id: string }> {
  return apiRequest(`/schools/${schoolId}/operations/library/loans`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function returnLibraryLoan(schoolId: string, loanId: string): Promise<unknown> {
  return apiRequest(`/schools/${schoolId}/operations/library/loans/${loanId}/return`, {
    method: "POST",
  });
}

export function createStockItem(
  schoolId: string,
  payload: { category: string; name: string; room_id: string; initial_quantity: number }
): Promise<{ id: string }> {
  return apiRequest(`/schools/${schoolId}/operations/stock/items`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createStockTransfer(
  schoolId: string,
  payload: { item_id: string; from_room_id: string; to_room_id: string; quantity: number; reason: string }
): Promise<unknown> {
  return apiRequest(`/schools/${schoolId}/operations/stock/transfers`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createSchoolAsset(
  schoolId: string,
  payload: { asset_tag: string; name: string; room_id?: string | null }
): Promise<{ id: string }> {
  return apiRequest(`/schools/${schoolId}/operations/assets`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function recordAssetMaintenance(
  schoolId: string,
  assetId: string,
  payload: { issue: string; resolution?: string; cost_paisa: number }
): Promise<unknown> {
  return apiRequest(`/schools/${schoolId}/operations/assets/${assetId}/maintenance`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createTransportRoute(
  schoolId: string,
  payload: { route_name: string; vehicle_no: string; driver_name: string }
): Promise<{ id: string }> {
  return apiRequest(`/schools/${schoolId}/operations/transport/routes`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function assignTransportRider(
  schoolId: string,
  payload: { route_id: string; student_id: string; stop_name: string; starts_on: string }
): Promise<{ id: string }> {
  return apiRequest(`/schools/${schoolId}/operations/transport/riders`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createPickupGrant(
  schoolId: string,
  payload: { student_id: string; authorized_person_name: string; relationship: string; expires_at: string }
): Promise<{ id: string; status: string }> {
  return apiRequest(`/schools/${schoolId}/operations/pickup/grants`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function recordPickupHandover(
  schoolId: string,
  grantId: string,
  physicalIdChecked: boolean
): Promise<unknown> {
  return apiRequest(`/schools/${schoolId}/operations/pickup/grants/${grantId}/handover`, {
    method: "POST",
    body: JSON.stringify({ physical_id_checked: physicalIdChecked }),
  });
}

export function checkInVisitor(
  schoolId: string,
  payload: { visitor_name: string; purpose: string }
): Promise<{ id: string }> {
  return apiRequest(`/schools/${schoolId}/operations/visitors/check-in`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function checkOutVisitor(schoolId: string, visitorId: string): Promise<unknown> {
  return apiRequest(`/schools/${schoolId}/operations/visitors/${visitorId}/check-out`, {
    method: "POST",
  });
}

export interface FinancialAccountSummary {
  id: string;
  school_id: string;
  campus_id: string | null;
  account_type: "cash" | "bank" | "easypaisa" | "jazzcash" | "other";
  name: string;
  receiving_account_id: string | null;
  account_number: string | null;
  bank_name: string | null;
  is_default: boolean;
  is_active: boolean;
  available_balance_paisa: number;
  created_at: string;
  updated_at: string;
}

export interface FinancialAccountsSummary {
  total_available_paisa: number;
  unassigned_cashbook_balance_paisa: number;
  accounts: FinancialAccountSummary[];
}

export interface FinancialContributionSummary {
  id: string;
  school_id: string;
  campus_id: string | null;
  financial_account_id: string;
  account_name: string;
  entry_type: "opening_balance" | "owner_contribution" | "owner_loan" | "other_income";
  amount_paisa: number;
  entry_date: string;
  reference: string;
  description: string;
  cashbook_entry_id: string | null;
  created_at: string;
}

export interface FinancialAccountTransferSummary {
  id: string;
  school_id: string;
  from_account_id: string;
  from_account_name: string;
  to_account_id: string;
  to_account_name: string;
  amount_paisa: number;
  transfer_date: string;
  reference: string;
  description: string;
  created_at: string;
}

export function listFundingAccounts(
  schoolId: string,
  activeOnly = false
): Promise<FinancialAccountsSummary> {
  const qs = activeOnly ? "?active_only=true" : "";
  return apiRequest<FinancialAccountsSummary>(`/schools/${schoolId}/finance/funding-accounts${qs}`);
}

export function createFundingAccount(
  schoolId: string,
  payload: {
    account_type: FinancialAccountSummary["account_type"];
    name: string;
    campus_id?: string | null;
    receiving_account_id?: string | null;
    account_number?: string | null;
    bank_name?: string | null;
    is_default?: boolean;
    is_active?: boolean;
  }
): Promise<FinancialAccountSummary> {
  return apiRequest<FinancialAccountSummary>(`/schools/${schoolId}/finance/funding-accounts`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateFundingAccount(
  schoolId: string,
  accountId: string,
  payload: {
    name?: string;
    campus_id?: string | null;
    receiving_account_id?: string | null;
    account_number?: string | null;
    bank_name?: string | null;
    is_default?: boolean;
    is_active?: boolean;
  }
): Promise<FinancialAccountSummary> {
  return apiRequest<FinancialAccountSummary>(
    `/schools/${schoolId}/finance/funding-accounts/${accountId}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export function listFunds(schoolId: string): Promise<FinancialContributionSummary[]> {
  return apiRequest<FinancialContributionSummary[]>(`/schools/${schoolId}/finance/funds`);
}

export function addFunds(
  schoolId: string,
  payload: {
    entry_type: FinancialContributionSummary["entry_type"];
    financial_account_id: string;
    amount_paisa: number;
    entry_date: string;
    reference?: string | null;
    description: string;
    campus_id?: string | null;
  }
): Promise<FinancialContributionSummary> {
  return apiRequest<FinancialContributionSummary>(`/schools/${schoolId}/finance/funds`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listAccountTransfers(schoolId: string): Promise<FinancialAccountTransferSummary[]> {
  return apiRequest<FinancialAccountTransferSummary[]>(
    `/schools/${schoolId}/finance/transfers`
  );
}

export function createAccountTransfer(
  schoolId: string,
  payload: {
    from_account_id: string;
    to_account_id: string;
    amount_paisa: number;
    transfer_date: string;
    reference?: string | null;
    description: string;
  }
): Promise<FinancialAccountTransferSummary> {
  return apiRequest<FinancialAccountTransferSummary>(`/schools/${schoolId}/finance/transfers`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
