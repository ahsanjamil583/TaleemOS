/* eslint-disable */
// This file is auto-generated from apps/api/openapi.json. Do not edit manually.

import type { AccountsQueueOut, Admission, Applications, ApprovalDecisionInput, ApprovalPolicyCreateRequest, ApprovalPolicySummary, ApprovalRequestCreateRequest, ApprovalRequestResubmitInput, ApprovalRequestSummary, ApprovalStepSpec, Assessment, AssessmentCreate, AssessmentDateUpdate, AssessmentOut, AssetMaintenanceCreate, AssetMaintenanceOut, Assignment, AttendanceHistory, AttendanceRevisionSummary, AuditEventSummary, BankSettlementCreate, BankSettlementOut, BillingPreviewItem, BillingRunRequest, BillingRunResponse, BulkDocumentBatchOut, BulkDocumentBatchRequest, CalendarEventCreateRequest, CalendarEventSummary, CalendarSummary, CalendarUpsertRequest, CampusCreateRequest, CampusFinancialReportOut, CampusFinancialRow, CampusSummary, Candidate, CashbookEntryCreate, CashbookEntryOut, CertificateIssueRequest, CircularCreateRequest, CircularSummary, CircularUpdateRequest, ClassCreateRequest, ClassSummary, ComplaintMessageInput, ComplaintMessageSummary, ConductActionCreate, ConductActionOut, ConductCaseCreate, ConductCaseGuardianOut, ConductCaseRestrictedOut, ConsentHistoryItem, ContextSwitchRequest, Converted, CorrectionChangeInput, CoverAssignRequest, CoverAssignmentOut, CustomFormCreate, CustomFormOut, DailyCashbookSummaryOut, DeadLetterEventSummary, DeliveryReconcileRequest, DeviceEnrollRequest, DeviceEnrollmentSummary, DispatchBatchResponse, Document, Draft, DraftSlotOut, EarlySupportDecisionRequest, EarlySupportFlagCreate, EarlySupportFlagOut, Editor, EnrolmentCreateRequest, EnrolmentSummary, ExamSessionCreate, ExamSessionOut, ExportJobSummary, ExtensionAssessmentItem, ExtensionRolloutGateRequest, ExtensionRolloutGateResponse, FamilyAttendanceEntry, FamilyBillingSummaryOut, FamilyChildAttendanceResponse, FamilyChildDetailResponse, FamilyChildSummary, FamilyHomeworkItem, FamilyLeaveApplyRequest, FeatureRequestCreate, FeatureRequestSummary, FeeAllocationOut, FeeConcessionCreate, FeeConcessionOut, FeeInvoiceLineOut, FeeInvoiceOut, FeePaymentOut, FeeReminderOut, FeeRuleCreate, FeeRuleOut, FeedbackMessageInput, FeedbackMessageSummary, FeedbackThreadCreateRequest, FeedbackThreadSummary, FileUploadRequest, FinancePeriodOut, FormConfig, FormDefinition, FormField, FormFieldSpec, FormSubmissionOut, FormSubmitRequest, FullHandoffGateResponse, GradeBandInput, GradingScaleCreate, GradingScaleOut, GrantAssignmentInput, GuardianCreateRequest, GuardianInvitationCreateRequest, GuardianInvitationCreatedResponse, GuardianInvitationRedeemRequest, GuardianInvitationRedeemResponse, GuardianPreferenceSummary, GuardianPreferenceUpdateRequest, GuardianSummary, HTTPValidationError, HistoricEnrolmentResultOut, HolidayEntry, HomeworkAmendRequest, HomeworkAttachmentInput, HomeworkCompletionBatchRequest, HomeworkCompletionRow, HomeworkCompletionUpdateItem, HomeworkCreateRequest, HomeworkSummary, IdCardBatchRequest, ImportBatchCreateRequest, ImportBatchDetailResponse, ImportBatchSummary, ImportCommitResponse, ImportMappingRequest, ImportRowPreview, IssuedDocumentOut, Lead, LessonPlanCreate, LessonPlanOut, LessonPlanReviewRequest, LibraryCopyCreate, LibraryCopyOut, LibraryLoanIssueRequest, LibraryLoanOut, LibraryTitleCreate, LibraryTitleOut, LinkRevokeRequest, LivenessResponse, MarkSubmitInput, MeResponse, MeetingBookRequest, MeetingNotesUpdateRequest, MeetingSlotCreateRequest, MeetingSlotSummary, MembershipGrantSummary, MembershipGrantsUpdateRequest, MenuItemSummary, Message, MessageTemplateSummary, MessageTemplateUpsertRequest, MfaConfirmRequest, MfaEnrollResponse, MfaVerifyRequest, ModuleToggleRequest, ModuleToggleResponse, MonthlyAttendanceReportResponse, MonthlyPupilReportRow, MoveRequest, MovementRecord, Note, NotificationDeliverySummary, OcrBatchCreateRequest, OcrBatchOut, OcrRowInput, OcrRowOut, OcrRowVerifyRequest, OfficeMessage, Officer, OnlineIntentCreate, OnlineIntentOut, OwnerOverviewOut, PageContent, PasswordChangeRequest, PasswordResetConfirmRequest, PasswordResetRequest, PasswordResetResponse, PaymentCreateRequest, PayrollPrepareRequest, PayrollRunOut, PayslipOut, PendingCorrectionSummary, PerformanceTrendsOut, PeriodCloseRequest, PeriodCreate, PeriodOut, PeriodReopenRequest, PermissionCatalogItem, PickupGrantCreate, PickupGrantOut, PickupHandoverOut, PickupHandoverRequest, PilotGateSummary, PilotGateUpdateRequest, PilotScorecardResponse, PlanSummary, PlatformInvoiceSummary, PlatformSchoolCreateRequest, PlatformSchoolSummary, PlatformSubscriptionUpdateRequest, PlatformUsageSchoolRow, PrincipalOverviewResponse, PrintTemplateCreate, PrintTemplateOut, PrivateComplaintCreateRequest, PrivateComplaintSummary, ProviderBindingCreate, ProviderBindingOut, PublicSite, Queue, ReadinessResponse, ReceptionQueueOut, Reference, RefundRequest, RegisterCorrectionRequest, RegisterCorrectionResponse, RegisterEntry, RegisterPupilRow, RegisterRosterResponse, RegisterSubmitRequest, RegisterSubmitResponse, RehearsalActionResponse, ResultReviewDecisionRequest, ResultSnapshotOut, ResultSubmitRequest, RetentionPolicySummary, RetentionPolicyUpdateRequest, RoleCreateRequest, RolePermissionsUpdateRequest, RoleWithPermissions, RolloverBatchOut, RolloverItemInput, RolloverItemOut, RolloverPreviewRequest, RoomCreate, RoomOut, SafeReportOut, SafeReportRequest, SalaryStructureCreate, SalaryStructureOut, SandboxCallbackRequest, SandboxCallbackResponse, Scan, ScheduleDraftOut, ScheduleGenerateRequest, SchoolAssetCreate, SchoolAssetOut, SchoolAssetReassignRequest, SchoolBrandingSummary, SchoolContextResponse, SchoolCoreGateCheckItem, SchoolCoreGateResponse, SchoolMembershipSummary, SchoolSettingResponse, SchoolSettingUpdateRequest, SchoolSubscriptionResponse, ScoreBatchUpsertRequest, ScoreEntryItem, ScoreEntryOut, SectionCreateRequest, SectionOption, SectionSummary, ServiceNoticeCreateRequest, ServiceNoticeSummary, SessionCreateRequest, SessionResponse, SessionSummary, SetupStateResponse, SetupStepStatus, StaffAttendanceCorrectRequest, StaffAttendanceCreate, StaffAttendanceOut, StaffDirectoryItem, StaffInvitationCreateRequest, StaffInvitationCreateResponse, StaffInvitationRedeemRequest, StaffInvitationRedeemResponse, StaffInvitationSummary, StaffLeaveBalanceOut, StaffLeaveRequestCreate, StaffLeaveRequestOut, StaffMembershipSummary, StaffProfileCreateRequest, StockItemCreate, StockItemOut, StockMovementOut, StockTransferRequest, StoredFileSummary, StudentCreateRequest, StudentDetailResponse, StudentGuardianLinkCreateRequest, StudentGuardianLinkSummary, StudentGuardianLinkUpdateRequest, StudentHistory, StudentLeaveCreateRequest, StudentLeaveSummary, StudentRegister, StudentSearchResponse, StudentSummary, StudentUpdateRequest, SubjectCreateRequest, SubjectSummary, Submission, SubmittedRegisterSummary, SupportCaseCreateRequest, SupportCaseResolveRequest, SupportCaseSummary, SyllabusProgressUpdate, SyllabusTopicCreate, SyllabusTopicOut, TeacherDailyClassItem, TeacherDailyViewResponse, TeachingAssignmentCreateRequest, TeachingAssignmentSummary, TeachingLoadRequirement, TemplatePreviewRequest, TemplatePreviewResponse, TermCreateRequest, TermSummary, TimetableSlotCreate, TimetableSlotOut, TopicTrendOut, TransportDelayAlertOut, TransportDelayAlertRequest, TransportRiderCreate, TransportRouteCreate, TransportRouteOut, TrendPointOut, TripConsentFormCreateRequest, TripConsentFormSummary, TripConsentReplyRequest, UnsubmittedClassSummary, Upload, UsageMetricSummary, ValidationError, VerificationChallengeResponse, VerificationConfirmInput, VerificationRequestInput, Version, VisitorCheckInRequest, VisitorLogOut, WeeklySummaryApproveRequest, WeeklySummaryDraftRequest, WeeklySummaryOut, WeightedResultPreviewOut, YearCreateRequest, YearSummary } from "./schema";

