import type {
  MembershipGrantSummary,
  MembershipGrantsUpdateRequest,
  PermissionCatalogItem,
  RoleCreateRequest,
  RolePermissionsUpdateRequest,
  RoleWithPermissions,
  SchoolContextResponse,
  StaffMembershipSummary,
} from "../../generated/schema";
import { apiRequest } from "../auth/api";

export type {
  MembershipGrantSummary,
  PermissionCatalogItem,
  RoleWithPermissions,
  SchoolContextResponse,
  StaffMembershipSummary,
};

export function fetchSchoolContext(schoolId: string): Promise<SchoolContextResponse> {
  return apiRequest<SchoolContextResponse>(`/schools/${schoolId}/context`);
}

export function fetchPermissionCatalog(schoolId: string): Promise<PermissionCatalogItem[]> {
  return apiRequest<PermissionCatalogItem[]>(`/schools/${schoolId}/permissions`);
}

export function fetchSchoolRoles(schoolId: string): Promise<RoleWithPermissions[]> {
  return apiRequest<RoleWithPermissions[]>(`/schools/${schoolId}/roles`);
}

export function createCustomRole(
  schoolId: string,
  payload: RoleCreateRequest
): Promise<RoleWithPermissions> {
  return apiRequest<RoleWithPermissions>(`/schools/${schoolId}/roles`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateRolePermissions(
  schoolId: string,
  roleId: string,
  payload: RolePermissionsUpdateRequest
): Promise<RoleWithPermissions> {
  return apiRequest<RoleWithPermissions>(`/schools/${schoolId}/roles/${roleId}/permissions`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function fetchSchoolMemberships(schoolId: string): Promise<StaffMembershipSummary[]> {
  return apiRequest<StaffMembershipSummary[]>(`/schools/${schoolId}/memberships`);
}

export function replaceMembershipGrants(
  schoolId: string,
  membershipId: string,
  payload: MembershipGrantsUpdateRequest
): Promise<MembershipGrantSummary[]> {
  return apiRequest<MembershipGrantSummary[]>(
    `/schools/${schoolId}/memberships/${membershipId}/grants`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}
