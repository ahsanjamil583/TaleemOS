/* eslint-disable */
// This file is auto-generated from apps/api/openapi.json. Do not edit manually.

export interface AccountsQueueOut {
  outstanding_dues_paisa: number;
  pending_expense_approvals: number;
  period_key: string;
  total_collections_paisa: number;
  unmatched_bank_settlements: number;
}

export interface ActivationRequest {
  password: string;
  token: string;
}

export interface ActivationResponse {
  activated: boolean;
  login_identifier: string;
  school_slug: string;
}

export interface Admission {
  admission_no: string;
  expected_version: number;
  roll_no: string;
  section_id: string;
  starts_on: string;
}

export interface Applications {
  items: Array<Candidate>;
  next_cursor: string | null;
  sections: Array<SectionOption>;
}

export interface ApprovalDecisionInput {
  comment?: string | null;
  decision: "approved" | "rejected" | "returned";
  expected_step?: number | null;
  expected_target_version: number;
}

export interface ApprovalFact {
  label: string;
  value: string;
}

export interface ApprovalPolicyCreateRequest {
  allow_self_approval?: boolean;
  domain: "results" | "admissions" | "leave" | "attendance_change" | "discount" | "expense" | "announcement";
  expiry_hours?: number;
  mode?: "direct" | "multi_stage";
  name: string;
  steps: Array<ApprovalStepSpec>;
}

export interface ApprovalPolicySummary {
  allow_self_approval: boolean;
  created_at: string;
  domain: string;
  expiry_hours: number;
  id: string;
  is_active: boolean;
  mode: string;
  name: string;
  school_id: string;
  steps: Array<Record<string, unknown>>;
  version: number;
}

export interface ApprovalRequestSummary {
  can_decide: boolean;
  can_resubmit: boolean;
  can_return: boolean;
  cannot_decide_reason: string | null;
  created_at: string;
  current_step: number;
  domain: string;
  expires_at: string;
  facts: Array<ApprovalFact>;
  id: string;
  nobody_can_decide: boolean;
  policy_name: string;
  requester_name: string;
  sent_by_me: boolean;
  stages: Array<ApprovalStage>;
  status: string;
  target_id: string;
  target_type: string;
  target_version: number;
  title: string;
  total_steps: number;
}

export interface ApprovalSetupOut {
  roles: Array<ApproverRole>;
  waiting_without_rule: Record<string, unknown>;
}

export interface ApprovalStage {
  approver_names: Array<string>;
  comment: string | null;
  decided_at: string | null;
  decided_by: string | null;
  role_name: string;
  state: "current" | "later" | "not_needed" | "approved" | "rejected" | "returned";
  step_order: number;
}

export interface ApprovalStepSpec {
  permission_key: string;
  role_code: string;
  step_order: number;
}

export interface ApproverRole {
  people: Array<string>;
  permission_key: string;
  role_code: string;
  role_name: string;
}

export interface Assessment {
  assessment_at: string | null;
  expected_version: number;
  note: string;
}

export interface AssessmentCreate {
  assessment_type: "quiz" | "class_test" | "practical" | "midterm" | "final";
  exam_date: string;
  exam_session_id: string;
  pass_marks?: number | string;
  practical_max_marks?: number | string;
  room?: string | null;
  section_id: string;
  subject_id: string;
  theory_max_marks: number | string;
  title: string;
  topic_tags?: Array<string>;
  weight_percent: number | string;
}

export interface AssessmentDateUpdate {
  exam_date: string;
  room?: string | null;
}

export interface AssessmentOut {
  assessment_type: string;
  exam_date: string;
  exam_session_id: string;
  id: string;
  pass_marks: string;
  practical_max_marks: string;
  revision: number;
  room: string | null;
  school_id: string;
  section_id: string;
  subject_id: string;
  theory_max_marks: string;
  title: string;
  topic_tags?: Array<string>;
  weight_percent: string;
}

export interface AssessmentWeight {
  assessment_id: string;
  weight_percent: number | string;
}

export interface AssessmentWeightsUpdate {
  weights: Array<AssessmentWeight>;
}

export interface AssetMaintenanceCreate {
  cost_paisa?: number;
  issue: string;
  resolution?: string | null;
}

export interface AssetMaintenanceOut {
  asset_id: string;
  cost_paisa: number;
  id: string;
  issue: string;
  reported_at: string;
  resolution: string | null;
}

export interface Assignment {
  expected_version: number;
  follow_up: string | null;
  owner_id: string | null;
}

export interface AttachmentOut {
  content_type: string;
  id: string;
  name: string;
  size_bytes: number;
}

export interface AttendanceHistory {
  day: string;
  enrolment_id: string;
  status: string;
}

export interface AttendanceRevisionSummary {
  action: string;
  actor_user_id: string;
  changes: Array<Record<string, unknown>>;
  created_at: string;
  id: string;
  reason: string | null;
  register_id: string;
  version: number;
}

export interface AuditEventSummary {
  action: string;
  actor_context: string;
  actor_user_id: string | null;
  id: string;
  metadata_json: Record<string, unknown>;
  occurred_at: string;
  reason: string | null;
  revision: number | null;
  school_id: string;
  scope_campus_id: string | null;
  target_id: string;
  target_type: string;
}

export interface BankSettlementCreate {
  amount_paisa: number;
  reference: string;
  settlement_date: string;
}

export interface BankSettlementOut {
  amount_paisa: number;
  id: string;
  match_status: string;
  matched_payment_id: string | null;
  reference: string;
  school_id: string;
  settlement_date: string;
}

export interface BillingPreviewItem {
  already_billed: boolean;
  discount_paisa: number;
  enrolment_id: string;
  net_amount_paisa: number;
  prior_arrears_paisa: number;
  student_id: string;
  student_name: string;
  subtotal_paisa: number;
  total_payable_paisa: number;
}

export interface BillingRunRequest {
  class_level_id?: string | null;
  dry_run?: boolean;
  due_date: string;
  enrolment_id?: string | null;
  period_key: string;
}

export interface BillingRunResponse {
  dry_run: boolean;
  invoices_created: number;
  invoices_skipped: number;
  items: Array<BillingPreviewItem>;
  period_key: string;
  total_net_paisa: number;
}

export interface BulkDocumentBatchOut {
  batch_key: string;
  doc_type: string;
  id: string;
  newly_issued_count: number;
  processed_count: number;
  status: string;
  total_count: number;
}

export interface BulkDocumentBatchRequest {
  batch_key: string;
  campus_id?: string | null;
  doc_type?: "id_card" | "character_certificate" | "exam_slip";
  section_id?: string | null;
}

export interface CalendarEventCreateRequest {
  audience?: "everyone" | "parents" | "staff" | "teachers";
  campus_id?: string | null;
  description?: string | null;
  ends_at?: string | null;
  ends_on: string;
  event_type: "holiday" | "exam" | "event" | "trip" | "meeting" | "fee_deadline";
  notify?: boolean;
  section_ids?: Array<string>;
  starts_at?: string | null;
  starts_on: string;
  title: string;
}

export interface CalendarEventSummary {
  audience?: "everyone" | "parents" | "staff" | "teachers";
  campus_id?: string | null;
  can_manage?: boolean;
  description?: string | null;
  ends_at?: string | null;
  ends_on: string;
  event_type: string;
  goes_to: string;
  id: string;
  school_id: string;
  section_ids?: Array<string>;
  source?: "event" | "school_holiday" | "homework" | "trip" | "meeting";
  starts_at?: string | null;
  starts_on: string;
  status?: string;
  title: string;
}

export interface CalendarSummary {
  campus_id: string | null;
  holidays: Array<Record<string, unknown>>;
  id: string;
  name: string;
  school_year_id: string;
  version: number;
  working_days: Array<string>;
}

export interface CalendarUpsertRequest {
  campus_id?: string | null;
  expected_version?: number;
  holidays?: Array<HolidayEntry>;
  name: string;
  school_year_id: string;
  working_days: Array<"mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun">;
}

export interface CampusCreateRequest {
  code: string;
  is_default?: boolean;
  name: string;
}

export interface CampusFinancialReportOut {
  period_key: string;
  rows: Array<CampusFinancialRow>;
}

export interface CampusFinancialRow {
  campus_id: string | null;
  campus_name: string;
  expenses_paisa: number;
  net_paisa: number;
  other_income_paisa: number;
  receipts_paisa: number;
  refunds_paisa: number;
}

export interface CampusSummary {
  code: string;
  id: string;
  is_default: boolean;
  name: string;
  school_id: string;
  status: string;
}

export interface Candidate {
  answers: Record<string, unknown>;
  assessment_at: string | null;
  assessment_note: string | null;
  consent: boolean;
  documents: Array<Document>;
  id: string;
  missing: Array<string>;
  name: string;
  phone: string;
  reference: string;
  request_id: string | null;
  review_at: string;
  status: string;
  student_id: string | null;
  version: number;
}

export interface CashbookEntryCreate {
  amount_paisa: number;
  campus_id?: string | null;
  category: string;
  description: string;
  entry_date: string;
  entry_type: "receipt" | "other_income" | "expense" | "refund";
}

export interface CashbookEntryOut {
  amount_paisa: number;
  campus_id: string | null;
  category: string;
  created_at: string;
  description: string;
  entry_date: string;
  entry_type: string;
  id: string;
  school_id: string;
  source_payment_id: string | null;
  status: string;
}

export interface CertificateIssueRequest {
  doc_type: "admission_letter" | "leaving_certificate" | "character_certificate" | "achievement_award" | "staff_experience";
  remarks?: string;
  subject_id: string;
  subject_type?: "student" | "staff";
}

export interface CircularCreateRequest {
  attachment_ids?: Array<string>;
  audience?: "everyone" | "parents" | "staff" | "teachers";
  body: string;
  campus_id?: string | null;
  draft?: boolean;
  locale?: "en" | "ur";
  priority?: "normal" | "important" | "urgent";
  publish_at?: string | null;
  requires_acknowledgement?: boolean;
  section_ids?: Array<string>;
  title: string;
}

export interface CircularRecipientOut {
  acknowledged_at: string | null;
  detail: string;
  has_login: boolean;
  kind: "parent" | "staff";
  name: string;
}

export interface CircularSummary {
  acknowledged_by_me?: boolean;
  acknowledgement_count?: number;
  attachments: Array<AttachmentOut>;
  audience: "everyone" | "parents" | "staff" | "teachers";
  body: string;
  campus_id: string | null;
  can_manage?: boolean;
  change_waiting?: boolean;
  created_at: string;
  for_me?: boolean;
  goes_to: string;
  id: string;
  locale: string;
  priority: "normal" | "important" | "urgent";
  published_at: string | null;
  recipient_count?: number;
  requires_acknowledgement: boolean;
  scheduled: boolean;
  school_id: string;
  section_ids: Array<string>;
  status: string;
  title: string;
  version: number;
}

