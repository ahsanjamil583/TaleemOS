import type {
  ModuleToggleRequest,
  ModuleToggleResponse,
  PlanSummary,
  PlatformSchoolCreateRequest,
  PlatformSchoolCreateResponse,
  PlatformSchoolSummary,
  PlatformSubscriptionUpdateRequest,
  PlatformUsageSchoolRow,
  SchoolSubscriptionResponse,
} from "../../generated/schema";
import { apiRequest } from "../auth/api";

export type {
  ModuleToggleResponse,
  PlanSummary,
  PlatformSchoolSummary,
  PlatformUsageSchoolRow,
  SchoolSubscriptionResponse,
};

export function listPlatformPlans(): Promise<PlanSummary[]> {
  return apiRequest<PlanSummary[]>("/platform/plans");
}

export function listPlatformSchools(): Promise<PlatformSchoolSummary[]> {
  return apiRequest<PlatformSchoolSummary[]>("/platform/schools");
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
