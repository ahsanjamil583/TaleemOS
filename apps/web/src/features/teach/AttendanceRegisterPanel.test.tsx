import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AttendanceRegisterPanel } from "./AttendanceRegisterPanel";
import * as teachApi from "./api";
import * as offlineStore from "./offlineStore";

vi.mock("./api", async () => {
  const actual = await vi.importActual<typeof import("./api")>("./api");
  return {
    ...actual,
    getCurrentAttendanceDevice: vi.fn(),
    getSectionRegister: vi.fn(),
    listRegisterRevisions: vi.fn(),
  };
});

vi.mock("./offlineStore", async () => {
  const actual = await vi.importActual<typeof import("./offlineStore")>("./offlineStore");
  return {
    ...actual,
    listQueuedCommands: vi.fn(),
    loadCachedRoster: vi.fn(),
    saveMinimumRoster: vi.fn(),
  };
});

describe("AttendanceRegisterPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(teachApi.getCurrentAttendanceDevice).mockResolvedValue({
      device: null,
    } as never);
    vi.mocked(teachApi.listRegisterRevisions).mockResolvedValue({ revisions: [] } as never);
    vi.mocked(offlineStore.loadCachedRoster).mockResolvedValue(null);
    vi.mocked(offlineStore.saveMinimumRoster).mockResolvedValue(undefined);
  });

  it("renders all 5 attendance status options (P, A, L, LV, H) and queued conflict banner", async () => {
    vi.mocked(teachApi.getSectionRegister).mockResolvedValue({
      register_id: null,
      section_id: "sec-1",
      section_name: "Grade 6 A",
      date: "2026-12-25",
      slot: "DAY",
      roster_version: 1,
      version: 0,
      state: "open",
      allowed: ["P", "A", "L", "LV", "H"],
      late_cutoff_minutes: 15,
      policy_mode: "daily",
      enrolments: [
        {
          enrolment_id: "enr-1",
          student_id: "stu-1",
          admission_no: "ADM-01",
          full_name: "Bilal Ahmed",
          roll_no: "01",
          approved_leave: false,
          approved_leave_reason: null,
          current_status: null,
          minutes_late: null,
          reason: null,
        },
      ],
    });
    vi.mocked(offlineStore.listQueuedCommands).mockResolvedValue([
      {
        clientCommandId: "cmd-conflict-1",
        schoolId: "sch-1",
        userId: "usr-1",
        sectionId: "sec-1",
        sectionName: "Grade 6 A",
        date: "2026-12-25",
        slot: "DAY",
        rosterVersion: 1,
        expectedVersion: 0,
        marks: [{ enrolment_id: "enr-1", status: "P", minutes_late: null, reason: null }],
        status: "conflict",
        conflictDetail: "Register changed on server",
        currentServerVersion: 2,
        createdAt: 1000,
      },
    ]);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AttendanceRegisterPanel
          schoolId="sch-1"
          userId="usr-1"
          dailyView={{
            assigned_classes: [
              {
                section_id: "sec-1",
                section_name: "Grade 6 A",
                campus_id: "camp-1",
                campus_name: "Main",
                grade_name: "Grade 6",
              },
            ],
          } as never}
        />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Bilal Ahmed")).toBeInTheDocument();
    });

    for (const code of ["P", "A", "L", "LV", "H"]) {
      expect(screen.getByRole("button", { name: code })).toBeInTheDocument();
    }
    expect(screen.getByText(/Register changed on server/i)).toBeInTheDocument();
  });
});
