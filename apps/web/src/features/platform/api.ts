import type {
  ActivateSubscriptionRequest,
  CancelSubscriptionRequest,
  ChangePlanRequest,
  ExtendTrialRequest,
  ModuleToggleRequest,
  ModuleToggleResponse,
  PlanComparisonResponse,
  PlanCreateRequest,
  PlanImpactPreview,
  PlanSummary,
  PlanUpdateRequest,
  PlanVersionSummary,
  PlatformAnalyticsSummary,
  PlatformExpiryPolicySummary,
  PlatformExpiryPolicyUpdate,
  PlatformInvoiceSummary,
  PlatformPaymentCreateRequest,
  PlatformPaymentReverseRequest,
  PlatformPaymentSummary,
  PlatformSchoolCreateRequest,
  PlatformSchoolCreateResponse,
  PlatformSchoolSummary,
  PlatformSubscriptionsPage,
  PlatformSubscriptionUpdateRequest,
  PlatformUsageSchoolRow,
  RenewSubscriptionRequest,
  ResumeSubscriptionRequest,
  ScheduledChangeSummary,
  SchoolSubscriptionResponse,
  SubscriptionChangeHistoryPage,
  SubscriptionChangeRequestAdminAction,
  SubscriptionChangeRequestCreate,
  SubscriptionChangeRequestSummary,
  SuspendSubscriptionRequest,
} from "../../generated/schema";
import { apiRequest } from "../auth/api";

export type {
  ModuleToggleResponse,
  PlanComparisonResponse,
  PlanImpactPreview,
  PlanSummary,
  PlanVersionSummary,
  PlatformAnalyticsSummary,
  PlatformExpiryPolicySummary,
  PlatformInvoiceSummary,
  PlatformPaymentSummary,
  PlatformSchoolSummary,
  PlatformSubscriptionsPage,
  PlatformUsageSchoolRow,
  ScheduledChangeSummary,
  SchoolSubscriptionResponse,
  SubscriptionChangeHistoryPage,
  SubscriptionChangeRequestSummary,
};

function withKey(key?: string): HeadersInit | undefined {
  return key ? { "Idempotency-Key": key } : undefined;
}

export function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function listPlatformPlans(includeInactive = true): Promise<PlanSummary[]> {
  return apiRequest<PlanSummary[]>(`/platform/plans?include_inactive=${includeInactive}`);
}

