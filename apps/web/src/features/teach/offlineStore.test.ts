import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  enqueueAttendanceCommand,
  listQueuedCommands,
  loadCachedRoster,
  purgeRostersForUser,
  removeQueuedCommand,
  rosterCacheKey,
  saveMinimumRoster,
  type QueuedAttendanceCommand,
} from "./offlineStore";

function installMockIndexedDb() {
  const stores: Record<string, Map<string, unknown>> = {
    rosters: new Map(),
    commands: new Map(),
  };

  const makeReq = <T,>(run: () => T) => {
    const req: Record<string, unknown> = { result: undefined, error: null, onsuccess: null, onerror: null };
    queueMicrotask(() => {
      try {
        req.result = run();
        if (typeof req.onsuccess === "function") (req.onsuccess as () => void)();
      } catch (err) {
        req.error = err;
        if (typeof req.onerror === "function") (req.onerror as () => void)();
      }
    });
    return req;
  };

  const fakeDb = {
    objectStoreNames: { contains: (name: string) => name in stores },
    createObjectStore: (name: string) => {
      if (!stores[name]) stores[name] = new Map();
    },
    transaction: (storeName: string) => {
      const tx: Record<string, unknown> = { oncomplete: null, onerror: null, error: null };
      const map = stores[storeName];
      const finish = () =>
        queueMicrotask(() => {
          if (typeof tx.oncomplete === "function") (tx.oncomplete as () => void)();
        });
      tx.objectStore = () => ({
        put: (val: Record<string, string>) => {
          const key = storeName === "rosters" ? val.key : val.clientCommandId;
          map.set(key, val);
          finish();
        },
        get: (key: string) => makeReq(() => map.get(key)),
        getAll: () => makeReq(() => Array.from(map.values())),
        delete: (key: string) => {
          map.delete(key);
          finish();
        },
      });
      return tx;
    },
  };

  Object.defineProperty(globalThis, "indexedDB", {
    configurable: true,
    value: {
      open: () => {
        const req: Record<string, unknown> = {
          result: fakeDb,
          error: null,
          onupgradeneeded: null,
          onsuccess: null,
          onerror: null,
        };
        queueMicrotask(() => {
          if (typeof req.onupgradeneeded === "function") (req.onupgradeneeded as () => void)();
          if (typeof req.onsuccess === "function") (req.onsuccess as () => void)();
        });
        return req;
      },
    },
  });
}

describe("offlineStore", () => {
  beforeEach(() => {
    installMockIndexedDb();
    vi.restoreAllMocks();
  });

  it("formats rosterCacheKey deterministically", () => {
    expect(rosterCacheKey("sch1", "usr1", "sec1", "2026-12-25")).toBe(
      "sch1:usr1:sec1:2026-12-25:DAY"
    );
  });

  it("saves, loads, and expires cached rosters", async () => {
    const nowSpy = vi.spyOn(Date, "now").mockReturnValue(1_000_000);
    await saveMinimumRoster({
      schoolId: "s1",
      userId: "u1",
      sectionId: "sec1",
      sectionName: "Grade 5 A",
      date: "2026-12-25",
      slot: "DAY",
      rosterVersion: 2,
      version: 1,
      lateCutoffMinutes: 15,
      enrolments: [
        {
          enrolment_id: "e1",
          roll_no: "01",
          full_name: "Amina Khan",
          approved_leave: false,
          approved_leave_reason: null,
        },
      ],
    });

    const hit = await loadCachedRoster("s1", "u1", "sec1", "2026-12-25");
    expect(hit?.sectionName).toBe("Grade 5 A");
    expect(hit?.enrolments).toHaveLength(1);

    // Advance past 24h TTL
    nowSpy.mockReturnValue(1_000_000 + 25 * 60 * 60 * 1000);
    const expired = await loadCachedRoster("s1", "u1", "sec1", "2026-12-25");
    expect(expired).toBeNull();
  });

  it("purges only rosters for the specified school and user", async () => {
    await saveMinimumRoster({
      schoolId: "s1",
      userId: "u1",
      sectionId: "sec1",
      sectionName: "Class 1",
      date: "2026-12-25",
      slot: "DAY",
      rosterVersion: 1,
      version: 0,
      lateCutoffMinutes: 15,
      enrolments: [],
    });
    await saveMinimumRoster({
      schoolId: "s1",
      userId: "u2",
      sectionId: "sec2",
      sectionName: "Class 2",
      date: "2026-12-25",
      slot: "DAY",
      rosterVersion: 1,
      version: 0,
      lateCutoffMinutes: 15,
      enrolments: [],
    });

    await purgeRostersForUser("s1", "u1");
    expect(await loadCachedRoster("s1", "u1", "sec1", "2026-12-25")).toBeNull();
    expect(await loadCachedRoster("s1", "u2", "sec2", "2026-12-25")).not.toBeNull();
  });

  it("enqueues, lists in chronological order, and removes attendance commands", async () => {
    const cmd2: QueuedAttendanceCommand = {
      clientCommandId: "cmd-2",
      schoolId: "s1",
      userId: "u1",
      sectionId: "sec1",
      sectionName: "Class 1",
      date: "2026-12-25",
      slot: "DAY",
      rosterVersion: 1,
      expectedVersion: 0,
      marks: [{ enrolment_id: "e1", status: "P", minutes_late: null, reason: null }],
      status: "pending",
      createdAt: 200,
    };
    const cmd1: QueuedAttendanceCommand = { ...cmd2, clientCommandId: "cmd-1", createdAt: 100 };

    await enqueueAttendanceCommand(cmd2);
    await enqueueAttendanceCommand(cmd1);

    const listed = await listQueuedCommands("s1", "u1");
    expect(listed.map((c) => c.clientCommandId)).toEqual(["cmd-1", "cmd-2"]);

    await removeQueuedCommand("cmd-1");
    const afterRemove = await listQueuedCommands("s1", "u1");
    expect(afterRemove.map((c) => c.clientCommandId)).toEqual(["cmd-2"]);
  });
});
