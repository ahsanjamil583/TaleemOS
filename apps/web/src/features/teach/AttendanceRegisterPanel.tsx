import { formatDate } from "../timetable/WeekGrid";
import { useCallback, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiHttpError } from "../auth/api";
import {
  enrollAttendanceDevice,
  getCurrentAttendanceDevice,
  getSectionRegister,
  listRegisterRevisions,
  submitRegisterCorrection,
  submitSectionRegister,
  type AttendanceStatus,
  type RegisterRosterResponse,
} from "./api";
import type { ClassChoice } from "./classChoices";
import {
  enqueueAttendanceCommand,
  listQueuedCommands,
  loadCachedRoster,
  purgeRostersForUser,
  removeQueuedCommand,
  saveMinimumRoster,
  type QueuedAttendanceCommand,
} from "./offlineStore";

interface DraftMark {
  status: AttendanceStatus;
  minutes_late?: number | null;
  reason?: string | null;
}

const STATUS_OPTIONS: { code: AttendanceStatus; label: string }[] = [
  { code: "P", label: "Present" },
  { code: "A", label: "Absent" },
  { code: "L", label: "Late" },
  { code: "LV", label: "Leave" },
  { code: "H", label: "Half Day" },
];

function getOrCreateDeviceKey(): string {
  const storageKey = "taleemos_device_key";
  let existing = localStorage.getItem(storageKey);
  if (!existing) {
    existing = crypto.randomUUID();
    localStorage.setItem(storageKey, existing);
  }
  return existing;
}

