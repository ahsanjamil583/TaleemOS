import type {
  AttachmentOut,
  CalendarEventCreateRequest,
  CalendarEventSummary,
  CircularCreateRequest,
  CircularRecipientOut,
  CircularSummary,
  CircularUpdateRequest,
  FamilyMeetingOut,
  MeetingNotesUpdateRequest,
  MeetingSlotSummary,
  MeetingTeacherOut,
  ParentMeetingCreateRequest,
  ParentMeetingSummary,
  RemindedOut,
  TripConsentFormCreateRequest,
  TripConsentFormSummary,
  TripConsentReplyRequest,
  TripPupilOut,
} from "../../../generated/schema";
import { apiRequest } from "../../auth/api";
import { downloadFile } from "../api";

export type {
  AttachmentOut,
  CalendarEventCreateRequest,
  CalendarEventSummary,
  CircularCreateRequest,
  CircularSummary,
  FamilyMeetingOut,
  MeetingSlotSummary,
  ParentMeetingCreateRequest,
  ParentMeetingSummary,
  TripConsentFormCreateRequest,
  TripConsentFormSummary,
};

const at = (schoolId: string, path: string) => `/schools/${schoolId}/${path}`;
const get = <T>(schoolId: string, path: string) => apiRequest<T>(at(schoolId, path));
const send = <T>(schoolId: string, path: string, body?: unknown, method = "POST") =>
  apiRequest<T>(at(schoolId, path), { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
/** Names the child when a parent asks, so only what concerns that child comes back. */
const child = (studentId?: string) => (studentId ? `?student_id=${encodeURIComponent(studentId)}` : "");

// Calendar
export const listCalendarEvents = (sid: string) => get<CalendarEventSummary[]>(sid, "calendar-events");
export const createCalendarEvent = (sid: string, body: CalendarEventCreateRequest) =>
  send<CalendarEventSummary>(sid, "calendar-events", body);
export const updateCalendarEvent = (sid: string, id: string, body: CalendarEventCreateRequest) =>
  send<CalendarEventSummary>(sid, `calendar-events/${id}`, body, "PUT");
export const cancelCalendarEvent = (sid: string, id: string) =>
  send<CalendarEventSummary>(sid, `calendar-events/${id}/cancel`);
export const getFamilyChildCalendar = (sid: string, studentId: string) =>
  get<CalendarEventSummary[]>(sid, `family/children/${studentId}/calendar`);

// Circulars
export const listCirculars = (sid: string, studentId?: string) =>
  get<CircularSummary[]>(sid, `circulars${child(studentId)}`);
export const createCircular = (sid: string, body: CircularCreateRequest) => send<CircularSummary>(sid, "circulars", body);
export const updateCircular = (sid: string, id: string, body: CircularUpdateRequest) =>
  send<CircularSummary>(sid, `circulars/${id}`, body, "PATCH");
export const withdrawCircular = (sid: string, id: string) => send<CircularSummary>(sid, `circulars/${id}/withdraw`);
export const acknowledgeCircular = (sid: string, id: string, studentId?: string) =>
  send<CircularSummary>(sid, `circulars/${id}/acknowledge${child(studentId)}`);
export const listCircularRecipients = (sid: string, id: string) =>
  get<CircularRecipientOut[]>(sid, `circulars/${id}/recipients`);
export const remindCircular = (sid: string, id: string) => send<RemindedOut>(sid, `circulars/${id}/remind`);

export const saveAttachment = (sid: string, circularId: string, file: AttachmentOut, studentId?: string) =>
  downloadFile(
    at(sid, `circulars/${circularId}/attachments/${file.id}${child(studentId)}`),
    file.name,
    "This file could not be opened"
  );

// Trips
export const listTripConsentForms = (sid: string, studentId?: string) =>
  get<TripConsentFormSummary[]>(sid, `trip-consent-forms${child(studentId)}`);
export const createTripConsentForm = (sid: string, body: TripConsentFormCreateRequest) =>
  send<TripConsentFormSummary>(sid, "trip-consent-forms", body);
export const replaceTripConsentForm = (sid: string, id: string, body: TripConsentFormCreateRequest) =>
  send<TripConsentFormSummary>(sid, `trip-consent-forms/${id}`, body, "PUT");
export const closeTripConsentForm = (sid: string, id: string) =>
  send<TripConsentFormSummary>(sid, `trip-consent-forms/${id}/close`);
export const cancelTripConsentForm = (sid: string, id: string) =>
  send<TripConsentFormSummary>(sid, `trip-consent-forms/${id}/cancel`);
export const listTripPupils = (sid: string, id: string) => get<TripPupilOut[]>(sid, `trip-consent-forms/${id}/pupils`);
export const remindTripConsentForm = (sid: string, id: string) =>
  send<RemindedOut>(sid, `trip-consent-forms/${id}/remind`);
export const respondTripConsentForm = (sid: string, id: string, body: TripConsentReplyRequest) =>
  send<TripConsentFormSummary>(sid, `trip-consent-forms/${id}/respond`, body);

// Parent meetings
export const listMeetingTeachers = (sid: string, sectionIds: string[]) =>
  get<MeetingTeacherOut[]>(sid, `meetings/teachers?${sectionIds.map((id) => `section_id=${id}`).join("&")}`);
export const listParentMeetings = (sid: string) => get<ParentMeetingSummary[]>(sid, "meetings");
export const createParentMeeting = (sid: string, body: ParentMeetingCreateRequest) =>
  send<ParentMeetingSummary>(sid, "meetings", body);
export const cancelParentMeeting = (sid: string, id: string) => send<ParentMeetingSummary>(sid, `meetings/${id}/cancel`);
export const listMeetingSlots = (sid: string, meetingId: string) =>
  get<MeetingSlotSummary[]>(sid, `meetings/slots?meeting_id=${meetingId}`);
export const bookMeetingSlot = (sid: string, slotId: string, studentId: string) =>
  send<MeetingSlotSummary>(sid, `meetings/slots/${slotId}/book`, { student_id: studentId });
export const cancelMeetingSlot = (sid: string, slotId: string, remove = false) =>
  send<MeetingSlotSummary>(sid, `meetings/slots/${slotId}/cancel${remove ? "?remove=true" : ""}`);
export const saveMeetingNotes = (sid: string, slotId: string, body: MeetingNotesUpdateRequest) =>
  send<MeetingSlotSummary>(sid, `meetings/slots/${slotId}/notes`, body, "PATCH");
export const listFamilyMeetings = (sid: string, studentId: string) =>
  get<FamilyMeetingOut[]>(sid, `family/children/${studentId}/meetings`);
