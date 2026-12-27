import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { HomeworkPanel } from "./HomeworkPanel";

it("sends a start and an end date, and refuses dates the wrong way round", async () => {
  let sent: Record<string, unknown> | null = null;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (_url, init) => {
    if (init?.method !== "POST") return new Response("[]", { status: 200 });
    sent = JSON.parse(String(init.body));
    return new Response(JSON.stringify({ id: "h1", frozen_recipient_count: 3 }), { status: 200 });
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <HomeworkPanel schoolId="s1" classes={[{ section_id: "a", label: "Grade 7" } as never]} />
    </QueryClientProvider>
  );
  const type = (el: HTMLElement, value: string) => fireEvent.change(el, { target: { value } });
  const publish = screen.getByRole("button", { name: "Publish Homework" }) as HTMLButtonElement;
  type(screen.getByPlaceholderText("Homework title"), "Task 1");
  type(screen.getByPlaceholderText("Instructions..."), "Read chapter 3");
  type(screen.getByLabelText("Start date"), "2030-03-10");
  // Moving the start past the end carries the end along.
  expect((screen.getByLabelText("End date (due)") as HTMLInputElement).value).toBe("2030-03-10");
  type(screen.getByLabelText("End date (due)"), "2030-03-09");
  expect(screen.getByRole("alert").textContent).toMatch(/on or after the start date/);
  expect(publish.disabled).toBe(true);
  type(screen.getByLabelText("End date (due)"), "2030-03-15");
  fireEvent.click(publish);
  await waitFor(() => expect(sent).toMatchObject({ starts_on: "2030-03-10", due_date: "2030-03-15" }));
  vi.restoreAllMocks();
});
