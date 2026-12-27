import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { DocumentsPage } from "./DocumentsPage";

const template = {
  id: "t1", school_id: "s1", doc_type: "id_card", name: "Card", version: 1, logo_url: "file:old", is_active: true,
  header_text: "Light School Attock - Identification Card", body_wording: "Keep it safe", fields_json: [],
  signature_label: "Principal", authorized_signer_name: "   Muhammad Kashif", created_at: "2026-01-01",
};
const sent: { path: string; body: Record<string, unknown> }[] = [];

function show() {
  sent.length = 0;
  URL.createObjectURL = () => "blob:preview";
  URL.revokeObjectURL = () => {};
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "");
    if (init?.method === "POST") sent.push({ path, body: JSON.parse(String(init.body)) });
    const reply = path === "/me" ? { active_school_id: "s1" }
      : path.endsWith("/files") ? { id: "new-logo" }
      : path.endsWith("/templates") ? (init?.method === "POST" ? { ...template, version: 2 } : [template])
      : path.includes("/students") ? { items: [] } : [];
    return new Response(JSON.stringify(reply), { status: 200 });
  });
  render(<QueryClientProvider client={new QueryClient()}><DocumentsPage /></QueryClientProvider>);
}
afterEach(() => vi.restoreAllMocks());

it("starts from the active template, and previews without saving", async () => {
  show();
  await screen.findByDisplayValue("Light School Attock - Identification Card");
  expect(screen.getByDisplayValue("Muhammad Kashif")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Preview Design" }));
  expect((await screen.findByAltText("ID Card preview")).getAttribute("src")).toBe("blob:preview");
  expect(sent.map((s) => s.path)).toEqual(["/schools/s1/documents/templates/preview"]);
  fireEvent.change(screen.getByLabelText("Document"), { target: { value: "admission_letter" } });
  expect(screen.queryByAltText(/preview/)).toBeNull();
  expect(screen.queryByDisplayValue("Keep it safe")).toBeNull();
});

it("uploads a logo and saves it with the template; cleared wording stays cleared", async () => {
  show();
  fireEvent.change(await screen.findByDisplayValue("Keep it safe"), { target: { value: "" } });
  fireEvent.change(screen.getByLabelText(/School logo/), {
    target: { files: [new File(["x"], "logo.png", { type: "image/png" })] },
  });
  await screen.findByText("Using logo.png");
  fireEvent.change(screen.getByLabelText("Template name"), { target: { value: "Card 2027" } });
  fireEvent.click(screen.getByRole("button", { name: "Save Template Version" }));
  await waitFor(() => expect(sent.at(-1)?.path).toBe("/schools/s1/documents/templates"));
  expect(sent.at(-1)?.body).toMatchObject({ logo_url: "file:new-logo", body_wording: "", name: "Card 2027" });
});

it("lets the school write how to pay on its fee challan", async () => {
  show();
  await screen.findByDisplayValue("Muhammad Kashif");
  fireEvent.change(screen.getByLabelText("Document"), { target: { value: "challan" } });
  expect(screen.queryByLabelText("Signed by")).toBeNull();
  fireEvent.change(screen.getByLabelText(/How to pay/), { target: { value: "Sample Bank 0000" } });
  fireEvent.click(screen.getByRole("button", { name: "Preview Design" }));
  await screen.findByAltText("Fee Challan preview");
  expect(sent.at(-1)?.body).toMatchObject({ doc_type: "challan", body_wording: "Sample Bank 0000" });
});