export type { AccountsQueueOut, Admission, Applications, ApprovalDecisionInput, ApprovalPolicyCreateRequest, ApprovalPolicySummary, ApprovalRequestCreateRequest, ApprovalRequestResubmitInput, ApprovalRequestSummary, ApprovalStepSpec, Assessment, AssessmentCreate, AssessmentDateUpdate, AssessmentOut, AssetMaintenanceCreate, AssetMaintenanceOut, Assignment, AttendanceHistory, AttendanceRevisionSummary, AuditEventSummary, BankSettlementCreate, BankSettlementOut, BillingPreviewItem, BillingRunRequest, BillingRunResponse, BulkDocumentBatchOut, BulkDocumentBatchRequest, CalendarEventCreateRequest, CalendarEventSummary, CalendarSummary, CalendarUpsertRequest, CampusCreateRequest, CampusFinancialReportOut, CampusFinancialRow, CampusSummary, Candidate, CashbookEntryCreate, CashbookEntryOut, CertificateIssueRequest, CircularCreateRequest, CircularSummary, CircularUpdateRequest, ClassCreateRequest, ClassSummary, ComplaintMessageInput, ComplaintMessageSummary, ConductActionCreate, ConductActionOut, ConductCaseCreate, ConductCaseGuardianOut, ConductCaseRestrictedOut, ConsentHistoryItem, ContextSwitchRequest, Converted, CorrectionChangeInput, CoverAssignRequest, CoverAssignmentOut, CustomFormCreate, CustomFormOut, DailyCashbookSummaryOut, DeadLetterEventSummary, DeliveryReconcileRequest, DeviceEnrollRequest, DeviceEnrollmentSummary, DispatchBatchResponse, Document, Draft, DraftSlotOut, EarlySupportDecisionRequest, EarlySupportFlagCreate, EarlySupportFlagOut, Editor, EnrolmentCreateRequest, EnrolmentSummary, ExamSessionCreate, ExamSessionOut, ExportJobSummary, ExtensionAssessmentItem, ExtensionRolloutGateRequest, ExtensionRolloutGateResponse, FamilyAttendanceEntry, FamilyBillingSummaryOut, FamilyChildAttendanceResponse, FamilyChildDetailResponse, FamilyChildSummary, FamilyHomeworkItem, FamilyLeaveApplyRequest, FeatureRequestCreate, FeatureRequestSummary, FeeAllocationOut, FeeConcessionCreate, FeeConcessionOut, FeeInvoiceLineOut, FeeInvoiceOut, FeePaymentOut, FeeReminderOut, FeeRuleCreate, FeeRuleOut, FeedbackMessageInput, FeedbackMessageSummary, FeedbackThreadCreateRequest, FeedbackThreadSummary, FileUploadRequest, FinancePeriodOut, FormConfig, FormDefinition, FormField, FormFieldSpec, FormSubmissionOut, FormSubmitRequest, FullHandoffGateResponse, GradeBandInput, GradingScaleCreate, GradingScaleOut, GrantAssignmentInput, GuardianCreateRequest, GuardianInvitationCreateRequest, GuardianInvitationCreatedResponse, GuardianInvitationRedeemRequest, GuardianInvitationRedeemResponse, GuardianPreferenceSummary, GuardianPreferenceUpdateRequest, GuardianSummary, HTTPValidationError, HistoricEnrolmentResultOut, HolidayEntry, HomeworkAmendRequest, HomeworkAttachmentInput, HomeworkCompletionBatchRequest, HomeworkCompletionRow, HomeworkCompletionUpdateItem, HomeworkCreateRequest, HomeworkSummary, IdCardBatchRequest, ImportBatchCreateRequest, ImportBatchDetailResponse, ImportBatchSummary, ImportCommitResponse, ImportMappingRequest, ImportRowPreview, IssuedDocumentOut, Lead, LessonPlanCreate, LessonPlanOut, LessonPlanReviewRequest, LibraryCopyCreate, LibraryCopyOut, LibraryLoanIssueRequest, LibraryLoanOut, LibraryTitleCreate, LibraryTitleOut, LinkRevokeRequest, LivenessResponse, MarkSubmitInput, MeResponse, MeetingBookRequest, MeetingNotesUpdateRequest, MeetingSlotCreateRequest, MeetingSlotSummary, MembershipGrantSummary, MembershipGrantsUpdateRequest, MenuItemSummary, Message, MessageTemplateSummary, MessageTemplateUpsertRequest, MfaConfirmRequest, MfaEnrollResponse, MfaVerifyRequest, ModuleToggleRequest, ModuleToggleResponse, MonthlyAttendanceReportResponse, MonthlyPupilReportRow, MoveRequest, MovementRecord, Note, NotificationDeliverySummary, OcrBatchCreateRequest, OcrBatchOut, OcrRowInput, OcrRowOut, OcrRowVerifyRequest, OfficeMessage, Officer, OnlineIntentCreate, OnlineIntentOut, OwnerOverviewOut, PageContent, PasswordChangeRequest, PasswordResetConfirmRequest, PasswordResetRequest, PasswordResetResponse, PaymentCreateRequest, PayrollPrepareRequest, PayrollRunOut, PayslipOut, PendingCorrectionSummary, PerformanceTrendsOut, PeriodCloseRequest, PeriodCreate, PeriodOut, PeriodReopenRequest, PermissionCatalogItem, PickupGrantCreate, PickupGrantOut, PickupHandoverOut, PickupHandoverRequest, PilotGateSummary, PilotGateUpdateRequest, PilotScorecardResponse, PlanSummary, PlatformInvoiceSummary, PlatformSchoolCreateRequest, PlatformSchoolSummary, PlatformSubscriptionUpdateRequest, PlatformUsageSchoolRow, PrincipalOverviewResponse, PrintTemplateCreate, PrintTemplateOut, PrivateComplaintCreateRequest, PrivateComplaintSummary, ProviderBindingCreate, ProviderBindingOut, PublicSite, Queue, ReadinessResponse, ReceptionQueueOut, Reference, RefundRequest, RegisterCorrectionRequest, RegisterCorrectionResponse, RegisterEntry, RegisterPupilRow, RegisterRosterResponse, RegisterSubmitRequest, RegisterSubmitResponse, RehearsalActionResponse, ResultReviewDecisionRequest, ResultSnapshotOut, ResultSubmitRequest, RetentionPolicySummary, RetentionPolicyUpdateRequest, RoleCreateRequest, RolePermissionsUpdateRequest, RoleWithPermissions, RolloverBatchOut, RolloverItemInput, RolloverItemOut, RolloverPreviewRequest, RoomCreate, RoomOut, SafeReportOut, SafeReportRequest, SalaryStructureCreate, SalaryStructureOut, SandboxCallbackRequest, SandboxCallbackResponse, Scan, ScheduleDraftOut, ScheduleGenerateRequest, SchoolAssetCreate, SchoolAssetOut, SchoolAssetReassignRequest, SchoolBrandingSummary, SchoolContextResponse, SchoolCoreGateCheckItem, SchoolCoreGateResponse, SchoolMembershipSummary, SchoolSettingResponse, SchoolSettingUpdateRequest, SchoolSubscriptionResponse, ScoreBatchUpsertRequest, ScoreEntryItem, ScoreEntryOut, SectionCreateRequest, SectionOption, SectionSummary, ServiceNoticeCreateRequest, ServiceNoticeSummary, SessionCreateRequest, SessionResponse, SessionSummary, SetupStateResponse, SetupStepStatus, StaffAttendanceCorrectRequest, StaffAttendanceCreate, StaffAttendanceOut, StaffDirectoryItem, StaffInvitationCreateRequest, StaffInvitationCreateResponse, StaffInvitationRedeemRequest, StaffInvitationRedeemResponse, StaffInvitationSummary, StaffLeaveBalanceOut, StaffLeaveRequestCreate, StaffLeaveRequestOut, StaffMembershipSummary, StaffProfileCreateRequest, StockItemCreate, StockItemOut, StockMovementOut, StockTransferRequest, StoredFileSummary, StudentCreateRequest, StudentDetailResponse, StudentGuardianLinkCreateRequest, StudentGuardianLinkSummary, StudentGuardianLinkUpdateRequest, StudentHistory, StudentLeaveCreateRequest, StudentLeaveSummary, StudentRegister, StudentSearchResponse, StudentSummary, StudentUpdateRequest, SubjectCreateRequest, SubjectSummary, Submission, SubmittedRegisterSummary, SupportCaseCreateRequest, SupportCaseResolveRequest, SupportCaseSummary, SyllabusProgressUpdate, SyllabusTopicCreate, SyllabusTopicOut, TeacherDailyClassItem, TeacherDailyViewResponse, TeachingAssignmentCreateRequest, TeachingAssignmentSummary, TeachingLoadRequirement, TemplatePreviewRequest, TemplatePreviewResponse, TermCreateRequest, TermSummary, TimetableSlotCreate, TimetableSlotOut, TopicTrendOut, TransportDelayAlertOut, TransportDelayAlertRequest, TransportRiderCreate, TransportRouteCreate, TransportRouteOut, TrendPointOut, TripConsentFormCreateRequest, TripConsentFormSummary, TripConsentReplyRequest, UnsubmittedClassSummary, Upload, UsageMetricSummary, ValidationError, VerificationChallengeResponse, VerificationConfirmInput, VerificationRequestInput, Version, VisitorCheckInRequest, VisitorLogOut, WeeklySummaryApproveRequest, WeeklySummaryDraftRequest, WeeklySummaryOut, WeightedResultPreviewOut, YearCreateRequest, YearSummary };

export interface ApiCallResult<T> {
  httpStatus: number;
  payload: T;
}

const DEFAULT_BASE_URL = "";

async function requestJson<T>(
  url: string,
  init: RequestInit,
  allowedErrorStatuses: number[] = []
): Promise<ApiCallResult<T>> {
  const response = await fetch(url, {
    ...init,
    headers: {
      Accept: "application/json",
      ...(init.headers ?? {}),
    },
  });
  const payload = (await response.json()) as T;
  if (!response.ok && !allowedErrorStatuses.includes(response.status)) {
    throw new Error(`Unexpected API status: ${response.status}`);
  }
  return { httpStatus: response.status, payload };
}

export async function changePassword(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/auth/password/change`, { method: "POST" }, [422]);
}

export async function confirmPasswordReset(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/auth/password/reset-confirm`, { method: "POST" }, [422]);
}

