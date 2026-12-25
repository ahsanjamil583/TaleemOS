import type { AttendanceStatus } from "./api";

const DB_NAME = "taleemos_offline_attendance_v1";
const DB_VERSION = 1;
const ROSTER_STORE = "rosters";
const COMMAND_STORE = "commands";
const ROSTER_TTL_MS = 24 * 60 * 60 * 1000;

export interface CachedPupilMin {
  enrolment_id: string;
  roll_no: string;
  full_name: string;
  approved_leave: boolean;
  approved_leave_reason: string | null;
}

export interface CachedRosterRecord {
  key: string;
  schoolId: string;
  userId: string;
  sectionId: string;
  sectionName: string;
  date: string;
  slot: string;
  rosterVersion: number;
  version: number;
  lateCutoffMinutes: number;
  enrolments: CachedPupilMin[];
  cachedAt: number;
  expiresAt: number;
}

export interface QueuedMarkInput {
  enrolment_id: string;
  status: AttendanceStatus;
  minutes_late: number | null;
  reason: string | null;
}

export type QueuedCommandStatus = "pending" | "paused_auth" | "conflict";

export interface QueuedAttendanceCommand {
  clientCommandId: string;
  schoolId: string;
  userId: string;
  sectionId: string;
  sectionName: string;
  date: string;
  slot: string;
  rosterVersion: number;
  expectedVersion: number;
  marks: QueuedMarkInput[];
  status: QueuedCommandStatus;
  conflictDetail?: string;
  currentServerVersion?: number;
  createdAt: number;
}

function openOfflineDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(ROSTER_STORE)) {
        db.createObjectStore(ROSTER_STORE, { keyPath: "key" });
      }
      if (!db.objectStoreNames.contains(COMMAND_STORE)) {
        db.createObjectStore(COMMAND_STORE, { keyPath: "clientCommandId" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error("IndexedDB open failed"));
  });
}

export function rosterCacheKey(
  schoolId: string,
  userId: string,
  sectionId: string,
  date: string,
  slot = "DAY"
): string {
  return `${schoolId}:${userId}:${sectionId}:${date}:${slot}`;
}

export async function saveMinimumRoster(
  record: Omit<CachedRosterRecord, "key" | "cachedAt" | "expiresAt">
): Promise<void> {
  const db = await openOfflineDb();
  const now = Date.now();
  const full: CachedRosterRecord = {
    ...record,
    key: rosterCacheKey(
      record.schoolId,
      record.userId,
      record.sectionId,
      record.date,
      record.slot
    ),
    cachedAt: now,
    expiresAt: now + ROSTER_TTL_MS,
  };
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(ROSTER_STORE, "readwrite");
    tx.objectStore(ROSTER_STORE).put(full);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error ?? new Error("Failed to cache roster"));
  });
}

export async function loadCachedRoster(
  schoolId: string,
  userId: string,
  sectionId: string,
  date: string,
  slot = "DAY"
): Promise<CachedRosterRecord | null> {
  const db = await openOfflineDb();
  const key = rosterCacheKey(schoolId, userId, sectionId, date, slot);
  const record = await new Promise<CachedRosterRecord | undefined>((resolve, reject) => {
    const tx = db.transaction(ROSTER_STORE, "readonly");
    const req = tx.objectStore(ROSTER_STORE).get(key);
    req.onsuccess = () => resolve(req.result as CachedRosterRecord | undefined);
    req.onerror = () => reject(req.error ?? new Error("Failed to read cached roster"));
  });
  if (!record) return null;
  if (record.expiresAt <= Date.now()) {
    await deleteCachedRoster(key);
    return null;
  }
  return record;
}

async function deleteCachedRoster(key: string): Promise<void> {
  const db = await openOfflineDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(ROSTER_STORE, "readwrite");
    tx.objectStore(ROSTER_STORE).delete(key);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function purgeRostersForUser(schoolId: string, userId: string): Promise<void> {
  const db = await openOfflineDb();
  const all = await new Promise<CachedRosterRecord[]>((resolve, reject) => {
    const tx = db.transaction(ROSTER_STORE, "readonly");
    const req = tx.objectStore(ROSTER_STORE).getAll();
    req.onsuccess = () => resolve((req.result as CachedRosterRecord[]) ?? []);
    req.onerror = () => reject(req.error);
  });
  const toDelete = all.filter((r) => r.schoolId === schoolId && r.userId === userId);
  if (toDelete.length === 0) return;
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(ROSTER_STORE, "readwrite");
    const store = tx.objectStore(ROSTER_STORE);
    for (const item of toDelete) {
      store.delete(item.key);
    }
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function enqueueAttendanceCommand(cmd: QueuedAttendanceCommand): Promise<void> {
  const db = await openOfflineDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(COMMAND_STORE, "readwrite");
    tx.objectStore(COMMAND_STORE).put(cmd);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error ?? new Error("Failed to queue offline command"));
  });
}

export async function listQueuedCommands(
  schoolId: string,
  userId: string
): Promise<QueuedAttendanceCommand[]> {
  const db = await openOfflineDb();
  const all = await new Promise<QueuedAttendanceCommand[]>((resolve, reject) => {
    const tx = db.transaction(COMMAND_STORE, "readonly");
    const req = tx.objectStore(COMMAND_STORE).getAll();
    req.onsuccess = () => resolve((req.result as QueuedAttendanceCommand[]) ?? []);
    req.onerror = () => reject(req.error);
  });
  return all
    .filter((c) => c.schoolId === schoolId && c.userId === userId)
    .sort((a, b) => a.createdAt - b.createdAt);
}

export async function removeQueuedCommand(clientCommandId: string): Promise<void> {
  const db = await openOfflineDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(COMMAND_STORE, "readwrite");
    tx.objectStore(COMMAND_STORE).delete(clientCommandId);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}
