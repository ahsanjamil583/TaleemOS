/**
 * Remembers the applicant's own reference and token for this browser tab, so
 * the status page can be opened without putting the token in a URL (where it
 * would reach history and server logs).
 */
const KEY = "taleemos.registration";

export interface TrackingCredentials {
  tracking_ref: string;
  tracking_token: string;
}

export function rememberTracking(value: TrackingCredentials): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(value));
  } catch {
    // Storage can be blocked; the applicant still has the values on screen.
  }
}

export function recallTracking(): TrackingCredentials | null {
  try {
    const parsed = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as TrackingCredentials | null;
    return parsed?.tracking_ref && parsed.tracking_token ? parsed : null;
  } catch {
    return null;
  }
}
