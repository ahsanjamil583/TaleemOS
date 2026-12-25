import type {
  AttendanceRevisionSummary,
  DeviceEnrollmentSummary,
  DeviceEnrollRequest,
  HomeworkCompletionBatchRequest,
  HomeworkCompletionRow,
  HomeworkCreateRequest,
  HomeworkSummary,
  MonthlyAttendanceReportResponse,
  PrincipalOverviewResponse,
  RegisterCorrectionRequest,
  RegisterCorrectionResponse,
  RegisterRosterResponse,
  RegisterSubmitRequest,
  RegisterSubmitResponse,
  StaffDirectoryItem,
  StaffProfileCreateRequest,
  TeacherDailyViewResponse,
  TeachingAssignmentCreateRequest,
  TeachingAssignmentSummary,
} from "../../generated/schema";
import { apiRequest } from "../auth/api";

export type AttendanceStatus = "P" | "A" | "L" | "LV" | "H";

export type {
  AttendanceRevisionSummary,
  DeviceEnrollmentSummary,
  HomeworkCompletionRow,
  HomeworkSummary,
  MonthlyAttendanceReportResponse,
  PrincipalOverviewResponse,
  RegisterCorrectionResponse,
  RegisterRosterResponse,
  RegisterSubmitResponse,
  StaffDirectoryItem,
  TeacherDailyViewResponse,
  TeachingAssignmentSummary,
};

export function getTeacherDailyView(schoolId: string): Promise<TeacherDailyViewResponse> {
  return apiRequest<TeacherDailyViewResponse>(`/schools/${schoolId}/teach/today`);
}

export function listStaffDirectory(schoolId: string): Promise<StaffDirectoryItem[]> {
  return apiRequest<StaffDirectoryItem[]>(`/schools/${schoolId}/staff`);
}

export function createStaffProfile(
  schoolId: string,
  payload: StaffProfileCreateRequest
): Promise<StaffDirectoryItem> {
  return apiRequest<StaffDirectoryItem>(`/schools/${schoolId}/staff`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listTeachingAssignments(schoolId: string): Promise<TeachingAssignmentSummary[]> {
  return apiRequest<TeachingAssignmentSummary[]>(`/schools/${schoolId}/staff/assignments`);
}

export function createTeachingAssignment(
  schoolId: string,
  payload: TeachingAssignmentCreateRequest
): Promise<TeachingAssignmentSummary> {
  return apiRequest<TeachingAssignmentSummary>(`/schools/${schoolId}/staff/assignments`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSectionRegister(
  schoolId: string,
  sectionId: string,
  registerDate: string,
  slot = "DAY"
): Promise<RegisterRosterResponse> {
  return apiRequest<RegisterRosterResponse>(
    `/schools/${schoolId}/sections/${sectionId}/registers/${registerDate}?slot=${encodeURIComponent(slot)}`
  );
}

export function submitSectionRegister(
  schoolId: string,
  payload: RegisterSubmitRequest,
  idempotencyKey: string
): Promise<RegisterSubmitResponse> {
  return apiRequest<RegisterSubmitResponse>(`/schools/${schoolId}/registers/submit`, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(payload),
  });
}

export function submitRegisterCorrection(
  schoolId: string,
  registerId: string,
  payload: RegisterCorrectionRequest,
  idempotencyKey: string
): Promise<RegisterCorrectionResponse> {
  return apiRequest<RegisterCorrectionResponse>(
    `/schools/${schoolId}/registers/${registerId}/corrections`,
    {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(payload),
    }
  );
}

export function listRegisterRevisions(
  schoolId: string,
  registerId: string
): Promise<AttendanceRevisionSummary[]> {
  return apiRequest<AttendanceRevisionSummary[]>(
    `/schools/${schoolId}/registers/${registerId}/revisions`
  );
}

export function getPrincipalOverview(
  schoolId: string,
  targetDate: string
): Promise<PrincipalOverviewResponse> {
  return apiRequest<PrincipalOverviewResponse>(
    `/schools/${schoolId}/principal/overview?date=${encodeURIComponent(targetDate)}`
  );
}

export function approveRegisterCorrection(
  schoolId: string,
  registerId: string,
  revisionId: string
): Promise<RegisterCorrectionResponse> {
  return apiRequest<RegisterCorrectionResponse>(
    `/schools/${schoolId}/registers/${registerId}/corrections/${revisionId}/approve`,
    { method: "POST" }
  );
}

export function getMonthlyAttendanceReport(
  schoolId: string,
  sectionId: string,
  month: string,
  minAbsences = 3
): Promise<MonthlyAttendanceReportResponse> {
  return apiRequest<MonthlyAttendanceReportResponse>(
    `/schools/${schoolId}/sections/${sectionId}/reports/monthly?month=${encodeURIComponent(month)}&min_absences=${minAbsences}`
  );
}

export async function downloadMonthlyAttendanceFile(
  schoolId: string,
  sectionId: string,
  month: string,
  format: "csv" | "pdf",
  minAbsences = 3
): Promise<void> {
  const origin = import.meta.env.VITE_API_ORIGIN ?? "";
  const response = await fetch(
    `${origin}/api/v1/schools/${schoolId}/sections/${sectionId}/reports/monthly.${format}?month=${encodeURIComponent(month)}&min_absences=${minAbsences}`,
    { credentials: "include" }
  );
  if (!response.ok) {
    throw new Error(`Export failed (${response.status})`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `attendance-${sectionId}-${month}.${format}`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function enrollAttendanceDevice(
  schoolId: string,
  payload: DeviceEnrollRequest
): Promise<DeviceEnrollmentSummary> {
  return apiRequest<DeviceEnrollmentSummary>(`/schools/${schoolId}/devices/enroll`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getCurrentAttendanceDevice(
  schoolId: string,
  deviceKey: string
): Promise<DeviceEnrollmentSummary | null> {
  return apiRequest<DeviceEnrollmentSummary | null>(
    `/schools/${schoolId}/devices/current?device_key=${encodeURIComponent(deviceKey)}`
  );
}

export function listHomeworkTasks(schoolId: string): Promise<HomeworkSummary[]> {
  return apiRequest<HomeworkSummary[]>(`/schools/${schoolId}/homework`);
}

export function createHomeworkTask(
  schoolId: string,
  payload: HomeworkCreateRequest,
  idempotencyKey: string
): Promise<HomeworkSummary> {
  return apiRequest<HomeworkSummary>(`/schools/${schoolId}/homework`, {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: JSON.stringify(payload),
  });
}

export function listHomeworkCompletions(
  schoolId: string,
  homeworkId: string
): Promise<HomeworkCompletionRow[]> {
  return apiRequest<HomeworkCompletionRow[]>(
    `/schools/${schoolId}/homework/${homeworkId}/completions`
  );
}

export function recordHomeworkCompletions(
  schoolId: string,
  homeworkId: string,
  payload: HomeworkCompletionBatchRequest
): Promise<HomeworkCompletionRow[]> {
  return apiRequest<HomeworkCompletionRow[]>(
    `/schools/${schoolId}/homework/${homeworkId}/completions`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}

export function revokeTeachingAssignment(
  schoolId: string,
  assignmentId: string
): Promise<TeachingAssignmentSummary> {
  return apiRequest<TeachingAssignmentSummary>(
    `/schools/${schoolId}/staff/assignments/${assignmentId}/revoke`,
    { method: "POST" }
  );
}