export interface CircularUpdateRequest {
  attachment_ids?: Array<string> | null;
  audience?: "everyone" | "parents" | "staff" | "teachers" | null;
  body?: string | null;
  campus_id?: string | null;
  draft?: boolean;
  locale?: "en" | "ur" | null;
  priority?: "normal" | "important" | "urgent" | null;
  publish_at?: string | null;
  requires_acknowledgement?: boolean | null;
  section_ids?: Array<string> | null;
  title?: string | null;
}

export interface ClassCreateRequest {
  code: string;
  name: string;
  sort_order?: number;
}

export interface ClassResultsOut {
  assessments: Array<AssessmentOut>;
  exam_session_id: string;
  require_approval: boolean;
  section_id: string;
  students: Array<StudentResultRow>;
  total_weight: string;
}

export interface ClassSummary {
  code: string;
  id: string;
  name: string;
  sort_order: number;
}

export interface ComplaintMessageInput {
  body: string;
  is_internal_note?: boolean;
}

export interface ComplaintMessageSummary {
  author_user_id: string;
  body: string;
  created_at: string;
  id: string;
  is_internal_note: boolean;
}

export interface ConductActionCreate {
  action_taken: string;
  follow_up_date?: string | null;
}

export interface ConductActionOut {
  action_taken: string;
  case_id: string;
  created_at: string;
  follow_up_date: string | null;
  id: string;
}

export interface ConductCaseCreate {
  category: string;
  guardian_summary?: string;
  incident_date: string;
  private_narrative: string;
  share_with_guardian?: boolean;
  student_id: string;
}

export interface ConductCaseGuardianOut {
  actions?: Array<ConductActionOut>;
  category: string;
  guardian_summary: string;
  id: string;
  incident_date: string;
  status: string;
}

export interface ConductCaseRestrictedOut {
  actions?: Array<ConductActionOut>;
  category: string;
  created_at: string;
  guardian_summary: string;
  id: string;
  incident_date: string;
  private_narrative: string;
  share_with_guardian: boolean;
  status: string;
  student_id: string;
  student_name: string;
}

export interface ConductGuardianMessage {
  guardian_summary: string;
  share_with_guardian: boolean;
}

export interface ConsentHistoryItem {
  actor_user_id: string | null;
  channel: "portal" | "email" | "whatsapp" | "sms";
  consented: boolean;
  created_at: string;
  guardian_id: string;
  id: string;
  reason: string | null;
  source: string;
}

export interface ContextSwitchRequest {
  context_type: "staff" | "guardian";
  school_id: string;
}

export interface Converted {
  student_id: string;
}

export interface CorrectionChangeInput {
  enrolment_id: string;
  minutes_late?: number | null;
  reason?: string | null;
  status: "P" | "A" | "L" | "LV" | "H";
}

export interface CoverAssignRequest {
  cover_date: string;
  substitute_staff_id: string;
  timetable_slot_id: string;
}

export interface CoverAssignmentOut {
  absent_staff_id: string;
  access_expires_at: string;
  cover_date: string;
  id: string;
  school_id: string;
  status: string;
  substitute_staff_id: string;
  timetable_slot_id: string;
}

export interface CoverDayOut {
  cover_date: string;
  lessons: Array<CoverLesson>;
  today: string;
}

export interface CoverLesson {
  class_name: string;
  cover_id: string | null;
  ends_at: string;
  free: Array<CoverPerson>;
  period_label: string;
  reason: string;
  starts_at: string;
  subject_name: string;
  substitute_name: string | null;
  teacher_name: string;
  timetable_slot_id: string;
}

export interface CoverPerson {
  designation: string;
  full_name: string;
  id: string;
}

export interface CoverRow {
  absent_name: string;
  absent_staff_id: string;
  access_expires_at: string;
  class_name: string;
  cover_date: string;
  id: string;
  period_label: string;
  school_id: string;
  status: string;
  subject_name: string;
  substitute_name: string;
  substitute_staff_id: string;
  timetable_slot_id: string;
}

export interface CustomFormCreate {
  fields: Array<FormFieldSpec>;
  form_key: string;
  title: string;
}

export interface CustomFormOut {
  created_at: string;
  fields_json: Array<Record<string, unknown>>;
  form_key: string;
  id: string;
  is_active: boolean;
  title: string;
  version: number;
}

export interface DailyCashbookSummaryOut {
  closing_balance_paisa: number;
  entries: Array<CashbookEntryOut>;
  opening_balance_paisa: number;
  pending_expenses_paisa?: number;
  period_key: string;
  status?: string;
  total_expenses_paisa: number;
  total_other_income_paisa: number;
  total_receipts_paisa: number;
  total_refunds_paisa: number;
}

export interface DeadLetterEventSummary {
  aggregate_id: string;
  aggregate_type: string;
  attempts: number;
  correlation_id: string | null;
  created_at: string;
  event_type: string;
  id: string;
  last_error: string | null;
  school_id: string;
  status: string;
}

export interface DeliveryReconcileRequest {
  note?: string | null;
  resolved_status: "delivered" | "failed";
}

export interface DeviceEnrollRequest {
  device_key: string;
  device_label: string;
  is_shared_device?: boolean;
}

export interface DeviceEnrollmentSummary {
  approved_at: string;
  device_key: string;
  device_label: string;
  id: string;
  is_shared_device: boolean;
  offline_allowed: boolean;
  revoked_at: string | null;
  school_id: string;
  status: string;
  user_id: string;
}

export interface DispatchBatchResponse {
  corrections_queued: number;
  deliveries_accepted: number;
  deliveries_cancelled: number;
  processed_events: number;
}

export interface Document {
  id: string;
  label: string;
  status: string;
}

export interface DocumentDesignPreviewRequest {
  authorized_signer_name?: string | null;
  body_wording?: string | null;
  doc_type: "id_card" | "admission_letter" | "leaving_certificate" | "character_certificate" | "achievement_award" | "staff_experience" | "report_card" | "exam_slip" | "challan";
  header_text?: string;
  logo_url?: string | null;
  signature_label?: string;
}

export interface Draft {
  content: PageContent;
  expected_version: number;
}

export interface DraftSlotOut {
  day_of_week: number;
  id: string;
  is_manual_override: boolean;
  period_id: string;
  room_id: string;
  section_id: string;
  staff_id: string;
  subject_id: string;
}

export interface EarlySupportDecisionRequest {
  decision_note: string;
  status: "reviewed" | "family_contacted" | "dismissed";
}

export interface EarlySupportFlagCreate {
  evidence_json?: Record<string, unknown>;
  reason: string;
  source_type: "falling_scores" | "repeated_absences" | "unfinished_work";
  student_id: string;
}

export interface EarlySupportFlagOut {
  created_at: string;
  decision_note: string | null;
  evidence_json: Record<string, unknown>;
  id: string;
  reason: string;
  school_id: string;
  source_type: string;
  status: string;
  student_id: string;
}

export interface Editor {
  draft: PageContent | null;
  published: boolean;
  version: number;
}

export interface EnrolmentCreateRequest {
  ends_on?: string | null;
  roll_no: string;
  section_id: string;
  starts_on: string;
  student_id: string;
}

export interface EnrolmentSummary {
  ends_on: string | null;
  id: string;
  roll_no: string;
  school_id: string;
  school_year_id: string;
  section_id: string;
  starts_on: string;
  status: string;
  student_id: string;
}

export interface ExamSessionCreate {
  grading_scale_id: string;
  name: string;
  require_approval?: boolean;
  term: string;
}

export interface ExamSessionOut {
  created_at: string;
  grading_scale_id: string;
  id: string;
  name: string;
  require_approval: boolean;
  school_id: string;
  status: string;
  term: string;
}

export interface ExportJobSummary {
  created_at: string;
  expires_at: string;
  export_type: string;
  id: string;
  revoked_at: string | null;
  row_counts: Record<string, unknown>;
  school_id: string;
  status: string;
}

export interface ExtensionAssessmentItem {
  adoption_ready: boolean;
  cost_impact: string;
  data_sharing_scope: string;
  extension_key: string;
  manual_fallback: string;
  off_switch_verified: boolean;
  quality_gate: string;
  rollback_action: string;
  status: "approved" | "disabled" | "deferred";
  support_owner: string;
  title: string;
}

export interface ExtensionRolloutGateRequest {
  deferred_extensions?: Array<string>;
}

export interface ExtensionRolloutGateResponse {
  checks: Array<SchoolCoreGateCheckItem>;
  deferred_extensions: Array<string>;
  extensions: Array<ExtensionAssessmentItem>;
  passed: boolean;
  training_guide_steps: Array<string>;
}

export interface FamilyAttendanceEntry {
  date: string;
  minutes_late?: number | null;
  reason?: string | null;
  register_id: string;
  section_name: string;
  slot: string;
  status: "P" | "A" | "L" | "LV" | "H";
}

export interface FamilyBillingSummaryOut {
  balance_due_paisa: number;
  invoices: Array<FeeInvoiceOut>;
  payments: Array<FeePaymentOut>;
  student_id: string;
  total_billed_paisa: number;
  total_paid_paisa: number;
}

export interface FamilyChildAttendanceResponse {
  counts: Record<string, unknown>;
  entries: Array<FamilyAttendanceEntry>;
  student_id: string;
  total_sessions: number;
}

export interface FamilyChildDetailResponse {
  admission_no: string;
  branding?: SchoolBrandingSummary;
  can_receive_alerts: boolean;
  can_view_academics: boolean;
  can_view_attendance: boolean;
  can_view_fees: boolean;
  current_roll_no?: string | null;
  current_section_name?: string | null;
  date_of_birth?: string | null;
  expires_at: string | null;
  full_name: string;
  gender?: string | null;
  is_billing_contact: boolean;
  link_id: string;
  pickup_authorized: boolean;
  relationship_type: string;
  school_id: string;
  school_locale?: string;
  school_name: string;
  status: string;
  student_id: string;
}

export interface FamilyChildSummary {
  admission_no: string;
  branding?: SchoolBrandingSummary;
  can_receive_alerts: boolean;
  can_view_academics: boolean;
  can_view_attendance: boolean;
  can_view_fees: boolean;
  expires_at: string | null;
  full_name: string;
  is_billing_contact: boolean;
  link_id: string;
  pickup_authorized: boolean;
  relationship_type: string;
  school_id: string;
  school_locale?: string;
  school_name: string;
  student_id: string;
}

