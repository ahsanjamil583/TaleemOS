import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AttendanceRegisterPanel } from "./AttendanceRegisterPanel";
import { classChoices } from "./classChoices";
import * as teachApi from "./api";
import * as offlineStore from "./offlineStore";

vi.mock("./api", async () => {
  const actual = await vi.importActual<typeof import("./api")>("./api");
  return {
    ...actual,
    getCurrentAttendanceDevice: vi.fn(),
    getSectionRegister: vi.fn(),
    listRegisterRevisions: vi.fn(),
    submitSectionRegister: vi.fn(),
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
          classes={[{ section_id: "sec-1", label: "Grade 6 A" }]}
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

  const pupil = (n: number) => ({
    enrolment_id: `enr-${n}`,
    student_id: `stu-${n}`,
    admission_no: `ADM-${n}`,
    full_name: `Pupil ${n}`,
    roll_no: `${n}`,
    approved_leave: false,
    approved_leave_reason: null,
    current_status: null,
    minutes_late: null,
    reason: null,
  });

  function open(enrolments: ReturnType<typeof pupil>[]) {
    vi.mocked(offlineStore.listQueuedCommands).mockResolvedValue([]);
    vi.mocked(teachApi.getSectionRegister).mockResolvedValue({
      register_id: null,
      section_id: "sec-1",
      section_name: "Section A",
      date: "2026-12-26",
      slot: "DAY",
      roster_version: 0,
      version: 0,
      state: "open",
      allowed: ["P", "A", "L", "LV", "H"],
      late_cutoff_minutes: 15,
      policy_mode: "daily",
      enrolments,
    } as never);
    const subject = (id: string) => ({
      assignment_id: id,
      section_id: "sec-1",
      section_name: "Section A",
      class_name: "Grade 7",
    });
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <AttendanceRegisterPanel
          schoolId="sch-1"
          userId="usr-1"
          classes={classChoices([subject("english"), subject("urdu")] as never)}
        />
      </QueryClientProvider>
    );
  }

  it("explains an empty section instead of offering buttons that cannot work", async () => {
    open([]);
    expect(await screen.findByText("No pupils to mark")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /mark all present/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /submit register/i })).not.toBeInTheDocument();
    // Two subjects in one section are still one register.
    expect(screen.getAllByRole("option", { name: "Grade 7 - Section A" })).toHaveLength(1);
  });

  it("marks everyone present, keeps an exception, and submits", async () => {
    vi.mocked(teachApi.submitSectionRegister).mockResolvedValue({
      state: "submitted",
      version: 1,
      absence_events: 1,
    } as never);
    open([pupil(1), pupil(2)]);
    await screen.findByText("Pupil 2");
    const submit = screen.getByRole("button", { name: /submit register/i });
    expect(submit).toBeDisabled();
    fireEvent.click(screen.getAllByRole("button", { name: "A" })[1]);
    fireEvent.click(screen.getByRole("button", { name: /mark all present/i }));
    fireEvent.click(submit);
    expect(await screen.findByText(/1 absence event/i)).toBeInTheDocument();
    const marks = vi.mocked(teachApi.submitSectionRegister).mock.calls[0][1].marks;
    expect(marks.map((m) => m.status)).toEqual(["P", "A"]);
  });
});
