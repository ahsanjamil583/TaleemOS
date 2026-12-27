import type {
  CampusSummary,
  ContextSwitchRequest,
  MeResponse,
  MfaConfirmRequest,
  MfaEnrollResponse,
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
  MfaEnrollResponse,
  SessionResponse,
  SessionSummary,
  VerificationChallengeResponse,
};

const API_ORIGIN = import.meta.env.VITE_API_ORIGIN ?? "";

export function readCsrfCookie(): string {
  const match = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("taleemos_csrf="));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : "";
}

export class ApiHttpError extends Error {
  status: number;
  currentVersion?: number;
  /** Which part of the request each validation message is about. */
  fields: FieldProblem[];

  constructor(message: string, status: number, currentVersion?: number, fields: FieldProblem[] = []) {
    super(message);
    this.fields = fields;
    this.name = "ApiHttpError";
    this.status = status;
    this.currentVersion = currentVersion;
  }
}

export interface FieldProblem {
  path: string;
  message: string;
}

function fieldProblems(detail: unknown): FieldProblem[] {
  if (!Array.isArray(detail)) return [];
  return (detail as { loc?: (string | number)[]; msg?: string }[]).flatMap((d) =>
    d.loc && d.msg
      ? [{ path: d.loc.slice(1).join("."), message: d.msg.replace(/^Value error, /, "") }]
      : []
  );
}

/** Validation errors arrive as a list; show their messages rather than "[object Object]". */
function errorDetail(detail: string | Array<{ msg?: string }> | undefined): string | undefined {
  if (!Array.isArray(detail)) return detail;
  const messages = detail.flatMap((d) => (d.msg ? [d.msg.replace(/^Value error, /, "")] : []));
  return messages.length > 0 ? messages.join(". ") : undefined;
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
    detail?: string | Array<{ msg?: string }>;
    current_version?: number;
  };
  if (!response.ok) {
    throw new ApiHttpError(
      errorDetail(data.detail) ?? `Request failed (${response.status})`,
      response.status,
      data.current_version,
      fieldProblems(data.detail)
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

export function enrollSessionMfa(): Promise<MfaEnrollResponse> {
  return apiRequest<MfaEnrollResponse>("/sessions/mfa/enroll", { method: "POST" });
}

export function confirmSessionMfa(payload: MfaConfirmRequest): Promise<SessionResponse> {
  return apiRequest<SessionResponse>("/sessions/mfa/confirm", {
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