export interface FamilyHomeworkItem {
  attachments: Array<Record<string, unknown>>;
  completion_status: string;
  due_date: string;
  homework_id: string;
  instructions: string;
  locale: string;
  marks_awarded: number | null;
  starts_on: string | null;
  status: string;
  teacher_comment: string | null;
  title: string;
  version: number;
}

export interface FamilyLeaveApplyRequest {
  ends_on: string;
  reason: string;
  starts_on: string;
}

export interface FamilyMeetingOut {
  book_by: string | null;
  id: string;
  location: string | null;
  meeting_date: string;
  notes: string | null;
  open: boolean;
  status: string;
  teachers: Array<FamilyMeetingTeacherOut>;
  title: string;
}

export interface FamilyMeetingTeacherOut {
  agreed_actions?: string;
  follow_up_date?: string | null;
  full_name: string;
  slots: Array<FamilySlotOut>;
  staff_id: string;
  subjects: Array<string>;
}

export interface FamilyMessageOut {
  body: string;
  id: string;
  sent_at: string;
  subject: string | null;
}

export interface FamilySlotOut {
  ends_at: string;
  id: string;
  starts_at: string;
  state: "free" | "taken" | "mine";
}

export interface FeatureRequestCreate {
  description: string;
  internal_notes?: string | null;
  is_bespoke_estimate?: boolean;
  title: string;
  visibility?: string;
}

export interface FeatureRequestSummary {
  created_at: string;
  description: string;
  id: string;
  internal_notes?: string | null;
  is_bespoke_estimate: boolean;
  is_own_school: boolean;
  status: string;
  title: string;
  visibility: string;
  vote_count: number;
}

export interface FeeAllocationOut {
  amount_paisa: number;
  id: string;
  invoice_line_id: string;
  reversed_at: string | null;
}

export interface FeeConcessionCreate {
  amount_paisa: number;
  concession_type: "sibling" | "scholarship" | "concession";
  fee_rule_id?: string | null;
  reason: string;
  status?: "pending" | "approved" | "rejected";
  student_id: string;
}

export interface FeeConcessionOut {
  amount_paisa: number;
  concession_type: string;
  created_at: string;
  fee_rule_id: string | null;
  id: string;
  reason: string;
  school_id: string;
  status: string;
  student_id: string;
}

export interface FeeInvoiceLineOut {
  description: string;
  discount_paisa: number;
  fee_rule_id: string;
  gross_paisa: number;
  id: string;
  net_paisa: number;
  paid_paisa: number;
}

export interface FeeInvoiceOut {
  discount_paisa: number;
  due_date: string;
  enrolment_id: string;
  id: string;
  invoice_number: string;
  lines?: Array<FeeInvoiceLineOut>;
  net_amount_paisa: number;
  paid_paisa: number;
  period_key: string;
  prior_arrears_paisa: number;
  school_id: string;
  status: string;
  student_id: string;
  subtotal_paisa: number;
}

export interface FeePaymentOut {
  allocations?: Array<FeeAllocationOut>;
  amount_paisa: number;
  created_at: string;
  id: string;
  payment_date: string;
  payment_method: string;
  receipt_number: string;
  reference: string | null;
  school_id: string;
  status: string;
  student_id: string;
}

export interface FeeReminderOut {
  balance_due_paisa: number;
  days_overdue: number;
  due_date: string;
  invoice_id: string;
  invoice_number: string;
  period_key: string;
  student_id: string;
  student_name: string;
}

export interface FeeRuleCreate {
  amount_paisa: number;
  billing_frequency?: "monthly" | "quarterly" | "annual" | "one_off";
  category: "tuition" | "transport" | "computer" | "laboratory" | "examination" | "admission" | "other";
  class_level_id?: string | null;
  effective_from: string;
  effective_to?: string | null;
  is_active?: boolean;
  late_fee_paisa?: number;
  name: string;
  student_id?: string | null;
}

export interface FeeRuleOut {
  amount_paisa: number;
  billing_frequency: string;
  category: string;
  class_level_id: string | null;
  effective_from: string;
  effective_to: string | null;
  id: string;
  is_active: boolean;
  late_fee_paisa: number;
  name: string;
  school_id: string;
  student_id: string | null;
}

export interface FeedbackMessageInput {
  body: string;
}

export interface FeedbackMessageSummary {
  body: string;
  created_at: string;
  id: string;
  sender_role: string;
  sender_user_id: string;
}

export interface FeedbackThreadCreateRequest {
  initial_message: string;
  student_id: string;
  subject: string;
}

export interface FeedbackThreadSummary {
  created_at: string;
  id: string;
  messages?: Array<FeedbackMessageSummary>;
  section_id: string;
  student_id: string;
  subject: string;
}

export interface FileUploadRequest {
  content_base64: string;
  content_type: string;
  filename: string;
}

export interface FinancePeriodOut {
  closed_at: string | null;
  closing_balance_paisa: number | null;
  id: string;
  opening_balance_paisa: number;
  period_key: string;
  reopen_reason: string | null;
  reopened_at: string | null;
  school_id: string;
  status: string;
}

export interface FormConfig {
  definition: FormDefinition;
  version: number;
}

export interface FormDefinition {
  documents: Array<string>;
  fields: Array<FormField>;
  review_days: number;
}

export interface FormField {
  kind: "text" | "date" | "checkbox" | "dropdown";
  label: string;
  options?: Array<string>;
  required: boolean;
}

export interface FormFieldSpec {
  field_type?: "text" | "number" | "date" | "select" | "boolean";
  key: string;
  label: string;
  options?: Array<string>;
  required?: boolean;
}

export interface FormSubmissionOut {
  answers_json: Record<string, unknown>;
  form_definition_id: string;
  form_version: number;
  id: string;
  subject_id: string | null;
  submitted_at: string;
}

export interface FormSubmitRequest {
  answers?: Record<string, unknown>;
  subject_id?: string | null;
}

export interface FullHandoffGateResponse {
  approved_scope_summary: Array<string>;
  checks: Array<SchoolCoreGateCheckItem>;
  deferred_scope: Array<string>;
  export_runbook_commands: Array<string>;
  passed: boolean;
  training_guide_steps: Array<string>;
}

export interface GradeBandInput {
  label: string;
  max_percent: number | string;
  min_percent: number | string;
}

export interface GradingScaleCreate {
  bands: Array<GradeBandInput>;
  name: string;
  rounding_decimals?: number;
}

export interface GradingScaleOut {
  bands_json: Array<Record<string, unknown>>;
  id: string;
  is_active: boolean;
  name: string;
  rounding_decimals: number;
  school_id: string;
  version: number;
}

export interface GrantAssignmentInput {
  campus_id?: string | null;
  ends_on?: string | null;
  role_id: string;
  starts_on?: string | null;
}

export interface GuardianCreateRequest {
  email?: string | null;
  full_name: string;
  phone?: string | null;
  preferred_language?: "en" | "ur";
}

export interface GuardianInvitationAcceptRequest {
  password: string;
  token: string;
}

export interface GuardianInvitationAcceptResponse {
  account_created: boolean;
  login_identifier: string;
  school_id: string;
  school_name: string;
}

export interface GuardianInvitationCreateRequest {
  expires_in_hours?: number;
}

export interface GuardianInvitationCreatedResponse {
  channel: string;
  expires_at: string;
  guardian_id: string;
  invitation_id: string;
  invite_token: string;
  school_id: string;
  target_contact: string;
}

export interface GuardianInvitationPreview {
  guardian_name: string;
  has_account: boolean;
  login_identifier: string;
  school_name: string;
}

export interface GuardianInvitationRedeemRequest {
  token: string;
}

export interface GuardianInvitationRedeemResponse {
  guardian_id: string;
  membership_id: string;
  redeemed_at: string;
  school_id: string;
  school_name: string;
}

export interface GuardianPreferenceSummary {
  consent_email: boolean;
  consent_portal: boolean;
  consent_sms: boolean;
  consent_whatsapp: boolean;
  fallback_channel: "portal" | "email" | "whatsapp" | "sms" | null;
  guardian_id: string;
  id: string;
  preferred_channel: "portal" | "email" | "whatsapp" | "sms";
  preferred_language: "en" | "ur";
  school_id: string;
  updated_at: string;
}

export interface GuardianPreferenceUpdateRequest {
  consent_email?: boolean | null;
  consent_portal?: boolean | null;
  consent_sms?: boolean | null;
  consent_whatsapp?: boolean | null;
  fallback_channel?: "portal" | "email" | "whatsapp" | "sms" | null;
  preferred_channel?: "portal" | "email" | "whatsapp" | "sms" | null;
  preferred_language?: "en" | "ur" | null;
  reason?: string | null;
}

export interface GuardianSummary {
  contact_verified_at: string | null;
  email: string | null;
  full_name: string;
  id: string;
  links?: Array<StudentGuardianLinkSummary>;
  masked_phone?: string | null;
  preferred_language: string;
  school_id: string;
  status: string;
  user_id: string | null;
}

export interface HTTPValidationError {
  detail?: Array<ValidationError>;
}

export interface HistoricEnrolmentResultOut {
  ends_on: string | null;
  enrolment_id: string;
  published_results: Array<ResultSnapshotOut>;
  school_year_name: string;
  section_id: string;
  section_name: string;
  starts_on: string;
}

export interface HolidayEntry {
  date: string;
  label: string;
}

export interface HomeworkAmendRequest {
  due_date: string;
  expected_version: number;
  instructions: string;
  note?: string | null;
  title: string;
}

export interface HomeworkAttachmentInput {
  kind?: "file" | "video_link" | "worksheet" | "photo" | "voice";
  label: string;
  url: string;
}

export interface HomeworkCompletionBatchRequest {
  items: Array<HomeworkCompletionUpdateItem>;
}

export interface HomeworkCompletionRow {
  completion_status: string;
  enrolment_id: string;
  id: string;
  marks_awarded: number | null;
  overdue_reminder_eligible: boolean;
  roll_no: string;
  student_id: string;
  student_name: string;
  teacher_comment: string | null;
}

export interface HomeworkCompletionUpdateItem {
  completion_status: "unreviewed" | "completed" | "late" | "incomplete" | "exempt";
  enrolment_id: string;
  marks_awarded?: number | null;
  teacher_comment?: string | null;
}

export interface HomeworkCreateRequest {
  attachments?: Array<HomeworkAttachmentInput>;
  due_date: string;
  instructions: string;
  locale?: "en" | "ur";
  publish_now?: boolean;
  section_id: string;
  starts_on?: string | null;
  subject_id?: string | null;
  title: string;
}

