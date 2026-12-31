/* eslint-disable */
// This file is auto-generated from apps/api/openapi.json. Do not edit manually.

export interface AccountBalanceRow {
  account_type: string;
  available_balance_paisa: number;
  id: string;
  name: string;
}

export interface AccountsQueueOut {
  outstanding_dues_paisa: number;
  pending_expense_approvals: number;
  period_key: string;
  total_collections_paisa: number;
  unmatched_bank_settlements: number;
}

export interface ActivateSubscriptionRequest {
  amount_paisa?: number | null;
  billing_cycle?: "monthly" | "quarterly" | "half_yearly" | "yearly";
  discount_paisa?: number;
  expected_version?: number | null;
  generate_invoice?: boolean;
  period_end?: string | null;
  period_start?: string | null;
  plan_code?: string | null;
  reason?: string;
  remarks?: string | null;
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

export interface ActiveSessionOut {
  active_context_type?: string | null;
  audience: string;
  created_at?: string | null;
  expires_at: string;
  id: string;
  is_current: boolean;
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
  domain: "results" | "admissions" | "leave" | "attendance_change" | "discount" | "expense" | "announcement" | "inventory" | "stock_writeoff" | "asset_writeoff";
  expiry_hours?: number;
  mode?: "direct" | "multi_stage";
  name: string;
  principal_requires_owner?: boolean;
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

export interface AssetDashboardOut {
  active_assets: number;
  assigned_assets: number;
  in_repair_assets: number;
  lost_assets: number;
  retired_assets: number;
  total_assets: number;
  unassigned_assets: number;
  upcoming_warranty_expiries: number;
}

export interface AssetHistoryOut {
  actor_name?: string;
  department?: string | null;
  event_type: string;
  from_room_name?: string | null;
  from_staff_name?: string | null;
  id: string;
  occurred_at: string;
  reason?: string | null;
  to_room_name?: string | null;
  to_staff_name?: string | null;
}

export interface AssetLifecycleRequest {
  action: "mark_damaged" | "mark_lost" | "retire" | "dispose" | "recover";
  reason: string;
  room_id?: string | null;
}

export interface AssetMaintenanceCreate {
  cost_paisa?: number | null;
  estimated_cost_paisa?: number | null;
  expected_completion_date?: string | null;
  issue: string;
  repair_provider?: string | null;
  report_date?: string | null;
  resolution?: string | null;
  start_repair_now?: boolean;
}

export interface AssetMaintenanceOut {
  actual_cost_paisa?: number | null;
  asset_id: string;
  cashbook_entry_id?: string | null;
  cost_paisa?: number;
  estimated_cost_paisa?: number | null;
  expected_completion_date?: string | null;
  id: string;
  issue: string;
  payment_status?: string;
  repair_provider?: string | null;
  repaired_at?: string | null;
  report_date?: string | null;
  reported_at: string;
  reported_by_name?: string | null;
  resolution?: string | null;
  status?: string;
}

export interface AssetMaintenanceUpdate {
  actual_cost_paisa?: number | null;
  finance?: FinanceLinkInput;
  repair_provider?: string | null;
  resolution?: string | null;
  status: "under_repair" | "completed" | "cancelled";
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

export interface AttendanceTrendPointOut {
  attendance_percentage: number | null;
  date: string;
  label: string;
  marked_count: number;
}

export interface AuditEventPage {
  items: Array<AuditEventSummary>;
  page: number;
  page_size: number;
  total: number;
}

export interface AuditEventSummary {
  action: string;
  actor_context: string;
  actor_name?: string | null;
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

export interface AvatarUploadRequest {
  content_base64: string;
  content_type: string;
  filename: string;
}

export interface BankSettlementCreate {
  amount_paisa: number;
  receiving_account_id?: string | null;
  reference: string;
  settlement_date: string;
}

export interface BankSettlementManualMatchRequest {
  exception_reason?: string | null;
  payment_id: string;
}

export interface BankSettlementOut {
  amount_paisa: number;
  id: string;
  match_status: string;
  matched_payment_id: string | null;
  receipt_numbers?: Array<string>;
  receiving_account_id?: string | null;
  reference: string;
  school_id: string;
  settlement_date: string;
}

export interface BankStatementCsvImportRequest {
  amount_col?: string;
  amount_in_rupees?: boolean;
  csv_text: string;
  date_col?: string;
  dry_run?: boolean;
  receiving_account_id?: string | null;
  ref_col?: string;
}

export interface BankStatementImportResultOut {
  dry_run: boolean;
  duplicate_count: number;
  imported_count: number;
  matched_count: number;
  rows: Array<BankStatementRowPreviewOut>;
  total_rows: number;
  unmatched_count: number;
}

export interface BankStatementRowPreviewOut {
  amount_paisa: number;
  matched_payment_id?: string | null;
  matched_receipt_number?: string | null;
  reference: string;
  row_number: number;
  settlement_date: string;
  status: "matched" | "unmatched" | "ambiguous" | "duplicate";
}

export interface BillingPreviewItem {
  already_billed: boolean;
  class_name?: string;
  discount_paisa: number;
  enrolment_id: string;
  lines?: Array<BillingPreviewLineItem>;
  net_amount_paisa: number;
  prior_arrears_paisa: number;
  section_name?: string;
  skip_reason?: string | null;
  student_id: string;
  student_name: string;
  subtotal_paisa: number;
  total_payable_paisa: number;
}

export interface BillingPreviewLineItem {
  description: string;
  discount_paisa: number;
  fee_rule_id: string;
  gross_paisa: number;
  net_paisa: number;
}

export interface BillingRunRequest {
  class_level_id?: string | null;
  dry_run?: boolean;
  due_date: string;
  enrolment_id?: string | null;
  period_key: string;
  reminder_days_after?: number | null;
  reminder_days_before?: number | null;
}

export interface BillingRunResponse {
  dry_run: boolean;
  invoices_created: number;
  invoices_skipped: number;
  items: Array<BillingPreviewItem>;
  message?: string;
  period_key: string;
  total_discount_paisa?: number;
  total_net_paisa: number;
  total_payable_paisa?: number;
  total_prior_arrears_paisa?: number;
  total_subtotal_paisa?: number;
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

export interface BulkSalaryPayRequest {
  financial_account_id: string;
  notes?: string | null;
  payment_date: string;
  payment_method: "cash" | "bank_transfer" | "easypaisa" | "jazzcash" | "other";
  payslip_ids?: Array<string> | null;
  transaction_reference?: string | null;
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

export interface CancelSubscriptionRequest {
  effective_date?: string | null;
  effective_mode?: "immediate" | "period_end";
  expected_version?: number | null;
  notify_owner?: boolean;
  reason: string;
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
  entry_type: "other_income" | "expense";
  financial_account_id: string;
}

export interface CashbookEntryOut {
  amount_paisa: number;
  campus_id: string | null;
  category: string;
  created_at: string;
  description: string;
  entry_date: string;
  entry_type: string;
  financial_account_id?: string | null;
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

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface ChangePasswordResponse {
  other_sessions_revoked?: number;
  password_changed?: boolean;
}

export interface ChangePlanRequest {
  billing_method?: "no_invoice" | "full_invoice" | "next_renewal";
  effective_date?: string | null;
  effective_mode?: "immediate" | "period_end";
  expected_version?: number | null;
  keep_current_status?: boolean;
  reason: string;
  target_plan_code: string;
  target_status?: "trial" | "active" | null;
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

export interface ClassCollectionRowOut {
  billed_paisa: number;
  class_name: string;
  collected_paisa: number;
  outstanding_paisa: number;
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
  allow_edit_until_close?: boolean;
  audience_config?: Record<string, unknown>;
  audience_type?: "parents" | "staff" | "both" | "internal";
  category?: string;
  change_summary?: string | null;
  closes_at?: string | null;
  confirmation_message?: string | null;
  description?: string | null;
  fields?: Array<FormFieldSpec>;
  form_key?: string | null;
  is_sensitive?: boolean;
  opens_at?: string | null;
  response_policy?: "one_per_recipient" | "one_per_student" | "multiple";
  status?: "draft" | "published" | "scheduled";
  title: string;
}

export interface CustomFormDraftUpdate {
  allow_edit_until_close?: boolean | null;
  audience_config?: Record<string, unknown> | null;
  audience_type?: "parents" | "staff" | "both" | "internal" | null;
  category?: string | null;
  change_summary?: string | null;
  closes_at?: string | null;
  confirmation_message?: string | null;
  description?: string | null;
  expected_edit_version?: number | null;
  fields?: Array<FormFieldSpec> | null;
  is_sensitive?: boolean | null;
  opens_at?: string | null;
  response_policy?: "one_per_recipient" | "one_per_student" | "multiple" | null;
  title?: string | null;
}

export interface CustomFormOut {
  allow_edit_until_close?: boolean;
  audience_config?: Record<string, unknown>;
  audience_type?: string;
  category?: string;
  change_summary?: string | null;
  closes_at?: string | null;
  confirmation_message?: string | null;
  created_at: string;
  created_by_name?: string | null;
  description?: string | null;
  edit_version?: number;
  fields_json: Array<Record<string, unknown>>;
  form_key: string;
  id: string;
  is_active: boolean;
  is_sensitive?: boolean;
  opens_at?: string | null;
  published_at?: string | null;
  response_count?: number;
  response_policy?: string;
  status?: string;
  title: string;
  updated_at?: string | null;
  version: number;
}

export interface DailyCashbookSummaryOut {
  closing_balance_paisa: number;
  entries: Array<CashbookEntryOut>;
  opening_balance_paisa: number;
  outstanding_salaries_paisa?: number;
  pending_expenses_paisa?: number;
  period_key: string;
  projected_balance_after_salaries_paisa?: number;
  status?: string;
  total_contributions_paisa?: number;
  total_expenses_paisa: number;
  total_other_expenses_paisa?: number;
  total_other_income_paisa: number;
  total_receipts_paisa: number;
  total_refunds_paisa: number;
  total_salaries_paid_paisa?: number;
}

export interface DataExportCreateRequest {
  datasets: Array<string>;
  export_format?: "csv" | "xlsx" | "pdf";
  export_name: string;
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
  evidence_note?: string | null;
  reason: string;
  source_type: "falling_scores" | "repeated_absences" | "unfinished_work";
  student_id: string;
}

export interface EarlySupportFlagOut {
  admission_no?: string;
  can_dismiss?: boolean;
  class_name?: string;
  created_at: string;
  decided_at?: string | null;
  decided_by_name?: string | null;
  decision_note: string | null;
  evidence_json: Record<string, unknown>;
  history_json?: Array<Record<string, unknown>>;
  id: string;
  origin?: string;
  raised_by_name?: string;
  reason: string;
  school_id: string;
  section_name?: string;
  source_type: string;
  status: string;
  student_id: string;
  student_name?: string;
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

export interface ExportDatasetColumn {
  col_type: string;
  key: string;
  label: string;
}

export interface ExportDatasetOption {
  category: string;
  columns?: Array<ExportDatasetColumn>;
  description: string;
  key: string;
  label: string;
  permission: string;
}

export interface ExportJobPage {
  items: Array<ExportJobSummary>;
  page: number;
  page_size: number;
  total: number;
}

export interface ExportJobSummary {
  cleanup_status?: string;
  completed_at?: string | null;
  created_at: string;
  created_by_name?: string | null;
  error_message?: string | null;
  expires_at: string;
  export_format?: string;
  export_name?: string | null;
  export_type: string;
  file_size_bytes?: number | null;
  id: string;
  revoked_at: string | null;
  row_counts: Record<string, unknown>;
  school_id: string;
  selected_datasets?: Array<string>;
  status: string;
}

export interface ExtendTrialRequest {
  allow_expired_reactivation?: boolean;
  expected_version?: number | null;
  extension_days?: number | null;
  new_trial_ends_on?: string | null;
  reason: string;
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
  pending_verification_paisa?: number;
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

export interface FamilyChildTransportOut {
  driver_name: string;
  recent_delay_alerts?: Array<FamilyTransportAlertOut>;
  route_id: string;
  route_name: string;
  starts_on: string;
  stop_name: string;
  student_id: string;
  student_name: string;
  vehicle_no: string;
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

export interface FamilyTransportAlertOut {
  delay_minutes?: number | null;
  id: string;
  message: string;
  sent_at: string;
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

export interface FeeAgingBreakdownOut {
  current_paisa: number;
  days_1_30_paisa: number;
  days_31_60_paisa: number;
  days_60_plus_paisa: number;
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
  admission_no?: string;
  class_name?: string;
  discount_paisa: number;
  due_date: string;
  enrolment_id: string;
  id: string;
  invoice_number: string;
  lines?: Array<FeeInvoiceLineOut>;
  net_amount_paisa: number;
  paid_paisa: number;
  payment_reference?: string | null;
  period_key: string;
  prior_arrears_paisa: number;
  school_id: string;
  section_name?: string;
  status: string;
  student_id: string;
  student_name?: string;
  subtotal_paisa: number;
}

export interface FeePaymentOut {
  allocations?: Array<FeeAllocationOut>;
  amount_paisa: number;
  bank_name?: string | null;
  cheque_date?: string | null;
  cheque_number?: string | null;
  cleared_at?: string | null;
  created_at: string;
  id: string;
  payment_date: string;
  payment_method: string;
  receipt_number: string;
  receiving_account_id?: string | null;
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
  can_delete?: boolean;
  category: string;
  class_level_id: string | null;
  class_level_name?: string | null;
  effective_from: string;
  effective_to: string | null;
  id: string;
  is_active: boolean;
  late_fee_paisa: number;
  name: string;
  overlap_warnings?: Array<string>;
  reference_count?: number;
  school_id: string;
  student_id: string | null;
  student_name?: string | null;
}

export interface FeeRuleStatusUpdate {
  is_active: boolean;
}

export interface FeeRuleUpdate {
  amount_paisa?: number | null;
  billing_frequency?: "monthly" | "quarterly" | "annual" | "one_off" | null;
  category?: "tuition" | "transport" | "computer" | "laboratory" | "examination" | "admission" | "other" | null;
  class_level_id?: string | null;
  clear_class_level?: boolean;
  clear_effective_to?: boolean;
  clear_student?: boolean;
  effective_from?: string | null;
  effective_to?: string | null;
  late_fee_paisa?: number | null;
  name?: string | null;
  student_id?: string | null;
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

export interface FileArchiveRequest {
  reason?: string | null;
}

export interface FileDependencyOut {
  label: string;
  module: string;
  protected?: boolean;
  record_id: string;
  record_type: string;
}

export interface FileMetadataUpdateRequest {
  campus_id?: string | null;
  category?: string | null;
  classification?: "general" | "internal" | "confidential" | "restricted" | "financial_evidence" | null;
  description?: string | null;
  display_name?: string | null;
  document_date?: string | null;
}

export interface FileUploadRequest {
  campus_id?: string | null;
  category?: string;
  classification?: "general" | "internal" | "confidential" | "restricted" | "financial_evidence";
  content_base64: string;
  content_type: string;
  description?: string | null;
  display_name?: string | null;
  document_date?: string | null;
  filename: string;
}

export interface FilesOverviewStats {
  active_exports: number;
  approved_bytes: number;
  approved_files: number;
  archive_bytes: number;
  archived_files: number;
  by_category?: Array<StorageBucketStat>;
  by_content_type?: Array<StorageBucketStat>;
  export_bytes: number;
  failed_cleanup_jobs: number;
  malware_scan_required: boolean;
  malware_scanner_backend: string;
  missing_files_count: number;
  monthly_uploads?: Array<MonthlyUploadStat>;
  orphaned_files_count: number;
  quarantine_bytes: number;
  quarantined_files: number;
  recent_exports?: Array<ExportJobSummary>;
  recent_files?: Array<StoredFileSummary>;
  rejected_files: number;
  total_files: number;
  total_storage_bytes: number;
}

export interface FinanceAnalyticsOut {
  aging: FeeAgingBreakdownOut;
  class_collection: Array<ClassCollectionRowOut>;
  method_breakdown: Array<PaymentMethodBreakdownOut>;
  monthly_trend: Array<MonthlyCollectionPointOut>;
  summary: FinanceAnalyticsSummaryOut;
}

export interface FinanceAnalyticsSummaryOut {
  collection_rate_pct: number;
  confirmed_collection_paisa: number;
  fully_paid_students: number;
  outstanding_fees_paisa: number;
  overdue_fees_paisa: number;
  partially_paid_students: number;
  pending_cheque_clearance_paisa: number;
  pending_verification_paisa: number;
  period_key: string;
  today_collections_paisa: number;
  total_billed_paisa: number;
  unmatched_bank_lines: number;
  unpaid_students: number;
}

export interface FinanceLinkInput {
  amount_paisa?: number | null;
  description?: string | null;
  existing_cashbook_entry_id?: string | null;
  financial_account_id?: string | null;
  mode?: "none" | "pending" | "new_payment" | "existing_entry";
  payment_date?: string | null;
  reference?: string | null;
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

export interface FinanceStudentSearchItem {
  admission_no: string;
  full_name: string;
  id: string;
  roll_no?: string | null;
  section_name?: string | null;
}

export interface FinancialAccountCreate {
  account_number?: string | null;
  account_type: "cash" | "bank" | "easypaisa" | "jazzcash" | "other";
  bank_name?: string | null;
  campus_id?: string | null;
  is_active?: boolean;
  is_default?: boolean;
  name: string;
  receiving_account_id?: string | null;
}

export interface FinancialAccountOut {
  account_number: string | null;
  account_type: string;
  available_balance_paisa: number;
  bank_name: string | null;
  campus_id: string | null;
  created_at: string;
  id: string;
  is_active: boolean;
  is_default: boolean;
  name: string;
  receiving_account_id: string | null;
  school_id: string;
  updated_at: string;
}

export interface FinancialAccountTransferCreate {
  amount_paisa: number;
  description: string;
  from_account_id: string;
  reference?: string | null;
  to_account_id: string;
  transfer_date: string;
}

export interface FinancialAccountTransferOut {
  amount_paisa: number;
  created_at: string;
  description: string;
  from_account_id: string;
  from_account_name: string;
  id: string;
  reference: string;
  school_id: string;
  to_account_id: string;
  to_account_name: string;
  transfer_date: string;
}

export interface FinancialAccountUpdate {
  account_number?: string | null;
  bank_name?: string | null;
  campus_id?: string | null;
  is_active?: boolean | null;
  is_default?: boolean | null;
  name?: string | null;
  receiving_account_id?: string | null;
}

export interface FinancialAccountsSummaryOut {
  accounts: Array<FinancialAccountOut>;
  total_available_paisa: number;
  unassigned_cashbook_balance_paisa?: number;
}

export interface FinancialContributionCreate {
  amount_paisa: number;
  campus_id?: string | null;
  description: string;
  entry_date: string;
  entry_type: "opening_balance" | "owner_contribution" | "owner_loan" | "other_income";
  financial_account_id: string;
  reference?: string | null;
}

export interface FinancialContributionOut {
  account_name: string;
  amount_paisa: number;
  campus_id: string | null;
  cashbook_entry_id: string | null;
  created_at: string;
  description: string;
  entry_date: string;
  entry_type: string;
  financial_account_id: string;
  id: string;
  reference: string;
  school_id: string;
}

export interface FinancialReversalOut {
  amount_paisa: number;
  created_at: string;
  financial_account_id: string;
  id: string;
  reason: string;
  reversal_date: string;
  salary_payment_id: string;
  school_id: string;
}

export interface FinancialSequenceOut {
  last_value: number;
  period_year: number;
  prefix: string;
  seq_type: "receipt" | "challan" | "payment_ref";
}

export interface FinancialSequenceUpdate {
  period_year?: number | null;
  prefix: string;
  seq_type: "receipt" | "challan" | "payment_ref";
}

export interface FormAnalyticsOut {
  field_stats: Array<Record<string, unknown>>;
  form_id: string;
  form_title: string;
  total_responses: number;
}

export interface FormAttachmentUploadOut {
  file_id: string;
  filename: string;
  reference: string;
  scan_status: string;
  size_bytes: number;
}

export interface FormAttachmentUploadRequest {
  content_base64: string;
  content_type: string;
  filename: string;
  student_id?: string | null;
}

export interface FormAudiencePreviewOut {
  eligible_guardians?: number;
  eligible_staff?: number;
  eligible_students?: number;
  form_id: string;
  pending_count?: number;
  submitted_count?: number;
}

export interface FormConfig {
  definition: FormDefinition;
  version: number;
}

export interface FormDashboardSummary {
  archived_forms: number;
  closed_forms: number;
  draft_forms: number;
  published_forms: number;
  total_forms: number;
  total_responses: number;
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
  field_type?: "text" | "short_text" | "long_text" | "number" | "email" | "phone" | "date" | "time" | "boolean" | "radio" | "checkbox" | "select" | "rating" | "student_select" | "class_select" | "section_select" | "staff_select" | "file" | "heading" | "instructions";
  help_text?: string | null;
  key: string;
  label: string;
  label_ur?: string | null;
  max_length?: number | null;
  max_select?: number | null;
  max_value?: number | null;
  min_length?: number | null;
  min_select?: number | null;
  min_value?: number | null;
  options?: Array<string>;
  required?: boolean;
}

export interface FormPendingRecipientOut {
  name: string;
  recipient_type: string;
  section_name?: string | null;
  student_id?: string | null;
  student_name?: string | null;
}

export interface FormPublishRequest {
  change_summary?: string | null;
  closes_at?: string | null;
  opens_at?: string | null;
}

export interface FormReminderResultOut {
  form_id: string;
  parents_reminded?: number;
  staff_reminded?: number;
  total_reminded?: number;
}

export interface FormSubmissionEditRequest {
  answers?: Record<string, unknown>;
  edit_reason?: string | null;
}

export interface FormSubmissionOut {
  answers_json: Record<string, unknown>;
  campus_id?: string | null;
  form_definition_id: string;
  form_title?: string | null;
  form_version: number;
  id: string;
  respondent_name?: string | null;
  respondent_type?: string;
  status?: string;
  subject_id?: string | null;
  submitted_at: string;
  updated_at?: string | null;
}

export interface FormSubmitRequest {
  answers?: Record<string, unknown>;
  campus_id?: string | null;
  expected_version?: number | null;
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
  email: string;
  full_name: string;
  phone: string;
  preferred_language?: "en" | "ur";
}

export interface GuardianEmailUpdateRequest {
  email: string;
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

export interface GuardianInvitationSendResponse {
  delivery_status: "sent" | "failed" | "unavailable" | "development";
  email_sent: boolean;
  expires_at: string;
  guardian_id: string;
  invitation_id: string;
  message: string;
  public_url_warning?: string | null;
  school_id: string;
  target_email: string;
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
  invitation_expires_at?: string | null;
  invitation_id?: string | null;
  invitation_status?: "active" | "no_email" | "no_student" | "not_sent" | "sent" | "failed" | "expired" | "revoked";
  last_invited_at?: string | null;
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

export interface HomeworkChartBreakdownOut {
  completed: number;
  exempt: number;
  incomplete: number;
  late: number;
  unreviewed: number;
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

export interface LegacyCorrection {
  confirmed_error_or_recovery: true;
  reason: string;
  reversal_date?: string | null;
}

export interface LegacySalaryEntry {
  amount_paisa: number;
  entry_date: string;
  id: string;
  reversed: boolean;
}

export interface LessonPlanOut {
  activities: string;
  assessment: string;
  can_review?: boolean;
  created_at: string;
  created_by: string | null;
  finalized?: boolean;
  homework: string;
  id: string;
  is_author?: boolean;
  objectives: string;
  owner_review_required?: boolean;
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
  expect_finalize?: boolean | null;
  removed_weeks?: Array<string>;
  section_id: string;
  subject_id: string;
  submit_for_review?: boolean;
  term_id: string;
  weeks?: Array<LessonWeek>;
}

export interface LessonReviewPolicy {
  can_configure: boolean;
  owner_campuses: Array<string>;
  principal_campuses: Array<string>;
  principal_requires_owner: boolean;
  version: number;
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
  barcode?: string | null;
  condition?: "good" | "fair" | "damaged";
  condition_notes?: string | null;
  purchase_cost_paisa?: number | null;
  purchase_date?: string | null;
  quantity?: number;
  room_id?: string | null;
  shelf_location?: string | null;
  title_id: string;
}

export interface LibraryCopyOut {
  author?: string;
  barcode: string;
  condition?: string;
  condition_notes?: string | null;
  id: string;
  isbn?: string | null;
  purchase_cost_paisa?: number | null;
  purchase_date?: string | null;
  room_id?: string | null;
  room_name?: string;
  shelf_location?: string | null;
  status: string;
  title?: string;
  title_id: string;
}

export interface LibraryCopyRecoverRequest {
  action: "restore_available" | "retire";
  condition?: "good" | "fair" | "damaged";
  notes: string;
}

export interface LibraryDashboardOut {
  available_copies: number;
  damaged_copies: number;
  issued_copies: number;
  lost_copies: number;
  overdue_loans: number;
  total_copies: number;
  total_titles: number;
}

export interface LibraryLoanIssueRequest {
  borrower_id: string;
  borrower_type: "student" | "staff";
  copy_id: string;
  due_on?: string | null;
  issued_on?: string | null;
}

export interface LibraryLoanLostRequest {
  financial_account_id?: string | null;
  fine_amount_paisa?: number | null;
  remarks: string;
}

export interface LibraryLoanOut {
  barcode?: string;
  book_title?: string;
  borrower_id: string;
  borrower_identifier?: string;
  borrower_name?: string;
  borrower_type: string;
  class_name?: string;
  copy_id: string;
  days_overdue?: number;
  due_on: string;
  id: string;
  issued_by_name?: string;
  issued_on: string;
  last_reminder_sent_at?: string | null;
  renewal_count?: number;
  renewals?: Array<LibraryRenewalHistoryOut>;
  return_condition?: string | null;
  return_remarks?: string | null;
  returned_at?: string | null;
  returned_by_name?: string | null;
  section_name?: string;
  status?: string;
  title_id?: string | null;
}

export interface LibraryLoanRenewRequest {
  new_due_on?: string | null;
  reason: string;
}

export interface LibraryLoanReturnRequest {
  remarks?: string | null;
  return_condition?: "good" | "damaged";
}

export interface LibraryReminderOut {
  channel: string;
  id: string;
  loan_id: string;
  message_preview: string;
  recipient_label: string;
  recipient_type: string;
  sent_at: string;
  sent_by_name?: string;
}

export interface LibraryRenewalHistoryOut {
  id: string;
  new_due_on: string;
  previous_due_on: string;
  reason: string;
  renewed_at: string;
  renewed_by_name?: string;
}

export interface LibrarySettingsOut {
  default_loan_days?: number;
  max_active_staff_loans?: number;
  max_active_student_loans?: number;
  max_renewals?: number;
  overdue_fines_enabled?: boolean;
  overdue_reminders_enabled?: boolean;
  version?: number;
}

export interface LibrarySettingsUpdate {
  default_loan_days: number;
  max_active_staff_loans: number;
  max_active_student_loans: number;
  max_renewals: number;
  overdue_fines_enabled?: boolean;
  overdue_reminders_enabled?: boolean;
}

export interface LibraryTitleCreate {
  author: string;
  category?: string;
  confirm_duplicate?: boolean;
  description?: string | null;
  edition?: string | null;
  isbn?: string | null;
  publication_year?: number | null;
  publisher?: string | null;
  shelf_location?: string | null;
  title: string;
}

export interface LibraryTitleOut {
  author: string;
  available_copies?: number;
  category?: string;
  description?: string | null;
  edition?: string | null;
  id: string;
  isbn: string | null;
  issued_copies?: number;
  publication_year?: number | null;
  publisher?: string | null;
  shelf_location?: string | null;
  status?: string;
  title: string;
  total_copies?: number;
}

export interface LibraryTitleUpdate {
  author?: string | null;
  category?: string | null;
  description?: string | null;
  edition?: string | null;
  isbn?: string | null;
  publication_year?: number | null;
  publisher?: string | null;
  shelf_location?: string | null;
  status?: "active" | "archived" | null;
  title?: string | null;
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

export interface MonthlyCollectionPointOut {
  billed_paisa: number;
  collected_paisa: number;
  period_key: string;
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

export interface MonthlyUploadStat {
  bytes: number;
  count: number;
  month: string;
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

export interface MyAssignedFormOut {
  allow_edit_until_close?: boolean;
  already_submitted_for_student?: boolean;
  audience_type?: string;
  can_edit?: boolean;
  can_submit?: boolean;
  category?: string;
  closes_at?: string | null;
  confirmation_message?: string | null;
  description?: string | null;
  fields_json?: Array<Record<string, unknown>>;
  form_key: string;
  id: string;
  is_sensitive?: boolean;
  my_submission?: FormSubmissionOut | null;
  opens_at?: string | null;
  portal_status?: string;
  published_at?: string | null;
  question_count?: number;
  response_policy?: string;
  section_name?: string | null;
  student_id?: string | null;
  student_name?: string | null;
  title: string;
  version: number;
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
  approved_at?: string | null;
  base_salary_paisa: number;
  deductions_paisa: number;
  id: string;
  leave_deduction_paisa: number;
  net_pay_paisa: number;
  outstanding_paisa?: number;
  paid_paisa?: number;
  payment_status?: string;
  payments?: Array<SalaryPaymentOut>;
  payroll_run_id: string;
  period_key: string;
  posted_at: string | null;
  run_status?: string;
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

export interface OperationCashbookExpenseOut {
  amount_paisa: number;
  category: string;
  description: string;
  entry_date: string;
  financial_account_id?: string | null;
  financial_account_name?: string;
  id: string;
}

export interface OperationFinancialAccountOut {
  account_type: string;
  available_balance_paisa?: number;
  id: string;
  name: string;
}

export interface OperationPayment {
  amount_paisa: number | null;
  id: string;
  kind: "stock" | "asset" | "repair";
  label: string;
  status: string;
}

export interface OperationRoomOut {
  campus_id?: string | null;
  campus_name?: string;
  id: string;
  name: string;
}

export interface OperationStaffOptionOut {
  campus_id?: string | null;
  designation?: string;
  employee_code?: string | null;
  full_name: string;
  id: string;
}

export interface OperationStudentOptionOut {
  admission_no: string;
  campus_id?: string | null;
  class_name?: string;
  full_name: string;
  id: string;
  section_id?: string | null;
  section_name?: string;
}

export interface OwnerActivationResult {
  channel: "email" | "phone";
  delivery: "sent" | "development" | "failed" | "unavailable";
  destination: string;
  dev_activation_url?: string | null;
  expires_at: string;
}

export interface OwnerOverviewOut {
  account_balances?: Array<AccountBalanceRow>;
  active_enrolments: number;
  attendance_present_today: number;
  campus_breakdown: Array<CampusFinancialRow>;
  campus_id: string | null;
  expenses_paisa: number;
  insufficient_funds_alert?: boolean;
  net_paisa: number;
  other_income_paisa: number;
  outstanding_dues_paisa: number;
  outstanding_salaries_paisa?: number;
  pending_admissions: number;
  pending_payroll_approval_count?: number;
  period_key: string;
  receipts_paisa: number;
  refunds_paisa: number;
  salaries_paid_paisa?: number;
  total_available_funds_paisa?: number;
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
  email: string;
}

export interface PasswordResetResponse {
  expires_in_seconds: number;
  resend_after_seconds: number;
}

export interface PasswordResetVerifyRequest {
  code: string;
  email: string;
}

export interface PasswordResetVerifyResponse {
  expires_in_seconds: number;
  reset_token: string;
}

export interface PaymentCreateRequest {
  amount_paisa: number;
  bank_name?: string | null;
  campus_id?: string | null;
  cheque_date?: string | null;
  cheque_number?: string | null;
  clearance_status?: "confirmed" | "pending_clearance";
  invoice_ids?: Array<string> | null;
  payment_date: string;
  payment_method: "cash" | "bank_transfer" | "bank_deposit" | "jazzcash" | "easypaisa" | "raast" | "cheque" | "online";
  receipt_number?: string | null;
  receiving_account_id?: string | null;
  reference?: string | null;
  student_id: string;
}

export interface PaymentMethodBreakdownOut {
  amount_paisa: number;
  count: number;
  payment_method: string;
}

export interface PaymentQRCode {
  content_base64: string;
  content_type: "image/png" | "image/jpeg";
  filename: string;
}

export interface PaymentSubmissionCreate {
  allocations: Array<SubmissionAllocationInput>;
  amount_paisa: number;
  content_base64: string;
  content_type: "application/pdf" | "image/png" | "image/jpeg";
  filename: string;
  notes?: string | null;
  payment_date: string;
  payment_method: "bank_transfer" | "bank_deposit" | "jazzcash" | "easypaisa" | "raast" | "other";
  receiving_account_id?: string | null;
  transaction_reference?: string | null;
}

export interface PaymentSubmissionOut {
  allocations?: Array<SubmissionAllocationOut>;
  amount_paisa: number;
  approved_payment_id: string | null;
  created_at: string;
  guardian_id: string;
  guardian_name: string;
  history?: Array<SubmissionReviewHistoryOut>;
  id: string;
  notes: string | null;
  payment_date: string;
  payment_method: string;
  possible_duplicate?: boolean;
  proof_file_id: string | null;
  proof_filename?: string | null;
  receiving_account_id: string | null;
  receiving_account_label?: string | null;
  rejection_reason: string | null;
  review_notes: string | null;
  reviewed_at: string | null;
  school_id: string;
  status: string;
  superseded_by_id: string | null;
  transaction_reference: string | null;
}

export interface PaymentVerificationQueueOut {
  items: Array<PaymentSubmissionOut>;
  summary: VerificationQueueSummaryOut;
}

export interface PayrollApproveRequest {
  reviewed_revision?: string | null;
}

export interface PayrollPostRequest {
  financial_account_id?: string | null;
  paid_on?: string | null;
  reviewed_revision?: string | null;
}

export interface PayrollPrepareRequest {
  period_key: string;
}

export interface PayrollReopenRequest {
  reason: string;
}

export interface PayrollRunOut {
  approved_at?: string | null;
  cashbook_paisa?: number;
  created_at: string;
  id: string;
  legacy_entries?: Array<LegacySalaryEntry>;
  legacy_review_required?: boolean;
  missing_staff_ids?: Array<string>;
  needs_recalculation?: boolean;
  outstanding_paisa?: number;
  paid_paisa?: number;
  payment_status?: string;
  payslips?: Array<PayslipOut>;
  period_key: string;
  posted_at: string | null;
  revision?: string | null;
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
  outstanding_paisa?: number;
  paid_paisa?: number;
  payment_status?: string;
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

export interface PendingWriteOff {
  approval_pending?: true;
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
  admission_no?: string;
  authorized_person_name: string;
  class_name?: string;
  expires_at: string;
  id: string;
  relationship: string;
  section_name?: string;
  status: string;
  student_id: string;
  student_name?: string;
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

export interface PlanComparisonResponse {
  added_modules: Array<string>;
  blocking_reasons: Array<string>;
  campus_limit_ok: boolean;
  can_apply_immediately: boolean;
  current_campuses: number;
  current_period_end: string | null;
  current_plan: PlanSummary;
  current_status: string;
  current_students: number;
  default_effective_mode: "immediate" | "period_end";
  direction: "upgrade" | "downgrade" | "lateral";
  monthly_price_diff_paisa: number;
  removed_modules: Array<string>;
  retained_modules: Array<string>;
  school_disabled_modules: Array<string>;
  school_id: string;
  school_name: string;
  student_limit_ok: boolean;
  subscription_id: string;
  target_plan: PlanSummary;
  trial_ends_on: string | null;
  warnings: Array<string>;
}

export interface PlanCreateRequest {
  annual_price_paisa?: number | null;
  code: string;
  description?: string | null;
  display_order?: number;
  included_modules?: Array<string>;
  max_campuses: number;
  max_students: number;
  monthly_price_paisa: number;
  name: string;
  trial_days?: number;
}

export interface PlanImpactPreview {
  added_modules: Array<string>;
  affected_schools: number;
  campus_limit_diff: number;
  monthly_price_diff_paisa: number;
  plan_code: string;
  plan_id: string;
  removed_modules: Array<string>;
  student_limit_diff: number;
}

export interface PlanSummary {
  annual_price_paisa?: number | null;
  code: string;
  description?: string | null;
  display_order?: number;
  id: string;
  included_modules: Array<string>;
  is_active: boolean;
  max_campuses: number;
  max_students: number;
  monthly_price_paisa: number;
  name: string;
  trial_days?: number;
  version?: number;
}

export interface PlanUpdateRequest {
  annual_price_paisa?: number | null;
  description?: string | null;
  display_order?: number | null;
  included_modules?: Array<string> | null;
  is_active?: boolean | null;
  max_campuses?: number | null;
  max_students?: number | null;
  monthly_price_paisa?: number | null;
  name?: string | null;
  reason: string;
  trial_days?: number | null;
}

export interface PlanVersionSummary {
  annual_price_paisa: number | null;
  change_reason: string | null;
  created_at: string;
  id: string;
  included_modules: Array<string>;
  max_campuses: number;
  max_students: number;
  monthly_price_paisa: number;
  name: string;
  plan_id: string;
  trial_days: number;
  version: number;
}

export interface PlatformAnalyticsSummary {
  activations_count: number;
  active_customers: number;
  arr_paisa: number;
  cancellations_count: number;
  cancelled_subscriptions: number;
  collected_total_paisa: number;
  downgrades_count: number;
  expired_subscriptions: number;
  invoiced_total_paisa: number;
  mrr_paisa: number;
  outstanding_total_paisa: number;
  plan_distribution: Array<Record<string, unknown>>;
  suspended_subscriptions: number;
  total_schools: number;
  trial_customers: number;
  upgrades_count: number;
}

export interface PlatformExpiryPolicySummary {
  enforce_expiry: boolean;
  grace_period_days: number;
}

export interface PlatformExpiryPolicyUpdate {
  enforce_expiry: boolean;
  grace_period_days?: number;
}

export interface PlatformInvoiceSummary {
  amount_paisa: number;
  billing_cycle?: string | null;
  created_at: string;
  currency: string;
  discount_paisa?: number;
  due_date?: string | null;
  id: string;
  invoice_number: string;
  invoice_type?: string;
  notes?: string | null;
  original_amount_paisa?: number | null;
  outstanding_paisa?: number;
  paid_amount_paisa?: number;
  period_end: string;
  period_start: string;
  plan_code_snapshot?: string | null;
  plan_name_snapshot?: string | null;
  school_id?: string | null;
  school_name?: string | null;
  status: string;
  subscription_id?: string | null;
}

export interface PlatformPaymentCreateRequest {
  amount_paisa: number;
  invoice_id: string;
  payment_date?: string | null;
  payment_method?: "bank_transfer" | "cash" | "jazzcash" | "easypaisa" | "raast" | "cheque" | "other";
  payment_reference?: string | null;
  remarks?: string | null;
}

export interface PlatformPaymentReverseRequest {
  payment_date?: string | null;
  reason: string;
}

export interface PlatformPaymentSummary {
  amount_paisa: number;
  created_at: string;
  id: string;
  invoice_id: string;
  invoice_number?: string | null;
  is_reversal: boolean;
  payment_date: string;
  payment_method: string;
  payment_reference: string;
  recorded_by_user_id: string | null;
  remarks: string | null;
  reversed_payment_id: string | null;
  school_id: string;
  school_name?: string | null;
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
  billing_cycle?: string;
  campus_count?: number;
  current_period_end: string | null;
  current_period_start?: string | null;
  grace_period_ends_on?: string | null;
  max_campuses?: number;
  max_students?: number;
  name: string;
  outstanding_paisa?: number;
  owner_activation?: OwnerActivationResult | null;
  owner_activation_pending?: boolean;
  plan_code: string | null;
  plan_id?: string | null;
  plan_name?: string | null;
  school_id: string;
  slug: string;
  status: string;
  student_count?: number;
  subscription_id: string | null;
  subscription_status: string | null;
  subscription_version?: number;
  trial_ends_on: string | null;
}

export interface PlatformSchoolSummary {
  billing_cycle?: string;
  campus_count?: number;
  current_period_end: string | null;
  current_period_start?: string | null;
  grace_period_ends_on?: string | null;
  max_campuses?: number;
  max_students?: number;
  name: string;
  outstanding_paisa?: number;
  owner_activation_pending?: boolean;
  plan_code: string | null;
  plan_id?: string | null;
  plan_name?: string | null;
  school_id: string;
  slug: string;
  status: string;
  student_count?: number;
  subscription_id: string | null;
  subscription_status: string | null;
  subscription_version?: number;
  trial_ends_on: string | null;
}

export interface PlatformSubscriptionDashboardSummary {
  active_subscriptions: number;
  cancelled_subscriptions: number;
  expired_subscriptions: number;
  outstanding_saas_paisa: number;
  pending_upgrade_requests: number;
  suspended_schools: number;
  total_schools: number;
  trial_schools: number;
  trials_expiring_7d: number;
}

export interface PlatformSubscriptionUpdateRequest {
  current_period_end?: string | null;
  expected_version?: number | null;
  issue_invoice?: boolean;
  plan_code?: string | null;
  reason?: string | null;
  status?: "trial" | "active" | "suspended" | "cancelled" | null;
  trial_ends_on?: string | null;
}

export interface PlatformSubscriptionsPage {
  items: Array<PlatformSchoolSummary>;
  page: number;
  page_size: number;
  summary: PlatformSubscriptionDashboardSummary;
  total: number;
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
  active_students_count?: number;
  issued_documents_count: number;
  open_enquiries: number;
  pending_admissions: number;
  pending_guardian_verifications?: number;
}

export interface Reference {
  reference: string;
}

export interface RefundRequest {
  campus_id?: string | null;
  financial_account_id?: string | null;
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

export interface RenewSubscriptionRequest {
  billing_cycle?: "monthly" | "quarterly" | "half_yearly" | "yearly";
  discount_paisa?: number;
  expected_version?: number | null;
  generate_invoice?: boolean;
  reason?: string;
  remarks?: string | null;
}

export interface ReportColumnMeta {
  aggregatable?: boolean;
  col_type?: string;
  filterable?: boolean;
  groupable?: boolean;
  key: string;
  label: string;
  sortable?: boolean;
}

export interface ReportDatasetMeta {
  category: string;
  columns: Array<ReportColumnMeta>;
  default_columns: Array<string>;
  description: string;
  key: string;
  label: string;
  module_key?: string | null;
  required_permission: string;
}

export interface ReportFilter {
  field: string;
  op?: "eq" | "neq" | "contains" | "gt" | "lt" | "is_empty" | "is_not_empty";
  value?: unknown;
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

export interface ResumeSubscriptionRequest {
  expected_version?: number | null;
  notify_owner?: boolean;
  reason?: string;
}

export interface RetentionExecutionLogOut {
  bytes_recovered: number;
  candidates_count: number;
  category: string;
  cleaned_count: number;
  executed_at: string;
  executed_by_name?: string | null;
  failed_count: number;
  id: string;
  retention_days: number;
  skipped_count: number;
  summary_json: Record<string, unknown>;
  trigger_type: string;
}

export interface RetentionPolicySummary {
  category: string;
  description?: string | null;
  id: string;
  is_enabled?: boolean;
  name?: string | null;
  retention_days: number;
  school_id: string;
  updated_at: string;
}

export interface RetentionPolicyUpdateRequest {
  description?: string | null;
  is_enabled?: boolean;
  name?: string | null;
  retention_days: number;
}

export interface RetentionPreviewItemOut {
  category: string;
  created_at: string;
  id: string;
  label: string;
  reason: string;
  size_bytes: number;
}

export interface RetentionPreviewOut {
  candidates_count: number;
  category: string;
  protected_count: number;
  recoverable_bytes: number;
  retention_days: number;
  sample_candidates?: Array<RetentionPreviewItemOut>;
  skip_reasons: Record<string, unknown>;
}

export interface RevokeOtherSessionsResponse {
  revoked_count: number;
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

export interface RolloverCandidateOut {
  admission_no: string;
  class_name: string;
  full_name: string;
  roll_no: string;
  section_id: string;
  section_name: string;
  source_enrolment_id: string;
  student_id: string;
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

export interface RolloverSectionOut {
  campus_name?: string | null;
  class_name: string;
  code: string;
  id: string;
  name: string;
}

export interface RolloverYearOut {
  code: string;
  ends_on: string;
  id: string;
  is_current?: boolean;
  name: string;
  starts_on: string;
}

export interface RoomCreate {
  campus_id?: string | null;
  capacity?: number;
  name: string;
}

export interface RoomOut {
  campus_id?: string | null;
  capacity: number;
  id: string;
  name: string;
}

export interface SafeReportOut {
  column_labels?: Record<string, unknown>;
  column_types?: Record<string, unknown>;
  columns: Array<string>;
  dataset: string;
  generated_at?: string | null;
  groups?: Array<Record<string, unknown>>;
  label: string;
  page?: number;
  page_size?: number;
  rows: Array<Record<string, unknown>>;
  total_count?: number;
  totals?: Record<string, unknown>;
}

export interface SafeReportRequest {
  columns: Array<string>;
  dataset: string;
  filters?: Array<ReportFilter>;
  group_by?: string | null;
  page?: number;
  page_size?: number;
  sort_by?: string | null;
  sort_dir?: "asc" | "desc";
}

export interface SalariesPaidRequest {
  financial_account_id?: string | null;
  paid_on?: string | null;
}

export interface SalaryPaymentCreateRequest {
  amount_paisa: number;
  financial_account_id: string;
  notes?: string | null;
  payment_date: string;
  payment_method: "cash" | "bank_transfer" | "easypaisa" | "jazzcash" | "other";
  transaction_reference?: string | null;
}

export interface SalaryPaymentOut {
  account_name: string;
  amount_paisa: number;
  created_at: string;
  financial_account_id: string;
  id: string;
  notes: string | null;
  payment_date: string;
  payment_method: string;
  payroll_run_id: string;
  payslip_id: string;
  reference: string;
  school_id: string;
  staff_id: string;
  status: string;
  transaction_reference: string | null;
}

export interface SalaryPaymentReverseRequest {
  reason: string;
  reversal_date?: string | null;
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

export interface SavedReportCreate {
  category?: string;
  columns: Array<string>;
  dataset: string;
  description?: string | null;
  filters?: Array<ReportFilter>;
  group_by?: string | null;
  name: string;
  shared_role_codes?: Array<string>;
  shared_user_ids?: Array<string>;
  sort_by?: string | null;
  sort_dir?: "asc" | "desc";
  visibility?: "private" | "users" | "roles";
}

export interface SavedReportOut {
  category: string;
  columns_json: Array<string>;
  created_at: string;
  created_by_user_id: string;
  dataset: string;
  description: string | null;
  filters_json: Array<Record<string, unknown>>;
  group_by: string | null;
  id: string;
  name: string;
  shared_role_codes: Array<string>;
  shared_user_ids: Array<string>;
  sort_json: Record<string, unknown>;
  updated_at: string;
  visibility: string;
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

export interface ScheduledChangeSummary {
  applied_at: string | null;
  attempts: number;
  change_type: string;
  created_at: string;
  effective_date: string;
  id: string;
  last_error: string | null;
  reason: string;
  school_id: string;
  status: string;
  subscription_id: string;
  target_plan_code?: string | null;
}

export interface SchoolAssetCreate {
  asset_tag?: string | null;
  assigned_staff_id?: string | null;
  brand?: string | null;
  campus_id?: string | null;
  category?: string;
  condition?: "good" | "fair" | "damaged";
  department?: string | null;
  finance?: FinanceLinkInput;
  model?: string | null;
  name: string;
  notes?: string | null;
  purchase_cost_paisa?: number | null;
  purchase_date?: string | null;
  room_id?: string | null;
  serial_number?: string | null;
  supplier?: string | null;
  warranty_expiry?: string | null;
}

export interface SchoolAssetOut {
  asset_tag: string;
  assigned_staff_id?: string | null;
  assigned_staff_name?: string;
  brand?: string | null;
  campus_id?: string | null;
  cashbook_entry_id?: string | null;
  category?: string;
  condition?: string;
  department?: string | null;
  history?: Array<AssetHistoryOut>;
  id: string;
  maintenance_logs?: Array<AssetMaintenanceOut>;
  model?: string | null;
  name: string;
  notes?: string | null;
  payment_status?: string;
  purchase_cost_paisa?: number | null;
  purchase_date?: string | null;
  room_id?: string | null;
  room_name?: string;
  serial_number?: string | null;
  status: string;
  supplier?: string | null;
  warranty_expiry?: string | null;
}

export interface SchoolAssetReassignRequest {
  assigned_staff_id?: string | null;
  department?: string | null;
  reason?: string;
  return_to_store?: boolean;
  room_id?: string | null;
  status?: "active" | "in_repair" | "damaged" | "lost" | "retired" | "disposed" | null;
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
  current_period_end?: string | null;
  disabled_by_school?: Array<string>;
  enabled_modules: Array<string>;
  expiry_enforced?: boolean;
  grace_period_ends_on?: string | null;
  locale: string;
  menu_items: Array<MenuItemSummary>;
  permissions: Array<string>;
  plan_code?: string;
  plan_modules?: Array<string>;
  roles: Array<string>;
  school_id: string;
  school_name: string;
  school_permissions?: Array<string>;
  school_slug: string;
  subscription_status: string;
  trial_ends_on?: string | null;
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
  role_names: Array<string>;
  roles: Array<string>;
  school_id: string;
  school_name: string;
  school_slug: string;
}

export interface SchoolPaymentAccountCreate {
  account_number?: string | null;
  account_title: string;
  bank_name?: string | null;
  campus_id?: string | null;
  iban?: string | null;
  instructions_en?: string | null;
  instructions_ur?: string | null;
  is_active?: boolean;
  is_default?: boolean;
  label: string;
  method_type: "bank_transfer" | "bank_deposit" | "jazzcash" | "easypaisa" | "raast" | "other";
  mobile_number?: string | null;
}

export interface SchoolPaymentAccountOut {
  account_number: string | null;
  account_title: string;
  bank_name: string | null;
  campus_id: string | null;
  created_at: string;
  iban: string | null;
  id: string;
  instructions_en: string | null;
  instructions_ur: string | null;
  is_active: boolean;
  is_default: boolean;
  label: string;
  method_type: string;
  mobile_number: string | null;
  qr_file_id: string | null;
  school_id: string;
}

export interface SchoolPaymentAccountUpdate {
  account_number?: string | null;
  account_title?: string | null;
  bank_name?: string | null;
  campus_id?: string | null;
  iban?: string | null;
  instructions_en?: string | null;
  instructions_ur?: string | null;
  is_active?: boolean | null;
  is_default?: boolean | null;
  label?: string | null;
  mobile_number?: string | null;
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
  available_plans?: Array<PlanSummary>;
  billing_cycle?: string;
  campus_count?: number;
  current_period_end: string | null;
  current_period_start?: string | null;
  disabled_by_school?: Array<string>;
  enabled_modules: Array<string>;
  grace_period_ends_on?: string | null;
  invoices: Array<PlatformInvoiceSummary>;
  max_campuses: number;
  max_students: number;
  payments?: Array<PlatformPaymentSummary>;
  pending_requests?: Array<SubscriptionChangeRequestSummary>;
  plan_code: string;
  plan_modules: Array<string>;
  plan_name: string;
  school_id: string;
  school_name?: string | null;
  student_count?: number;
  subscription_id?: string | null;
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

export interface StaffInvitationAcceptRequest {
  password: string;
  token: string;
}

export interface StaffInvitationAcceptResponse {
  login_identifier: string;
  role_code: string;
  school_id: string;
  school_name: string;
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
  email_sent: boolean;
  invitation: StaffInvitationSummary;
  invite_url?: string | null;
}

export interface StaffInvitationPreview {
  full_name: string;
  has_account: boolean;
  login_identifier: string;
  role_name: string;
  school_name: string;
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

export interface StaffInvitationTokenRequest {
  token: string;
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

export interface StockAdjustmentCreate {
  counted_qty: number | string;
  item_id: string;
  reason: string;
  remarks?: string | null;
  room_id: string;
}

export interface StockAdjustmentDecide {
  decision: "approved" | "rejected";
  decision_note: string;
}

export interface StockAdjustmentOut {
  counted_qty: string;
  created_at: string;
  decided_at?: string | null;
  decided_by_name?: string | null;
  decision_note?: string | null;
  difference_qty: string;
  id: string;
  item_id: string;
  item_name?: string;
  reason: string;
  recorded_qty: string;
  remarks?: string | null;
  requested_by_name?: string;
  room_id: string;
  room_name?: string;
  status: string;
  unit?: string;
}

export interface StockDashboardOut {
  low_stock_items: number;
  out_of_stock_items: number;
  pending_adjustments_count: number;
  pending_supply_requests_count: number;
  recent_consumption_count: number;
  recent_receipts_count: number;
  recent_transfers_count: number;
  total_items: number;
}

export interface StockInRequest {
  finance?: FinanceLinkInput;
  item_id: string;
  notes?: string;
  quantity: number | string;
  reference_no?: string | null;
  room_id: string;
  source_type: "purchase" | "donation" | "opening_balance" | "returned_unused" | "approved_correction";
  supplier?: string | null;
  transaction_date?: string | null;
  unit_cost_paisa?: number | null;
}

export interface StockItemCreate {
  campus_id?: string | null;
  category: string;
  description?: string | null;
  initial_quantity: number | string;
  item_code?: string | null;
  min_stock_level?: number | string;
  name: string;
  room_id: string;
  unit?: "pieces" | "boxes" | "packets" | "reams" | "kilograms" | "litres";
  unit_cost_paisa?: number | null;
}

export interface StockItemOut {
  campus_id?: string | null;
  category: string;
  description?: string | null;
  id: string;
  item_code?: string | null;
  min_stock_level?: string;
  name: string;
  room_balances?: Array<StockRoomBalanceOut>;
  status?: string;
  stock_status?: string;
  total_quantity: string;
  unit?: string;
  unit_cost_paisa?: number | null;
}

export interface StockItemUpdate {
  category?: string | null;
  description?: string | null;
  min_stock_level?: number | string | null;
  name?: string | null;
  status?: "active" | "archived" | null;
  unit?: "pieces" | "boxes" | "packets" | "reams" | "kilograms" | "litres" | null;
  unit_cost_paisa?: number | null;
}

export interface StockMovementOut {
  approved_by_name?: string | null;
  cashbook_entry_id?: string | null;
  created_at: string;
  from_room_id?: string | null;
  from_room_name?: string;
  id: string;
  item_id: string;
  item_name?: string;
  movement_type: string;
  new_balance?: string | null;
  payment_status?: string;
  performed_by_name?: string;
  previous_balance?: string | null;
  quantity: string;
  reason: string;
  reference_no?: string | null;
  reversed_movement_id?: string | null;
  source_type?: string | null;
  supplier?: string | null;
  to_room_id?: string | null;
  to_room_name?: string;
  transaction_date?: string | null;
  unit?: string;
  unit_cost_paisa?: number | null;
}

export interface StockOutRequest {
  department_or_class?: string | null;
  item_id: string;
  notes: string;
  quantity: number | string;
  reason_type: "consumption" | "issued_classroom" | "issued_staff" | "damage" | "loss" | "disposal";
  recipient_staff_id?: string | null;
  room_id: string;
  transaction_date?: string | null;
}

export interface StockRoomBalanceOut {
  campus_id?: string | null;
  campus_name?: string;
  is_low_stock?: boolean;
  min_stock_level?: string | null;
  quantity: string;
  room_id: string;
  room_name: string;
}

export interface StockTransferRequest {
  from_room_id: string;
  item_id: string;
  quantity: number | string;
  reason: string;
  to_room_id: string;
  transaction_date?: string | null;
}

export interface StorageBucketStat {
  bytes: number;
  count: number;
  key: string;
  label: string;
}

export interface StorageConsistencyIssueOut {
  actual_bytes?: number | null;
  bucket: string;
  expected_bytes?: number | null;
  file_id?: string | null;
  kind: string;
  storage_key: string;
}

export interface StoredFileDetail {
  archive_reason?: string | null;
  archived_at?: string | null;
  campus_id?: string | null;
  campus_name?: string | null;
  can_delete?: boolean;
  category?: string;
  classification?: string;
  cleanup_status?: string;
  created_at: string;
  delete_blocked_reason?: string | null;
  dependencies?: Array<FileDependencyOut>;
  description?: string | null;
  detected_content_type: string;
  display_name?: string | null;
  document_date?: string | null;
  id: string;
  malware_scan_engine?: string | null;
  malware_scan_status?: string;
  malware_scanned_at?: string | null;
  original_filename: string;
  rejection_reason: string | null;
  scan_status: string;
  school_id: string;
  sha256_hex: string;
  size_bytes: number;
  source_module?: string;
  updated_at?: string | null;
  uploaded_by_name?: string | null;
}

export interface StoredFilePage {
  items: Array<StoredFileSummary>;
  page: number;
  page_size: number;
  total: number;
}

export interface StoredFileSummary {
  archive_reason?: string | null;
  archived_at?: string | null;
  campus_id?: string | null;
  campus_name?: string | null;
  category?: string;
  classification?: string;
  cleanup_status?: string;
  created_at: string;
  description?: string | null;
  detected_content_type: string;
  display_name?: string | null;
  document_date?: string | null;
  id: string;
  malware_scan_engine?: string | null;
  malware_scan_status?: string;
  malware_scanned_at?: string | null;
  original_filename: string;
  rejection_reason: string | null;
  scan_status: string;
  school_id: string;
  sha256_hex: string;
  size_bytes: number;
  source_module?: string;
  updated_at?: string | null;
  uploaded_by_name?: string | null;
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

export interface SubjectPerformancePointOut {
  average_percentage: number | null;
  pass_percentage: number | null;
  subject_name: string;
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

export interface SubmissionAllocationInput {
  amount_paisa: number;
  invoice_id: string;
  student_id: string;
}

export interface SubmissionAllocationOut {
  amount_paisa: number;
  id: string;
  invoice_id: string;
  invoice_number: string;
  period_key: string;
  student_id: string;
  student_name: string;
}

export interface SubmissionApproveRequest {
  campus_id?: string | null;
  notes?: string | null;
}

export interface SubmissionRejectRequest {
  notes?: string | null;
  reason: string;
}

export interface SubmissionReviewHistoryOut {
  action: string;
  created_at: string;
  id: string;
  notes: string | null;
  reason: string | null;
}

export interface SubmittedRegisterSummary {
  counts: Record<string, unknown>;
  register_id: string;
  section_id: string;
  section_name: string;
  state: string;
  version: number;
}

export interface SubscriptionChangeHistoryPage {
  items: Array<SubscriptionChangeSummary>;
  page: number;
  page_size: number;
  total: number;
}

export interface SubscriptionChangeRequestAdminAction {
  admin_notes?: string | null;
  billing_method?: "no_invoice" | "full_invoice" | "next_renewal";
  effective_date?: string | null;
  effective_mode?: "immediate" | "period_end";
  info_request_message?: string | null;
  keep_current_status?: boolean;
}

export interface SubscriptionChangeRequestCreate {
  owner_remarks?: string | null;
  preferred_effective_date?: string | null;
  reason: string;
  requested_plan_code: string;
}

export interface SubscriptionChangeRequestOwnerResponse {
  owner_response: string;
}

export interface SubscriptionChangeRequestSummary {
  admin_notes: string | null;
  applied_at: string | null;
  created_at: string;
  current_campuses?: number;
  current_plan_code: string;
  current_plan_name: string;
  current_students?: number;
  id: string;
  info_request_message: string | null;
  monthly_price_diff_paisa?: number;
  owner_remarks: string | null;
  owner_response: string | null;
  preferred_effective_date: string | null;
  reason: string;
  request_type: string;
  requested_by_user_id: string | null;
  requested_plan_code: string;
  requested_plan_name: string;
  reviewed_at: string | null;
  reviewed_by_user_id: string | null;
  scheduled_change_id: string | null;
  school_id: string;
  school_name?: string | null;
  status: string;
  subscription_id: string;
  target_max_campuses?: number;
  target_max_students?: number;
  updated_at: string;
}

export interface SubscriptionChangeSummary {
  action_type: string;
  created_at: string;
  effective_date: string;
  id: string;
  invoice_id: string | null;
  metadata_json?: Record<string, unknown>;
  new_period_end: string | null;
  new_period_start: string | null;
  new_plan_code: string | null;
  new_status: string | null;
  new_trial_ends_on: string | null;
  operator_name?: string | null;
  operator_user_id: string | null;
  previous_period_end: string | null;
  previous_period_start: string | null;
  previous_plan_code: string | null;
  previous_status: string | null;
  previous_trial_ends_on: string | null;
  reason: string;
  request_id: string | null;
  school_id: string;
  school_name?: string | null;
  subscription_id: string;
}

export interface SupplyCatalogueItemOut {
  category?: string;
  id: string;
  item_code?: string | null;
  name: string;
  unit?: string;
}

export interface SupplyFulfilItemIn {
  quantity: number | string;
  request_item_id: string;
  room_id: string;
}

export interface SupplyFulfilmentOut {
  id: string;
  issued_at: string;
  issued_by_name?: string;
  item_name?: string;
  notes?: string | null;
  quantity: string;
  request_item_id: string;
  room_id: string;
  room_name?: string;
}

export interface SupplyRequestCreate {
  campus_id?: string | null;
  department_or_class: string;
  items: Array<SupplyRequestItemIn>;
  purpose: string;
  remarks?: string | null;
  required_date: string;
  submit?: boolean;
}

export interface SupplyRequestFulfilIn {
  items: Array<SupplyFulfilItemIn>;
  notes?: string | null;
}

export interface SupplyRequestItemIn {
  item_id: string;
  requested_qty: number | string;
}

export interface SupplyRequestItemOut {
  id: string;
  issued_qty: string;
  item_id: string;
  item_name?: string;
  remaining_qty: string;
  requested_qty: string;
  unit?: string;
}

export interface SupplyRequestOut {
  created_at: string;
  department_or_class: string;
  fulfilments?: Array<SupplyFulfilmentOut>;
  id: string;
  items?: Array<SupplyRequestItemOut>;
  purpose: string;
  remarks?: string | null;
  requester_name?: string;
  requester_user_id: string;
  required_date: string;
  review_note?: string | null;
  reviewed_at?: string | null;
  reviewed_by_name?: string | null;
  status: string;
}

export interface SupplyRequestReviewIn {
  decision: "approved" | "rejected";
  review_note: string;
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

export interface SupportFlagScanOut {
  created_count: number;
  skipped_duplicates: number;
}

export interface SupportFlagStudentOptionOut {
  admission_no: string;
  class_name: string;
  section_id: string;
  section_name: string;
  student_id: string;
  student_name: string;
}

export interface SupportFlagThresholdsOut {
  falling_scores_drop_pct: number;
  flag_consistently_low?: boolean;
  flag_failed_result?: boolean;
  flag_failed_subjects?: boolean;
  low_score_count?: number;
  low_score_pct?: number;
  repeated_absences_days: number;
  unfinished_work_count: number;
  version?: number;
}

export interface SupportFlagThresholdsUpdate {
  falling_scores_drop_pct: number;
  flag_consistently_low?: boolean;
  flag_failed_result?: boolean;
  flag_failed_subjects?: boolean;
  low_score_count?: number;
  low_score_pct?: number;
  repeated_absences_days: number;
  unfinished_work_count: number;
}

export interface SuspendSubscriptionRequest {
  effective_date?: string | null;
  expected_version?: number | null;
  notify_owner?: boolean;
  reason: string;
  reason_category?: "outstanding_payment" | "school_request" | "temporary_closure" | "administrative_review" | "other";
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

export interface TeacherAttentionStudentOut {
  class_name: string;
  reason_type: string;
  roll_no: string | null;
  section_name: string;
  student_id: string;
  student_name: string;
  summary: string;
}

export interface TeacherCapabilitiesOut {
  can_apply_leave: boolean;
  can_mark_attendance: boolean;
  can_view_calendar: boolean;
  can_view_exams: boolean;
  can_view_messages: boolean;
  can_view_payslips: boolean;
  can_view_planning: boolean;
  can_view_students: boolean;
  can_view_timetable: boolean;
}

export interface TeacherChartsOut {
  homework_breakdown: HomeworkChartBreakdownOut;
  subject_performance: Array<SubjectPerformancePointOut>;
  weekly_attendance_trend: Array<AttendanceTrendPointOut>;
}

export interface TeacherClassPerformanceOut {
  assessment_completion_percentage: number | null;
  average_percentage: number | null;
  class_name: string;
  pass_percentage: number | null;
  section_id: string;
  section_name: string;
  subject_name: string;
}

export interface TeacherCommunicationsOut {
  pending_circulars_count: number;
  recent_messages: Array<TeacherMessageItemOut>;
  unread_messages_count: number;
  upcoming_events: Array<TeacherEventItemOut>;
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

export interface TeacherDashboardOut {
  attention_students: Array<TeacherAttentionStudentOut>;
  capabilities: TeacherCapabilitiesOut;
  charts: TeacherChartsOut;
  class_performance: Array<TeacherClassPerformanceOut>;
  communications: TeacherCommunicationsOut;
  exams: TeacherExamsSummaryOut;
  header: TeacherHeaderOut;
  homework: TeacherHomeworkSummaryOut;
  leave_summary: TeacherLeaveSummaryOut;
  overview: TeacherOverviewOut;
  payslip: TeacherPayslipSummaryOut;
  personal_attendance: TeacherPersonalAttendanceOut;
  student_attendance: TeacherStudentAttendanceOut;
  substitutions: Array<TeacherSubstitutionItemOut>;
  timetable: TeacherTimetableSummaryOut;
}

export interface TeacherEventItemOut {
  ends_at: string | null;
  ends_on: string;
  event_type: string;
  id: string;
  place_label: string;
  starts_at: string | null;
  starts_on: string;
  title: string;
}

export interface TeacherExamItemOut {
  assessment_id: string;
  assessment_type: string;
  class_name: string;
  entered_count: number;
  exam_date: string;
  exam_session_name: string;
  marks_status: string;
  section_name: string;
  session_status: string;
  subject_name: string;
  title: string;
  total_marks: number;
  total_students: number;
}

export interface TeacherExamsSummaryOut {
  items: Array<TeacherExamItemOut>;
  pending_marks_entry_count: number;
  published_results_count: number;
  submitted_marks_count: number;
  upcoming_assessments_count: number;
}

export interface TeacherHeaderOut {
  academic_session: string | null;
  campuses: Array<string>;
  current_time_iso: string;
  day_name: string;
  designation: string | null;
  has_staff_profile: boolean;
  is_holiday_today: boolean;
  on_approved_leave_today: boolean;
  role_labels: Array<string>;
  school_name: string;
  teacher_name: string;
  timezone: string;
  today: string;
}

export interface TeacherHomeworkItemOut {
  class_name: string;
  completed_count: number;
  due_date: string;
  id: string;
  outstanding_count: number;
  section_name: string;
  starts_on: string | null;
  status: string;
  subject_name: string | null;
  title: string;
  total_count: number;
  unreviewed_count: number;
}

export interface TeacherHomeworkSummaryOut {
  assigned_today: number;
  completion_percentage: number | null;
  due_today: number;
  missing_count: number;
  pending_reviews: number;
  recent_items: Array<TeacherHomeworkItemOut>;
  submitted_count: number;
  total_active: number;
  upcoming_deadlines: number;
}

export interface TeacherLeaveBalanceItemOut {
  allocated_days: number;
  leave_type: string;
  remaining_days: number;
  used_days: number;
}

export interface TeacherLeaveSummaryOut {
  approved_count: number;
  balances: Array<TeacherLeaveBalanceItemOut>;
  pending_count: number;
  rejected_count: number;
  upcoming_approved: Array<TeacherLeaveUpcomingItemOut>;
}

export interface TeacherLeaveUpcomingItemOut {
  days_count: number;
  end_date: string;
  id: string;
  leave_type: string;
  start_date: string;
}

export interface TeacherMessageItemOut {
  created_at: string;
  id: string;
  is_read: boolean;
  preview: string;
  title: string;
}

export interface TeacherOverviewOut {
  assigned_classes_count: number;
  assigned_students_count: number;
  assigned_subjects_count: number;
  classes_awaiting_attendance: number;
  pending_homework_reviews: number;
  pending_marks_entry: number;
  today_periods_count: number;
  unread_messages_count: number;
}

export interface TeacherPayslipSummaryOut {
  is_available: boolean;
  latest_period: string | null;
  status: string | null;
}

export interface TeacherPersonalAttendanceOut {
  check_in_at: string | null;
  monthly_absent: number;
  monthly_late: number;
  monthly_on_leave: number;
  monthly_percentage: number | null;
  monthly_present: number;
  today_status: string;
}

export interface TeacherSectionAttendanceOut {
  absent: number;
  attendance_percentage: number | null;
  campus_name: string;
  class_name: string;
  half_day: number;
  is_school_day: boolean;
  late: number;
  on_leave: number;
  present: number;
  register_state: string;
  section_id: string;
  section_name: string;
  slot_states?: Record<string, unknown>;
  total_students: number;
  unmarked: number;
}

export interface TeacherStudentAttendanceOut {
  absent: number;
  attendance_percentage: number | null;
  half_day: number;
  late: number;
  on_leave: number;
  pending_registers: number;
  present: number;
  sections: Array<TeacherSectionAttendanceOut>;
  submitted_registers: number;
  total_eligible: number;
}

export interface TeacherSubstitutionItemOut {
  absent_teacher_name: string | null;
  class_name: string;
  cover_date: string;
  ends_at: string;
  id: string;
  period_label: string;
  room_name: string | null;
  section_name: string;
  starts_at: string;
  subject_name: string;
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

export interface TeacherTimetablePeriodOut {
  absent_teacher_name: string | null;
  campus_name: string;
  class_name: string;
  ends_at: string;
  is_next: boolean;
  is_substitute: boolean;
  period_code: string;
  period_label: string;
  room_name: string | null;
  section_name: string;
  slot_id: string;
  starts_at: string;
  status: string;
  subject_name: string;
}

export interface TeacherTimetableSummaryOut {
  is_school_day: boolean;
  periods: Array<TeacherTimetablePeriodOut>;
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
  delay_minutes?: number | null;
  delivery_status?: string;
  id?: string | null;
  message?: string;
  notified_student_ids?: Array<string>;
  recipient_guardian_count?: number;
  recipient_student_count?: number;
  route_id: string;
  sent_at?: string | null;
  skipped_count?: number;
}

export interface TransportDelayAlertRequest {
  delay_minutes?: number | null;
  idempotency_key?: string | null;
  message: string;
}

export interface TransportFeeRuleOptionOut {
  amount_paisa: number;
  frequency: string;
  id: string;
  name: string;
}

export interface TransportPrintRiderOut {
  admission_no: string;
  class_name: string;
  section_name: string;
  serial_no: number;
  stop_name: string;
  student_name: string;
}

export interface TransportRiderCreate {
  route_id: string;
  starts_on: string;
  stop_name: string;
  student_id: string;
}

export interface TransportRiderEndRequest {
  ends_on?: string | null;
  reason?: string | null;
}

export interface TransportRiderOut {
  admission_no?: string;
  class_name?: string;
  end_reason?: string | null;
  ends_on?: string | null;
  id: string;
  is_scheduled?: boolean;
  route_id: string;
  route_name?: string;
  section_name?: string;
  starts_on: string;
  status: string;
  stop_name: string;
  student_id: string;
  student_name?: string;
  transferred_to_route_id?: string | null;
  transferred_to_route_name?: string | null;
}

export interface TransportRiderStopUpdate {
  stop_name: string;
}

export interface TransportRiderTransferRequest {
  destination_route_id: string;
  effective_date?: string | null;
  new_stop_name: string;
  reason?: string | null;
}

export interface TransportRouteCreate {
  campus_id?: string | null;
  driver_name: string;
  fee_rule_id?: string | null;
  route_name: string;
  seating_capacity?: number | null;
  vehicle_no: string;
}

export interface TransportRouteOut {
  active_riders_count?: number;
  available_seats?: number | null;
  campus_id?: string | null;
  campus_name?: string;
  distinct_stops?: Array<string>;
  distinct_stops_count?: number;
  driver_name: string;
  fee_amount_paisa?: number | null;
  fee_rule_id?: string | null;
  fee_rule_name?: string | null;
  id: string;
  occupancy_percent?: number | null;
  route_name: string;
  scheduled_riders_count?: number;
  school_today?: string | null;
  seating_capacity?: number | null;
  status?: string;
  vehicle_no: string;
}

export interface TransportRoutePrintOut {
  driver_name: string;
  print_date: string;
  riders?: Array<TransportPrintRiderOut>;
  route_name: string;
  school_name: string;
  seating_capacity?: number | null;
  total_students: number;
  vehicle_no: string;
}

export interface TransportRouteStatusUpdate {
  reason?: string | null;
  status: "active" | "inactive";
}

export interface TransportRouteUpdate {
  campus_id?: string | null;
  clear_capacity?: boolean;
  clear_fee_rule?: boolean;
  driver_name?: string | null;
  fee_rule_id?: string | null;
  route_name?: string | null;
  seating_capacity?: number | null;
  vehicle_no?: string | null;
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

export interface UserProfileOut {
  avatar_url?: string | null;
  email?: string | null;
  email_verified?: boolean;
  full_name: string;
  has_avatar?: boolean;
  mfa_enabled?: boolean;
  phone?: string | null;
  phone_verified?: boolean;
  updated_at?: string | null;
  user_id: string;
}

export interface UserProfileUpdateRequest {
  full_name: string;
  phone?: string | null;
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

export interface VerificationQueueSummaryOut {
  approved_today_count: number;
  pending_amount_paisa: number;
  pending_count: number;
  possible_duplicates_count: number;
  rejected_today_count: number;
}

export interface VerificationRequestInput {
  channel: "email" | "phone";
}

export interface VerificationSection {
  campus: string;
  campus_id: string;
  class_id: string;
  class_name: string;
  section: string;
  section_id: string;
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
