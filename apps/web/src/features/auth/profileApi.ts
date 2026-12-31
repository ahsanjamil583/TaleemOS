import { apiRequest } from "./api";

export interface UserProfile {
  user_id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  email_verified: boolean;
  phone_verified: boolean;
  mfa_enabled: boolean;
  has_avatar: boolean;
  avatar_url: string | null;
  updated_at?: string | null;
}

export function getMyProfile(): Promise<UserProfile> {
  return apiRequest<UserProfile>("/me/profile");
}

export function updateMyProfile(payload: {
  full_name: string;
  phone?: string | null;
}): Promise<UserProfile> {
  return apiRequest<UserProfile>("/me/profile", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function uploadMyAvatar(payload: {
  filename: string;
  content_type: string;
  content_base64: string;
}): Promise<UserProfile> {
  return apiRequest<UserProfile>("/me/avatar", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteMyAvatar(): Promise<void> {
  return apiRequest<void>("/me/avatar", { method: "DELETE" });
}

export interface ActiveSession {
  id: string;
  is_current: boolean;
  audience: string;
  active_context_type: string | null;
  created_at?: string | null;
  expires_at: string;
}

export function changeMyPassword(payload: {
  current_password: string;
  new_password: string;
}): Promise<{ password_changed: boolean; other_sessions_revoked: number }> {
  return apiRequest("/me/password", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listMySessions(): Promise<ActiveSession[]> {
  return apiRequest<ActiveSession[]>("/me/sessions");
}

export function revokeMyOtherSessions(): Promise<{ revoked_count: number }> {
  return apiRequest<{ revoked_count: number }>("/me/sessions/revoke-others", {
    method: "POST",
  });
}
