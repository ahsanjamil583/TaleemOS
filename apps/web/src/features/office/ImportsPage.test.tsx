import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import * as authApi from "../auth/api";
import * as officeApi from "./api";
import { ImportsPage } from "./ImportsPage";

vi.mock("../auth/api");
vi.mock("./api");
vi.mock("./RegisterScan", () => ({ RegisterScan: () => null }));

const batch = {
  id: "b-1",
  import_type: "students",
  source_filename: "roster.csv",
  file_format: "csv",
  status: "mapped",
  headers: ["year", "section"],
  column_mapping: { year: "year", section: "section" },
  total_rows: 1,
  valid_rows: 0,
  error_rows: 1,
  committed_rows: 0,
};
const errors = [
  'Unknown school year: 1999. Available academic years: "Year" (code Y)',
  'Unknown section: Z. Available sections: "Section A" (code a, Grade 7, Main)',
];

beforeEach(() => {
  vi.mocked(authApi.fetchMe).mockResolvedValue({ active_school_id: "sch-1" } as never);
  vi.mocked(officeApi.listImportBatches).mockResolvedValue([batch] as never);
  vi.mocked(officeApi.getImportBatch).mockResolvedValue({
    batch,
    rows: [
      { id: "r-1", row_number: 1, row_status: "error", is_valid: false, errors, normalized_data: {} },
    ],
  } as never);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ImportsPage />
    </QueryClientProvider>
  );
});

it("downloads the sample for the chosen roster type and reports a failure", async () => {
  vi.mocked(officeApi.downloadImportSampleCsv).mockResolvedValueOnce(undefined);
  const button = await screen.findByRole("button", { name: "Download Sample CSV" });
  fireEvent.click(button);
  await waitFor(() =>
    expect(officeApi.downloadImportSampleCsv).toHaveBeenCalledWith("sch-1", "students")
  );
  await waitFor(() => expect(button).toBeEnabled());

  vi.mocked(officeApi.downloadImportSampleCsv).mockRejectedValueOnce(
    new Error("Sample download failed (403)")
  );
  fireEvent.change(screen.getByDisplayValue("Students & Enrolments"), {
    target: { value: "staff" },
  });
  fireEvent.click(button);
  expect(await screen.findByText("Sample download failed (403)")).toBeInTheDocument();
  expect(officeApi.downloadImportSampleCsv).toHaveBeenLastCalledWith("sch-1", "staff");
});

it("lists each row error with the values that can be used", async () => {
  fireEvent.click(await screen.findByRole("button", { name: /roster\.csv/ }));
  for (const text of errors) {
    expect((await screen.findByText(text)).tagName).toBe("LI");
  }
});