export interface HomeworkSummary {
  attachments: Array<Record<string, unknown>>;
  created_at: string;
  due_date: string;
  frozen_recipient_count: number;
  id: string;
  instructions: string;
  locale: string;
  published_at: string | null;
  school_id: string;
  section_id: string;
  starts_on: string | null;
  status: string;
  subject_id: string | null;
  title: string;
  version: number;
}

export interface IdCardBatchRequest {
  section_id?: string | null;
  subject_ids?: Array<string>;
  subject_type?: "student" | "staff";
}

export interface ImportBatchCreateRequest {
  content_base64: string;
  filename: string;
  import_type?: "students" | "staff";
}

export interface ImportBatchDetailResponse {
  batch: ImportBatchSummary;
  rows: Array<ImportRowPreview>;
}

export interface ImportBatchSummary {
  approved_at: string | null;
  column_mapping: Record<string, unknown>;
  committed_at: string | null;
  committed_rows: number;
  created_at: string;
  error_rows: number;
  file_format: string;
  headers: Array<string>;
  id: string;
  import_type: string;
  school_id: string;
  skipped_rows: number;
  source_filename: string;
  status: string;
  total_rows: number;
  valid_rows: number;
}

export interface ImportCommitResponse {
  already_committed?: boolean;
  batch: ImportBatchSummary;
  committed_rows: number;
  skipped_rows: number;
}

export interface ImportMappingRequest {
  column_mapping?: Record<string, unknown>;
}

export interface ImportRowPreview {
  errors: Array<string>;
  id: string;
  is_valid: boolean;
  masked_phone?: string | null;
  normalized_data: Record<string, unknown>;
  row_number: number;
  row_status: string;
  target_record_id?: string | null;
}

export interface IssuedDocumentOut {
  doc_type: string;
  document_number: string;
  header_snapshot: string;
  id: string;
  issued_at: string;
  logo_snapshot_url: string | null;
  school_id: string;
  signature_snapshot: string;
  status: string;
  subject_id: string;
  subject_name: string;
  subject_type: string;
  template_id: string | null;
  template_version: number;
}

export interface Lead {
  consent: boolean;
  follow_up: string | null;
  id: string;
  name: string;
  notes: Array<Note>;
  owner_id: string | null;
  phone: string;
  stage: string;
  version: number;
}

export interface LessonPlanOut {
  activities: string;
  assessment: string;
  created_at: string;
  created_by: string | null;
  homework: string;
  id: string;
  objectives: string;
  resources: string;
  review_comment: string | null;
  reviewed_by: string | null;
  section_id: string;
  status: string;
  subject_id: string;
  term_id: string | null;
  topics: Array<SyllabusTopicRef>;
  version: number;
  week_end: string | null;
  week_key: string;
  week_number: number | null;
  week_start: string;
}

export interface LessonPlanReviewRequest {
  comment?: string;
  decision?: "reviewed" | "returned";
}

export interface LessonPlanSave {
  removed_weeks?: Array<string>;
  section_id: string;
  subject_id: string;
  submit_for_review?: boolean;
  term_id: string;
  weeks?: Array<LessonWeek>;
}

export interface LessonTopic {
  id?: string | null;
  title?: string;
}

export interface LessonWeek {
  activities?: string;
  assessment?: string;
  base_version?: number | null;
  homework?: string;
  objectives?: string;
  resources?: string;
  topics?: Array<LessonTopic>;
  week_end: string;
  week_key?: string | null;
  week_number: number;
  week_start: string;
}

export interface LibraryCopyCreate {
  barcode: string;
  title_id: string;
}

export interface LibraryCopyOut {
  barcode: string;
  id: string;
  status: string;
  title_id: string;
}

export interface LibraryLoanIssueRequest {
  borrower_id: string;
  borrower_type: "student" | "staff";
  copy_id: string;
  due_on: string;
}

export interface LibraryLoanOut {
  borrower_id: string;
  borrower_type: string;
  copy_id: string;
  due_on: string;
  id: string;
  issued_on: string;
  returned_at: string | null;
}

export interface LibraryTitleCreate {
  author: string;
  isbn?: string | null;
  title: string;
}

export interface LibraryTitleOut {
  author: string;
  id: string;
  isbn: string | null;
  title: string;
}

export interface LinkRevokeRequest {
  reason: string;
}

export interface LivenessResponse {
  environment: string;
  service: string;
  status: "ok";
  timestamp: string;
}

export interface MarkSubmitInput {
  enrolment_id: string;
  minutes_late?: number | null;
  reason?: string | null;
  status: "P" | "A" | "L" | "LV" | "H";
}

export interface MeResponse {
  active_context_type: "staff" | "guardian" | null;
  active_school_id: string | null;
  audience?: "school" | "platform";
  email: string | null;
  email_verified: boolean;
  full_name: string;
  is_platform_operator?: boolean;
  memberships: Array<SchoolMembershipSummary>;
  mfa_required: boolean;
  mfa_verified: boolean;
  phone: string | null;
  phone_verified: boolean;
  user_id: string;
}

export interface MeetingBookRequest {
  student_id: string;
}

export interface MeetingNotesUpdateRequest {
  agreed_actions?: string;
  follow_up_date?: string | null;
  internal_notes?: string;
}

export interface MeetingSlotCreateRequest {
  ends_at: string;
  slot_date: string;
  staff_id: string;
  starts_at: string;
}

export interface MeetingSlotSummary {
  agreed_actions: string;
  booked_by: string | null;
  ends_at: string;
  follow_up_date: string | null;
  id: string;
  internal_notes: string;
  meeting_id: string | null;
  slot_date: string;
  staff_id: string;
  starts_at: string;
  status: string;
  student_id: string | null;
  student_name: string | null;
  teacher_name: string;
}

export interface MeetingTeacherOut {
  full_name: string;
  staff_id: string;
  subjects: Array<string>;
}

export interface MembershipGrantSummary {
  campus_id: string | null;
  ends_on: string | null;
  id: string;
  role_code: string;
  role_id: string;
  role_name: string;
  starts_on: string | null;
}

export interface MembershipGrantsUpdateRequest {
  grants?: Array<GrantAssignmentInput>;
}

export interface MenuItemSummary {
  key: string;
  label: string;
  path: string;
}

export interface Message {
  consent: boolean;
  message: string;
  name: string;
  phone: string;
}

export interface MessageRecipientsOut {
  email_available: boolean;
  parents: number;
  staff: number;
  with_email: number;
  with_login: number;
}

export interface MessageTemplateSummary {
  body: string;
  channel: "portal" | "email" | "whatsapp" | "sms";
  conceal_sensitive: boolean;
  id: string;
  locale: "en" | "ur";
  required_placeholders: Array<string>;
  school_id: string;
  status: string;
  subject: string | null;
  template_key: string;
  updated_at: string;
  version: number;
}

export interface MessageTemplateUpsertRequest {
  body: string;
  channel: "portal" | "email" | "whatsapp" | "sms";
  conceal_sensitive?: boolean;
  locale: "en" | "ur";
  required_placeholders?: Array<string>;
  subject?: string | null;
  template_key: string;
}

export interface MfaConfirmRequest {
  code: string;
}

export interface MfaEnrollResponse {
  otpauth_uri: string;
  recovery_codes: Array<string>;
  secret: string;
}

export interface MfaVerifyRequest {
  code: string;
}

export interface ModuleToggleRequest {
  enabled: boolean;
}

export interface ModuleToggleResponse {
  effective_enabled: boolean;
  enabled: boolean;
  module_key: string;
}

export interface MonthlyAttendanceReportResponse {
  confirmed_sessions: number;
  document_header?: string | null;
  expected_school_days: number;
  missing_register_days: number;
  month: string;
  no_sessions: boolean;
  pupils: Array<MonthlyPupilReportRow>;
  school_name: string;
  section_id: string;
  section_name: string;
  totals: Record<string, unknown>;
}

export interface MonthlyPupilReportRow {
  absent: number;
  admission_no: string;
  attendance_percentage: number | null;
  display_rate: string;
  enrolment_id: string;
  full_name: string;
  half_day: number;
  late: number;
  leave: number;
  present: number;
  repeated_absence: boolean;
  roll_no: string;
  sessions_marked: number;
  student_id: string;
}

export interface MoveRequest {
  effective_on: string;
  enrolment_id: string;
  expected_version: number;
  kind: "transfer" | "withdrawal" | "readmission" | "graduation";
  reason: string;
  roll_no?: string | null;
  section_id?: string | null;
}

export interface MovementRecord {
  effective_on: string;
  from_id: string;
  id: string;
  kind: string;
  reason: string;
  to_id: string | null;
}

export interface MyLeaveBalance {
  allocated_days: number;
  leave_type: string;
  remaining_days: number;
  used_days: number;
  year: number;
}

export interface MyLeaveCreate {
  end_date: string;
  leave_type?: "casual" | "sick" | "earned" | "unpaid";
  reason: string;
  start_date: string;
}

export interface MyLeaveOut {
  approver_chosen: boolean;
  balances: Array<MyLeaveBalance>;
  requests: Array<MyLeaveRequestOut>;
}

export interface MyLeaveRequestOut {
  approval: ApprovalRequestSummary | null;
  created_at: string;
  days_count: number;
  end_date: string;
  id: string;
  leave_type: string;
  reason: string;
  school_id: string;
  staff_id: string;
  start_date: string;
  status: string;
}

export interface MyMessageOut {
  body: string;
  id: string;
  is_new: boolean;
  sent_at: string;
  subject: string | null;
}

export interface MyPayslipOut {
  allowances_paisa: number;
  base_salary_paisa: number;
  deductions_paisa: number;
  id: string;
  leave_deduction_paisa: number;
  net_pay_paisa: number;
  payroll_run_id: string;
  period_key: string;
  posted_at: string | null;
  school_id: string;
  staff_id: string;
  unpaid_leave_days: number;
}

export interface Note {
  message: string;
  reference: string;
  source: string;
}

export interface NotificationDeliverySummary {
  attempts: number;
  cancelled_at: string | null;
  channel: string;
  created_at: string;
  delivered_at: string | null;
  guardian_id: string;
  id: string;
  last_error: string | null;
  locale: string;
  max_attempts: number;
  outbox_event_id: string;
  provider_ref: string | null;
  purpose: string;
  recipient_ref: string;
  rendered_body: string;
  school_id: string;
  status: string;
  student_id: string | null;
}

export interface OcrBatchCreateRequest {
  files: Array<OcrUploadFile>;
}

export interface OcrBatchOut {
  committed_rows: number;
  created_at: string;
  expires_at: string;
  id: string;
  page_count: number;
  pages: Array<OcrPageOut>;
  rows: Array<OcrRowOut>;
  section_options: Array<string>;
  skipped_rows: number;
  source_filename: string;
  status: string;
  year_options: Array<string>;
}

