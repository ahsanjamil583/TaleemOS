import {
  getHealthReady,
  type ApiCallResult,
  type ReadinessResponse,
} from "../../generated/client";

export type ReadinessPayload = ReadinessResponse;
export type ReadinessResult = ApiCallResult<ReadinessResponse>;

const API_ORIGIN = import.meta.env.VITE_API_ORIGIN ?? "";

export async function fetchReadiness(): Promise<ReadinessResult> {
  return getHealthReady(API_ORIGIN);
}
