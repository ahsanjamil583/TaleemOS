import type {
  ActivationRequest,
  ActivationResponse,
  OwnerActivationResult,
  RegistrationApproveRequest,
  RegistrationApproveResponse,
  RegistrationOptions,
  RegistrationRequestSummary,
  RegistrationSendCodeResponse,
  RegistrationRespondRequest,
  RegistrationStatusResponse,
  RegistrationSubmitRequest,
  RegistrationSubmitResponse,
  RegistrationTrackingRequest,
  RegistrationVerifyRequest,
} from "../../generated/schema";
import { apiRequest } from "../auth/api";

export type {
  OwnerActivationResult,
  RegistrationApproveRequest,
  RegistrationApproveResponse,
  RegistrationOptions,
  RegistrationRequestSummary,
  RegistrationSendCodeResponse,
  RegistrationStatusResponse,
  RegistrationSubmitResponse,
};

export type RegistrationStatus = RegistrationStatusResponse["status"];
export type ContactChannel = RegistrationStatusResponse["contact_channel"];

function post<T>(path: string, body?: unknown): Promise<T> {
  return apiRequest<T>(path, {
    method: "POST",
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}

/* ----------------------------------------------------------- public -- */

export const getRegistrationOptions = () =>
  apiRequest<RegistrationOptions>("/registration/options");

export const submitSchoolRegistration = (body: RegistrationSubmitRequest) =>
  post<RegistrationSubmitResponse>("/registration/requests", body);

export const sendRegistrationCode = (body: RegistrationTrackingRequest) =>
  post<RegistrationSendCodeResponse>("/registration/requests/send-code", body);

export const verifySchoolRegistrationContact = (body: RegistrationVerifyRequest) =>
  post<RegistrationStatusResponse>("/registration/requests/verify", body);

export const getSchoolRegistrationStatus = (body: RegistrationTrackingRequest) =>
  post<RegistrationStatusResponse>("/registration/requests/status", body);

export const respondToRegistrationInfoRequest = (body: RegistrationRespondRequest) =>
  post<RegistrationStatusResponse>("/registration/requests/respond", body);

export const activateSchoolOwnerAccount = (body: ActivationRequest) =>
  post<ActivationResponse>("/registration/activate", body);

/* --------------------------------------------------------- operator -- */

export function listRegistrationRequests(
  statusFilter?: RegistrationStatus
): Promise<RegistrationRequestSummary[]> {
  const qs = statusFilter ? `?${new URLSearchParams({ status_filter: statusFilter })}` : "";
  return apiRequest<RegistrationRequestSummary[]>(`/platform/registration-requests${qs}`);
}

export const approveRegistrationRequest = (id: string, body: RegistrationApproveRequest) =>
  post<RegistrationApproveResponse>(`/platform/registration-requests/${id}/approve`, body);

export const rejectRegistrationRequest = (id: string, note: string) =>
  post<RegistrationRequestSummary>(`/platform/registration-requests/${id}/reject`, { note });

export const requestRegistrationInfo = (id: string, note: string) =>
  post<RegistrationRequestSummary>(`/platform/registration-requests/${id}/request-info`, { note });

export const reissueOwnerActivation = (schoolId: string) =>
  post<OwnerActivationResult>(`/platform/schools/${schoolId}/owner-activation`);