export interface OcrBatchSummary {
  created_at: string;
  expires_at: string;
  id: string;
  page_count: number;
  source_filename: string;
  status: string;
}

export interface OcrOverview {
  batches: Array<OcrBatchSummary>;
  engine_notice: string;
  engine_ready: boolean;
  max_pages: number;
  max_upload_bytes: number;
}

export interface OcrPageOut {
  content_type: string;
  error: string | null;
  page_number: number;
  source_filename: string;
  status: "pending" | "reading" | "done" | "failed";
}

export interface OcrRecord {
  admission_no?: string;
  date_of_birth?: string;
  gender?: string;
  guardian_ref?: string;
  phone?: string;
  roll_no?: string;
  section?: string;
  student_name?: string;
  year?: string;
}

export interface OcrRowOut {
  corrected_json: OcrRecord;
  errors: Array<string>;
  human_verified: boolean;
  id: string;
  page_number: number;
  read_json: OcrRecord;
  row_number: number;
  unsure_fields: Array<string>;
}

export interface OcrRowVerifyRequest {
  corrected_json: OcrRecord;
  human_verified?: boolean;
}

export interface OcrUploadFile {
  content_base64: string;
  filename: string;
}

export interface OfficeMessage {
  consent: boolean;
  message: string;
  name: string;
  phone: string;
  source: "call" | "visit" | "referral";
}

export interface Officer {
  id: string;
  name: string;
}

export interface OnlineIntentCreate {
  amount_paisa: number;
  invoice_id?: string | null;
  provider_code: "jazzcash" | "easypaisa" | "bank_sandbox";
  student_id: string;
}

export interface OnlineIntentOut {
  amount_paisa: number;
  created_at: string;
  id: string;
  intent_ref: string;
  payment_id: string | null;
  provider_code: string;
  school_id: string;
  status: string;
  student_id: string;
}

export interface OwnerActivationResult {
  channel: "email" | "phone";
  delivery: "sent" | "development" | "failed" | "unavailable";
  destination: string;
  dev_activation_url?: string | null;
  expires_at: string;
}

export interface OwnerOverviewOut {
  active_enrolments: number;
  attendance_present_today: number;
  campus_breakdown: Array<CampusFinancialRow>;
  campus_id: string | null;
  expenses_paisa: number;
  net_paisa: number;
  other_income_paisa: number;
  outstanding_dues_paisa: number;
  pending_admissions: number;
  period_key: string;
  receipts_paisa: number;
  refunds_paisa: number;
}

export interface PageContent {
  color: string;
  contact: string;
  facilities: string;
  fees: string;
  information: string;
  notices: string;
}

export interface ParentMeetingCreateRequest {
  book_by?: string | null;
  break_ends_at?: string | null;
  break_starts_at?: string | null;
  ends_at: string;
  gap_minutes?: number;
  location?: string | null;
  meeting_date: string;
  notes?: string | null;
  section_ids: Array<string>;
  slot_minutes: number;
  staff_ids?: Array<string>;
  starts_at: string;
  title: string;
}

export interface ParentMeetingSummary {
  book_by: string | null;
  booked: number;
  can_manage: boolean;
  ends_at: string;
  goes_to: string;
  id: string;
  location: string | null;
  meeting_date: string;
  notes: string | null;
  section_ids: Array<string>;
  slot_minutes: number;
  slots: number;
  starts_at: string;
  status: string;
  teachers: Array<string>;
  title: string;
}

export interface PasswordChangeRequest {
  current_password: string;
  new_password: string;
}

export interface PasswordResetConfirmRequest {
  new_password: string;
  token: string;
}

export interface PasswordResetRequest {
  identifier: string;
}

export interface PasswordResetResponse {
  dev_reset_token?: string | null;
  requested?: boolean;
}

export interface PaymentCreateRequest {
  amount_paisa: number;
  campus_id?: string | null;
  payment_date: string;
  payment_method: "cash" | "bank_transfer" | "cheque" | "online";
  receipt_number: string;
  reference?: string | null;
  student_id: string;
}

export interface PayrollPrepareRequest {
  period_key: string;
}

export interface PayrollRunOut {
  cashbook_paisa?: number;
  created_at: string;
  id: string;
  payslips?: Array<PayslipOut>;
  period_key: string;
  posted_at: string | null;
  school_id: string;
  status: string;
  total_net_paisa: number;
}

export interface PayslipOut {
  allowances_paisa: number;
  base_salary_paisa: number;
  deductions_paisa: number;
  id: string;
  leave_deduction_paisa: number;
  net_pay_paisa: number;
  payroll_run_id: string;
  school_id: string;
  staff_id: string;
  unpaid_leave_days: number;
}

export interface PendingCorrectionSummary {
  changes_count: number;
  created_at: string;
  reason: string | null;
  register_date: string;
  register_id: string;
  requested_by_user_id: string;
  revision_id: string;
  section_name: string;
}

export interface PerformanceTrendsOut {
  grading_scale_id: string;
  points: Array<TrendPointOut>;
  subject_id: string;
  topic_trends: Array<TopicTrendOut>;
}

export interface PeriodCloseRequest {
  period_key: string;
}

export interface PeriodCreate {
  code: string;
  ends_at: string;
  label: string;
  starts_at: string;
}

export interface PeriodOut {
  code: string;
  ends_at: string;
  id: string;
  label: string;
  starts_at: string;
}

export interface PeriodReopenRequest {
  period_key: string;
  reason: string;
}

export interface PermissionCatalogItem {
  category: string;
  key: string;
  label: string;
}

export interface PickupGrantCreate {
  authorized_person_name: string;
  expires_at: string;
  relationship: string;
  student_id: string;
}

export interface PickupGrantOut {
  authorized_person_name: string;
  expires_at: string;
  id: string;
  relationship: string;
  status: string;
  student_id: string;
}

export interface PickupHandoverOut {
  grant_id: string;
  handed_over_at: string;
  id: string;
  physical_id_checked: boolean;
}

export interface PickupHandoverRequest {
  physical_id_checked: boolean;
}

export interface PilotGateSummary {
  approved_at?: string | null;
  contact_channels_approved: boolean;
  notes?: string | null;
  pilot_review_approved: boolean;
  ready_for_live_rollout: boolean;
  real_data_approved: boolean;
}

export interface PilotGateUpdateRequest {
  contact_channels_approved: boolean;
  notes?: string | null;
  pilot_review_approved: boolean;
  real_data_approved: boolean;
}

export interface PilotScorecardResponse {
  confirmed_registers_count: number;
  failed_deliveries_count: number;
  gate: PilotGateSummary;
  open_support_cases_count: number;
  rollback_command?: string;
  students_count: number;
  training_guide_steps: Array<string>;
  verified_guardian_links_count: number;
}

export interface PlanSummary {
  code: string;
  id: string;
  included_modules: Array<string>;
  is_active: boolean;
  max_campuses: number;
  max_students: number;
  monthly_price_paisa: number;
  name: string;
}

export interface PlatformInvoiceSummary {
  amount_paisa: number;
  created_at: string;
  currency: string;
  id: string;
  invoice_number: string;
  period_end: string;
  period_start: string;
  status: string;
}

export interface PlatformSchoolCreateRequest {
  locale?: "en" | "ur";
  name: string;
  owner_email: string;
  owner_name: string;
  owner_password?: string | null;
  plan_code: string;
  reuse_existing_user?: boolean;
  slug: string;
  subscription_status?: "trial" | "active";
}

export interface PlatformSchoolCreateResponse {
  current_period_end: string | null;
  name: string;
  owner_activation?: OwnerActivationResult | null;
  owner_activation_pending?: boolean;
  plan_code: string | null;
  school_id: string;
  slug: string;
  status: string;
  subscription_id: string | null;
  subscription_status: string | null;
  trial_ends_on: string | null;
}

export interface PlatformSchoolSummary {
  current_period_end: string | null;
  name: string;
  owner_activation_pending?: boolean;
  plan_code: string | null;
  school_id: string;
  slug: string;
  status: string;
  subscription_id: string | null;
  subscription_status: string | null;
  trial_ends_on: string | null;
}

export interface PlatformSubscriptionUpdateRequest {
  current_period_end?: string | null;
  issue_invoice?: boolean;
  plan_code?: string | null;
  status?: "trial" | "active" | "suspended" | "cancelled" | null;
  trial_ends_on?: string | null;
}

export interface PlatformUsageSchoolRow {
  messages_sent: number;
  plan_code: string | null;
  saas_invoiced_paisa: number;
  school_id: string;
  school_name: string;
  school_slug: string;
  storage_bytes: number;
  subscription_status: string | null;
}

export interface PrincipalOverviewResponse {
  completion_label: string;
  confirmed_classes: number;
  date: string;
  expected_classes: number;
  is_school_day: boolean;
  pending_corrections: Array<PendingCorrectionSummary>;
  submitted_registers: Array<SubmittedRegisterSummary>;
  unsubmitted_classes: Array<UnsubmittedClassSummary>;
}

export interface PrintTemplateCreate {
  authorized_signer_name?: string | null;
  body_wording?: string;
  doc_type: "id_card" | "admission_letter" | "leaving_certificate" | "character_certificate" | "achievement_award" | "staff_experience" | "report_card" | "challan" | "receipt" | "exam_slip";
  fields_json?: Array<string>;
  header_text: string;
  logo_url?: string | null;
  name: string;
  signature_label?: string;
}

export interface PrintTemplateOut {
  authorized_signer_name: string | null;
  body_wording: string;
  created_at: string;
  doc_type: string;
  fields_json: Array<string>;
  header_text: string;
  id: string;
  is_active: boolean;
  logo_url: string | null;
  name: string;
  school_id: string;
  signature_label: string;
  version: number;
}

export interface PrivateComplaintCreateRequest {
  assigned_to_user_id?: string | null;
  message: string;
  student_id?: string | null;
  subject: string;
}

export interface PrivateComplaintSummary {
  assigned_to_user_id: string | null;
  created_at: string;
  id: string;
  messages?: Array<ComplaintMessageSummary>;
  reference_number: string;
  status: string;
  subject: string;
}

export interface ProviderBindingCreate {
  account_ref: string;
  is_enabled?: boolean;
  provider_code: "jazzcash" | "easypaisa" | "bank_sandbox";
}

export interface ProviderBindingOut {
  account_ref: string;
  id: string;
  is_enabled: boolean;
  provider_code: string;
  sandbox_mode: boolean;
  school_id: string;
}

export interface PublicSite {
  name: string;
  page: PageContent;
}

export interface Queue {
  applied: number;
  enrolled: number;
  items: Array<Lead>;
  next_cursor: string | null;
  officers: Array<Officer>;
  total: number;
}

