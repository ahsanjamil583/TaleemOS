import type { ReadinessResponse } from "../../generated/schema";

export type ReadinessPayload = ReadinessResponse;

export interface ReadinessResult {
  httpStatus: number;
  payload: ReadinessResponse;
}

const API_ORIGIN = import.meta.env.VITE_API_ORIGIN ?? "";

export async function fetchReadiness(): Promise<ReadinessResult> {
  const response = await fetch(`${API_ORIGIN}/api/v1/health/ready`, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  const payload = (await response.json()) as ReadinessResponse;
  return { httpStatus: response.status, payload };
}
