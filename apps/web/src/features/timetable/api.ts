import type {
  PeriodCreate,
  PeriodOut,
  RoomOut,
  TeacherTimetableOut,
  TimetableSlotOut,
  TimetableSlotUpdate,
  WeeklySlotCreate,
} from "../../generated/schema";
import { apiRequest } from "../auth/api";

export type { PeriodCreate, PeriodOut, RoomOut, TeacherTimetableOut, TimetableSlotOut };
export type TeacherTimetableEntry = TeacherTimetableOut["entries"][number];

const base = (schoolId: string) => `/schools/${schoolId}/timetable`;
const send = <T>(path: string, method: "POST" | "PUT", body: unknown) =>
  apiRequest<T>(path, { method, body: JSON.stringify(body) });
const remove = (path: string) => apiRequest<void>(path, { method: "DELETE" });

export const getMyTimetable = (school: string) =>
  apiRequest<TeacherTimetableOut>(`${base(school)}/mine`);

export const listPeriods = (school: string) => apiRequest<PeriodOut[]>(`${base(school)}/periods`);
export const createPeriod = (school: string, body: PeriodCreate) =>
  send<PeriodOut>(`${base(school)}/periods`, "POST", body);
export const updatePeriod = (school: string, id: string, body: PeriodCreate) =>
  send<PeriodOut>(`${base(school)}/periods/${id}`, "PUT", body);
export const deletePeriod = (school: string, id: string) => remove(`${base(school)}/periods/${id}`);

export const listRooms = (school: string) => apiRequest<RoomOut[]>(`${base(school)}/rooms`);
export const createRoom = (school: string, name: string, campusId?: string) =>
  send<RoomOut>(`${base(school)}/rooms`, "POST", { name, campus_id: campusId || undefined });
export const deleteRoom = (school: string, id: string) => remove(`${base(school)}/rooms/${id}`);

export const listSlots = (school: string) => apiRequest<TimetableSlotOut[]>(`${base(school)}/slots`);
export const createWeeklySlots = (school: string, body: WeeklySlotCreate) =>
  send<TimetableSlotOut[]>(`${base(school)}/slots/weekly`, "POST", body);
export const updateSlot = (school: string, id: string, body: TimetableSlotUpdate) =>
  send<TimetableSlotOut>(`${base(school)}/slots/${id}`, "PUT", body);
export const removeSlot = (school: string, id: string) => remove(`${base(school)}/slots/${id}`);