export interface ReadMessagesRequest {
  ids: Array<string>;
}

export interface ReadinessResponse {
  database: "connected" | "unavailable";
  detail?: string | null;
  environment: string;
  migration_head?: string | null;
  service: string;
  status: "ready" | "unavailable";
  storage_writable?: boolean | null;
  timestamp: string;
}

export interface ReceptionQueueOut {
  issued_documents_count: number;
  open_enquiries: number;
  pending_admissions: number;
}

export interface Reference {
  reference: string;
}

export interface RefundRequest {
  campus_id?: string | null;
  reason: string;
  refund_date: string;
}

export interface RegisterCorrectionRequest {
  changes: Array<CorrectionChangeInput>;
  expected_version: number;
  reason: string;
}

export interface RegisterCorrectionResponse {
  absence_events_cancelled: number;
  absence_events_created: number;
  counts: Record<string, unknown>;
  id: string;
  pending_approval?: boolean;
  register_id: string;
  revision_id: string;
  state: string;
  version: number;
}

export interface RegisterEntry {
  admission_no: string;
  day: string;
  kind: string;
  name: string;
  reason: string | null;
  section: string;
}

export interface RegisterPupilRow {
  admission_no: string;
  approved_leave?: boolean;
  approved_leave_reason?: string | null;
  current_status?: "P" | "A" | "L" | "LV" | "H" | null;
  enrolment_id: string;
  full_name: string;
  minutes_late?: number | null;
  reason?: string | null;
  roll_no: string;
  student_id: string;
}

export interface RegisterRosterResponse {
  allowed: Array<"P" | "A" | "L" | "LV" | "H">;
  date: string;
  enrolments: Array<RegisterPupilRow>;
  late_cutoff_minutes: number;
  policy_mode: string;
  register_id?: string | null;
  roster_version: number;
  section_id: string;
  section_name: string;
  slot: string;
  state: "open" | "submitted" | "confirmed" | "corrected";
  version: number;
}

export interface RegisterSubmitRequest {
  date: string;
  expected_version: number;
  marks: Array<MarkSubmitInput>;
  roster_version: number;
  section_id: string;
  slot?: string;
}

export interface RegisterSubmitResponse {
  absence_events: number;
  counts: Record<string, unknown>;
  date: string;
  id: string;
  section_id: string;
  slot: string;
  state: string;
  version: number;
}

export interface RegistrationApproveRequest {
  note?: string | null;
  plan_code?: string | null;
  reuse_existing_user?: boolean;
  slug?: string | null;
  subscription_status?: "trial" | "active";
}

export interface RegistrationApproveResponse {
  owner_activation?: OwnerActivationResult | null;
  request_id: string;
  school_id: string;
  slug: string;
  subscription_status: string;
}

export interface RegistrationChannelOption {
  channel: "email" | "phone";
  mode: "external" | "development";
}

export interface RegistrationOptions {
  channels: Array<RegistrationChannelOption>;
  plans: Array<RegistrationPublicPlan>;
}

export interface RegistrationPublicPlan {
  code: string;
  currency: string;
  monthly_price_paisa: number;
  name: string;
}

export interface RegistrationRequestSummary {
  activated_at: string | null;
  applicant_responded_at: string | null;
  applicant_response: string | null;
  city: string | null;
  contact_channel: "email" | "phone";
  contact_verified_at: string | null;
  created_at: string;
  estimated_students: number | null;
  existing_account?: boolean;
  id: string;
  locale: string;
  owner_email: string;
  owner_full_name: string;
  owner_phone: string | null;
  plan_code: string;
  provisioned_school_id: string | null;
  requested_slug: string;
  review_note: string | null;
  reviewed_at: string | null;
  school_name: string;
  status: "pending_verification" | "pending_review" | "info_requested" | "approved" | "rejected";
}

export interface RegistrationRespondRequest {
  message: string;
  tracking_ref: string;
  tracking_token: string;
}

export interface RegistrationReviewRequest {
  note: string;
}

export interface RegistrationSendCodeResponse {
  contact_channel: "email" | "phone";
  delivery: "sent" | "development";
  dev_verification_code?: string | null;
  expires_in_seconds: number;
  resend_after_seconds: number;
}

export interface RegistrationStatusResponse {
  activation_pending: boolean;
  applicant_response: string | null;
  contact_channel: "email" | "phone";
  contact_verified: boolean;
  email_verified: boolean;
  email_verified_at: string | null;
  owner_email: string;
  owner_full_name: string;
  plan_code: string;
  requested_slug: string;
  review_note: string | null;
  reviewed_at: string | null;
  school_name: string;
  status: "pending_verification" | "pending_review" | "info_requested" | "approved" | "rejected";
  submitted_at: string;
  tracking_ref: string;
}

export interface RegistrationSubmitRequest {
  city?: string | null;
  contact_channel?: "email" | "phone";
  estimated_students?: number | null;
  locale?: "en" | "ur";
  owner_email: string;
  owner_full_name: string;
  owner_phone?: string | null;
  plan_code: string;
  requested_slug: string;
  school_name: string;
}

export interface RegistrationSubmitResponse {
  contact_channel: "email" | "phone";
  request_id: string;
  status: "pending_verification" | "pending_review" | "info_requested" | "approved" | "rejected";
  tracking_ref: string;
  tracking_token: string;
}

export interface RegistrationTrackingRequest {
  tracking_ref: string;
  tracking_token: string;
}

export interface RegistrationVerifyRequest {
  code: string;
  tracking_ref: string;
  tracking_token: string;
}

export interface RehearsalActionResponse {
  removed_students?: number;
  section_code?: string;
  seeded_guardians?: number;
  seeded_students?: number;
  training_only?: boolean;
}

export interface RemindedOut {
  reminded: number;
}

export interface ResultReviewDecisionRequest {
  comment?: string;
}

export interface ResultSnapshotOut {
  attendance_summary_json: Record<string, unknown>;
  created_at: string;
  exam_session_id: string;
  grade_label: string;
  id: string;
  marks_version_hash: string;
  payload_json: Record<string, unknown>;
  percentage_text: string;
  published_at: string | null;
  review_comment: string | null;
  school_id: string;
  signature_snapshot: string;
  snapshot_version: number;
  status: string;
  student_id: string;
  teacher_comment: string;
  template_version: number;
}

export interface ResultSubmitRequest {
  exam_session_id: string;
  student_id: string;
  teacher_comment?: string;
}

export interface RetentionPolicySummary {
  category: string;
  id: string;
  retention_days: number;
  school_id: string;
  updated_at: string;
}

export interface RetentionPolicyUpdateRequest {
  retention_days: number;
}

export interface RoleCreateRequest {
  code: string;
  name: string;
  permission_keys?: Array<string>;
}

export interface RolePermissionsUpdateRequest {
  permission_keys?: Array<string>;
}

export interface RoleWithPermissions {
  code: string;
  id: string;
  is_system: boolean;
  name: string;
  permission_keys: Array<string>;
  school_id: string;
}

export interface RolloverBatchOut {
  batch_key: string;
  committed_at: string | null;
  exceptions_json: Array<Record<string, unknown>>;
  from_year_id: string;
  id: string;
  items?: Array<RolloverItemOut>;
  reversed_at: string | null;
  school_id: string;
  status: string;
  to_year_id: string;
  version: number;
}

export interface RolloverItemInput {
  decision: "promote" | "retain" | "graduate" | "transfer" | "withdraw";
  source_enrolment_id: string;
  student_id: string;
  target_roll_no?: string | null;
  target_section_id?: string | null;
}

export interface RolloverItemOut {
  decision: string;
  id: string;
  new_enrolment_id: string | null;
  source_enrolment_id: string;
  student_id: string;
  target_roll_no: string | null;
  target_section_id: string | null;
}

export interface RolloverPreviewRequest {
  batch_key: string;
  from_year_id: string;
  items: Array<RolloverItemInput>;
  to_year_id: string;
}

export interface RoomCreate {
  capacity?: number;
  name: string;
}

export interface RoomOut {
  capacity: number;
  id: string;
  name: string;
}

export interface SafeReportOut {
  columns: Array<string>;
  dataset: string;
  rows: Array<Record<string, unknown>>;
}

export interface SafeReportRequest {
  columns: Array<string>;
  dataset: "students" | "fee_invoices" | "exam_results";
}

export interface SalariesPaidRequest {
  paid_on?: string | null;
}

export interface SalaryStructureCreate {
  allowances_paisa?: number;
  base_salary_paisa: number;
  deductions_paisa?: number;
  effective_from: string;
  staff_id: string;
}

export interface SalaryStructureOut {
  allowances_paisa: number;
  base_salary_paisa: number;
  deductions_paisa: number;
  effective_from: string;
  id: string;
  is_active: boolean;
  school_id: string;
  staff_id: string;
}

export interface SandboxCallbackRequest {
  error?: string | null;
  provider_event_id: string;
  provider_ref: string;
  status: "delivered" | "failed" | "unknown";
}

export interface SandboxCallbackResponse {
  delivery_id?: string | null;
  delivery_status?: string | null;
  duplicate: boolean;
}

export interface Scan {
  label: string;
  status: string;
}

export interface ScheduleDraftOut {
  id: string;
  infeasible_slots_json: Array<Record<string, unknown>>;
  slots?: Array<DraftSlotOut>;
  status: string;
  title: string;
}

export interface ScheduleGenerateRequest {
  days?: Array<number>;
  draft_run_id?: string | null;
  requirements: Array<TeachingLoadRequirement>;
  title: string;
}

export interface SchoolAssetCreate {
  asset_tag: string;
  assigned_staff_id?: string | null;
  name: string;
  room_id?: string | null;
}

export interface SchoolAssetOut {
  asset_tag: string;
  assigned_staff_id: string | null;
  id: string;
  maintenance_logs?: Array<AssetMaintenanceOut>;
  name: string;
  room_id: string | null;
  status: string;
}

export interface SchoolAssetReassignRequest {
  assigned_staff_id?: string | null;
  room_id?: string | null;
  status?: "active" | "in_repair" | "retired";
}

export interface SchoolBrandingSummary {
  accent_color?: string;
  contact_email?: string | null;
  contact_phone?: string | null;
  document_header?: string | null;
  logo_url?: string | null;
  primary_color?: string;
}

export interface SchoolContextResponse {
  branding?: SchoolBrandingSummary;
  context_type: "staff" | "guardian";
  enabled_modules: Array<string>;
  locale: string;
  menu_items: Array<MenuItemSummary>;
  permissions: Array<string>;
  roles: Array<string>;
  school_id: string;
  school_name: string;
  school_permissions?: Array<string>;
  school_slug: string;
  subscription_status: string;
}

