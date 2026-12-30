import { apiRequest } from "../auth/api";

// --- Shared Lookups & Finance ---

export interface OperationRoom {
  id: string;
  name: string;
  campus_id: string | null;
  campus_name: string;
}

export interface OperationStudentOption {
  id: string;
  full_name: string;
  admission_no: string;
  class_name: string;
  section_id: string | null;
  section_name: string;
  campus_id: string | null;
}

export interface OperationStaffOption {
  id: string;
  full_name: string;
  employee_code: string | null;
  designation: string;
  campus_id: string | null;
}

export interface OperationFinancialAccount {
  id: string;
  name: string;
  account_type: string;
  available_balance_paisa: number;
}

export interface FinanceLinkInput {
  mode: "none" | "pending" | "new_payment" | "existing_entry";
  financial_account_id?: string | null;
  amount_paisa?: number | null;
  payment_date?: string | null;
  description?: string | null;
  reference?: string | null;
  existing_cashbook_entry_id?: string | null;
}

export function listOperationRooms(schoolId: string): Promise<OperationRoom[]> {
  return apiRequest(`/schools/${schoolId}/operations/lookups/rooms`);
}

export function searchOperationStudents(
  schoolId: string,
  q = "",
  limit = 50,
  offset = 0
): Promise<OperationStudentOption[]> {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return apiRequest(`/schools/${schoolId}/operations/lookups/students?${params.toString()}`);
}

export function searchOperationStaff(
  schoolId: string,
  q = "",
  limit = 50,
  offset = 0
): Promise<OperationStaffOption[]> {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return apiRequest(`/schools/${schoolId}/operations/lookups/staff?${params.toString()}`);
}

export interface OperationCashbookExpense {
  id: string;
  entry_date: string;
  category: string;
  amount_paisa: number;
  description: string;
  financial_account_id: string | null;
  financial_account_name: string;
}

export function listOperationFinancialAccounts(
  schoolId: string
): Promise<OperationFinancialAccount[]> {
  return apiRequest(`/schools/${schoolId}/operations/lookups/financial-accounts`);
}

export function listOperationCashbookExpenses(
  schoolId: string,
  q = ""
): Promise<OperationCashbookExpense[]> {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  const qs = params.toString();
  return apiRequest(`/schools/${schoolId}/operations/lookups/cashbook-expenses${qs ? `?${qs}` : ""}`);
}

// --- Library ---

export interface LibraryDashboard {
  total_titles: number;
  total_copies: number;
  available_copies: number;
  issued_copies: number;
  overdue_loans: number;
  lost_copies: number;
  damaged_copies: number;
}

export interface LibraryTitle {
  id: string;
  title: string;
  author: string;
  isbn: string | null;
  category: string;
  publisher: string | null;
  edition: string | null;
  publication_year: number | null;
  shelf_location: string | null;
  description: string | null;
  status: string;
  total_copies: number;
  available_copies: number;
  issued_copies: number;
}

export interface LibraryCopy {
  id: string;
  title_id: string;
  title: string;
  author: string;
  isbn: string | null;
  barcode: string;
  status: string;
  purchase_date: string | null;
  purchase_cost_paisa: number | null;
  room_id: string | null;
  room_name: string;
  shelf_location: string | null;
  condition: string;
  condition_notes: string | null;
}

export interface LibraryRenewalHistory {
  id: string;
  previous_due_on: string;
  new_due_on: string;
  renewed_by_name: string;
  reason: string;
  renewed_at: string;
}

export interface LibraryLoan {
  id: string;
  copy_id: string;
  title_id: string | null;
  book_title: string;
  barcode: string;
  borrower_type: "student" | "staff";
  borrower_id: string;
  borrower_name: string;
  borrower_identifier: string;
  class_name: string;
  section_name: string;
  issued_on: string;
  due_on: string;
  returned_at: string | null;
  status: string;
  days_overdue: number;
  issued_by_name: string;
  returned_by_name: string | null;
  return_condition: string | null;
  return_remarks: string | null;
  renewal_count: number;
  last_reminder_sent_at: string | null;
  renewals: LibraryRenewalHistory[];
}