export function AttendanceRegisterPanel({
  schoolId,
  userId,
  classes,
}: {
  schoolId: string;
  userId: string;
  classes: ClassChoice[];
}) {
  const queryClient = useQueryClient();
  const [sectionId, setSectionId] = useState<string>("");
  const [registerDate, setRegisterDate] = useState<string>(
    () => new Date().toISOString().slice(0, 10)
  );
  const [isOnline, setIsOnline] = useState<boolean>(() => navigator.onLine);
  const [deviceKey] = useState<string>(() => getOrCreateDeviceKey());
  const [draftMarks, setDraftMarks] = useState<Record<string, DraftMark>>({});
  const [correctionReason, setCorrectionReason] = useState("");
  const [offlineRoster, setOfflineRoster] = useState<RegisterRosterResponse | null>(null);
  const [queuedCommands, setQueuedCommands] = useState<QueuedAttendanceCommand[]>([]);
  const [syncingQueue, setSyncingQueue] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    if (!sectionId && classes.length > 0) {
      setSectionId(classes[0].section_id);
    }
  }, [sectionId, classes]);

  const deviceQuery = useQuery({
    queryKey: ["teach", "device", schoolId, deviceKey],
    queryFn: () => getCurrentAttendanceDevice(schoolId, deviceKey),
    enabled: Boolean(schoolId && isOnline),
  });

  const offlineAllowed = Boolean(deviceQuery.data?.offline_allowed);
  const isSharedDevice = Boolean(deviceQuery.data?.is_shared_device);

  const refreshQueue = useCallback(async () => {
    const cmds = await listQueuedCommands(schoolId, userId);
    setQueuedCommands(cmds);
  }, [schoolId, userId]);

  useEffect(() => {
    void refreshQueue();
  }, [refreshQueue]);

  useEffect(() => {
    if (isSharedDevice) {
      void purgeRostersForUser(schoolId, userId);
      setOfflineRoster(null);
    }
  }, [isSharedDevice, schoolId, userId]);

  const enrollMutation = useMutation({
    mutationFn: (sharedMode: boolean) =>
      enrollAttendanceDevice(schoolId, {
        device_key: deviceKey,
        device_label: sharedMode ? "Shared Staff Terminal" : "Approved Teacher Device",
        is_shared_device: sharedMode,
      }),
    onSuccess: async (dev) => {
      if (dev.is_shared_device) {
        await purgeRostersForUser(schoolId, userId);
        setOfflineRoster(null);
        setStatusMessage("Shared-device mode enabled: no roster will be cached locally.");
      } else {
        setStatusMessage("Device approved for minimum-roster offline attendance.");
      }
      void queryClient.invalidateQueries({ queryKey: ["teach", "device", schoolId, deviceKey] });
    },
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : "Device enrollment failed");
    },
  });

  const registerQuery = useQuery({
    queryKey: ["teach", "register", schoolId, sectionId, registerDate],
    queryFn: async () => {
      try {
        const res = await getSectionRegister(schoolId, sectionId, registerDate, "DAY");
        if (offlineAllowed && !isSharedDevice) {
          await saveMinimumRoster({
            schoolId,
            userId,
            sectionId: res.section_id,
            sectionName: res.section_name,
            date: res.date,
            slot: res.slot,
            rosterVersion: res.roster_version,
            version: res.version,
            lateCutoffMinutes: res.late_cutoff_minutes,
            enrolments: res.enrolments.map((e) => ({
              enrolment_id: e.enrolment_id,
              roll_no: e.roll_no,
              full_name: e.full_name,
              approved_leave: e.approved_leave ?? false,
              approved_leave_reason: e.approved_leave_reason ?? null,
            })),
          });
        }
        setOfflineRoster(null);
        return res;
      } catch (err) {
        if (!navigator.onLine || !(err instanceof ApiHttpError)) {
          if (offlineAllowed && !isSharedDevice) {
            const cached = await loadCachedRoster(schoolId, userId, sectionId, registerDate, "DAY");
            if (cached) {
              const fallback: RegisterRosterResponse = {
                register_id: null,
                section_id: cached.sectionId,
                section_name: cached.sectionName,
                date: cached.date,
                slot: cached.slot,
                roster_version: cached.rosterVersion,
                version: cached.version,
                state: "open",
                allowed: ["P", "A", "L", "LV", "H"],
                late_cutoff_minutes: cached.lateCutoffMinutes,
                policy_mode: "daily",
                enrolments: cached.enrolments.map((e) => ({
                  enrolment_id: e.enrolment_id,
                  student_id: e.enrolment_id,
                  admission_no: "",
                  full_name: e.full_name,
                  roll_no: e.roll_no,
                  approved_leave: e.approved_leave,
                  approved_leave_reason: e.approved_leave_reason,
                  current_status: null,
                  minutes_late: null,
                  reason: null,
                })),
              };
              setOfflineRoster(fallback);
              return fallback;
            }
          }
        }
        throw err;
      }
    },
    enabled: Boolean(schoolId && sectionId && registerDate),
  });

  const activeRegister = registerQuery.data ?? offlineRoster;
  const registerId = activeRegister?.register_id ?? null;

  const revisionsQuery = useQuery({
    queryKey: ["teach", "register-revisions", schoolId, registerId],
    queryFn: () => listRegisterRevisions(schoolId, registerId!),
    enabled: Boolean(schoolId && registerId && isOnline),
  });

  useEffect(() => {
    const rows = activeRegister?.enrolments ?? [];
    if (rows.length === 0) {
      setDraftMarks({});
      return;
    }
    const next: Record<string, DraftMark> = {};
    for (const row of rows) {
      if (row.current_status) {
        next[row.enrolment_id] = {
          status: row.current_status,
          minutes_late: row.minutes_late,
          reason: row.reason,
        };
      } else if (row.approved_leave) {
        next[row.enrolment_id] = {
          status: "LV",
          reason: row.approved_leave_reason ?? "Approved leave",
        };
      }
    }
    setDraftMarks(next);
  }, [activeRegister?.section_id, activeRegister?.date, activeRegister?.version]);

  const syncOfflineQueue = useCallback(async () => {
    if (!navigator.onLine || syncingQueue) return;
    setSyncingQueue(true);
    try {
      const cmds = await listQueuedCommands(schoolId, userId);
      for (const cmd of cmds) {
        if (cmd.status === "conflict") continue;
        try {
          await submitSectionRegister(
            schoolId,
            {
              section_id: cmd.sectionId,
              date: cmd.date,
              slot: cmd.slot,
              roster_version: cmd.rosterVersion,
              expected_version: cmd.expectedVersion,
              marks: cmd.marks,
            },
            cmd.clientCommandId
          );
          await removeQueuedCommand(cmd.clientCommandId);
          setStatusMessage(`Synced offline register for ${cmd.sectionName} (${cmd.date}).`);
        } catch (err) {
          if (err instanceof ApiHttpError) {
            if (err.status === 401 || err.status === 403) {
              await enqueueAttendanceCommand({ ...cmd, status: "paused_auth" });
              setErrorMessage("Session expired or unauthorized — sign in again to resume sync.");
              break;
            }
            if (err.status === 409 || err.status === 422) {
              await enqueueAttendanceCommand({
                ...cmd,
                status: "conflict",
                conflictDetail: err.message,
                currentServerVersion: err.currentVersion,
              });
              setErrorMessage(
                `Conflict on ${cmd.sectionName} (${cmd.date}): ${err.message}. Review required.`
              );
              continue;
            }
          }
          break;
        }
      }
      await refreshQueue();
      void queryClient.invalidateQueries({
        queryKey: ["teach", "register", schoolId, sectionId, registerDate],
      });
    } finally {
      setSyncingQueue(false);
    }
  }, [schoolId, userId, syncingQueue, refreshQueue, queryClient, sectionId, registerDate]);

  useEffect(() => {
    if (isOnline && queuedCommands.some((c) => c.status === "pending")) {
      void syncOfflineQueue();
    }
  }, [isOnline, queuedCommands, syncOfflineQueue]);

  const submitMutation = useMutation({
    mutationFn: async () => {
      const reg = activeRegister!;
      const marks = reg.enrolments.map((row) => {
        const draft = draftMarks[row.enrolment_id];
        if (!draft) {
          throw new Error(`Unmarked pupil: ${row.full_name}`);
        }
        return {
          enrolment_id: row.enrolment_id,
          status: draft.status,
          minutes_late: draft.status === "L" ? draft.minutes_late ?? null : null,
          reason: draft.reason ?? null,
        };
      });

      const clientCommandId = crypto.randomUUID();
      if (!navigator.onLine) {
        if (!offlineAllowed || isSharedDevice) {
          throw new Error("Offline queueing requires an approved non-shared device.");
        }
        await enqueueAttendanceCommand({
          clientCommandId,
          schoolId,
          userId,
          sectionId: reg.section_id,
          sectionName: reg.section_name,
          date: reg.date,
          slot: reg.slot,
          rosterVersion: reg.roster_version,
          expectedVersion: reg.version,
          marks,
          status: "pending",
          createdAt: Date.now(),
        });
        await refreshQueue();
        return null;
      }

      try {
        return await submitSectionRegister(
          schoolId,
          {
            section_id: reg.section_id,
            date: reg.date,
            slot: reg.slot,
            roster_version: reg.roster_version,
            expected_version: reg.version,
            marks,
          },
          clientCommandId
        );
      } catch (err) {
        if (!(err instanceof ApiHttpError) && offlineAllowed && !isSharedDevice) {
          await enqueueAttendanceCommand({
            clientCommandId,
            schoolId,
            userId,
            sectionId: reg.section_id,
            sectionName: reg.section_name,
            date: reg.date,
            slot: reg.slot,
            rosterVersion: reg.roster_version,
            expectedVersion: reg.version,
            marks,
            status: "pending",
            createdAt: Date.now(),
          });
          await refreshQueue();
          return null;
        }
        throw err;
      }
    },
    onSuccess: (res) => {
      setErrorMessage(null);
      if (res === null) {
        setStatusMessage("Saved to offline queue (pending sync — not yet sent).");
      } else {
        setStatusMessage(
          `Register ${res.state} (v${res.version}): ${res.absence_events} absence event(s).`
        );
        void queryClient.invalidateQueries({
          queryKey: ["teach", "register", schoolId, sectionId, registerDate],
        });
      }
    },
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : "Failed to submit register");
    },
  });

  const correctionMutation = useMutation({
    mutationFn: () => {
      const reg = activeRegister!;
      if (!reg.register_id) {
        throw new Error("Register has not been submitted yet");
      }
      if (!correctionReason.trim()) {
        throw new Error("Enter a reason for the correction");
      }
      const changes = reg.enrolments
        .filter((row) => {
          const draft = draftMarks[row.enrolment_id];
          return (
            draft &&
            (draft.status !== row.current_status ||
              (draft.status === "L" && draft.minutes_late !== row.minutes_late))
          );
        })
        .map((row) => {
          const draft = draftMarks[row.enrolment_id];
          return {
            enrolment_id: row.enrolment_id,
            status: draft.status,
            minutes_late: draft.status === "L" ? draft.minutes_late ?? null : null,
            reason: draft.reason ?? null,
          };
        });
      if (changes.length === 0) {
        throw new Error("Change at least one pupil mark before submitting a correction");
      }
      return submitRegisterCorrection(
        schoolId,
        reg.register_id,
        {
          expected_version: reg.version,
          reason: correctionReason.trim(),
          changes,
        },
        crypto.randomUUID()
      );
    },
    onSuccess: (res) => {
      setCorrectionReason("");
      setErrorMessage(null);
      setStatusMessage(
        res.pending_approval
          ? "Correction submitted for supervisor approval."
          : `Correction applied (v${res.version}).`
      );
      void queryClient.invalidateQueries({
        queryKey: ["teach", "register", schoolId, sectionId, registerDate],
      });
      void queryClient.invalidateQueries({
        queryKey: ["teach", "register-revisions", schoolId, res.register_id],
      });
    },
    onError: (err) => {
      setErrorMessage(err instanceof Error ? err.message : "Correction failed");
    },
  });

  const enrolments = activeRegister?.enrolments ?? [];
  const unmarkedCount = enrolments.filter((e) => !draftMarks[e.enrolment_id]).length;

  // A message about one register must not stay on screen over another.
  function clearMessages() {
    setErrorMessage(null);
    setStatusMessage(null);
  }

  function markAllPresent() {
    const next: Record<string, DraftMark> = { ...draftMarks };
    for (const row of enrolments) {
      if (!next[row.enrolment_id]) {
        next[row.enrolment_id] = { status: "P" };
      }
    }
    setDraftMarks(next);
  }

  return (
    <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-edge pb-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-ink">Daily Attendance Register</h2>
            <span
              className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                isOnline ? "bg-soft-accent text-primary" : "bg-status-warning-bg text-[var(--warning-text)]"
              }`}
            >
              {isOnline ? "Online" : "Offline"}
            </span>
          </div>
          <p className="text-xs text-ink-secondary">
            Confirm roster, mark all present, record exceptions, and submit once.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <select
            aria-label="Register section"
            value={sectionId}
            onChange={(e) => {
              setSectionId(e.target.value);
              clearMessages();
            }}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
          >
            <option value="">Select class...</option>
            {classes.map((c) => (
              <option key={c.section_id} value={c.section_id}>
                {c.label}
              </option>
            ))}
          </select>
          <input
            type="date"
            aria-label="Register date"
            value={registerDate}
            onChange={(e) => {
              setRegisterDate(e.target.value);
              clearMessages();
            }}
            className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-input)] border border-edge bg-surface-secondary px-3 py-2 text-xs">
        <span className="text-ink-secondary">
          Device Mode:{" "}
          <strong>
            {deviceQuery.data
              ? isSharedDevice
                ? "Shared Device (No Offline Cache)"
                : "Approved Personal Device (Minimum Roster Cached)"
              : "Not Enrolled"}
          </strong>
        </span>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={enrollMutation.isPending}
            onClick={() => enrollMutation.mutate(false)}
            className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink hover:bg-surface-hover"
          >
            Approve Offline Device
          </button>
          <button
            type="button"
            disabled={enrollMutation.isPending}
            onClick={() => enrollMutation.mutate(true)}
            className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink hover:bg-surface-hover"
          >
            Shared-Device Mode
          </button>
        </div>
      </div>

      {queuedCommands.length > 0 ? (
        <div className="rounded-[var(--radius-button)] border border-status-warning bg-[var(--warning-bg)] p-3 text-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-[var(--warning-text)]">
              Offline Queue ({queuedCommands.length} pending/paused)
            </span>
            <button
              type="button"
              disabled={!isOnline || syncingQueue}
              onClick={() => void syncOfflineQueue()}
              className="rounded bg-status-warning px-2.5 py-1 font-medium text-white hover:bg-status-warning disabled:opacity-50"
            >
              {syncingQueue ? "Syncing..." : "Sync Now"}
            </button>
          </div>
          <ul className="space-y-1">
            {queuedCommands.map((cmd) => (
              <li
                key={cmd.clientCommandId}
                className="flex flex-wrap items-center justify-between gap-2 rounded bg-white px-2.5 py-1.5"
              >
                <span>
                  {cmd.sectionName} ({cmd.date}) —{" "}
                  <strong className="uppercase">{cmd.status}</strong>
                  {cmd.conflictDetail ? ` — ${cmd.conflictDetail}` : ""}
                </span>
                <button
                  type="button"
                  onClick={async () => {
                    await removeQueuedCommand(cmd.clientCommandId);
                    await refreshQueue();
                  }}
                  className="text-status-error-text hover:underline"
                >
                  Discard
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {errorMessage ? (
        <p className="rounded bg-[var(--error-bg)] px-3 py-2 text-xs text-status-error-text">{errorMessage}</p>
      ) : null}
      {statusMessage ? (
        <p className="rounded bg-[var(--success-bg)] px-3 py-2 text-xs text-primary">{statusMessage}</p>
      ) : null}

      {!sectionId ? (
        <p className="text-sm text-ink-muted">Select an assigned section to open the register.</p>
      ) : registerQuery.isLoading && !activeRegister ? (
        <p className="text-sm text-ink-muted">Loading class roster...</p>
      ) : registerQuery.isError && !activeRegister ? (
        <p role="alert" className="text-sm text-status-error-text">
          Could not open this register: {registerQuery.error.message}
        </p>
      ) : activeRegister && enrolments.length === 0 ? (
        <div className="rounded-[var(--radius-button)] border border-dashed border-edge p-5 text-center">
          <p className="text-sm font-semibold text-ink">No pupils to mark</p>
          <p className="mt-1 text-xs text-ink-secondary">
            Nobody is enrolled in {activeRegister.section_name} on {formatDate(registerDate)}. Ask your
            school office to place students in this section, or choose a date after their enrolment starts.
          </p>
        </div>
      ) : activeRegister ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="text-ink-secondary">
              State: <strong className="uppercase">{activeRegister.state}</strong> • Roster v
              {activeRegister.roster_version} • Unmarked: <strong>{unmarkedCount}</strong> •
              Late cutoff: {activeRegister.late_cutoff_minutes} min
            </span>
            {activeRegister.state === "open" ? (
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={markAllPresent}
                  className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 font-medium text-ink hover:bg-surface-secondary"
                >
                  Mark All Present
                </button>
                <button
                  type="button"
                  disabled={unmarkedCount > 0 || submitMutation.isPending}
                  onClick={() => submitMutation.mutate()}
                  className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 font-medium text-white hover:bg-primary-hover disabled:opacity-50"
                >
                  {submitMutation.isPending
                    ? "Saving..."
                    : isOnline
                      ? "Submit Register"
                      : "Save Offline (Pending)"}
                </button>
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  placeholder="Correction reason..."
                  value={correctionReason}
                  onChange={(e) => setCorrectionReason(e.target.value)}
                  className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1 text-xs"
                />
                <button
                  type="button"
                  disabled={!correctionReason.trim() || correctionMutation.isPending}
                  onClick={() => correctionMutation.mutate()}
                  className="rounded-[var(--radius-button)] bg-status-warning px-3 py-1.5 font-medium text-white hover:bg-status-warning disabled:opacity-50"
                >
                  {correctionMutation.isPending ? "Saving..." : "Submit Correction"}
                </button>
              </div>
            )}
          </div>

          <div className="overflow-x-auto rounded-[var(--radius-button)] border border-edge">
            <table className="min-w-full divide-y divide-edge text-xs">
              <thead className="bg-surface-secondary text-left text-ink-secondary">
                <tr>
                  <th className="px-3 py-2">Roll #</th>
                  <th className="px-3 py-2">Pupil</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Late (min)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge bg-white">
                {enrolments.map((row) => {
                  const mark = draftMarks[row.enrolment_id];
                  return (
                    <tr key={row.enrolment_id}>
                      <td className="px-3 py-2 font-mono">{row.roll_no}</td>
                      <td className="px-3 py-2">
                        <div className="font-medium text-ink">{row.full_name}</div>
                        {row.approved_leave ? (
                          <div className="text-[11px] text-status-warning-text">
                            Approved leave: {row.approved_leave_reason}
                          </div>
                        ) : null}
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex flex-wrap gap-1">
                          {STATUS_OPTIONS.map((opt) => (
                            <button
                              key={opt.code}
                              type="button"
                              onClick={() =>
                                setDraftMarks((prev) => ({
                                  ...prev,
                                  [row.enrolment_id]: {
                                    ...prev[row.enrolment_id],
                                    status: opt.code,
                                  },
                                }))
                              }
                              className={`rounded px-2 py-1 font-medium ${
                                mark?.status === opt.code
                                  ? "bg-primary text-white"
                                  : "border border-edge text-ink-secondary hover:bg-surface-secondary"
                              }`}
                            >
                              {opt.code}
                            </button>
                          ))}
                        </div>
                      </td>
                      <td className="px-3 py-2">
                        {mark?.status === "L" ? (
                          <input
                            type="number"
                            min={0}
                            max={600}
                            value={mark.minutes_late ?? ""}
                            onChange={(e) =>
                              setDraftMarks((prev) => ({
                                ...prev,
                                [row.enrolment_id]: {
                                  ...prev[row.enrolment_id],
                                  status: "L",
                                  minutes_late: e.target.value ? Number(e.target.value) : null,
                                },
                              }))
                            }
                            className="w-20 rounded border border-edge px-2 py-1"
                          />
                        ) : (
                          "—"
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {(revisionsQuery.data ?? []).length > 0 ? (
            <div className="rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-3">
              <h3 className="text-xs font-semibold text-ink">Revision History</h3>
              <ul className="mt-2 space-y-1 text-xs text-ink-secondary">
                {(revisionsQuery.data ?? []).map((rev) => (
                  <li key={rev.id} className="flex flex-wrap justify-between gap-2">
                    <span>
                      v{rev.version} • <strong className="uppercase">{rev.action}</strong>
                      {rev.reason ? ` — ${rev.reason}` : ""}
                    </span>
                    <span className="font-mono text-ink-muted">
                      {new Date(rev.created_at).toLocaleString()}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
