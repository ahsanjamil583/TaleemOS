import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as authApi from "../auth/api";
import { ApplicationDesk } from "./Applications";

vi.mock("../auth/api", () => ({ apiRequest: vi.fn() }));

const DOCS = ["B-Form", "Photo"];
let candidate: Record<string, unknown>;
let policies: unknown[];
let rejected: string[];
let uploads: string[];

beforeEach(() => {
  policies = [{ domain: "admissions", is_active: true }];
  rejected = [];
  uploads = [];
  candidate = {
    id: "app-1",
    version: 1,
    reference: "ref",
    name: "Applicant",
    phone: "1",
    answers: {},
    documents: [],
    missing: [...DOCS],
    review_at: "2027-01-02T00:00:00Z",
    assessment_at: null,
    assessment_note: null,
    status: "submitted",
  };
  vi.mocked(authApi.apiRequest).mockImplementation(async (path: string, init?: RequestInit) => {
    if (path.endsWith("/documents")) {
      const { label } = JSON.parse(String(init?.body));
      uploads.push(label);
      if (rejected.includes(label)) return { label, status: "rejected" } as never;
      candidate = {
        ...candidate,
        version: Number(candidate.version) + 1,
        missing: (candidate.missing as string[]).filter((k) => k !== label),
      };
      return { label, status: "approved" } as never;
    }
    if (path.endsWith("/approval-policies")) return policies as never;
    if (path.endsWith("/applications"))
      return { items: [candidate], sections: [], next_cursor: null } as never;
    return { version: 1, definition: { fields: [], documents: [], review_days: 7 } } as never;
  });
});

async function open() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ApplicationDesk
        actor="u"
        school={{ school_id: "s", school_permissions: ["setup.manage", "students.manage"] } as never}
      />
    </QueryClientProvider>
  );
  return screen.findByRole("button", { name: "Send for approval", hidden: true });
}
const choose = (label: string) =>
  fireEvent.change(screen.getByLabelText(new RegExp(`^${label} ·`)), {
    target: { files: [new File(["x"], `${label}.png`, { type: "image/png" })] },
  });

describe("application review", () => {
  it("uploads every chosen document at once and then allows sending", async () => {
    const send = await open();
    expect(send).toBeDisabled();
    expect(screen.getByText(/Upload these first: B-Form, Photo/)).toBeInTheDocument();
    DOCS.forEach(choose);
    fireEvent.click(screen.getByRole("button", { name: "Upload 2 chosen documents", hidden: true }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Send for approval", hidden: true })).toBeEnabled()
    );
    expect(uploads).toEqual(DOCS);
  });

  it("keeps a refused document on the list and says why", async () => {
    rejected = ["B-Form"];
    await open();
    DOCS.forEach(choose);
    fireEvent.click(screen.getByRole("button", { name: "Upload 2 chosen documents", hidden: true }));
    expect(await screen.findByText(/B-Form · not accepted/)).toHaveTextContent("Photo · uploaded");
    expect(await screen.findByText(/Upload these first: B-Form\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send for approval", hidden: true })).toBeDisabled();
  });

  it("explains a future assessment and a missing approver", async () => {
    candidate.missing = [];
    candidate.assessment_at = new Date(Date.now() + 86_400_000).toISOString();
    policies = [];
    expect(await open()).toBeDisabled();
    expect(screen.getByText(/The assessment is set for/)).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "Choose who approves admissions", hidden: true })
    ).toBeInTheDocument();
  });
});
