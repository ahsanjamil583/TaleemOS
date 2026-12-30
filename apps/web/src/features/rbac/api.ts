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

/** People the school manages as staff. Owners run the school, so they are not on these lists. */
export function employedStaff(memberships: StaffMembershipSummary[]): StaffMembershipSummary[] {
  return memberships.filter(
    (m) => m.context_type === "staff" && !m.grants.some((g) => g.role_code === "owner")
  );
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

export interface StaffInvitationSummary {
  id: string;
  school_id: string;
  email: string;
  full_name: string;
  role_id: string;
  role_code: string;
  role_name: string;
  campus_id: string | null;
  expires_at: string;
  redeemed_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface StaffInvitationCreateResponse {
  invitation: StaffInvitationSummary;
  email_sent: boolean;
  invite_url?: string | null;
}

export function fetchStaffInvitations(schoolId: string): Promise<StaffInvitationSummary[]> {
  return apiRequest<StaffInvitationSummary[]>(`/schools/${schoolId}/staff-invitations`);
}

export function createStaffInvitation(
  schoolId: string,
  payload: { email: string; full_name: string; role_id: string; campus_id: string | null }
): Promise<StaffInvitationCreateResponse> {
  return apiRequest<StaffInvitationCreateResponse>(`/schools/${schoolId}/staff-invitations`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function revokeStaffInvitation(schoolId: string, invitationId: string): Promise<void> {
  return apiRequest<void>(`/schools/${schoolId}/staff-invitations/${invitationId}/revoke`, {
    method: "POST",
  });
}