export function createPlatformPlan(payload: PlanCreateRequest): Promise<PlanSummary> {
  return apiRequest<PlanSummary>("/platform/plans", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function previewPlanImpact(
  planId: string,
  payload: PlanUpdateRequest
): Promise<PlanImpactPreview> {
  return apiRequest<PlanImpactPreview>(`/platform/plans/${planId}/impact-preview`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updatePlatformPlan(
  planId: string,
  payload: PlanUpdateRequest
): Promise<PlanSummary> {
  return apiRequest<PlanSummary>(`/platform/plans/${planId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listPlanVersions(planId: string): Promise<PlanVersionSummary[]> {
  return apiRequest<PlanVersionSummary[]>(`/platform/plans/${planId}/versions`);
}

export function listPlatformSchools(): Promise<PlatformSchoolSummary[]> {
  return apiRequest<PlatformSchoolSummary[]>("/platform/schools");
}

export function listPlatformSubscriptions(params: {
  q?: string;
  planCode?: string;
  status?: string;
  expiringWithinDays?: number | null;
  page?: number;
  pageSize?: number;
} = {}): Promise<PlatformSubscriptionsPage> {
  const qs = new URLSearchParams();
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.planCode && params.planCode !== "all") qs.set("plan_code", params.planCode);
  if (params.status && params.status !== "all") qs.set("status", params.status);
  if (params.expiringWithinDays !== null && params.expiringWithinDays !== undefined) {
    qs.set("expiring_within_days", String(params.expiringWithinDays));
  }
  qs.set("page", String(params.page ?? 1));
  qs.set("page_size", String(params.pageSize ?? 25));
  return apiRequest<PlatformSubscriptionsPage>(`/platform/subscriptions?${qs.toString()}`);
}

export function compareSubscriptionPlan(
  subscriptionId: string,
  targetPlanCode: string
): Promise<PlanComparisonResponse> {
  return apiRequest<PlanComparisonResponse>(
    `/platform/subscriptions/${subscriptionId}/compare?target_plan_code=${encodeURIComponent(targetPlanCode)}`
  );
}

export function changeSubscriptionPlan(
  subscriptionId: string,
  payload: ChangePlanRequest,
  idempotencyKey?: string
): Promise<PlatformSchoolSummary> {
  return apiRequest<PlatformSchoolSummary>(`/platform/subscriptions/${subscriptionId}/change-plan`, {
    method: "POST",
    headers: withKey(idempotencyKey),
    body: JSON.stringify(payload),
  });
}

export function extendSubscriptionTrial(
  subscriptionId: string,
  payload: ExtendTrialRequest,
  idempotencyKey?: string
): Promise<PlatformSchoolSummary> {
  return apiRequest<PlatformSchoolSummary>(`/platform/subscriptions/${subscriptionId}/extend-trial`, {
    method: "POST",
    headers: withKey(idempotencyKey),
    body: JSON.stringify(payload),
  });
}

export function activateSubscription(
  subscriptionId: string,
  payload: ActivateSubscriptionRequest,
  idempotencyKey?: string
): Promise<PlatformSchoolSummary> {
  return apiRequest<PlatformSchoolSummary>(`/platform/subscriptions/${subscriptionId}/activate`, {
    method: "POST",
    headers: withKey(idempotencyKey),
    body: JSON.stringify(payload),
  });
}

export function renewSubscription(
  subscriptionId: string,
  payload: RenewSubscriptionRequest,
  idempotencyKey?: string
): Promise<PlatformSchoolSummary> {
  return apiRequest<PlatformSchoolSummary>(`/platform/subscriptions/${subscriptionId}/renew`, {
    method: "POST",
    headers: withKey(idempotencyKey),
    body: JSON.stringify(payload),
  });
}

export function suspendSubscription(
  subscriptionId: string,
  payload: SuspendSubscriptionRequest
): Promise<PlatformSchoolSummary> {
  return apiRequest<PlatformSchoolSummary>(`/platform/subscriptions/${subscriptionId}/suspend`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function resumeSubscription(
  subscriptionId: string,
  payload: ResumeSubscriptionRequest
): Promise<PlatformSchoolSummary> {
  return apiRequest<PlatformSchoolSummary>(`/platform/subscriptions/${subscriptionId}/resume`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelSubscription(
  subscriptionId: string,
  payload: CancelSubscriptionRequest
): Promise<PlatformSchoolSummary> {
  return apiRequest<PlatformSchoolSummary>(`/platform/subscriptions/${subscriptionId}/cancel`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listSubscriptionHistory(params: {
  schoolId?: string;
  actionType?: string;
  page?: number;
  pageSize?: number;
} = {}): Promise<SubscriptionChangeHistoryPage> {
  const qs = new URLSearchParams();
  if (params.schoolId) qs.set("school_id", params.schoolId);
  if (params.actionType && params.actionType !== "all") qs.set("action_type", params.actionType);
  qs.set("page", String(params.page ?? 1));
  qs.set("page_size", String(params.pageSize ?? 25));
  return apiRequest<SubscriptionChangeHistoryPage>(`/platform/subscription-history?${qs.toString()}`);
}

export function listScheduledChanges(statusFilter = "all"): Promise<ScheduledChangeSummary[]> {
  return apiRequest<ScheduledChangeSummary[]>(
    `/platform/scheduled-changes?status=${encodeURIComponent(statusFilter)}`
  );
}

export function cancelScheduledChange(changeId: string): Promise<ScheduledChangeSummary> {
  return apiRequest<ScheduledChangeSummary>(`/platform/scheduled-changes/${changeId}/cancel`, {
    method: "POST",
  });
}

export function listPlatformSubscriptionRequests(
  statusFilter = "all"
): Promise<SubscriptionChangeRequestSummary[]> {
  return apiRequest<SubscriptionChangeRequestSummary[]>(
    `/platform/subscription-requests?status=${encodeURIComponent(statusFilter)}`
  );
}

export function actionPlatformSubscriptionRequest(
  requestId: string,
  action: "start_review" | "request_info" | "awaiting_payment" | "reject" | "approve" | "apply",
  payload: SubscriptionChangeRequestAdminAction
): Promise<SubscriptionChangeRequestSummary> {
  return apiRequest<SubscriptionChangeRequestSummary>(
    `/platform/subscription-requests/${requestId}/${action}`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function listPlatformInvoices(params: {
  schoolId?: string;
  status?: string;
} = {}): Promise<PlatformInvoiceSummary[]> {
  const qs = new URLSearchParams();
  if (params.schoolId) qs.set("school_id", params.schoolId);
  if (params.status && params.status !== "all") qs.set("status", params.status);
  return apiRequest<PlatformInvoiceSummary[]>(`/platform/invoices?${qs.toString()}`);
}

export function listPlatformPayments(schoolId?: string): Promise<PlatformPaymentSummary[]> {
  const qs = schoolId ? `?school_id=${encodeURIComponent(schoolId)}` : "";
  return apiRequest<PlatformPaymentSummary[]>(`/platform/payments${qs}`);
}

export function recordPlatformPayment(
  payload: PlatformPaymentCreateRequest,
  idempotencyKey?: string
): Promise<PlatformPaymentSummary> {
  return apiRequest<PlatformPaymentSummary>("/platform/payments", {
    method: "POST",
    headers: withKey(idempotencyKey),
    body: JSON.stringify(payload),
  });
}

export function reversePlatformPayment(
  paymentId: string,
  payload: PlatformPaymentReverseRequest
): Promise<PlatformPaymentSummary> {
  return apiRequest<PlatformPaymentSummary>(`/platform/payments/${paymentId}/reverse`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getPlatformExpiryPolicy(): Promise<PlatformExpiryPolicySummary> {
  return apiRequest<PlatformExpiryPolicySummary>("/platform/settings/expiry-policy");
}

export function updatePlatformExpiryPolicy(
  payload: PlatformExpiryPolicyUpdate
): Promise<PlatformExpiryPolicySummary> {
  return apiRequest<PlatformExpiryPolicySummary>("/platform/settings/expiry-policy", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function getPlatformAnalytics(): Promise<PlatformAnalyticsSummary> {
  return apiRequest<PlatformAnalyticsSummary>("/platform/analytics");
}

export function createPlatformSchool(
  payload: PlatformSchoolCreateRequest
): Promise<PlatformSchoolCreateResponse> {
  return apiRequest<PlatformSchoolCreateResponse>("/platform/schools", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updatePlatformSubscription(
  subscriptionId: string,
  payload: PlatformSubscriptionUpdateRequest
): Promise<PlatformSchoolSummary> {
  return apiRequest<PlatformSchoolSummary>(`/platform/subscriptions/${subscriptionId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function getPlatformUsage(): Promise<PlatformUsageSchoolRow[]> {
  return apiRequest<PlatformUsageSchoolRow[]>("/platform/usage");
}

export function getSchoolSubscription(schoolId: string): Promise<SchoolSubscriptionResponse> {
  return apiRequest<SchoolSubscriptionResponse>(`/schools/${schoolId}/subscription`);
}

export function createSchoolSubscriptionRequest(
  schoolId: string,
  payload: SubscriptionChangeRequestCreate
): Promise<SubscriptionChangeRequestSummary> {
  return apiRequest<SubscriptionChangeRequestSummary>(`/schools/${schoolId}/subscription/requests`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelSchoolSubscriptionRequest(
  schoolId: string,
  requestId: string
): Promise<SubscriptionChangeRequestSummary> {
  return apiRequest<SubscriptionChangeRequestSummary>(
    `/schools/${schoolId}/subscription/requests/${requestId}/cancel`,
    { method: "POST" }
  );
}

export function respondSchoolSubscriptionRequest(
  schoolId: string,
  requestId: string,
  ownerResponse: string
): Promise<SubscriptionChangeRequestSummary> {
  return apiRequest<SubscriptionChangeRequestSummary>(
    `/schools/${schoolId}/subscription/requests/${requestId}/respond`,
    {
      method: "POST",
      body: JSON.stringify({ owner_response: ownerResponse }),
    }
  );
}

export function setSchoolModuleEnabled(
  schoolId: string,
  moduleKey: string,
  payload: ModuleToggleRequest
): Promise<ModuleToggleResponse> {
  return apiRequest<ModuleToggleResponse>(`/schools/${schoolId}/modules/${moduleKey}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}