export interface SchoolCoreGateCheckItem {
  detail: string;
  key: string;
  passed: boolean;
}

export interface SchoolCoreGateResponse {
  checks: Array<SchoolCoreGateCheckItem>;
  passed: boolean;
  training_guide_steps: Array<string>;
}

export interface SchoolMembershipSummary {
  context_type: "staff" | "guardian";
  locale: string;
  roles: Array<string>;
  school_id: string;
  school_name: string;
  school_slug: string;
}

export interface SchoolSettingResponse {
  id: string;
  key: string;
  updated_at: string;
  value: Record<string, unknown>;
  version: number;
}

export interface SchoolSettingUpdateRequest {
  expected_version: number;
  reason?: string | null;
  value: Record<string, unknown>;
}

export interface SchoolSubscriptionResponse {
  current_period_end: string | null;
  enabled_modules: Array<string>;
  invoices: Array<PlatformInvoiceSummary>;
  max_campuses: number;
  max_students: number;
  plan_code: string;
  plan_modules: Array<string>;
  plan_name: string;
  school_id: string;
  subscription_status: string;
  trial_ends_on: string | null;
  usage_metrics: Array<UsageMetricSummary>;
}

export interface ScoreBatchUpsertRequest {
  entries: Array<ScoreEntryItem>;
}

export interface ScoreEntryItem {
  practical_marks?: number | string | null;
  remarks?: string | null;
  status: "scored" | "absent" | "missing" | "exempt";
  student_id: string;
  theory_marks?: number | string | null;
}

export interface ScoreEntryOut {
  assessment_id: string;
  id: string;
  practical_marks: string | null;
  remarks: string | null;
  status: string;
  student_id: string;
  theory_marks: string | null;
  updated_at: string;
}

export interface SectionCreateRequest {
  campus_id: string;
  class_level_id: string;
  code: string;
  name: string;
  school_year_id: string;
}

export interface SectionOption {
  class_id: string;
  class_name: string;
  id: string;
  label: string;
}

export interface SectionSummary {
  campus_id: string;
  class_level_id: string;
  code: string;
  id: string;
  name: string;
  school_year_id: string;
}

export interface SendMessageRequest {
  audience: "everyone" | "all" | "section" | "student" | "staff" | "teachers" | "staff_member";
  body: string;
  by_email?: boolean;
  membership_id?: string | null;
  section_id?: string | null;
  student_id?: string | null;
  subject?: string | null;
}

export interface SentMessageOut {
  body: string;
  by_email: boolean;
  emails_can_retry: boolean;
  emails_failed: number;
  emails_sent: number;
  emails_waiting: number;
  id: string;
  parents: number;
  sent_at: string;
  sent_to: string;
  staff: number;
  staff_read: number;
  subject: string | null;
}

export interface ServiceNoticeCreateRequest {
  body: string;
  severity?: "info" | "maintenance" | "warning";
  title: string;
}

export interface ServiceNoticeSummary {
  body: string;
  created_at: string;
  id: string;
  school_id: string;
  severity: string;
  title: string;
}

export interface SessionCreateRequest {
  audience?: "school" | "platform";
  identifier: string;
  mfa_code?: string | null;
  password: string;
}

export interface SessionResponse {
  active_context_type: "staff" | "guardian" | null;
  active_school_id: string | null;
  audience?: "school" | "platform";
  expires_at: string;
  mfa_enrollment_required?: boolean;
  mfa_required: boolean;
  mfa_verified: boolean;
  session_id: string;
}

export interface SessionSummary {
  active_context_type: "staff" | "guardian" | null;
  active_school_id: string | null;
  created_at: string;
  expires_at: string;
  id: string;
  is_current: boolean;
  mfa_verified: boolean;
  revoked_at: string | null;
}

export interface SetupStateResponse {
  all_completed: boolean;
  calendars: Array<CalendarSummary>;
  classes: Array<ClassSummary>;
  resume_step: string;
  school_id: string;
  sections: Array<SectionSummary>;
  settings: Array<SchoolSettingResponse>;
  steps: Array<SetupStepStatus>;
  subjects: Array<SubjectSummary>;
  terms: Array<TermSummary>;
  years: Array<YearSummary>;
}

export interface SetupStepStatus {
  completed: boolean;
  count: number;
  key: string;
  label: string;
}

export interface StaffAttendanceBulk {
  attendance_date: string;
  entries: Array<StaffAttendanceMark>;
}

export interface StaffAttendanceCorrectRequest {
  reason: string;
  status: "present" | "late" | "absent" | "on_leave";
}

export interface StaffAttendanceCreate {
  attendance_date: string;
  check_in_at?: string | null;
  staff_id: string;
  status: "present" | "late" | "absent" | "on_leave";
}

export interface StaffAttendanceMark {
  staff_id: string;
  status: "present" | "late" | "absent" | "on_leave";
}

export interface StaffAttendanceOut {
  attendance_date: string;
  check_in_at: string | null;
  corrected_at: string | null;
  corrected_by_user_id: string | null;
  correction_reason: string | null;
  id: string;
  school_id: string;
  staff_id: string;
  status: string;
}

export interface StaffBalancesRow {
  balances: Array<MyLeaveBalance>;
  designation: string;
  full_name: string;
  staff_id: string;
}

export interface StaffDayOut {
  attendance_date: string;
  rows: Array<StaffDayRow>;
  today: string;
}

export interface StaffDayRow {
  designation: string;
  full_name: string;
  leave_type: string | null;
  record: StaffAttendanceOut | null;
  staff_id: string;
}

export interface StaffDirectoryItem {
  campus_id: string | null;
  designation: string;
  employee_code: string;
  full_name: string;
  id: string;
  joined_on: string | null;
  membership_id: string;
  qualification: string | null;
  school_id: string;
  status: string;
}

export interface StaffInvitationCreateRequest {
  campus_id?: string | null;
  email: string;
  full_name: string;
  role_id: string;
  section_id?: string | null;
  subject_id?: string | null;
}

export interface StaffInvitationCreateResponse {
  invitation: StaffInvitationSummary;
  invite_token: string;
}

export interface StaffInvitationRedeemRequest {
  password: string;
}

export interface StaffInvitationRedeemResponse {
  membership_id: string;
  role_code: string;
  school_id: string;
  school_name: string;
  user_id: string;
}

export interface StaffInvitationSummary {
  campus_id: string | null;
  created_at: string;
  email: string;
  expires_at: string;
  full_name: string;
  id: string;
  redeemed_at: string | null;
  revoked_at: string | null;
  role_code: string;
  role_id: string;
  role_name: string;
  school_id: string;
}

export interface StaffLeaveBalanceOut {
  allocated_days: number;
  id: string;
  leave_type: string;
  remaining_days: number;
  staff_id: string;
  used_days: number;
  year: number;
}

export interface StaffLeaveRequestCreate {
  end_date: string;
  leave_type?: "casual" | "sick" | "earned" | "unpaid";
  reason: string;
  staff_id: string;
  start_date: string;
}

export interface StaffLeaveRequestOut {
  created_at: string;
  days_count: number;
  end_date: string;
  id: string;
  leave_type: string;
  reason: string;
  school_id: string;
  staff_id: string;
  start_date: string;
  status: string;
}

export interface StaffLeaveRow {
  approval: ApprovalRequestSummary | null;
  created_at: string;
  days_count: number;
  end_date: string;
  id: string;
  leave_type: string;
  reason: string;
  school_id: string;
  staff_id: string;
  staff_name: string;
  start_date: string;
  status: string;
}

export interface StaffMembershipSummary {
  context_type: "staff" | "guardian";
  email: string | null;
  full_name: string;
  grants: Array<MembershipGrantSummary>;
  membership_id: string;
  status: string;
  user_id: string;
}

export interface StaffProfileCreateRequest {
  campus_id?: string | null;
  designation?: string;
  employee_code: string;
  full_name: string;
  joined_on?: string | null;
  membership_id: string;
  qualification?: string | null;
}

export interface StaffRecipientOut {
  full_name: string;
  job: string | null;
  membership_id: string;
}

export interface StockItemCreate {
  category: string;
  initial_quantity: number;
  name: string;
  room_id: string;
}

export interface StockItemOut {
  category: string;
  id: string;
  name: string;
  total_quantity: number;
}

export interface StockMovementOut {
  created_at: string;
  from_room_id: string | null;
  id: string;
  item_id: string;
  movement_type: string;
  quantity: number;
  reason: string;
  to_room_id: string | null;
}

export interface StockTransferRequest {
  from_room_id: string;
  item_id: string;
  quantity: number;
  reason: string;
  to_room_id: string;
}

export interface StoredFileSummary {
  created_at: string;
  detected_content_type: string;
  id: string;
  original_filename: string;
  rejection_reason: string | null;
  scan_status: string;
  school_id: string;
  sha256_hex: string;
  size_bytes: number;
}

export interface StudentCreateRequest {
  admission_no: string;
  date_of_birth?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  full_name: string;
  gender?: string | null;
  medical_notes?: string | null;
}

export interface StudentDetailResponse {
  admission_no: string;
  date_of_birth: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  enrolments: Array<EnrolmentSummary>;
  full_name: string;
  gender: string | null;
  id: string;
  medical_notes?: string | null;
  restricted_fields_visible: boolean;
  school_id: string;
  status: string;
}

export interface StudentGuardianLinkCreateRequest {
  can_receive_alerts?: boolean;
  can_view_academics?: boolean;
  can_view_attendance?: boolean;
  can_view_fees?: boolean;
  custody_notes?: string | null;
  expires_at?: string | null;
  is_billing_contact?: boolean;
  pickup_authorized?: boolean;
  relationship_type: string;
  student_id: string;
}

export interface StudentGuardianLinkSummary {
  admission_no: string;
  can_receive_alerts: boolean;
  can_view_academics: boolean;
  can_view_attendance: boolean;
  can_view_fees: boolean;
  custody_notes: string | null;
  expires_at: string | null;
  guardian_id: string;
  id: string;
  is_billing_contact: boolean;
  pickup_authorized: boolean;
  relationship_type: string;
  revocation_reason: string | null;
  revoked_at: string | null;
  school_id: string;
  student_id: string;
  student_name: string;
  verification_status: string;
  verified_at: string | null;
}

export interface StudentGuardianLinkUpdateRequest {
  can_receive_alerts?: boolean | null;
  can_view_academics?: boolean | null;
  can_view_attendance?: boolean | null;
  can_view_fees?: boolean | null;
  custody_notes?: string | null;
  expires_at?: string | null;
  is_billing_contact?: boolean | null;
  pickup_authorized?: boolean | null;
  relationship_type?: string | null;
}

