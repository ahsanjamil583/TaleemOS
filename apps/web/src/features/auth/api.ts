import type {
  CampusSummary,
  ContextSwitchRequest,
  MeResponse,
  MfaVerifyRequest,
  SessionCreateRequest,
  SessionResponse,
  SessionSummary,
  VerificationChallengeResponse,
  VerificationConfirmInput,
  VerificationRequestInput,
} from "../../generated/schema";

export type {
  CampusSummary,
  MeResponse,
  SessionResponse,
  SessionSummary,
  VerificationChallengeResponse,
};

const API_ORIGIN = import.meta.env.VITE_API_ORIGIN ?? "";

function readCsrfCookie(): string {
  const match = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("taleemos_csrf="));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : "";
}

export class ApiHttpError extends Error {
  status: number;
  currentVersion?: number;

  constructor(message: string, status: number, currentVersion?: number) {
    super(message);
    this.name = "ApiHttpError";
    this.status = status;
    this.currentVersion = currentVersion;
  }
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(init.body ? { "Content-Type": "application/json" } : {}),
    ...(!["GET", "HEAD", "OPTIONS"].includes(method)
      ? { "X-CSRF-Token": readCsrfCookie() }
      : {}),
    ...((init.headers as Record<string, string> | undefined) ?? {}),
  };

  const response = await fetch(`${API_ORIGIN}/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const data = (await response.json().catch(() => ({}))) as {
    detail?: string;
    current_version?: number;
  };
  if (!response.ok) {
    throw new ApiHttpError(
      data.detail ?? `Request failed (${response.status})`,
      response.status,
      data.current_version
    );
  }
  return data as T;
}

export function loginSession(payload: SessionCreateRequest): Promise<SessionResponse> {
  return apiRequest<SessionResponse>("/sessions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function verifySessionMfa(payload: MfaVerifyRequest): Promise<SessionResponse> {
  return apiRequest<SessionResponse>("/sessions/mfa", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logoutCurrentSession(): Promise<void> {
  return apiRequest<void>("/sessions/current", { method: "DELETE" });
}

export function listMySessions(): Promise<SessionSummary[]> {
  return apiRequest<SessionSummary[]>("/sessions");
}

export function revokeSessionById(sessionId: string): Promise<void> {
  return apiRequest<void>(`/sessions/${sessionId}`, { method: "DELETE" });
}

export function revokeAllSessions(): Promise<void> {
  return apiRequest<void>("/sessions/revoke-all", { method: "POST" });
}

export function fetchMe(): Promise<MeResponse> {
  return apiRequest<MeResponse>("/me");
}

export function switchSchoolContext(payload: ContextSwitchRequest): Promise<SessionResponse> {
  return apiRequest<SessionResponse>("/sessions/context", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchSchoolCampuses(schoolId: string): Promise<CampusSummary[]> {
  return apiRequest<CampusSummary[]>(`/schools/${schoolId}/campuses`);
}

export function redeemStaffInvitation(
  token: string,
  password: string
): Promise<{ school_id: string; school_name: string; user_id: string; membership_id: string; role_code: string }> {
  return apiRequest(`/staff-invitations/${encodeURIComponent(token.trim())}/redeem`, {
    method: "POST",
    body: JSON.stringify({ password }),
  });
}

export function requestPasswordReset(
  identifier: string
): Promise<{ requested: boolean; dev_reset_token: string | null }> {
  return apiRequest("/auth/password/reset-request", {
    method: "POST",
    body: JSON.stringify({ identifier }),
  });
}

export function confirmPasswordReset(token: string, newPassword: string): Promise<void> {
  return apiRequest<void>("/auth/password/reset-confirm", {
    method: "POST",
    body: JSON.stringify({ token, new_password: newPassword }),
  });
}

export function requestContactVerification(
  payload: VerificationRequestInput
): Promise<VerificationChallengeResponse> {
  return apiRequest<VerificationChallengeResponse>("/verifications/request", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function confirmContactVerification(payload: VerificationConfirmInput): Promise<void> {
  return apiRequest<void>("/verifications/confirm", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
