import type {
  CalendarSummary,
  CalendarUpsertRequest,
  CampusCreateRequest,
  CampusSummary,
  ClassCreateRequest,
  ClassSummary,
  SchoolSettingResponse,
  SchoolSettingUpdateRequest,
  SectionCreateRequest,
  SectionSummary,
  SetupStateResponse,
  SubjectCreateRequest,
  SubjectSummary,
  TermCreateRequest,
  TermSummary,
  YearCreateRequest,
  YearSummary,
} from "../../generated/schema";
import { apiRequest } from "../auth/api";

export type { SetupStateResponse, SchoolSettingResponse, CalendarSummary };

export function getSetupState(schoolId: string): Promise<SetupStateResponse> {
  return apiRequest<SetupStateResponse>(`/schools/${schoolId}/setup/state`);
}

export function createSetupCampus(
  schoolId: string,
  payload: CampusCreateRequest
): Promise<CampusSummary> {
  return apiRequest<CampusSummary>(`/schools/${schoolId}/setup/campuses`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createSetupYear(
  schoolId: string,
  payload: YearCreateRequest
): Promise<YearSummary> {
  return apiRequest<YearSummary>(`/schools/${schoolId}/setup/years`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createSetupTerm(
  schoolId: string,
  payload: TermCreateRequest
): Promise<TermSummary> {
  return apiRequest<TermSummary>(`/schools/${schoolId}/setup/terms`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createSetupClass(
  schoolId: string,
  payload: ClassCreateRequest
): Promise<ClassSummary> {
  return apiRequest<ClassSummary>(`/schools/${schoolId}/setup/classes`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createSetupSection(
  schoolId: string,
  payload: SectionCreateRequest
): Promise<SectionSummary> {
  return apiRequest<SectionSummary>(`/schools/${schoolId}/setup/sections`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createSetupSubject(
  schoolId: string,
  payload: SubjectCreateRequest
): Promise<SubjectSummary> {
  return apiRequest<SubjectSummary>(`/schools/${schoolId}/setup/subjects`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function upsertSetupCalendar(
  schoolId: string,
  payload: CalendarUpsertRequest
): Promise<CalendarSummary> {
  return apiRequest<CalendarSummary>(`/schools/${schoolId}/setup/calendars`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateSchoolSetting(
  schoolId: string,
  key: "attendance_policy" | "locale_policy" | "grading_policy" | "fee_policy" | "lesson_plan_policy",
  payload: SchoolSettingUpdateRequest
): Promise<SchoolSettingResponse> {
  return apiRequest<SchoolSettingResponse>(`/schools/${schoolId}/settings/${key}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}