export interface LibraryReminder {
  id: string;
  loan_id: string;
  recipient_type: string;
  recipient_label: string;
  channel: string;
  sent_by_name: string;
  sent_at: string;
  message_preview: string;
}

export interface LibrarySettings {
  default_loan_days: number;
  max_active_student_loans: number;
  max_active_staff_loans: number;
  max_renewals: number;
  overdue_reminders_enabled: boolean;
  overdue_fines_enabled: boolean;
  version: number;
}

export function getLibraryDashboard(schoolId: string): Promise<LibraryDashboard> {
  return apiRequest(`/schools/${schoolId}/operations/library/dashboard`);
}

export function getLibrarySettings(schoolId: string): Promise<LibrarySettings> {
  return apiRequest(`/schools/${schoolId}/operations/library/settings`);
}

export function updateLibrarySettings(
  schoolId: string,
  payload: Omit<LibrarySettings, "version">
): Promise<LibrarySettings> {
  return apiRequest(`/schools/${schoolId}/operations/library/settings`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function listLibraryTitles(
  schoolId: string,
  opts: { q?: string; status?: string; category?: string } = {}
): Promise<LibraryTitle[]> {
  const params = new URLSearchParams();
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.status) params.set("status", opts.status);
  if (opts.category) params.set("category", opts.category);
  return apiRequest(`/schools/${schoolId}/operations/library/titles?${params.toString()}`);
}

export function createLibraryTitle(
  schoolId: string,
  payload: {
    title: string;
    author: string;
    isbn?: string | null;
    category?: string;
    publisher?: string | null;
    edition?: string | null;
    publication_year?: number | null;
    shelf_location?: string | null;
    description?: string | null;
    confirm_duplicate?: boolean;
  }
): Promise<LibraryTitle> {
  return apiRequest(`/schools/${schoolId}/operations/library/titles`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateLibraryTitle(
  schoolId: string,
  titleId: string,
  payload: Partial<{
    title: string;
    author: string;
    isbn: string | null;
    category: string;
    publisher: string | null;
    edition: string | null;
    publication_year: number | null;
    shelf_location: string | null;
    description: string | null;
    status: "active" | "archived";
  }>
): Promise<LibraryTitle> {
  return apiRequest(`/schools/${schoolId}/operations/library/titles/${titleId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listLibraryCopies(
  schoolId: string,
  opts: { q?: string; status?: string; titleId?: string } = {}
): Promise<LibraryCopy[]> {
  const params = new URLSearchParams();
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.status) params.set("status", opts.status);
  if (opts.titleId) params.set("title_id", opts.titleId);
  return apiRequest(`/schools/${schoolId}/operations/library/copies?${params.toString()}`);
}

export function createLibraryCopiesBulk(
  schoolId: string,
  payload: {
    title_id: string;
    barcode?: string | null;
    quantity?: number;
    purchase_date?: string | null;
    purchase_cost_paisa?: number | null;
    room_id?: string | null;
    shelf_location?: string | null;
    condition?: "good" | "fair" | "damaged";
    condition_notes?: string | null;
  }
): Promise<LibraryCopy[]> {
  return apiRequest(`/schools/${schoolId}/operations/library/copies/bulk`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function recoverLibraryCopy(
  schoolId: string,
  copyId: string,
  payload: { action: "restore_available" | "retire"; condition: "good" | "fair" | "damaged"; notes: string }
): Promise<LibraryCopy> {
  return apiRequest(`/schools/${schoolId}/operations/library/copies/${copyId}/recover`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listLibraryLoans(
  schoolId: string,
  opts: {
    status?: string;
    borrowerType?: string;
    q?: string;
    overdueOnly?: boolean;
    dueTodayOnly?: boolean;
  } = {}
): Promise<LibraryLoan[]> {
  const params = new URLSearchParams();
  if (opts.status) params.set("status", opts.status);
  if (opts.borrowerType) params.set("borrower_type", opts.borrowerType);
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.overdueOnly) params.set("overdue_only", "true");
  if (opts.dueTodayOnly) params.set("due_today_only", "true");
  return apiRequest(`/schools/${schoolId}/operations/library/loans?${params.toString()}`);
}

export function issueLibraryLoan(
  schoolId: string,
  payload: {
    copy_id: string;
    borrower_type: "student" | "staff";
    borrower_id: string;
    issued_on?: string | null;
    due_on?: string | null;
  }
): Promise<LibraryLoan> {
  return apiRequest(`/schools/${schoolId}/operations/library/loans`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function returnLibraryLoan(
  schoolId: string,
  loanId: string,
  payload: { return_condition: "good" | "damaged"; remarks?: string | null }
): Promise<LibraryLoan> {
  return apiRequest(`/schools/${schoolId}/operations/library/loans/${loanId}/return`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function markLibraryLoanLost(
  schoolId: string,
  loanId: string,
  payload: { remarks: string; fine_amount_paisa?: number | null; financial_account_id?: string | null }
): Promise<LibraryLoan> {
  return apiRequest(`/schools/${schoolId}/operations/library/loans/${loanId}/lost`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function renewLibraryLoan(
  schoolId: string,
  loanId: string,
  payload: { new_due_on?: string | null; reason: string }
): Promise<LibraryLoan> {
  return apiRequest(`/schools/${schoolId}/operations/library/loans/${loanId}/renew`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function sendLibraryOverdueReminder(schoolId: string, loanId: string): Promise<LibraryReminder> {
  return apiRequest(`/schools/${schoolId}/operations/library/loans/${loanId}/remind`, {
    method: "POST",
  });
}

export function listLibraryReminders(schoolId: string): Promise<LibraryReminder[]> {
  return apiRequest(`/schools/${schoolId}/operations/library/reminders`);
}

// --- Stock & Inventory ---

export interface StockDashboard {
  total_items: number;
  low_stock_items: number;
  out_of_stock_items: number;
  recent_receipts_count: number;
  recent_consumption_count: number;
  recent_transfers_count: number;
  pending_adjustments_count: number;
  pending_supply_requests_count: number;
}

export interface StockRoomBalance {
  room_id: string;
  room_name: string;
  campus_id: string | null;
  campus_name: string;
  quantity: string;
  min_stock_level: string | null;
  is_low_stock: boolean;
}

export interface StockItem {
  id: string;
  item_code: string | null;
  category: string;
  name: string;
  unit: string;
  description: string | null;
  total_quantity: string;
  min_stock_level: string;
  unit_cost_paisa: number | null;
  campus_id: string | null;
  status: string;
  stock_status: "normal" | "low_stock" | "out_of_stock";
  room_balances: StockRoomBalance[];
}

export interface SupplyCatalogueItem {
  id: string;
  item_code: string | null;
  name: string;
  category: string;
  unit: string;
}

export interface StockMovement {
  id: string;
  reference_no: string | null;
  item_id: string;
  item_name: string;
  unit: string;
  movement_type: string;
  from_room_id: string | null;
  from_room_name: string;
  to_room_id: string | null;
  to_room_name: string;
  quantity: string;
  previous_balance: string | null;
  new_balance: string | null;
  transaction_date: string | null;
  source_type: string | null;
  supplier: string | null;
  unit_cost_paisa: number | null;
  performed_by_name: string;
  approved_by_name: string | null;
  cashbook_entry_id: string | null;
  payment_status?: string;
  reversed_movement_id: string | null;
  reason: string;
  created_at: string;
}

export interface StockAdjustment {
  id: string;
  item_id: string;
  item_name: string;
  unit: string;
  room_id: string;
  room_name: string;
  recorded_qty: string;
  counted_qty: string;
  difference_qty: string;
  reason: string;
  remarks: string | null;
  status: "pending" | "approved" | "rejected";
  requested_by_name: string;
  decided_by_name: string | null;
  decided_at: string | null;
  decision_note: string | null;
  created_at: string;
}

export interface SupplyRequestItem {
  id: string;
  item_id: string;
  item_name: string;
  unit: string;
  requested_qty: string;
  issued_qty: string;
  remaining_qty: string;
}

export interface SupplyFulfilment {
  id: string;
  request_item_id: string;
  item_name: string;
  room_id: string;
  room_name: string;
  quantity: string;
  issued_by_name: string;
  notes: string | null;
  issued_at: string;
}

export interface SupplyRequest {
  id: string;
  requester_user_id: string;
  requester_name: string;
  department_or_class: string;
  required_date: string;
  purpose: string;
  remarks: string | null;
  status: string;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  created_at: string;
  items: SupplyRequestItem[];
  fulfilments: SupplyFulfilment[];
}

export function getStockDashboard(schoolId: string): Promise<StockDashboard> {
  return apiRequest(`/schools/${schoolId}/operations/stock/dashboard`);
}

export function listSupplyCatalogue(
  schoolId: string,
  q = ""
): Promise<SupplyCatalogueItem[]> {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  const qs = params.toString();
  return apiRequest(`/schools/${schoolId}/operations/supply-requests/catalogue${qs ? `?${qs}` : ""}`);
}

export function listStockItems(
  schoolId: string,
  opts: { q?: string; category?: string; stockStatus?: string; status?: string } = {}
): Promise<StockItem[]> {
  const params = new URLSearchParams();
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.category) params.set("category", opts.category);
  if (opts.stockStatus) params.set("stock_status", opts.stockStatus);
  if (opts.status) params.set("status", opts.status);
  return apiRequest(`/schools/${schoolId}/operations/stock/items?${params.toString()}`);
}

export function createStockItem(
  schoolId: string,
  payload: {
    item_code?: string | null;
    category: string;
    name: string;
    unit: string;
    description?: string | null;
    min_stock_level: number;
    room_id: string;
    initial_quantity: number;
    unit_cost_paisa?: number | null;
  }
): Promise<StockItem> {
  return apiRequest(`/schools/${schoolId}/operations/stock/items`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function receiveStock(
  schoolId: string,
  payload: {
    item_id: string;
    room_id: string;
    quantity: number;
    transaction_date?: string | null;
    source_type: string;
    supplier?: string | null;
    unit_cost_paisa?: number | null;
    reference_no?: string | null;
    notes: string;
    finance: FinanceLinkInput;
  }
): Promise<StockMovement> {
  return submitOperation(`/schools/${schoolId}/operations/stock/in`, "POST", payload);
}

export function issueStockOut(
  schoolId: string,
  payload: {
    item_id: string;
    room_id: string;
    quantity: number;
    transaction_date?: string | null;
    reason_type: string;
    recipient_staff_id?: string | null;
    department_or_class?: string | null;
    notes: string;
  }
): Promise<StockMovement | { approval_pending: true }> {
  return apiRequest(`/schools/${schoolId}/operations/stock/out`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function transferStockBetweenRooms(
  schoolId: string,
  payload: {
    item_id: string;
    from_room_id: string;
    to_room_id: string;
    quantity: number;
    transaction_date?: string | null;
    reason: string;
  }
): Promise<StockMovement> {
  return apiRequest(`/schools/${schoolId}/operations/stock/transfers`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listStockMovements(
  schoolId: string,
  opts: { itemId?: string; roomId?: string; movementType?: string } = {}
): Promise<StockMovement[]> {
  const params = new URLSearchParams();
  if (opts.itemId) params.set("item_id", opts.itemId);
  if (opts.roomId) params.set("room_id", opts.roomId);
  if (opts.movementType) params.set("movement_type", opts.movementType);
  return apiRequest(`/schools/${schoolId}/operations/stock/movements?${params.toString()}`);
}

export function reverseStockMovement(
  schoolId: string,
  movementId: string,
  reason: string
): Promise<StockMovement> {
  return apiRequest(
    `/schools/${schoolId}/operations/stock/movements/${movementId}/reverse?reason=${encodeURIComponent(reason)}`,
    { method: "POST" }
  );
}

export function listStockAdjustments(schoolId: string, status = "all"): Promise<StockAdjustment[]> {
  return apiRequest(`/schools/${schoolId}/operations/stock/adjustments?status=${encodeURIComponent(status)}`);
}

export function createStockAdjustment(
  schoolId: string,
  payload: { item_id: string; room_id: string; counted_qty: number; reason: string; remarks?: string | null }
): Promise<StockAdjustment> {
  return apiRequest(`/schools/${schoolId}/operations/stock/adjustments`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function decideStockAdjustment(
  schoolId: string,
  adjustmentId: string,
  payload: { decision: "approved" | "rejected"; decision_note: string }
): Promise<StockAdjustment> {
  return apiRequest(`/schools/${schoolId}/operations/stock/adjustments/${adjustmentId}/decide`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listSupplyRequests(schoolId: string, status = "all"): Promise<SupplyRequest[]> {
  return apiRequest(`/schools/${schoolId}/operations/supply-requests?status=${encodeURIComponent(status)}`);
}

export function createSupplyRequest(
  schoolId: string,
  payload: {
    department_or_class: string;
    required_date: string;
    purpose: string;
    remarks?: string | null;
    items: { item_id: string; requested_qty: number }[];
  }
): Promise<SupplyRequest> {
  return apiRequest(`/schools/${schoolId}/operations/supply-requests`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function reviewSupplyRequest(
  schoolId: string,
  requestId: string,
  payload: { decision: "approved" | "rejected"; review_note: string }
): Promise<SupplyRequest> {
  return apiRequest(`/schools/${schoolId}/operations/supply-requests/${requestId}/review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fulfilSupplyRequest(
  schoolId: string,
  requestId: string,
  payload: { items: { request_item_id: string; room_id: string; quantity: number }[]; notes?: string | null }
): Promise<SupplyRequest> {
  return apiRequest(`/schools/${schoolId}/operations/supply-requests/${requestId}/fulfil`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// --- Assets ---

export interface AssetDashboard {
  total_assets: number;
  active_assets: number;
  assigned_assets: number;
  unassigned_assets: number;
  in_repair_assets: number;
  retired_assets: number;
  lost_assets: number;
  upcoming_warranty_expiries: number;
}

export interface AssetMaintenance {
  id: string;
  asset_id: string;
  issue: string;
  resolution: string | null;
  cost_paisa: number;
  actual_cost_paisa: number | null;
  estimated_cost_paisa: number | null;
  repair_provider: string | null;
  expected_completion_date: string | null;
  report_date: string | null;
  reported_by_name: string | null;
  status: "reported" | "under_repair" | "completed" | "cancelled";
  cashbook_entry_id: string | null;
  payment_status?: string;
  reported_at: string;
  repaired_at: string | null;
}

export interface AssetHistory {
  id: string;
  event_type: string;
  from_room_name: string | null;
  to_room_name: string | null;
  from_staff_name: string | null;
  to_staff_name: string | null;
  department: string | null;
  reason: string | null;
  actor_name: string;
  occurred_at: string;
}

export interface SchoolAsset {
  id: string;
  asset_tag: string;
  name: string;
  category: string;
  serial_number: string | null;
  brand: string | null;
  model: string | null;
  purchase_date: string | null;
  purchase_cost_paisa: number | null;
  supplier: string | null;
  warranty_expiry: string | null;
  campus_id: string | null;
  room_id: string | null;
  room_name: string;
  assigned_staff_id: string | null;
  assigned_staff_name: string;
  department: string | null;
  condition: string;
  status: string;
  notes: string | null;
  cashbook_entry_id: string | null;
  payment_status?: string;
  maintenance_logs: AssetMaintenance[];
  history: AssetHistory[];
}

export function getAssetDashboard(schoolId: string): Promise<AssetDashboard> {
  return apiRequest(`/schools/${schoolId}/operations/assets/dashboard`);
}

export function listSchoolAssets(
  schoolId: string,
  opts: { q?: string; category?: string; status?: string } = {}
): Promise<SchoolAsset[]> {
  const params = new URLSearchParams();
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.category) params.set("category", opts.category);
  if (opts.status) params.set("status", opts.status);
  return apiRequest(`/schools/${schoolId}/operations/assets?${params.toString()}`);
}

export function createSchoolAsset(
  schoolId: string,
  payload: {
    asset_tag?: string | null;
    name: string;
    category?: string;
    serial_number?: string | null;
    brand?: string | null;
    model?: string | null;
    purchase_date?: string | null;
    purchase_cost_paisa?: number | null;
    supplier?: string | null;
    warranty_expiry?: string | null;
    room_id?: string | null;
    assigned_staff_id?: string | null;
    department?: string | null;
    condition?: "good" | "fair" | "damaged";
    notes?: string | null;
    finance: FinanceLinkInput;
  }
): Promise<SchoolAsset> {
  return submitOperation(`/schools/${schoolId}/operations/assets`, "POST", payload);
}

export function reassignSchoolAsset(
  schoolId: string,
  assetId: string,
  payload: {
    room_id?: string | null;
    assigned_staff_id?: string | null;
    department?: string | null;
    reason: string;
    return_to_store?: boolean;
  }
): Promise<SchoolAsset> {
  return apiRequest(`/schools/${schoolId}/operations/assets/${assetId}/reassign`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function updateAssetLifecycle(
  schoolId: string,
  assetId: string,
  payload: { action: "mark_damaged" | "mark_lost" | "retire" | "dispose" | "recover"; reason: string }
): Promise<SchoolAsset | { approval_pending: true }> {
  return apiRequest(`/schools/${schoolId}/operations/assets/${assetId}/lifecycle`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function addAssetMaintenance(
  schoolId: string,
  assetId: string,
  payload: {
    issue: string;
    estimated_cost_paisa?: number | null;
    repair_provider?: string | null;
    expected_completion_date?: string | null;
    start_repair_now?: boolean;
  }
): Promise<AssetMaintenance> {
  return apiRequest(`/schools/${schoolId}/operations/assets/${assetId}/maintenance`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateAssetMaintenance(
  schoolId: string,
  logId: string,
  payload: {
    status: "under_repair" | "completed" | "cancelled";
    resolution?: string | null;
    actual_cost_paisa?: number | null;
    repair_provider?: string | null;
    finance: FinanceLinkInput;
  }
): Promise<AssetMaintenance> {
  return submitOperation(`/schools/${schoolId}/operations/assets/maintenance/${logId}`, "PATCH", payload);
}

// --- Pickup ---

export interface PickupGrant {
  id: string;
  student_id: string;
  student_name: string;
  admission_no: string;
  class_name: string;
  section_name: string;
  authorized_person_name: string;
  relationship: string;
  expires_at: string;
  status: string;
}

export function listPickupGrants(schoolId: string): Promise<PickupGrant[]> {
  return apiRequest(`/schools/${schoolId}/operations/pickup/grants`);
}

export interface OperationPayment {
  kind: "stock" | "asset" | "repair";
  id: string;
  label: string;
  amount_paisa: number | null;
  status: string;
}

export function listOperationPayments(schoolId: string) {
  return apiRequest<OperationPayment[]>(`/schools/${schoolId}/operations/payments`);
}

export function settleOperationPayment(schoolId: string, row: OperationPayment, payment: FinanceLinkInput) {
  return submitOperation<OperationPayment>(
    `/schools/${schoolId}/operations/payments/${row.kind}/${row.id}`, "POST", payment
  );
}

// Keep a retry token until the server confirms success. Never store financial data in browser storage.
const retries = new Map<string, string>();

async function submitOperation<T>(path: string, method: string, payload: object): Promise<T> {
  const body = JSON.stringify(payload);
  const submission = [path, method, body].join("\n");
  const key = retries.get(submission) ?? crypto.randomUUID();
  retries.set(submission, key);
  const result = await apiRequest<T>(path, { method, headers: { "Idempotency-Key": key }, body });
  if (retries.get(submission) === key) retries.delete(submission);
  return result;
}

// --- Transport v2 ---

export interface TransportRouteV2 {
  id: string;
  campus_id: string | null;
  campus_name: string;
  route_name: string;
  vehicle_no: string;
  driver_name: string;
  seating_capacity: number | null;
  status: "active" | "inactive";
  fee_rule_id: string | null;
  fee_rule_name: string | null;
  fee_amount_paisa: number | null;
  active_riders_count: number;
  scheduled_riders_count?: number;
  distinct_stops_count: number;
  distinct_stops?: string[];
  available_seats: number | null;
  occupancy_percent: number | null;
  school_today?: string | null;
}

export interface TransportRider {
  id: string;
  route_id: string;
  route_name: string;
  student_id: string;
  student_name: string;
  admission_no: string;
  class_name: string;
  section_name: string;
  stop_name: string;
  starts_on: string;
  ends_on: string | null;
  status: "active" | "ended";
  is_scheduled?: boolean;
  end_reason: string | null;
  transferred_to_route_id: string | null;
  transferred_to_route_name: string | null;
}

export interface TransportDelayAlert {
  id: string | null;
  route_id: string;
  delay_minutes: number | null;
  message: string;
  notified_student_ids: string[];
  recipient_student_count: number;
  recipient_guardian_count: number;
  skipped_count: number;
  delivery_status: string;
  sent_at: string | null;
}

export interface TransportRoutePrintData {
  school_name: string;
  route_name: string;
  vehicle_no: string;
  driver_name: string;
  print_date: string;
  total_students: number;
  seating_capacity: number | null;
  riders: {
    serial_no: number;
    student_name: string;
    admission_no: string;
    class_name: string;
    section_name: string;
    stop_name: string;
  }[];
}

export interface TransportFeeRuleOption {
  id: string;
  name: string;
  amount_paisa: number;
  frequency: string;
}

export interface FamilyChildTransport {
  student_id: string;
  student_name: string;
  route_id: string;
  route_name: string;
  vehicle_no: string;
  driver_name: string;
  stop_name: string;
  starts_on: string;
  recent_delay_alerts: {
    id: string;
    delay_minutes: number | null;
    message: string;
    sent_at: string;
  }[];
}

export function listTransportRoutesV2(
  schoolId: string,
  status: "active" | "inactive" | "all" = "active"
): Promise<TransportRouteV2[]> {
  return apiRequest(`/schools/${schoolId}/operations/transport/routes?status=${status}`);
}

export function listTransportFeeRules(schoolId: string): Promise<TransportFeeRuleOption[]> {
  return apiRequest(`/schools/${schoolId}/operations/transport/fee-rules`);
}

export function createTransportRouteV2(
  schoolId: string,
  payload: {
    route_name: string;
    vehicle_no: string;
    driver_name: string;
    campus_id?: string | null;
    seating_capacity?: number | null;
    fee_rule_id?: string | null;
  }
): Promise<TransportRouteV2> {
  return apiRequest(`/schools/${schoolId}/operations/transport/routes`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateTransportRoute(
  schoolId: string,
  routeId: string,
  payload: {
    route_name?: string;
    vehicle_no?: string;
    driver_name?: string;
    campus_id?: string | null;
    seating_capacity?: number | null;
    clear_capacity?: boolean;
    fee_rule_id?: string | null;
    clear_fee_rule?: boolean;
  }
): Promise<TransportRouteV2> {
  return apiRequest(`/schools/${schoolId}/operations/transport/routes/${routeId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function updateTransportRouteStatus(
  schoolId: string,
  routeId: string,
  payload: { status: "active" | "inactive"; reason?: string | null }
): Promise<TransportRouteV2> {
  return apiRequest(`/schools/${schoolId}/operations/transport/routes/${routeId}/status`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listTransportRouteRiders(
  schoolId: string,
  routeId: string,
  opts: { includeHistory?: boolean; q?: string; stop?: string; limit?: number; offset?: number } = {}
): Promise<TransportRider[]> {
  const params = new URLSearchParams();
  if (opts.includeHistory) params.set("include_history", "true");
  if (opts.q?.trim()) params.set("q", opts.q.trim());
  if (opts.stop?.trim()) params.set("stop", opts.stop.trim());
  if (opts.limit != null) params.set("limit", String(opts.limit));
  if (opts.offset != null) params.set("offset", String(opts.offset));
  const qs = params.toString();
  return apiRequest(`/schools/${schoolId}/operations/transport/routes/${routeId}/riders${qs ? `?${qs}` : ""}`);
}

export function assignTransportRiderV2(
  schoolId: string,
  payload: { route_id: string; student_id: string; stop_name: string; starts_on: string }
): Promise<TransportRider> {
  return apiRequest(`/schools/${schoolId}/operations/transport/riders`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateTransportRiderStop(
  schoolId: string,
  riderId: string,
  stop_name: string
): Promise<TransportRider> {
  return apiRequest(`/schools/${schoolId}/operations/transport/riders/${riderId}/stop`, {
    method: "PATCH",
    body: JSON.stringify({ stop_name }),
  });
}

export function transferTransportRider(
  schoolId: string,
  riderId: string,
  payload: {
    destination_route_id: string;
    new_stop_name: string;
    effective_date?: string | null;
    reason?: string | null;
  }
): Promise<TransportRider> {
  return apiRequest(`/schools/${schoolId}/operations/transport/riders/${riderId}/transfer`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function endTransportRiderV2(
  schoolId: string,
  riderId: string,
  payload: { ends_on?: string | null; reason?: string | null } = {}
): Promise<TransportRider> {
  return apiRequest(`/schools/${schoolId}/operations/transport/riders/${riderId}/end`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelScheduledTransportRider(
  schoolId: string,
  riderId: string,
  payload: { reason?: string | null } = {}
): Promise<TransportRider> {
  return apiRequest(`/schools/${schoolId}/operations/transport/riders/${riderId}/cancel`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function sendTransportDelayAlertV2(
  schoolId: string,
  routeId: string,
  payload: { delay_minutes?: number | null; message: string; idempotency_key?: string | null }
): Promise<TransportDelayAlert> {
  return apiRequest(`/schools/${schoolId}/operations/transport/routes/${routeId}/delay-alert`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listTransportDelayAlerts(
  schoolId: string,
  routeId: string
): Promise<TransportDelayAlert[]> {
  return apiRequest(`/schools/${schoolId}/operations/transport/routes/${routeId}/delay-alerts`);
}

export function getTransportRoutePrintData(
  schoolId: string,
  routeId: string
): Promise<TransportRoutePrintData> {
  return apiRequest(`/schools/${schoolId}/operations/transport/routes/${routeId}/print`);
}

export function getFamilyChildTransport(
  schoolId: string,
  studentId: string
): Promise<FamilyChildTransport | null> {
  return apiRequest(`/schools/${schoolId}/operations/transport/family/children/${studentId}`);
}