export async function requestPasswordReset(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PasswordResetResponse>> {
  return requestJson<PasswordResetResponse>(`${baseUrl}/api/v1/auth/password/reset-request`, { method: "POST" }, [422]);
}

export async function listFamilyChildren(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FamilyChildSummary>>> {
  return requestJson<Array<FamilyChildSummary>>(`${baseUrl}/api/v1/family/children`, { method: "GET" }, []);
}

export async function redeemGuardianInvitation(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<GuardianInvitationRedeemResponse>> {
  return requestJson<GuardianInvitationRedeemResponse>(`${baseUrl}/api/v1/guardian-invitations/redeem`, { method: "POST" }, [422]);
}

export async function getHealthLive(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<LivenessResponse>> {
  return requestJson<LivenessResponse>(`${baseUrl}/api/v1/health/live`, { method: "GET" }, []);
}

export async function getHealthReady(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ReadinessResponse>> {
  return requestJson<ReadinessResponse>(`${baseUrl}/api/v1/health/ready`, { method: "GET" }, [503]);
}

export async function receive_payment_webhook_api_v1_hooks_payments__provider_code__post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/hooks/payments/{provider_code}`, { method: "POST" }, [422]);
}

export async function getMe(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MeResponse>> {
  return requestJson<MeResponse>(`${baseUrl}/api/v1/me`, { method: "GET" }, []);
}

export async function listPlatformDeadLetterEvents(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<DeadLetterEventSummary>>> {
  return requestJson<Array<DeadLetterEventSummary>>(`${baseUrl}/api/v1/platform/outbox/dead-letter`, { method: "GET" }, []);
}

export async function requeueDeadLetterEvent(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<DeadLetterEventSummary>> {
  return requestJson<DeadLetterEventSummary>(`${baseUrl}/api/v1/platform/outbox/{event_id}/requeue`, { method: "POST" }, [422]);
}

export async function listPlatformPlans(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<PlanSummary>>> {
  return requestJson<Array<PlanSummary>>(`${baseUrl}/api/v1/platform/plans`, { method: "GET" }, []);
}

export async function listPlatformSchools(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<PlatformSchoolSummary>>> {
  return requestJson<Array<PlatformSchoolSummary>>(`${baseUrl}/api/v1/platform/schools`, { method: "GET" }, []);
}

export async function createPlatformSchool(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PlatformSchoolSummary>> {
  return requestJson<PlatformSchoolSummary>(`${baseUrl}/api/v1/platform/schools`, { method: "POST" }, [422]);
}

export async function updatePlatformSubscription(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PlatformSchoolSummary>> {
  return requestJson<PlatformSchoolSummary>(`${baseUrl}/api/v1/platform/subscriptions/{subscription_id}`, { method: "PATCH" }, [422]);
}

export async function getPlatformUsage(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<PlatformUsageSchoolRow>>> {
  return requestJson<Array<PlatformUsageSchoolRow>>(`${baseUrl}/api/v1/platform/usage`, { method: "GET" }, []);
}

export async function readPublicSite(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PublicSite>> {
  return requestJson<PublicSite>(`${baseUrl}/api/v1/public/{slug}`, { method: "GET" }, [422]);
}

export async function applyOnline(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Reference>> {
  return requestJson<Reference>(`${baseUrl}/api/v1/public/{slug}/applications`, { method: "POST" }, [422]);
}

export async function sendApplicationDocument(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Scan>> {
  return requestJson<Scan>(`${baseUrl}/api/v1/public/{slug}/documents`, { method: "POST" }, [422]);
}

export async function sendPublicEnquiry(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Reference>> {
  return requestJson<Reference>(`${baseUrl}/api/v1/public/{slug}/enquiries`, { method: "POST" }, [422]);
}

export async function publicAdmissionForm(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FormConfig>> {
  return requestJson<FormConfig>(`${baseUrl}/api/v1/public/{slug}/form`, { method: "GET" }, [422]);
}

export async function readAdmissionForm(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FormConfig>> {
  return requestJson<FormConfig>(`${baseUrl}/api/v1/schools/{school_id}/admission-form`, { method: "GET" }, [422]);
}

export async function configureAdmissionForm(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FormConfig>> {
  return requestJson<FormConfig>(`${baseUrl}/api/v1/schools/{school_id}/admission-form`, { method: "PUT" }, [422]);
}

export async function listApplications(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Applications>> {
  return requestJson<Applications>(`${baseUrl}/api/v1/schools/{school_id}/applications`, { method: "GET" }, [422]);
}

export async function applyAtReception(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Reference>> {
  return requestJson<Reference>(`${baseUrl}/api/v1/schools/{school_id}/applications`, { method: "POST" }, [422]);
}

export async function admitApplication(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Converted>> {
  return requestJson<Converted>(`${baseUrl}/api/v1/schools/{school_id}/applications/{uid}/admit`, { method: "POST" }, [422]);
}

export async function scheduleAdmissionAssessment(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/applications/{uid}/assessment`, { method: "PUT" }, [422]);
}

export async function stageApplicationDocument(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Scan>> {
  return requestJson<Scan>(`${baseUrl}/api/v1/schools/{school_id}/applications/{uid}/documents`, { method: "POST" }, [422]);
}

export async function downloadApplicationDocument(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/applications/{uid}/documents/{doc_id}`, { method: "GET" }, [422]);
}

export async function routeApplication(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/applications/{uid}/review`, { method: "POST" }, [422]);
}

export async function listApprovalPolicies(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ApprovalPolicySummary>>> {
  return requestJson<Array<ApprovalPolicySummary>>(`${baseUrl}/api/v1/schools/{school_id}/approval-policies`, { method: "GET" }, [422]);
}

export async function createApprovalPolicy(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ApprovalPolicySummary>> {
  return requestJson<ApprovalPolicySummary>(`${baseUrl}/api/v1/schools/{school_id}/approval-policies`, { method: "POST" }, [422]);
}

export async function listApprovalRequests(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ApprovalRequestSummary>>> {
  return requestJson<Array<ApprovalRequestSummary>>(`${baseUrl}/api/v1/schools/{school_id}/approval-requests`, { method: "GET" }, [422]);
}

export async function createApprovalRequest(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ApprovalRequestSummary>> {
  return requestJson<ApprovalRequestSummary>(`${baseUrl}/api/v1/schools/{school_id}/approval-requests`, { method: "POST" }, [422]);
}

export async function decideApprovalRequest(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ApprovalRequestSummary>> {
  return requestJson<ApprovalRequestSummary>(`${baseUrl}/api/v1/schools/{school_id}/approval-requests/{request_id}/decide`, { method: "POST" }, [422]);
}

export async function resubmitApprovalRequest(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ApprovalRequestSummary>> {
  return requestJson<ApprovalRequestSummary>(`${baseUrl}/api/v1/schools/{school_id}/approval-requests/{request_id}/resubmit`, { method: "POST" }, [422]);
}

export async function listAuditEvents(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<AuditEventSummary>>> {
  return requestJson<Array<AuditEventSummary>>(`${baseUrl}/api/v1/schools/{school_id}/audit-events`, { method: "GET" }, [422]);
}

export async function listCalendarEvents(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<CalendarEventSummary>>> {
  return requestJson<Array<CalendarEventSummary>>(`${baseUrl}/api/v1/schools/{school_id}/calendar-events`, { method: "GET" }, [422]);
}

export async function createCalendarEvent(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CalendarEventSummary>> {
  return requestJson<CalendarEventSummary>(`${baseUrl}/api/v1/schools/{school_id}/calendar-events`, { method: "POST" }, [422]);
}

export async function listSchoolCampuses(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<CampusSummary>>> {
  return requestJson<Array<CampusSummary>>(`${baseUrl}/api/v1/schools/{school_id}/campuses`, { method: "GET" }, [422]);
}

export async function listCirculars(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<CircularSummary>>> {
  return requestJson<Array<CircularSummary>>(`${baseUrl}/api/v1/schools/{school_id}/circulars`, { method: "GET" }, [422]);
}

export async function createCircular(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CircularSummary>> {
  return requestJson<CircularSummary>(`${baseUrl}/api/v1/schools/{school_id}/circulars`, { method: "POST" }, [422]);
}

export async function updateCircular(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CircularSummary>> {
  return requestJson<CircularSummary>(`${baseUrl}/api/v1/schools/{school_id}/circulars/{circular_id}`, { method: "PATCH" }, [422]);
}

export async function acknowledgeCircular(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CircularSummary>> {
  return requestJson<CircularSummary>(`${baseUrl}/api/v1/schools/{school_id}/circulars/{circular_id}/acknowledge`, { method: "POST" }, [422]);
}

export async function submit_private_complaint_api_v1_schools__school_id__complaints_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PrivateComplaintSummary>> {
  return requestJson<PrivateComplaintSummary>(`${baseUrl}/api/v1/schools/{school_id}/complaints`, { method: "POST" }, [422]);
}

export async function get_private_complaint_api_v1_schools__school_id__complaints__complaint_id__get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PrivateComplaintSummary>> {
  return requestJson<PrivateComplaintSummary>(`${baseUrl}/api/v1/schools/{school_id}/complaints/{complaint_id}`, { method: "GET" }, [422]);
}

export async function post_complaint_message_api_v1_schools__school_id__complaints__complaint_id__messages_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ComplaintMessageSummary>> {
  return requestJson<ComplaintMessageSummary>(`${baseUrl}/api/v1/schools/{school_id}/complaints/{complaint_id}/messages`, { method: "POST" }, [422]);
}

export async function list_conduct_cases_api_v1_schools__school_id__conduct_cases_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ConductCaseRestrictedOut>>> {
  return requestJson<Array<ConductCaseRestrictedOut>>(`${baseUrl}/api/v1/schools/{school_id}/conduct/cases`, { method: "GET" }, [422]);
}

export async function create_conduct_case_api_v1_schools__school_id__conduct_cases_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ConductCaseRestrictedOut>> {
  return requestJson<ConductCaseRestrictedOut>(`${baseUrl}/api/v1/schools/{school_id}/conduct/cases`, { method: "POST" }, [422]);
}

export async function add_conduct_action_api_v1_schools__school_id__conduct_cases__case_id__actions_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ConductActionOut>> {
  return requestJson<ConductActionOut>(`${baseUrl}/api/v1/schools/{school_id}/conduct/cases/{case_id}/actions`, { method: "POST" }, [422]);
}

export async function getSchoolContext(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SchoolContextResponse>> {
  return requestJson<SchoolContextResponse>(`${baseUrl}/api/v1/schools/{school_id}/context`, { method: "GET" }, [422]);
}

export async function get_accounts_queue_api_v1_schools__school_id__dashboards_accounts_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<AccountsQueueOut>> {
  return requestJson<AccountsQueueOut>(`${baseUrl}/api/v1/schools/{school_id}/dashboards/accounts`, { method: "GET" }, [422]);
}

export async function compare_campuses_api_v1_schools__school_id__dashboards_campus_compare_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<OwnerOverviewOut>> {
  return requestJson<OwnerOverviewOut>(`${baseUrl}/api/v1/schools/{school_id}/dashboards/campus-compare`, { method: "GET" }, [422]);
}

export async function get_owner_overview_api_v1_schools__school_id__dashboards_owner_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<OwnerOverviewOut>> {
  return requestJson<OwnerOverviewOut>(`${baseUrl}/api/v1/schools/{school_id}/dashboards/owner`, { method: "GET" }, [422]);
}

export async function get_reception_queue_api_v1_schools__school_id__dashboards_reception_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ReceptionQueueOut>> {
  return requestJson<ReceptionQueueOut>(`${baseUrl}/api/v1/schools/{school_id}/dashboards/reception`, { method: "GET" }, [422]);
}

export async function getCurrentAttendanceDevice(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<DeviceEnrollmentSummary | null>> {
  return requestJson<DeviceEnrollmentSummary | null>(`${baseUrl}/api/v1/schools/{school_id}/devices/current`, { method: "GET" }, [422]);
}

export async function enrollAttendanceDevice(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<DeviceEnrollmentSummary>> {
  return requestJson<DeviceEnrollmentSummary>(`${baseUrl}/api/v1/schools/{school_id}/devices/enroll`, { method: "POST" }, [422]);
}

export async function run_bulk_document_batch_api_v1_schools__school_id__documents_bulk_batches_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<BulkDocumentBatchOut>> {
  return requestJson<BulkDocumentBatchOut>(`${baseUrl}/api/v1/schools/{school_id}/documents/bulk-batches`, { method: "POST" }, [422]);
}

export async function issue_certificate_api_v1_schools__school_id__documents_certificates_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<IssuedDocumentOut>> {
  return requestJson<IssuedDocumentOut>(`${baseUrl}/api/v1/schools/{school_id}/documents/certificates`, { method: "POST" }, [422]);
}

export async function issue_id_card_batch_api_v1_schools__school_id__documents_id_cards_batch_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<IssuedDocumentOut>>> {
  return requestJson<Array<IssuedDocumentOut>>(`${baseUrl}/api/v1/schools/{school_id}/documents/id-cards/batch`, { method: "POST" }, [422]);
}

export async function list_issued_documents_api_v1_schools__school_id__documents_issued_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<IssuedDocumentOut>>> {
  return requestJson<Array<IssuedDocumentOut>>(`${baseUrl}/api/v1/schools/{school_id}/documents/issued`, { method: "GET" }, [422]);
}

export async function download_issued_document_pdf_api_v1_schools__school_id__documents_issued__doc_id__pdf_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/documents/issued/{doc_id}/pdf`, { method: "GET" }, [422]);
}

export async function list_print_templates_api_v1_schools__school_id__documents_templates_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<PrintTemplateOut>>> {
  return requestJson<Array<PrintTemplateOut>>(`${baseUrl}/api/v1/schools/{school_id}/documents/templates`, { method: "GET" }, [422]);
}

export async function create_print_template_api_v1_schools__school_id__documents_templates_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PrintTemplateOut>> {
  return requestJson<PrintTemplateOut>(`${baseUrl}/api/v1/schools/{school_id}/documents/templates`, { method: "POST" }, [422]);
}

export async function enquiryQueue(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Queue>> {
  return requestJson<Queue>(`${baseUrl}/api/v1/schools/{school_id}/enquiries`, { method: "GET" }, [422]);
}

export async function recordEnquiry(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Reference>> {
  return requestJson<Reference>(`${baseUrl}/api/v1/schools/{school_id}/enquiries`, { method: "POST" }, [422]);
}

export async function assignEnquiry(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/enquiries/{uid}`, { method: "PUT" }, [422]);
}

export async function createEnrolment(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<EnrolmentSummary>> {
  return requestJson<EnrolmentSummary>(`${baseUrl}/api/v1/schools/{school_id}/enrolments`, { method: "POST" }, [422]);
}

export async function list_assessments_api_v1_schools__school_id__exams_assessments_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<AssessmentOut>>> {
  return requestJson<Array<AssessmentOut>>(`${baseUrl}/api/v1/schools/{school_id}/exams/assessments`, { method: "GET" }, [422]);
}

export async function create_assessment_api_v1_schools__school_id__exams_assessments_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<AssessmentOut>> {
  return requestJson<AssessmentOut>(`${baseUrl}/api/v1/schools/{school_id}/exams/assessments`, { method: "POST" }, [422]);
}

export async function update_assessment_date_api_v1_schools__school_id__exams_assessments__assessment_id__date_patch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<AssessmentOut>> {
  return requestJson<AssessmentOut>(`${baseUrl}/api/v1/schools/{school_id}/exams/assessments/{assessment_id}/date`, { method: "PATCH" }, [422]);
}

export async function export_mark_register_csv_api_v1_schools__school_id__exams_assessments__assessment_id__register_csv_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/exams/assessments/{assessment_id}/register.csv`, { method: "GET" }, [422]);
}

export async function list_scores_api_v1_schools__school_id__exams_assessments__assessment_id__scores_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ScoreEntryOut>>> {
  return requestJson<Array<ScoreEntryOut>>(`${baseUrl}/api/v1/schools/{school_id}/exams/assessments/{assessment_id}/scores`, { method: "GET" }, [422]);
}

export async function upsert_scores_api_v1_schools__school_id__exams_assessments__assessment_id__scores_put(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ScoreEntryOut>>> {
  return requestJson<Array<ScoreEntryOut>>(`${baseUrl}/api/v1/schools/{school_id}/exams/assessments/{assessment_id}/scores`, { method: "PUT" }, [422]);
}

export async function list_grading_scales_api_v1_schools__school_id__exams_grading_scales_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<GradingScaleOut>>> {
  return requestJson<Array<GradingScaleOut>>(`${baseUrl}/api/v1/schools/{school_id}/exams/grading-scales`, { method: "GET" }, [422]);
}

export async function create_grading_scale_api_v1_schools__school_id__exams_grading_scales_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<GradingScaleOut>> {
  return requestJson<GradingScaleOut>(`${baseUrl}/api/v1/schools/{school_id}/exams/grading-scales`, { method: "POST" }, [422]);
}

export async function list_exam_sessions_api_v1_schools__school_id__exams_sessions_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ExamSessionOut>>> {
  return requestJson<Array<ExamSessionOut>>(`${baseUrl}/api/v1/schools/{school_id}/exams/sessions`, { method: "GET" }, [422]);
}

export async function create_exam_session_api_v1_schools__school_id__exams_sessions_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ExamSessionOut>> {
  return requestJson<ExamSessionOut>(`${baseUrl}/api/v1/schools/{school_id}/exams/sessions`, { method: "POST" }, [422]);
}

export async function download_roll_slip_pdf_api_v1_schools__school_id__exams_sessions__exam_session_id__roll_slips__student_id__pdf_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/exams/sessions/{exam_session_id}/roll-slips/{student_id}/pdf`, { method: "GET" }, [422]);
}

export async function preview_student_result_api_v1_schools__school_id__exams_sessions__exam_session_id__students__student_id__preview_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<WeightedResultPreviewOut>> {
  return requestJson<WeightedResultPreviewOut>(`${baseUrl}/api/v1/schools/{school_id}/exams/sessions/{exam_session_id}/students/{student_id}/preview`, { method: "GET" }, [422]);
}

export async function get_student_academic_history_api_v1_schools__school_id__exams_students__student_id__academic_history_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<HistoricEnrolmentResultOut>>> {
  return requestJson<Array<HistoricEnrolmentResultOut>>(`${baseUrl}/api/v1/schools/{school_id}/exams/students/{student_id}/academic-history`, { method: "GET" }, [422]);
}

export async function get_performance_trends_api_v1_schools__school_id__exams_trends_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PerformanceTrendsOut>> {
  return requestJson<PerformanceTrendsOut>(`${baseUrl}/api/v1/schools/{school_id}/exams/trends`, { method: "GET" }, [422]);
}

export async function listSchoolExports(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ExportJobSummary>>> {
  return requestJson<Array<ExportJobSummary>>(`${baseUrl}/api/v1/schools/{school_id}/exports`, { method: "GET" }, [422]);
}

export async function createSchoolExport(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ExportJobSummary>> {
  return requestJson<ExportJobSummary>(`${baseUrl}/api/v1/schools/{school_id}/exports`, { method: "POST" }, [422]);
}

export async function downloadSchoolExport(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/exports/{export_id}/download`, { method: "GET" }, [422]);
}

export async function revokeSchoolExport(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ExportJobSummary>> {
  return requestJson<ExportJobSummary>(`${baseUrl}/api/v1/schools/{school_id}/exports/{export_id}/revoke`, { method: "POST" }, [422]);
}

export async function getFamilyChildDetail(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FamilyChildDetailResponse>> {
  return requestJson<FamilyChildDetailResponse>(`${baseUrl}/api/v1/schools/{school_id}/family/children/{student_id}`, { method: "GET" }, [422]);
}

export async function getFamilyChildAttendance(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FamilyChildAttendanceResponse>> {
  return requestJson<FamilyChildAttendanceResponse>(`${baseUrl}/api/v1/schools/{school_id}/family/children/{student_id}/attendance`, { method: "GET" }, [422]);
}

export async function getFamilyChildCalendar(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<CalendarEventSummary>>> {
  return requestJson<Array<CalendarEventSummary>>(`${baseUrl}/api/v1/schools/{school_id}/family/children/{student_id}/calendar`, { method: "GET" }, [422]);
}

export async function list_guardian_conduct_api_v1_schools__school_id__family_children__student_id__conduct_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ConductCaseGuardianOut>>> {
  return requestJson<Array<ConductCaseGuardianOut>>(`${baseUrl}/api/v1/schools/{school_id}/family/children/{student_id}/conduct`, { method: "GET" }, [422]);
}

export async function getFamilyChildHomework(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FamilyHomeworkItem>>> {
  return requestJson<Array<FamilyHomeworkItem>>(`${baseUrl}/api/v1/schools/{school_id}/family/children/{student_id}/homework`, { method: "GET" }, [422]);
}

export async function applyFamilyStudentLeave(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentLeaveSummary>> {
  return requestJson<StudentLeaveSummary>(`${baseUrl}/api/v1/schools/{school_id}/family/children/{student_id}/leave-requests`, { method: "POST" }, [422]);
}

export async function list_family_published_results_api_v1_schools__school_id__family_children__student_id__results_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ResultSnapshotOut>>> {
  return requestJson<Array<ResultSnapshotOut>>(`${baseUrl}/api/v1/schools/{school_id}/family/children/{student_id}/results`, { method: "GET" }, [422]);
}

export async function list_feature_requests_api_v1_schools__school_id__feature_requests_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FeatureRequestSummary>>> {
  return requestJson<Array<FeatureRequestSummary>>(`${baseUrl}/api/v1/schools/{school_id}/feature-requests`, { method: "GET" }, [422]);
}

export async function create_feature_request_api_v1_schools__school_id__feature_requests_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeatureRequestSummary>> {
  return requestJson<FeatureRequestSummary>(`${baseUrl}/api/v1/schools/{school_id}/feature-requests`, { method: "POST" }, [422]);
}

export async function vote_feature_request_api_v1_schools__school_id__feature_requests__request_id__vote_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeatureRequestSummary>> {
  return requestJson<FeatureRequestSummary>(`${baseUrl}/api/v1/schools/{school_id}/feature-requests/{request_id}/vote`, { method: "POST" }, [422]);
}

export async function createFeedbackThread(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeedbackThreadSummary>> {
  return requestJson<FeedbackThreadSummary>(`${baseUrl}/api/v1/schools/{school_id}/feedback-threads`, { method: "POST" }, [422]);
}

export async function getFeedbackThread(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeedbackThreadSummary>> {
  return requestJson<FeedbackThreadSummary>(`${baseUrl}/api/v1/schools/{school_id}/feedback-threads/{thread_id}`, { method: "GET" }, [422]);
}

export async function postFeedbackMessage(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeedbackMessageSummary>> {
  return requestJson<FeedbackMessageSummary>(`${baseUrl}/api/v1/schools/{school_id}/feedback-threads/{thread_id}/messages`, { method: "POST" }, [422]);
}

export async function listSchoolFiles(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<StoredFileSummary>>> {
  return requestJson<Array<StoredFileSummary>>(`${baseUrl}/api/v1/schools/{school_id}/files`, { method: "GET" }, [422]);
}

export async function uploadSchoolFile(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StoredFileSummary>> {
  return requestJson<StoredFileSummary>(`${baseUrl}/api/v1/schools/{school_id}/files`, { method: "POST" }, [422]);
}

export async function downloadSchoolFile(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/files/{file_id}`, { method: "GET" }, [422]);
}

export async function run_billing_api_v1_schools__school_id__finance_billing_runs_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<BillingRunResponse>> {
  return requestJson<BillingRunResponse>(`${baseUrl}/api/v1/schools/{school_id}/finance/billing-runs`, { method: "POST" }, [422]);
}

export async function get_cashbook_summary_api_v1_schools__school_id__finance_cashbook_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<DailyCashbookSummaryOut>> {
  return requestJson<DailyCashbookSummaryOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/cashbook`, { method: "GET" }, [422]);
}

export async function create_cashbook_entry_api_v1_schools__school_id__finance_cashbook_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CashbookEntryOut>> {
  return requestJson<CashbookEntryOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/cashbook`, { method: "POST" }, [422]);
}

export async function approve_cashbook_expense_api_v1_schools__school_id__finance_cashbook__entry_id__approve_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CashbookEntryOut>> {
  return requestJson<CashbookEntryOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/cashbook/{entry_id}/approve`, { method: "POST" }, [422]);
}

export async function list_concessions_api_v1_schools__school_id__finance_concessions_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FeeConcessionOut>>> {
  return requestJson<Array<FeeConcessionOut>>(`${baseUrl}/api/v1/schools/{school_id}/finance/concessions`, { method: "GET" }, [422]);
}

export async function create_concession_api_v1_schools__school_id__finance_concessions_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeeConcessionOut>> {
  return requestJson<FeeConcessionOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/concessions`, { method: "POST" }, [422]);
}

export async function list_invoices_api_v1_schools__school_id__finance_invoices_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FeeInvoiceOut>>> {
  return requestJson<Array<FeeInvoiceOut>>(`${baseUrl}/api/v1/schools/{school_id}/finance/invoices`, { method: "GET" }, [422]);
}

export async function download_challan_pdf_api_v1_schools__school_id__finance_invoices__invoice_id__challan_pdf_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/finance/invoices/{invoice_id}/challan.pdf`, { method: "GET" }, [422]);
}

export async function create_online_intent_api_v1_schools__school_id__finance_online_intents_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<OnlineIntentOut>> {
  return requestJson<OnlineIntentOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/online/intents`, { method: "POST" }, [422]);
}

export async function get_redirect_status_api_v1_schools__school_id__finance_online_redirect_status_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<OnlineIntentOut>> {
  return requestJson<OnlineIntentOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/online/redirect-status`, { method: "GET" }, [422]);
}

export async function list_payments_api_v1_schools__school_id__finance_payments_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FeePaymentOut>>> {
  return requestJson<Array<FeePaymentOut>>(`${baseUrl}/api/v1/schools/{school_id}/finance/payments`, { method: "GET" }, [422]);
}

export async function collect_payment_api_v1_schools__school_id__finance_payments_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeePaymentOut>> {
  return requestJson<FeePaymentOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/payments`, { method: "POST" }, [422]);
}

export async function download_receipt_pdf_api_v1_schools__school_id__finance_payments__payment_id__receipt_pdf_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/finance/payments/{payment_id}/receipt.pdf`, { method: "GET" }, [422]);
}

export async function refund_payment_api_v1_schools__school_id__finance_payments__payment_id__refund_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeePaymentOut>> {
  return requestJson<FeePaymentOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/payments/{payment_id}/refund`, { method: "POST" }, [422]);
}

export async function close_period_api_v1_schools__school_id__finance_periods_close_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FinancePeriodOut>> {
  return requestJson<FinancePeriodOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/periods/close`, { method: "POST" }, [422]);
}

export async function reopen_period_api_v1_schools__school_id__finance_periods_reopen_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FinancePeriodOut>> {
  return requestJson<FinancePeriodOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/periods/reopen`, { method: "POST" }, [422]);
}

export async function list_provider_bindings_api_v1_schools__school_id__finance_providers_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ProviderBindingOut>>> {
  return requestJson<Array<ProviderBindingOut>>(`${baseUrl}/api/v1/schools/{school_id}/finance/providers`, { method: "GET" }, [422]);
}

export async function upsert_provider_binding_api_v1_schools__school_id__finance_providers_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ProviderBindingOut>> {
  return requestJson<ProviderBindingOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/providers`, { method: "POST" }, [422]);
}

export async function list_reminders_api_v1_schools__school_id__finance_reminders_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FeeReminderOut>>> {
  return requestJson<Array<FeeReminderOut>>(`${baseUrl}/api/v1/schools/{school_id}/finance/reminders`, { method: "GET" }, [422]);
}

export async function campus_financial_report_api_v1_schools__school_id__finance_reports_campuses_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CampusFinancialReportOut>> {
  return requestJson<CampusFinancialReportOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/reports/campuses`, { method: "GET" }, [422]);
}

export async function export_finance_csv_api_v1_schools__school_id__finance_reports_export_csv_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/finance/reports/export.csv`, { method: "GET" }, [422]);
}

export async function list_fee_rules_api_v1_schools__school_id__finance_rules_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FeeRuleOut>>> {
  return requestJson<Array<FeeRuleOut>>(`${baseUrl}/api/v1/schools/{school_id}/finance/rules`, { method: "GET" }, [422]);
}

export async function create_fee_rule_api_v1_schools__school_id__finance_rules_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FeeRuleOut>> {
  return requestJson<FeeRuleOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/rules`, { method: "POST" }, [422]);
}

export async function list_bank_settlements_api_v1_schools__school_id__finance_settlements_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<BankSettlementOut>>> {
  return requestJson<Array<BankSettlementOut>>(`${baseUrl}/api/v1/schools/{school_id}/finance/settlements`, { method: "GET" }, [422]);
}

export async function create_bank_settlement_api_v1_schools__school_id__finance_settlements_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<BankSettlementOut>> {
  return requestJson<BankSettlementOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/settlements`, { method: "POST" }, [422]);
}

export async function get_student_billing_summary_api_v1_schools__school_id__finance_students__student_id__billing_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FamilyBillingSummaryOut>> {
  return requestJson<FamilyBillingSummaryOut>(`${baseUrl}/api/v1/schools/{school_id}/finance/students/{student_id}/billing`, { method: "GET" }, [422]);
}

export async function list_forms_api_v1_schools__school_id__forms_definitions_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<CustomFormOut>>> {
  return requestJson<Array<CustomFormOut>>(`${baseUrl}/api/v1/schools/{school_id}/forms/definitions`, { method: "GET" }, [422]);
}

export async function create_form_version_api_v1_schools__school_id__forms_definitions_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CustomFormOut>> {
  return requestJson<CustomFormOut>(`${baseUrl}/api/v1/schools/{school_id}/forms/definitions`, { method: "POST" }, [422]);
}

export async function submit_form_api_v1_schools__school_id__forms_definitions__form_id__submit_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FormSubmissionOut>> {
  return requestJson<FormSubmissionOut>(`${baseUrl}/api/v1/schools/{school_id}/forms/definitions/{form_id}/submit`, { method: "POST" }, [422]);
}

export async function run_safe_report_api_v1_schools__school_id__forms_reports_run_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SafeReportOut>> {
  return requestJson<SafeReportOut>(`${baseUrl}/api/v1/schools/{school_id}/forms/reports/run`, { method: "POST" }, [422]);
}

export async function list_submissions_api_v1_schools__school_id__forms_submissions_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<FormSubmissionOut>>> {
  return requestJson<Array<FormSubmissionOut>>(`${baseUrl}/api/v1/schools/{school_id}/forms/submissions`, { method: "GET" }, [422]);
}

export async function updateGuardianLink(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentGuardianLinkSummary>> {
  return requestJson<StudentGuardianLinkSummary>(`${baseUrl}/api/v1/schools/{school_id}/guardian-links/{link_id}`, { method: "PATCH" }, [422]);
}

export async function revokeGuardianLink(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentGuardianLinkSummary>> {
  return requestJson<StudentGuardianLinkSummary>(`${baseUrl}/api/v1/schools/{school_id}/guardian-links/{link_id}/revoke`, { method: "POST" }, [422]);
}

export async function verifyGuardianLink(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentGuardianLinkSummary>> {
  return requestJson<StudentGuardianLinkSummary>(`${baseUrl}/api/v1/schools/{school_id}/guardian-links/{link_id}/verify`, { method: "POST" }, [422]);
}

export async function listGuardians(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<GuardianSummary>>> {
  return requestJson<Array<GuardianSummary>>(`${baseUrl}/api/v1/schools/{school_id}/guardians`, { method: "GET" }, [422]);
}

export async function createGuardian(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<GuardianSummary>> {
  return requestJson<GuardianSummary>(`${baseUrl}/api/v1/schools/{school_id}/guardians`, { method: "POST" }, [422]);
}

export async function listGuardianConsentHistory(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ConsentHistoryItem>>> {
  return requestJson<Array<ConsentHistoryItem>>(`${baseUrl}/api/v1/schools/{school_id}/guardians/{guardian_id}/consent-history`, { method: "GET" }, [422]);
}

export async function createGuardianInvitation(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<GuardianInvitationCreatedResponse>> {
  return requestJson<GuardianInvitationCreatedResponse>(`${baseUrl}/api/v1/schools/{school_id}/guardians/{guardian_id}/invitations`, { method: "POST" }, [422]);
}

export async function createGuardianLink(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentGuardianLinkSummary>> {
  return requestJson<StudentGuardianLinkSummary>(`${baseUrl}/api/v1/schools/{school_id}/guardians/{guardian_id}/links`, { method: "POST" }, [422]);
}

export async function getGuardianPreferences(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<GuardianPreferenceSummary>> {
  return requestJson<GuardianPreferenceSummary>(`${baseUrl}/api/v1/schools/{school_id}/guardians/{guardian_id}/preferences`, { method: "GET" }, [422]);
}

export async function updateGuardianPreferences(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<GuardianPreferenceSummary>> {
  return requestJson<GuardianPreferenceSummary>(`${baseUrl}/api/v1/schools/{school_id}/guardians/{guardian_id}/preferences`, { method: "PUT" }, [422]);
}

export async function listHomeworkTasks(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<HomeworkSummary>>> {
  return requestJson<Array<HomeworkSummary>>(`${baseUrl}/api/v1/schools/{school_id}/homework`, { method: "GET" }, [422]);
}

export async function createHomeworkTask(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<HomeworkSummary>> {
  return requestJson<HomeworkSummary>(`${baseUrl}/api/v1/schools/{school_id}/homework`, { method: "POST" }, [422]);
}

export async function amendHomeworkTask(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<HomeworkSummary>> {
  return requestJson<HomeworkSummary>(`${baseUrl}/api/v1/schools/{school_id}/homework/{homework_id}`, { method: "PATCH" }, [422]);
}

export async function cancelHomeworkTask(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<HomeworkSummary>> {
  return requestJson<HomeworkSummary>(`${baseUrl}/api/v1/schools/{school_id}/homework/{homework_id}/cancel`, { method: "POST" }, [422]);
}

export async function listHomeworkCompletions(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<HomeworkCompletionRow>>> {
  return requestJson<Array<HomeworkCompletionRow>>(`${baseUrl}/api/v1/schools/{school_id}/homework/{homework_id}/completions`, { method: "GET" }, [422]);
}

export async function recordHomeworkCompletions(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<HomeworkCompletionRow>>> {
  return requestJson<Array<HomeworkCompletionRow>>(`${baseUrl}/api/v1/schools/{school_id}/homework/{homework_id}/completions`, { method: "PUT" }, [422]);
}

export async function listImportBatches(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ImportBatchSummary>>> {
  return requestJson<Array<ImportBatchSummary>>(`${baseUrl}/api/v1/schools/{school_id}/imports`, { method: "GET" }, [422]);
}

export async function createImportBatch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ImportBatchDetailResponse>> {
  return requestJson<ImportBatchDetailResponse>(`${baseUrl}/api/v1/schools/{school_id}/imports`, { method: "POST" }, [422]);
}

export async function stage_ocr_register_batch_api_v1_schools__school_id__imports_ocr_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<OcrBatchOut>> {
  return requestJson<OcrBatchOut>(`${baseUrl}/api/v1/schools/{school_id}/imports/ocr`, { method: "POST" }, [422]);
}

export async function verify_ocr_row_api_v1_schools__school_id__imports_ocr_rows__row_id__patch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<OcrRowOut>> {
  return requestJson<OcrRowOut>(`${baseUrl}/api/v1/schools/{school_id}/imports/ocr/rows/{row_id}`, { method: "PATCH" }, [422]);
}

export async function commit_ocr_batch_api_v1_schools__school_id__imports_ocr__batch_id__commit_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<OcrBatchOut>> {
  return requestJson<OcrBatchOut>(`${baseUrl}/api/v1/schools/{school_id}/imports/ocr/{batch_id}/commit`, { method: "POST" }, [422]);
}

export async function getImportBatch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ImportBatchDetailResponse>> {
  return requestJson<ImportBatchDetailResponse>(`${baseUrl}/api/v1/schools/{school_id}/imports/{batch_id}`, { method: "GET" }, [422]);
}

export async function approveImportBatch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ImportBatchSummary>> {
  return requestJson<ImportBatchSummary>(`${baseUrl}/api/v1/schools/{school_id}/imports/{batch_id}/approve`, { method: "POST" }, [422]);
}

export async function commitImportBatch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ImportCommitResponse>> {
  return requestJson<ImportCommitResponse>(`${baseUrl}/api/v1/schools/{school_id}/imports/{batch_id}/commit`, { method: "POST" }, [422]);
}

export async function downloadImportErrorsCsv(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/imports/{batch_id}/errors.csv`, { method: "GET" }, [422]);
}

export async function mapImportBatch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ImportBatchDetailResponse>> {
  return requestJson<ImportBatchDetailResponse>(`${baseUrl}/api/v1/schools/{school_id}/imports/{batch_id}/map`, { method: "POST" }, [422]);
}

export async function listStudentLeaveRequests(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<StudentLeaveSummary>>> {
  return requestJson<Array<StudentLeaveSummary>>(`${baseUrl}/api/v1/schools/{school_id}/leave-requests`, { method: "GET" }, [422]);
}

export async function createStudentLeaveRequest(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentLeaveSummary>> {
  return requestJson<StudentLeaveSummary>(`${baseUrl}/api/v1/schools/{school_id}/leave-requests`, { method: "POST" }, [422]);
}

export async function approveStudentLeaveRequest(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentLeaveSummary>> {
  return requestJson<StudentLeaveSummary>(`${baseUrl}/api/v1/schools/{school_id}/leave-requests/{leave_id}/approve`, { method: "POST" }, [422]);
}

export async function list_meeting_slots_api_v1_schools__school_id__meetings_slots_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<MeetingSlotSummary>>> {
  return requestJson<Array<MeetingSlotSummary>>(`${baseUrl}/api/v1/schools/{school_id}/meetings/slots`, { method: "GET" }, [422]);
}

export async function create_meeting_slot_api_v1_schools__school_id__meetings_slots_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MeetingSlotSummary>> {
  return requestJson<MeetingSlotSummary>(`${baseUrl}/api/v1/schools/{school_id}/meetings/slots`, { method: "POST" }, [422]);
}

export async function book_meeting_slot_api_v1_schools__school_id__meetings_slots__slot_id__book_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MeetingSlotSummary>> {
  return requestJson<MeetingSlotSummary>(`${baseUrl}/api/v1/schools/{school_id}/meetings/slots/{slot_id}/book`, { method: "POST" }, [422]);
}

export async function cancel_meeting_slot_api_v1_schools__school_id__meetings_slots__slot_id__cancel_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MeetingSlotSummary>> {
  return requestJson<MeetingSlotSummary>(`${baseUrl}/api/v1/schools/{school_id}/meetings/slots/{slot_id}/cancel`, { method: "POST" }, [422]);
}

export async function update_meeting_notes_api_v1_schools__school_id__meetings_slots__slot_id__notes_patch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MeetingSlotSummary>> {
  return requestJson<MeetingSlotSummary>(`${baseUrl}/api/v1/schools/{school_id}/meetings/slots/{slot_id}/notes`, { method: "PATCH" }, [422]);
}

export async function listSchoolMemberships(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<StaffMembershipSummary>>> {
  return requestJson<Array<StaffMembershipSummary>>(`${baseUrl}/api/v1/schools/{school_id}/memberships`, { method: "GET" }, [422]);
}

export async function replaceMembershipGrants(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<MembershipGrantSummary>>> {
  return requestJson<Array<MembershipGrantSummary>>(`${baseUrl}/api/v1/schools/{school_id}/memberships/{membership_id}/grants`, { method: "PUT" }, [422]);
}

export async function setSchoolModuleEnabled(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ModuleToggleResponse>> {
  return requestJson<ModuleToggleResponse>(`${baseUrl}/api/v1/schools/{school_id}/modules/{module_key}`, { method: "PUT" }, [422]);
}

export async function listMessageTemplates(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<MessageTemplateSummary>>> {
  return requestJson<Array<MessageTemplateSummary>>(`${baseUrl}/api/v1/schools/{school_id}/notification-templates`, { method: "GET" }, [422]);
}

export async function upsertMessageTemplate(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MessageTemplateSummary>> {
  return requestJson<MessageTemplateSummary>(`${baseUrl}/api/v1/schools/{school_id}/notification-templates`, { method: "POST" }, [422]);
}

export async function previewMessageTemplate(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TemplatePreviewResponse>> {
  return requestJson<TemplatePreviewResponse>(`${baseUrl}/api/v1/schools/{school_id}/notification-templates/{template_id}/preview`, { method: "POST" }, [422]);
}

export async function publishMessageTemplate(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MessageTemplateSummary>> {
  return requestJson<MessageTemplateSummary>(`${baseUrl}/api/v1/schools/{school_id}/notification-templates/{template_id}/publish`, { method: "POST" }, [422]);
}

export async function handleSandboxProviderCallback(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SandboxCallbackResponse>> {
  return requestJson<SandboxCallbackResponse>(`${baseUrl}/api/v1/schools/{school_id}/notifications/callbacks/sandbox`, { method: "POST" }, [422]);
}

export async function listNotificationDeliveries(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<NotificationDeliverySummary>>> {
  return requestJson<Array<NotificationDeliverySummary>>(`${baseUrl}/api/v1/schools/{school_id}/notifications/deliveries`, { method: "GET" }, [422]);
}

export async function reconcileNotificationDelivery(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<NotificationDeliverySummary>> {
  return requestJson<NotificationDeliverySummary>(`${baseUrl}/api/v1/schools/{school_id}/notifications/deliveries/{delivery_id}/reconcile`, { method: "POST" }, [422]);
}

export async function retryNotificationDelivery(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<NotificationDeliverySummary>> {
  return requestJson<NotificationDeliverySummary>(`${baseUrl}/api/v1/schools/{school_id}/notifications/deliveries/{delivery_id}/retry`, { method: "POST" }, [422]);
}

export async function dispatchNotificationOutbox(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<DispatchBatchResponse>> {
  return requestJson<DispatchBatchResponse>(`${baseUrl}/api/v1/schools/{school_id}/notifications/dispatch`, { method: "POST" }, [422]);
}

export async function list_assets_api_v1_schools__school_id__operations_assets_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<SchoolAssetOut>>> {
  return requestJson<Array<SchoolAssetOut>>(`${baseUrl}/api/v1/schools/{school_id}/operations/assets`, { method: "GET" }, [422]);
}

export async function create_asset_api_v1_schools__school_id__operations_assets_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SchoolAssetOut>> {
  return requestJson<SchoolAssetOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/assets`, { method: "POST" }, [422]);
}

export async function add_asset_maintenance_api_v1_schools__school_id__operations_assets__asset_id__maintenance_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<AssetMaintenanceOut>> {
  return requestJson<AssetMaintenanceOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/assets/{asset_id}/maintenance`, { method: "POST" }, [422]);
}

export async function reassign_asset_api_v1_schools__school_id__operations_assets__asset_id__reassign_patch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SchoolAssetOut>> {
  return requestJson<SchoolAssetOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/assets/{asset_id}/reassign`, { method: "PATCH" }, [422]);
}

export async function list_library_copies_api_v1_schools__school_id__operations_library_copies_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<LibraryCopyOut>>> {
  return requestJson<Array<LibraryCopyOut>>(`${baseUrl}/api/v1/schools/{school_id}/operations/library/copies`, { method: "GET" }, [422]);
}

export async function create_library_copy_api_v1_schools__school_id__operations_library_copies_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<LibraryCopyOut>> {
  return requestJson<LibraryCopyOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/library/copies`, { method: "POST" }, [422]);
}

export async function issue_library_loan_api_v1_schools__school_id__operations_library_loans_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<LibraryLoanOut>> {
  return requestJson<LibraryLoanOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/library/loans`, { method: "POST" }, [422]);
}

export async function return_library_loan_api_v1_schools__school_id__operations_library_loans__loan_id__return_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<LibraryLoanOut>> {
  return requestJson<LibraryLoanOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/library/loans/{loan_id}/return`, { method: "POST" }, [422]);
}

export async function create_library_title_api_v1_schools__school_id__operations_library_titles_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<LibraryTitleOut>> {
  return requestJson<LibraryTitleOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/library/titles`, { method: "POST" }, [422]);
}

export async function create_pickup_grant_api_v1_schools__school_id__operations_pickup_grants_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PickupGrantOut>> {
  return requestJson<PickupGrantOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/pickup/grants`, { method: "POST" }, [422]);
}

export async function record_pickup_handover_api_v1_schools__school_id__operations_pickup_grants__grant_id__handover_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PickupHandoverOut>> {
  return requestJson<PickupHandoverOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/pickup/grants/{grant_id}/handover`, { method: "POST" }, [422]);
}

export async function list_stock_items_api_v1_schools__school_id__operations_stock_items_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<StockItemOut>>> {
  return requestJson<Array<StockItemOut>>(`${baseUrl}/api/v1/schools/{school_id}/operations/stock/items`, { method: "GET" }, [422]);
}

export async function create_stock_item_api_v1_schools__school_id__operations_stock_items_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StockItemOut>> {
  return requestJson<StockItemOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/stock/items`, { method: "POST" }, [422]);
}

export async function transfer_stock_api_v1_schools__school_id__operations_stock_transfers_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StockMovementOut>> {
  return requestJson<StockMovementOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/stock/transfers`, { method: "POST" }, [422]);
}

export async function assign_transport_rider_api_v1_schools__school_id__operations_transport_riders_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/operations/transport/riders`, { method: "POST" }, [422]);
}

export async function end_transport_rider_api_v1_schools__school_id__operations_transport_riders__rider_id__end_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/operations/transport/riders/{rider_id}/end`, { method: "POST" }, [422]);
}

export async function list_transport_routes_api_v1_schools__school_id__operations_transport_routes_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<TransportRouteOut>>> {
  return requestJson<Array<TransportRouteOut>>(`${baseUrl}/api/v1/schools/{school_id}/operations/transport/routes`, { method: "GET" }, [422]);
}

export async function create_transport_route_api_v1_schools__school_id__operations_transport_routes_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TransportRouteOut>> {
  return requestJson<TransportRouteOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/transport/routes`, { method: "POST" }, [422]);
}

export async function send_transport_delay_alert_api_v1_schools__school_id__operations_transport_routes__route_id__delay_alert_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TransportDelayAlertOut>> {
  return requestJson<TransportDelayAlertOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/transport/routes/{route_id}/delay-alert`, { method: "POST" }, [422]);
}

export async function list_visitors_api_v1_schools__school_id__operations_visitors_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<VisitorLogOut>>> {
  return requestJson<Array<VisitorLogOut>>(`${baseUrl}/api/v1/schools/{school_id}/operations/visitors`, { method: "GET" }, [422]);
}

export async function check_in_visitor_api_v1_schools__school_id__operations_visitors_check_in_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<VisitorLogOut>> {
  return requestJson<VisitorLogOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/visitors/check-in`, { method: "POST" }, [422]);
}

export async function check_out_visitor_api_v1_schools__school_id__operations_visitors__visitor_id__check_out_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<VisitorLogOut>> {
  return requestJson<VisitorLogOut>(`${baseUrl}/api/v1/schools/{school_id}/operations/visitors/{visitor_id}/check-out`, { method: "POST" }, [422]);
}

export async function listSchoolDeadLetterEvents(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<DeadLetterEventSummary>>> {
  return requestJson<Array<DeadLetterEventSummary>>(`${baseUrl}/api/v1/schools/{school_id}/outbox/dead-letter`, { method: "GET" }, [422]);
}

export async function get_payslip_api_v1_schools__school_id__payroll_payslips__payslip_id__get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PayslipOut>> {
  return requestJson<PayslipOut>(`${baseUrl}/api/v1/schools/{school_id}/payroll/payslips/{payslip_id}`, { method: "GET" }, [422]);
}

export async function list_payroll_runs_api_v1_schools__school_id__payroll_runs_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<PayrollRunOut>>> {
  return requestJson<Array<PayrollRunOut>>(`${baseUrl}/api/v1/schools/{school_id}/payroll/runs`, { method: "GET" }, [422]);
}

export async function prepare_payroll_run_api_v1_schools__school_id__payroll_runs_prepare_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PayrollRunOut>> {
  return requestJson<PayrollRunOut>(`${baseUrl}/api/v1/schools/{school_id}/payroll/runs/prepare`, { method: "POST" }, [422]);
}

export async function post_payroll_run_api_v1_schools__school_id__payroll_runs__run_id__post_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PayrollRunOut>> {
  return requestJson<PayrollRunOut>(`${baseUrl}/api/v1/schools/{school_id}/payroll/runs/{run_id}/post`, { method: "POST" }, [422]);
}

export async function list_salary_structures_api_v1_schools__school_id__payroll_salaries_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<SalaryStructureOut>>> {
  return requestJson<Array<SalaryStructureOut>>(`${baseUrl}/api/v1/schools/{school_id}/payroll/salaries`, { method: "GET" }, [422]);
}

export async function upsert_salary_structure_api_v1_schools__school_id__payroll_salaries_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SalaryStructureOut>> {
  return requestJson<SalaryStructureOut>(`${baseUrl}/api/v1/schools/{school_id}/payroll/salaries`, { method: "POST" }, [422]);
}

export async function listPermissionCatalog(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<PermissionCatalogItem>>> {
  return requestJson<Array<PermissionCatalogItem>>(`${baseUrl}/api/v1/schools/{school_id}/permissions`, { method: "GET" }, [422]);
}

export async function updatePilotGate(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PilotGateSummary>> {
  return requestJson<PilotGateSummary>(`${baseUrl}/api/v1/schools/{school_id}/pilot/gate`, { method: "PUT" }, [422]);
}

export async function getPilotScorecard(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PilotScorecardResponse>> {
  return requestJson<PilotScorecardResponse>(`${baseUrl}/api/v1/schools/{school_id}/pilot/scorecard`, { method: "GET" }, [422]);
}

export async function list_lesson_plans_api_v1_schools__school_id__planning_lesson_plans_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<LessonPlanOut>>> {
  return requestJson<Array<LessonPlanOut>>(`${baseUrl}/api/v1/schools/{school_id}/planning/lesson-plans`, { method: "GET" }, [422]);
}

export async function create_lesson_plan_api_v1_schools__school_id__planning_lesson_plans_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<LessonPlanOut>> {
  return requestJson<LessonPlanOut>(`${baseUrl}/api/v1/schools/{school_id}/planning/lesson-plans`, { method: "POST" }, [422]);
}

export async function review_lesson_plan_api_v1_schools__school_id__planning_lesson_plans__plan_id__review_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<LessonPlanOut>> {
  return requestJson<LessonPlanOut>(`${baseUrl}/api/v1/schools/{school_id}/planning/lesson-plans/{plan_id}/review`, { method: "POST" }, [422]);
}

export async function list_support_flags_api_v1_schools__school_id__planning_support_flags_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<EarlySupportFlagOut>>> {
  return requestJson<Array<EarlySupportFlagOut>>(`${baseUrl}/api/v1/schools/{school_id}/planning/support-flags`, { method: "GET" }, [422]);
}

export async function create_support_flag_api_v1_schools__school_id__planning_support_flags_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<EarlySupportFlagOut>> {
  return requestJson<EarlySupportFlagOut>(`${baseUrl}/api/v1/schools/{school_id}/planning/support-flags`, { method: "POST" }, [422]);
}

export async function decide_support_flag_api_v1_schools__school_id__planning_support_flags__flag_id__decide_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<EarlySupportFlagOut>> {
  return requestJson<EarlySupportFlagOut>(`${baseUrl}/api/v1/schools/{school_id}/planning/support-flags/{flag_id}/decide`, { method: "POST" }, [422]);
}

export async function list_syllabus_topics_api_v1_schools__school_id__planning_syllabus_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<SyllabusTopicOut>>> {
  return requestJson<Array<SyllabusTopicOut>>(`${baseUrl}/api/v1/schools/{school_id}/planning/syllabus`, { method: "GET" }, [422]);
}

export async function create_syllabus_topic_api_v1_schools__school_id__planning_syllabus_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SyllabusTopicOut>> {
  return requestJson<SyllabusTopicOut>(`${baseUrl}/api/v1/schools/{school_id}/planning/syllabus`, { method: "POST" }, [422]);
}

export async function update_syllabus_progress_api_v1_schools__school_id__planning_syllabus__topic_id__progress_patch(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SyllabusTopicOut>> {
  return requestJson<SyllabusTopicOut>(`${baseUrl}/api/v1/schools/{school_id}/planning/syllabus/{topic_id}/progress`, { method: "PATCH" }, [422]);
}

export async function draft_weekly_summary_api_v1_schools__school_id__planning_weekly_summaries_draft_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<WeeklySummaryOut>> {
  return requestJson<WeeklySummaryOut>(`${baseUrl}/api/v1/schools/{school_id}/planning/weekly-summaries/draft`, { method: "POST" }, [422]);
}

export async function list_family_weekly_summaries_api_v1_schools__school_id__planning_weekly_summaries_family__student_id__get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<WeeklySummaryOut>>> {
  return requestJson<Array<WeeklySummaryOut>>(`${baseUrl}/api/v1/schools/{school_id}/planning/weekly-summaries/family/{student_id}`, { method: "GET" }, [422]);
}

export async function approve_weekly_summary_api_v1_schools__school_id__planning_weekly_summaries__summary_id__approve_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<WeeklySummaryOut>> {
  return requestJson<WeeklySummaryOut>(`${baseUrl}/api/v1/schools/{school_id}/planning/weekly-summaries/{summary_id}/approve`, { method: "POST" }, [422]);
}

export async function getPrincipalOverview(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PrincipalOverviewResponse>> {
  return requestJson<PrincipalOverviewResponse>(`${baseUrl}/api/v1/schools/{school_id}/principal/overview`, { method: "GET" }, [422]);
}

export async function submitSectionRegister(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RegisterSubmitResponse>> {
  return requestJson<RegisterSubmitResponse>(`${baseUrl}/api/v1/schools/{school_id}/registers/submit`, { method: "POST" }, [422]);
}

export async function submitRegisterCorrection(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RegisterCorrectionResponse>> {
  return requestJson<RegisterCorrectionResponse>(`${baseUrl}/api/v1/schools/{school_id}/registers/{register_id}/corrections`, { method: "POST" }, [422]);
}

export async function approveRegisterCorrection(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RegisterCorrectionResponse>> {
  return requestJson<RegisterCorrectionResponse>(`${baseUrl}/api/v1/schools/{school_id}/registers/{register_id}/corrections/{revision_id}/approve`, { method: "POST" }, [422]);
}

export async function listRegisterRevisions(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<AttendanceRevisionSummary>>> {
  return requestJson<Array<AttendanceRevisionSummary>>(`${baseUrl}/api/v1/schools/{school_id}/registers/{register_id}/revisions`, { method: "GET" }, [422]);
}

export async function runExtensionRolloutGate(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ExtensionRolloutGateResponse>> {
  return requestJson<ExtensionRolloutGateResponse>(`${baseUrl}/api/v1/schools/{school_id}/rehearsal/extension-gate`, { method: "POST" }, [422]);
}

export async function runFullProductHandoffGate(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<FullHandoffGateResponse>> {
  return requestJson<FullHandoffGateResponse>(`${baseUrl}/api/v1/schools/{school_id}/rehearsal/full-handoff-gate`, { method: "POST" }, [422]);
}

export async function runOperationsGate(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SchoolCoreGateResponse>> {
  return requestJson<SchoolCoreGateResponse>(`${baseUrl}/api/v1/schools/{school_id}/rehearsal/operations-gate`, { method: "POST" }, [422]);
}

export async function resetRehearsalData(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RehearsalActionResponse>> {
  return requestJson<RehearsalActionResponse>(`${baseUrl}/api/v1/schools/{school_id}/rehearsal/reset`, { method: "POST" }, [422]);
}

export async function runSchoolCoreGate(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SchoolCoreGateResponse>> {
  return requestJson<SchoolCoreGateResponse>(`${baseUrl}/api/v1/schools/{school_id}/rehearsal/school-core-gate`, { method: "POST" }, [422]);
}

export async function seedRehearsalData(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RehearsalActionResponse>> {
  return requestJson<RehearsalActionResponse>(`${baseUrl}/api/v1/schools/{school_id}/rehearsal/seed`, { method: "POST" }, [422]);
}

export async function list_result_snapshots_api_v1_schools__school_id__results_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ResultSnapshotOut>>> {
  return requestJson<Array<ResultSnapshotOut>>(`${baseUrl}/api/v1/schools/{school_id}/results`, { method: "GET" }, [422]);
}

export async function submit_result_snapshot_api_v1_schools__school_id__results_submit_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ResultSnapshotOut>> {
  return requestJson<ResultSnapshotOut>(`${baseUrl}/api/v1/schools/{school_id}/results/submit`, { method: "POST" }, [422]);
}

export async function approve_result_snapshot_api_v1_schools__school_id__results__snapshot_id__approve_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ResultSnapshotOut>> {
  return requestJson<ResultSnapshotOut>(`${baseUrl}/api/v1/schools/{school_id}/results/{snapshot_id}/approve`, { method: "POST" }, [422]);
}

export async function publish_result_snapshot_api_v1_schools__school_id__results__snapshot_id__publish_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ResultSnapshotOut>> {
  return requestJson<ResultSnapshotOut>(`${baseUrl}/api/v1/schools/{school_id}/results/{snapshot_id}/publish`, { method: "POST" }, [422]);
}

export async function reject_result_snapshot_api_v1_schools__school_id__results__snapshot_id__reject_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ResultSnapshotOut>> {
  return requestJson<ResultSnapshotOut>(`${baseUrl}/api/v1/schools/{school_id}/results/{snapshot_id}/reject`, { method: "POST" }, [422]);
}

export async function download_report_card_pdf_api_v1_schools__school_id__results__snapshot_id__report_card_pdf_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/results/{snapshot_id}/report-card.pdf`, { method: "GET" }, [422]);
}

export async function listRetentionPolicies(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<RetentionPolicySummary>>> {
  return requestJson<Array<RetentionPolicySummary>>(`${baseUrl}/api/v1/schools/{school_id}/retention`, { method: "GET" }, [422]);
}

export async function upsertRetentionPolicy(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RetentionPolicySummary>> {
  return requestJson<RetentionPolicySummary>(`${baseUrl}/api/v1/schools/{school_id}/retention/{category}`, { method: "PUT" }, [422]);
}

export async function listSchoolRoles(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<RoleWithPermissions>>> {
  return requestJson<Array<RoleWithPermissions>>(`${baseUrl}/api/v1/schools/{school_id}/roles`, { method: "GET" }, [422]);
}

export async function createCustomRole(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RoleWithPermissions>> {
  return requestJson<RoleWithPermissions>(`${baseUrl}/api/v1/schools/{school_id}/roles`, { method: "POST" }, [422]);
}

export async function updateRolePermissions(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RoleWithPermissions>> {
  return requestJson<RoleWithPermissions>(`${baseUrl}/api/v1/schools/{school_id}/roles/{role_id}/permissions`, { method: "PUT" }, [422]);
}

export async function list_rollover_batches_api_v1_schools__school_id__rollovers_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<RolloverBatchOut>>> {
  return requestJson<Array<RolloverBatchOut>>(`${baseUrl}/api/v1/schools/{school_id}/rollovers`, { method: "GET" }, [422]);
}

export async function preview_rollover_batch_api_v1_schools__school_id__rollovers_preview_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RolloverBatchOut>> {
  return requestJson<RolloverBatchOut>(`${baseUrl}/api/v1/schools/{school_id}/rollovers/preview`, { method: "POST" }, [422]);
}

export async function commit_rollover_batch_api_v1_schools__school_id__rollovers__batch_id__commit_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RolloverBatchOut>> {
  return requestJson<RolloverBatchOut>(`${baseUrl}/api/v1/schools/{school_id}/rollovers/{batch_id}/commit`, { method: "POST" }, [422]);
}

export async function reverse_rollover_batch_api_v1_schools__school_id__rollovers__batch_id__reverse_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RolloverBatchOut>> {
  return requestJson<RolloverBatchOut>(`${baseUrl}/api/v1/schools/{school_id}/rollovers/{batch_id}/reverse`, { method: "POST" }, [422]);
}

export async function getSectionRegister(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RegisterRosterResponse>> {
  return requestJson<RegisterRosterResponse>(`${baseUrl}/api/v1/schools/{school_id}/sections/{section_id}/registers/{register_date}`, { method: "GET" }, [422]);
}

export async function getMonthlyAttendanceReport(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MonthlyAttendanceReportResponse>> {
  return requestJson<MonthlyAttendanceReportResponse>(`${baseUrl}/api/v1/schools/{school_id}/sections/{section_id}/reports/monthly`, { method: "GET" }, [422]);
}

export async function downloadMonthlyAttendanceCsv(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/sections/{section_id}/reports/monthly.csv`, { method: "GET" }, [422]);
}

export async function downloadMonthlyAttendancePdf(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/sections/{section_id}/reports/monthly.pdf`, { method: "GET" }, [422]);
}

export async function listServiceNotices(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<ServiceNoticeSummary>>> {
  return requestJson<Array<ServiceNoticeSummary>>(`${baseUrl}/api/v1/schools/{school_id}/service-notices`, { method: "GET" }, [422]);
}

export async function createServiceNotice(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ServiceNoticeSummary>> {
  return requestJson<ServiceNoticeSummary>(`${baseUrl}/api/v1/schools/{school_id}/service-notices`, { method: "POST" }, [422]);
}

export async function updateSchoolSetting(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SchoolSettingResponse>> {
  return requestJson<SchoolSettingResponse>(`${baseUrl}/api/v1/schools/{school_id}/settings/{key}`, { method: "PATCH" }, [422]);
}

export async function upsertSetupCalendar(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CalendarSummary>> {
  return requestJson<CalendarSummary>(`${baseUrl}/api/v1/schools/{school_id}/setup/calendars`, { method: "POST" }, [422]);
}

export async function createSetupCampus(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CampusSummary>> {
  return requestJson<CampusSummary>(`${baseUrl}/api/v1/schools/{school_id}/setup/campuses`, { method: "POST" }, [422]);
}

export async function createSetupClass(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ClassSummary>> {
  return requestJson<ClassSummary>(`${baseUrl}/api/v1/schools/{school_id}/setup/classes`, { method: "POST" }, [422]);
}

export async function createSetupSection(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SectionSummary>> {
  return requestJson<SectionSummary>(`${baseUrl}/api/v1/schools/{school_id}/setup/sections`, { method: "POST" }, [422]);
}

export async function getSetupState(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SetupStateResponse>> {
  return requestJson<SetupStateResponse>(`${baseUrl}/api/v1/schools/{school_id}/setup/state`, { method: "GET" }, [422]);
}

export async function createSetupSubject(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SubjectSummary>> {
  return requestJson<SubjectSummary>(`${baseUrl}/api/v1/schools/{school_id}/setup/subjects`, { method: "POST" }, [422]);
}

export async function createSetupTerm(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TermSummary>> {
  return requestJson<TermSummary>(`${baseUrl}/api/v1/schools/{school_id}/setup/terms`, { method: "POST" }, [422]);
}

export async function createSetupYear(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<YearSummary>> {
  return requestJson<YearSummary>(`${baseUrl}/api/v1/schools/{school_id}/setup/years`, { method: "POST" }, [422]);
}

export async function listStaffDirectory(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<StaffDirectoryItem>>> {
  return requestJson<Array<StaffDirectoryItem>>(`${baseUrl}/api/v1/schools/{school_id}/staff`, { method: "GET" }, [422]);
}

export async function createStaffProfile(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffDirectoryItem>> {
  return requestJson<StaffDirectoryItem>(`${baseUrl}/api/v1/schools/{school_id}/staff`, { method: "POST" }, [422]);
}

export async function listStaffInvitations(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<StaffInvitationSummary>>> {
  return requestJson<Array<StaffInvitationSummary>>(`${baseUrl}/api/v1/schools/{school_id}/staff-invitations`, { method: "GET" }, [422]);
}

export async function createStaffInvitation(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffInvitationCreateResponse>> {
  return requestJson<StaffInvitationCreateResponse>(`${baseUrl}/api/v1/schools/{school_id}/staff-invitations`, { method: "POST" }, [422]);
}

export async function revokeStaffInvitation(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/staff-invitations/{invitation_id}/revoke`, { method: "POST" }, [422]);
}

export async function list_staff_attendance_api_v1_schools__school_id__staff_ops_attendance_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<StaffAttendanceOut>>> {
  return requestJson<Array<StaffAttendanceOut>>(`${baseUrl}/api/v1/schools/{school_id}/staff-ops/attendance`, { method: "GET" }, [422]);
}

export async function record_staff_attendance_api_v1_schools__school_id__staff_ops_attendance_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffAttendanceOut>> {
  return requestJson<StaffAttendanceOut>(`${baseUrl}/api/v1/schools/{school_id}/staff-ops/attendance`, { method: "POST" }, [422]);
}

export async function correct_staff_attendance_api_v1_schools__school_id__staff_ops_attendance__record_id__correct_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffAttendanceOut>> {
  return requestJson<StaffAttendanceOut>(`${baseUrl}/api/v1/schools/{school_id}/staff-ops/attendance/{record_id}/correct`, { method: "POST" }, [422]);
}

export async function get_leave_balance_api_v1_schools__school_id__staff_ops_leave_balances_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffLeaveBalanceOut>> {
  return requestJson<StaffLeaveBalanceOut>(`${baseUrl}/api/v1/schools/{school_id}/staff-ops/leave-balances`, { method: "GET" }, [422]);
}

export async function list_leave_requests_api_v1_schools__school_id__staff_ops_leave_requests_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<StaffLeaveRequestOut>>> {
  return requestJson<Array<StaffLeaveRequestOut>>(`${baseUrl}/api/v1/schools/{school_id}/staff-ops/leave-requests`, { method: "GET" }, [422]);
}

export async function submit_leave_request_api_v1_schools__school_id__staff_ops_leave_requests_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffLeaveRequestOut>> {
  return requestJson<StaffLeaveRequestOut>(`${baseUrl}/api/v1/schools/{school_id}/staff-ops/leave-requests`, { method: "POST" }, [422]);
}

export async function approve_leave_request_api_v1_schools__school_id__staff_ops_leave_requests__request_id__approve_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffLeaveRequestOut>> {
  return requestJson<StaffLeaveRequestOut>(`${baseUrl}/api/v1/schools/{school_id}/staff-ops/leave-requests/{request_id}/approve`, { method: "POST" }, [422]);
}

export async function cancel_leave_request_api_v1_schools__school_id__staff_ops_leave_requests__request_id__cancel_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffLeaveRequestOut>> {
  return requestJson<StaffLeaveRequestOut>(`${baseUrl}/api/v1/schools/{school_id}/staff-ops/leave-requests/{request_id}/cancel`, { method: "POST" }, [422]);
}

export async function listTeachingAssignments(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<TeachingAssignmentSummary>>> {
  return requestJson<Array<TeachingAssignmentSummary>>(`${baseUrl}/api/v1/schools/{school_id}/staff/assignments`, { method: "GET" }, [422]);
}

export async function createTeachingAssignment(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TeachingAssignmentSummary>> {
  return requestJson<TeachingAssignmentSummary>(`${baseUrl}/api/v1/schools/{school_id}/staff/assignments`, { method: "POST" }, [422]);
}

export async function revokeTeachingAssignment(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TeachingAssignmentSummary>> {
  return requestJson<TeachingAssignmentSummary>(`${baseUrl}/api/v1/schools/{school_id}/staff/assignments/{assignment_id}/revoke`, { method: "POST" }, [422]);
}

export async function studentRegister(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentRegister>> {
  return requestJson<StudentRegister>(`${baseUrl}/api/v1/schools/{school_id}/student-registers/{kind}`, { method: "GET" }, [422]);
}

export async function listStudents(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentSearchResponse>> {
  return requestJson<StudentSearchResponse>(`${baseUrl}/api/v1/schools/{school_id}/students`, { method: "GET" }, [422]);
}

export async function createStudent(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentSummary>> {
  return requestJson<StudentSummary>(`${baseUrl}/api/v1/schools/{school_id}/students`, { method: "POST" }, [422]);
}

export async function getStudentDetail(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentDetailResponse>> {
  return requestJson<StudentDetailResponse>(`${baseUrl}/api/v1/schools/{school_id}/students/{student_id}`, { method: "GET" }, [422]);
}

export async function updateStudent(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentSummary>> {
  return requestJson<StudentSummary>(`${baseUrl}/api/v1/schools/{school_id}/students/{student_id}`, { method: "PATCH" }, [422]);
}

export async function getStudentHistory(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StudentHistory>> {
  return requestJson<StudentHistory>(`${baseUrl}/api/v1/schools/{school_id}/students/{student_id}/history`, { method: "GET" }, [422]);
}

export async function moveStudent(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MovementRecord>> {
  return requestJson<MovementRecord>(`${baseUrl}/api/v1/schools/{school_id}/students/{student_id}/movements`, { method: "POST" }, [422]);
}

export async function getSchoolSubscription(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SchoolSubscriptionResponse>> {
  return requestJson<SchoolSubscriptionResponse>(`${baseUrl}/api/v1/schools/{school_id}/subscription`, { method: "GET" }, [422]);
}

export async function listSupportCases(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<SupportCaseSummary>>> {
  return requestJson<Array<SupportCaseSummary>>(`${baseUrl}/api/v1/schools/{school_id}/support-cases`, { method: "GET" }, [422]);
}

export async function createSupportCase(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SupportCaseSummary>> {
  return requestJson<SupportCaseSummary>(`${baseUrl}/api/v1/schools/{school_id}/support-cases`, { method: "POST" }, [422]);
}

export async function resolveSupportCase(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SupportCaseSummary>> {
  return requestJson<SupportCaseSummary>(`${baseUrl}/api/v1/schools/{school_id}/support-cases/{case_id}/resolve`, { method: "POST" }, [422]);
}

export async function getTeacherDailyView(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TeacherDailyViewResponse>> {
  return requestJson<TeacherDailyViewResponse>(`${baseUrl}/api/v1/schools/{school_id}/teach/today`, { method: "GET" }, [422]);
}

export async function list_covers_api_v1_schools__school_id__timetable_covers_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<CoverAssignmentOut>>> {
  return requestJson<Array<CoverAssignmentOut>>(`${baseUrl}/api/v1/schools/{school_id}/timetable/covers`, { method: "GET" }, [422]);
}

export async function assign_cover_api_v1_schools__school_id__timetable_covers_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CoverAssignmentOut>> {
  return requestJson<CoverAssignmentOut>(`${baseUrl}/api/v1/schools/{school_id}/timetable/covers`, { method: "POST" }, [422]);
}

export async function check_cover_access_api_v1_schools__school_id__timetable_covers__cover_id__access_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/schools/{school_id}/timetable/covers/{cover_id}/access`, { method: "GET" }, [422]);
}

export async function cancel_cover_api_v1_schools__school_id__timetable_covers__cover_id__cancel_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<CoverAssignmentOut>> {
  return requestJson<CoverAssignmentOut>(`${baseUrl}/api/v1/schools/{school_id}/timetable/covers/{cover_id}/cancel`, { method: "POST" }, [422]);
}

export async function generate_schedule_draft_api_v1_schools__school_id__timetable_drafts_generate_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ScheduleDraftOut>> {
  return requestJson<ScheduleDraftOut>(`${baseUrl}/api/v1/schools/{school_id}/timetable/drafts/generate`, { method: "POST" }, [422]);
}

export async function publish_schedule_draft_api_v1_schools__school_id__timetable_drafts__draft_run_id__publish_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<ScheduleDraftOut>> {
  return requestJson<ScheduleDraftOut>(`${baseUrl}/api/v1/schools/{school_id}/timetable/drafts/{draft_run_id}/publish`, { method: "POST" }, [422]);
}

export async function list_periods_api_v1_schools__school_id__timetable_periods_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<PeriodOut>>> {
  return requestJson<Array<PeriodOut>>(`${baseUrl}/api/v1/schools/{school_id}/timetable/periods`, { method: "GET" }, [422]);
}

export async function create_period_api_v1_schools__school_id__timetable_periods_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<PeriodOut>> {
  return requestJson<PeriodOut>(`${baseUrl}/api/v1/schools/{school_id}/timetable/periods`, { method: "POST" }, [422]);
}

export async function list_rooms_api_v1_schools__school_id__timetable_rooms_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<RoomOut>>> {
  return requestJson<Array<RoomOut>>(`${baseUrl}/api/v1/schools/{school_id}/timetable/rooms`, { method: "GET" }, [422]);
}

export async function create_room_api_v1_schools__school_id__timetable_rooms_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<RoomOut>> {
  return requestJson<RoomOut>(`${baseUrl}/api/v1/schools/{school_id}/timetable/rooms`, { method: "POST" }, [422]);
}

export async function list_timetable_slots_api_v1_schools__school_id__timetable_slots_get(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<TimetableSlotOut>>> {
  return requestJson<Array<TimetableSlotOut>>(`${baseUrl}/api/v1/schools/{school_id}/timetable/slots`, { method: "GET" }, [422]);
}

export async function publish_timetable_slot_api_v1_schools__school_id__timetable_slots_post(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TimetableSlotOut>> {
  return requestJson<TimetableSlotOut>(`${baseUrl}/api/v1/schools/{school_id}/timetable/slots`, { method: "POST" }, [422]);
}

export async function listTripConsentForms(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<TripConsentFormSummary>>> {
  return requestJson<Array<TripConsentFormSummary>>(`${baseUrl}/api/v1/schools/{school_id}/trip-consent-forms`, { method: "GET" }, [422]);
}

export async function createTripConsentForm(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TripConsentFormSummary>> {
  return requestJson<TripConsentFormSummary>(`${baseUrl}/api/v1/schools/{school_id}/trip-consent-forms`, { method: "POST" }, [422]);
}

export async function replaceTripConsentForm(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TripConsentFormSummary>> {
  return requestJson<TripConsentFormSummary>(`${baseUrl}/api/v1/schools/{school_id}/trip-consent-forms/{form_id}`, { method: "PUT" }, [422]);
}

export async function respondTripConsentForm(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<TripConsentFormSummary>> {
  return requestJson<TripConsentFormSummary>(`${baseUrl}/api/v1/schools/{school_id}/trip-consent-forms/{form_id}/respond`, { method: "POST" }, [422]);
}

export async function previewSchoolWebsite(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Editor>> {
  return requestJson<Editor>(`${baseUrl}/api/v1/schools/{school_id}/website`, { method: "GET" }, [422]);
}

export async function saveSchoolWebsite(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Editor>> {
  return requestJson<Editor>(`${baseUrl}/api/v1/schools/{school_id}/website`, { method: "PUT" }, [422]);
}

export async function publishSchoolWebsite(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Editor>> {
  return requestJson<Editor>(`${baseUrl}/api/v1/schools/{school_id}/website/publish`, { method: "POST" }, [422]);
}

export async function listMySessions(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<Array<SessionSummary>>> {
  return requestJson<Array<SessionSummary>>(`${baseUrl}/api/v1/sessions`, { method: "GET" }, []);
}

export async function createSession(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SessionResponse>> {
  return requestJson<SessionResponse>(`${baseUrl}/api/v1/sessions`, { method: "POST" }, [422]);
}

export async function switchSchoolContext(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SessionResponse>> {
  return requestJson<SessionResponse>(`${baseUrl}/api/v1/sessions/context`, { method: "POST" }, [422]);
}

export async function logoutCurrentSession(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/sessions/current`, { method: "DELETE" }, []);
}

export async function verifySessionMfa(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SessionResponse>> {
  return requestJson<SessionResponse>(`${baseUrl}/api/v1/sessions/mfa`, { method: "POST" }, [422]);
}

export async function confirmSessionMfa(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<SessionResponse>> {
  return requestJson<SessionResponse>(`${baseUrl}/api/v1/sessions/mfa/confirm`, { method: "POST" }, [422]);
}

export async function enrollSessionMfa(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<MfaEnrollResponse>> {
  return requestJson<MfaEnrollResponse>(`${baseUrl}/api/v1/sessions/mfa/enroll`, { method: "POST" }, []);
}

export async function revokeAllSessions(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/sessions/revoke-all`, { method: "POST" }, []);
}

export async function revokeSessionById(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/sessions/{session_id}`, { method: "DELETE" }, [422]);
}

export async function redeemStaffInvitation(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<StaffInvitationRedeemResponse>> {
  return requestJson<StaffInvitationRedeemResponse>(`${baseUrl}/api/v1/staff-invitations/{token}/redeem`, { method: "POST" }, [422]);
}

export async function confirmContactVerification(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<unknown>> {
  return requestJson<unknown>(`${baseUrl}/api/v1/verifications/confirm`, { method: "POST" }, [422]);
}

export async function requestContactVerification(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<VerificationChallengeResponse>> {
  return requestJson<VerificationChallengeResponse>(`${baseUrl}/api/v1/verifications/request`, { method: "POST" }, [422]);
}
