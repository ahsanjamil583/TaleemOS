import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import type { OcrBatchOut } from "../../generated/schema";
import * as api from "./api";
import { RegisterScan } from "./RegisterScan";

vi.mock("./api");

const record = {
  admission_no: "1001",
  student_name: "احمد علی",
  year: "Year",
  section: "Section A",
  roll_no: "12",
  guardian_ref: "",
  phone: "",
  gender: "",
  date_of_birth: "",
};
const uploaded: OcrBatchOut = {
  id: "s-1",
  source_filename: "register.jpg",
  status: "staged",
  created_at: "2026-12-27T00:00:00Z",
  expires_at: "2027-01-03T00:00:00Z",
  page_count: 1,
  pages: [
    { page_number: 1, source_filename: "register.jpg", content_type: "image/jpeg", status: "pending", error: null },
  ],
  rows: [],
  year_options: ["Year"],
  section_options: ["Section A"],
  committed_rows: 0,
  skipped_rows: 0,
};
const read: OcrBatchOut = {
  ...uploaded,
  pages: [{ ...uploaded.pages[0]!, status: "done" }],
  rows: [
    {
      id: "r-1",
      row_number: 1,
      page_number: 1,
      read_json: record,
      corrected_json: record,
      unsure_fields: ["admission_no"],
      errors: ["Student admission_no already exists: 1001"],
      human_verified: false,
    },
  ],
};

function open(engine_ready = true) {
  vi.mocked(api.getOcrOverview).mockResolvedValue({
    engine_ready,
    engine_notice: "Pages are sent to Groq.",
    max_upload_bytes: 20_971_520,
    max_pages: 30,
    batches: [],
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RegisterScan schoolId="sch-1" />
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  URL.createObjectURL = vi.fn(() => "blob:page");
  URL.revokeObjectURL = vi.fn();
  vi.mocked(api.fetchOcrPage).mockResolvedValue(new Blob(["x"], { type: "image/jpeg" }));
  vi.mocked(api.uploadOcrRegister).mockResolvedValue(uploaded);
  vi.mocked(api.readOcrPage).mockResolvedValue(read);
  vi.mocked(api.getOcrRegister).mockResolvedValue(read);
});

it("uploads, shows the page beside its students, and needs a check before approval", async () => {
  open();
  fireEvent.change(await screen.findByLabelText(/Register pages/), {
    target: { files: [new File(["scan"], "register.jpg", { type: "image/jpeg" })] },
  });
  fireEvent.click(screen.getByRole("button", { name: "Upload Scanned Register" }));

  const row = await screen.findByRole("listitem", { name: "احمد علی" });
  expect(await screen.findByAltText("Page 1 of the scanned register")).toBeInTheDocument();
  expect(api.readOcrPage).toHaveBeenCalledWith("sch-1", "s-1", 1);
  expect(within(row).getByText(/already exists: 1001/)).toBeInTheDocument();
  expect(within(row).getByText("Hard to read: check")).toBeInTheDocument();
  const approve = screen.getByRole("button", { name: "Approve Verified Students" });
  expect(approve).toBeDisabled();

  const fixed = { ...record, admission_no: "1002" };
  vi.mocked(api.saveOcrRow).mockResolvedValue({
    ...read,
    rows: [{ ...read.rows[0]!, corrected_json: fixed, errors: [], human_verified: true }],
  });
  fireEvent.change(within(row).getByLabelText(/Admission no/), { target: { value: "1002" } });
  expect(within(row).queryByText("Hard to read: check")).not.toBeInTheDocument();
  fireEvent.click(within(row).getByRole("button", { name: /Save and verify/ }));
  await waitFor(() => expect(approve).toBeEnabled());
  expect(api.saveOcrRow).toHaveBeenCalledWith("sch-1", "r-1", {
    corrected_json: fixed,
    human_verified: true,
  });

  vi.mocked(api.approveOcrRegister).mockResolvedValue({ ...read, status: "reviewed" });
  fireEvent.click(approve);
  const save = await screen.findByRole("button", { name: "Save to Student Records" });
  vi.mocked(api.commitOcrRegister).mockResolvedValue({
    ...read,
    status: "committed",
    committed_rows: 1,
  });
  fireEvent.click(save);
  expect(await screen.findByText("Saved 1 student.")).toBeInTheDocument();
});

it("explains when scans cannot be read, and offers no upload or sample", async () => {
  open(false);
  expect(await screen.findByText(/not set up on this server yet/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Upload|Sample/ })).not.toBeInTheDocument();
});