export interface StudentHistory {
  attendance: Array<AttendanceHistory>;
  movements: Array<MovementRecord>;
  placements: Array<EnrolmentSummary>;
  sections: Array<SectionOption>;
  version: number;
}

export interface StudentLeaveCreateRequest {
  ends_on: string;
  reason: string;
  starts_on: string;
  student_id: string;
}

export interface StudentLeaveSummary {
  approved_at: string | null;
  ends_on: string;
  id: string;
  reason: string;
  school_id: string;
  starts_on: string;
  status: string;
  student_id: string;
}

export interface StudentRegister {
  entries: Array<RegisterEntry>;
  sections: Array<SectionOption>;
  total: number;
}

export interface StudentResultRow {
  admission_no: string;
  components: Array<Record<string, unknown>>;
  full_name: string;
  grade_label: string | null;
  missing: Array<string>;
  out_of_date: boolean;
  parents_with_access: number;
  percentage: string | null;
  roll_no: string;
  snapshot: ResultSnapshotOut | null;
  student_id: string;
  submitted_by: string | null;
  submitted_by_me: boolean;
}

export interface StudentSearchResponse {
  items: Array<StudentSummary>;
  next_cursor?: string | null;
}

export interface StudentSummary {
  admission_no: string;
  date_of_birth: string | null;
  full_name: string;
  gender: string | null;
  id: string;
  school_id: string;
  status: string;
}

export interface StudentUpdateRequest {
  date_of_birth?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  full_name?: string | null;
  gender?: string | null;
  medical_notes?: string | null;
}

export interface SubjectCreateRequest {
  code: string;
  name: string;
}

export interface SubjectSummary {
  code: string;
  id: string;
  name: string;
}

export interface Submission {
  answers: Record<string, unknown>;
  consent: boolean;
  enquiry_reference?: string | null;
  form_version: number;
  name: string;
  phone: string;
}

export interface SubmittedRegisterSummary {
  counts: Record<string, unknown>;
  register_id: string;
  section_id: string;
  section_name: string;
  state: string;
  version: number;
}

export interface SupportCaseCreateRequest {
  category?: string;
  description: string;
  subject: string;
}

export interface SupportCaseResolveRequest {
  resolution_note: string;
}

export interface SupportCaseSummary {
  category: string;
  created_at: string;
  description: string;
  id: string;
  resolution_note: string | null;
  resolved_at: string | null;
  school_id: string;
  status: string;
  subject: string;
}

export interface SyllabusProgressUpdate {
  coverage_percent: number;
}

export interface SyllabusTopicCreate {
  section_id: string;
  subject_id: string;
  term_id: string;
  title: string;
}

export interface SyllabusTopicOut {
  coverage_percent: number;
  id: string;
  section_id: string;
  subject_id: string;
  term: string;
  term_id: string | null;
  title: string;
}

export interface SyllabusTopicRef {
  id: string;
  title: string;
}

export interface TeacherDailyClassItem {
  assignment_id: string;
  campus_name: string;
  class_name: string;
  ends_on: string | null;
  section_code: string;
  section_id: string;
  section_name: string;
  starts_on: string;
  subject_code: string | null;
  subject_id: string | null;
  subject_name: string | null;
}

export interface TeacherDailyViewResponse {
  assigned_classes: Array<TeacherDailyClassItem>;
  school_date: string;
  staff_profile_id: string | null;
}

export interface TeacherTimetableEntry {
  class_name: string;
  day_of_week: number;
  effective_from: string;
  effective_to: string | null;
  id: string;
  period_id: string;
  room_name: string;
  section_name: string;
  subject_name: string;
}

export interface TeacherTimetableOut {
  entries: Array<TeacherTimetableEntry>;
  periods: Array<PeriodOut>;
  staff_profile_id: string | null;
  today: string;
}

export interface TeachingAssignmentCreateRequest {
  ends_on?: string | null;
  section_id: string;
  staff_profile_id: string;
  starts_on: string;
  subject_id?: string | null;
}

export interface TeachingAssignmentSummary {
  ends_on: string | null;
  id: string;
  revoked_at: string | null;
  school_id: string;
  section_id: string;
  staff_profile_id: string;
  starts_on: string;
  subject_id: string | null;
}

export interface TeachingLoadRequirement {
  periods_per_week: number;
  section_id: string;
  staff_id: string;
  subject_id: string;
}

export interface TemplatePreviewRequest {
  check_time_hhmm?: string | null;
  guardian_id?: string | null;
  simulated_recipient?: string;
  variables?: Record<string, unknown>;
}

export interface TemplatePreviewResponse {
  channel: "portal" | "email" | "whatsapp" | "sms";
  concealed_sensitive_fields: boolean;
  dispatch_allowed: boolean;
  eligible_channel: "portal" | "email" | "whatsapp" | "sms" | null;
  in_quiet_hours: boolean;
  locale: "en" | "ur";
  rendered_body: string;
  rendered_subject: string | null;
  simulated_recipient: string;
  suppression_reason?: string | null;
  template_id: string;
  template_key: string;
}

export interface TermCreateRequest {
  code: string;
  ends_on: string;
  name: string;
  school_year_id: string;
  starts_on: string;
}

export interface TermSummary {
  code: string;
  ends_on: string;
  id: string;
  name: string;
  school_year_id: string;
  starts_on: string;
}

export interface TimetableSlotCreate {
  day_of_week: number;
  effective_from: string;
  effective_to?: string | null;
  period_id: string;
  room_id: string;
  section_id: string;
  staff_id: string;
  subject_id: string;
}

export interface TimetableSlotOut {
  day_of_week: number;
  effective_from: string;
  effective_to: string | null;
  id: string;
  period_id: string;
  room_id: string;
  school_id: string;
  section_id: string;
  staff_id: string;
  status: string;
  subject_id: string;
}

export interface TimetableSlotUpdate {
  room_id: string;
  staff_id: string;
  subject_id: string;
}

export interface TopicTrendOut {
  assessment_count: number;
  average_percent: string;
  topic: string;
}

export interface TransportDelayAlertOut {
  notified_student_ids: Array<string>;
  route_id: string;
}

export interface TransportDelayAlertRequest {
  message: string;
}

export interface TransportRiderCreate {
  route_id: string;
  starts_on: string;
  stop_name: string;
  student_id: string;
}

export interface TransportRouteCreate {
  driver_name: string;
  fee_rule_id?: string | null;
  route_name: string;
  vehicle_no: string;
}

export interface TransportRouteOut {
  driver_name: string;
  fee_rule_id: string | null;
  id: string;
  route_name: string;
  vehicle_no: string;
}

export interface TrendPointOut {
  assessment_id: string;
  assessment_type: string;
  exam_date: string;
  exam_session_id: string;
  label: string;
  percent: string | null;
  status: string;
  title: string;
  topic_tags: Array<string>;
}

export interface TripConsentFormCreateRequest {
  bring?: string | null;
  destination?: string | null;
  details?: string;
  ends_at?: string | null;
  event_date: string;
  fee_paisa?: number;
  in_charge?: string | null;
  meeting_point?: string | null;
  respond_by?: string | null;
  section_ids?: Array<string>;
  starts_at?: string | null;
  title: string;
  transport?: string | null;
}

export interface TripConsentFormSummary {
  approved_count?: number;
  bring: string | null;
  can_manage?: boolean;
  declined_count?: number;
  destination: string | null;
  details: string;
  ends_at: string | null;
  event_date: string;
  fee_paisa: number;
  goes_to: string;
  id: string;
  in_charge: string | null;
  meeting_point: string | null;
  my_decision?: string | null;
  my_note?: string | null;
  open: boolean;
  pending_count?: number;
  respond_by: string | null;
  school_id: string;
  section_ids: Array<string>;
  starts_at: string | null;
  status: string;
  title: string;
  transport: string | null;
  version: number;
}

export interface TripConsentReplyRequest {
  decision: "approved" | "declined";
  note?: string | null;
  student_id: string;
}

export interface TripPupilOut {
  answered_by: string | null;
  class_name: string;
  decision: "approved" | "declined" | null;
  full_name: string;
  note: string | null;
  responded_at: string | null;
  student_id: string;
}

export interface UnsubmittedClassSummary {
  enrolled_count: number;
  section_id: string;
  section_name: string;
}

export interface Upload {
  content_base64: string;
  content_type: "application/pdf" | "image/png" | "image/jpeg";
  filename: string;
  label: string;
}

export interface UsageMetricSummary {
  metric_key: string;
  metric_value: number;
  recorded_at: string;
}

export interface ValidationError {
  ctx?: Record<string, unknown>;
  input?: unknown;
  loc: Array<string | number>;
  msg: string;
  type: string;
}

export interface VerificationChallengeResponse {
  channel: "email" | "phone";
  dev_code?: string | null;
  expires_at: string;
  target: string;
}

export interface VerificationConfirmInput {
  channel: "email" | "phone";
  code: string;
}

export interface VerificationRequestInput {
  channel: "email" | "phone";
}

export interface Version {
  expected_version: number;
}

export interface VisitorCheckInRequest {
  host_staff_id?: string | null;
  purpose: string;
  visitor_name: string;
}

export interface VisitorLogOut {
  checked_in_at: string;
  checked_out_at: string | null;
  host_staff_id: string | null;
  id: string;
  purpose: string;
  visitor_name: string;
}

export interface WeeklySlotCreate {
  days: Array<number>;
  period_id: string;
  room_id: string;
  section_id: string;
  staff_id: string;
  subject_id: string;
}

export interface WeeklySummaryApproveRequest {
  publish_to_family?: boolean;
  teacher_edited_narrative: string;
}

export interface WeeklySummaryDraftRequest {
  student_id: string;
  use_ai_assist?: boolean;
  week_start: string;
}

export interface WeeklySummaryOut {
  approved_at: string | null;
  deterministic_metrics_json: Record<string, unknown>;
  draft_narrative: string;
  id: string;
  is_ai_assisted: boolean;
  source_refs_json: Record<string, unknown>;
  status: string;
  student_id: string;
  teacher_edited_narrative: string;
  week_start: string;
}

export interface WeightedResultPreviewOut {
  components: Array<Record<string, unknown>>;
  exam_session_id: string;
  grade_label: string;
  has_missing: boolean;
  percentage: string;
  student_id: string;
}

export interface YearCreateRequest {
  campus_id?: string | null;
  code: string;
  ends_on: string;
  is_current?: boolean;
  name: string;
  starts_on: string;
}

export interface YearSummary {
  campus_id: string | null;
  code: string;
  ends_on: string;
  id: string;
  is_current: boolean;
  name: string;
  school_id: string;
  starts_on: string;
}
