import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { PlatformPage } from "./PlatformPage";
import { MySubscriptionPage } from "../subscription/MySubscriptionPage";
import { SubscriptionRestriction } from "../subscription/SubscriptionRestriction";

afterEach(() => vi.restoreAllMocks());

const plans = [
  {
    id: "p1", code: "professional", name: "Professional", monthly_price_paisa: 1000000,
    max_students: 500, max_campuses: 2, trial_days: 14, display_order: 1, version: 1,
    included_modules: ["core", "rbac", "attendance", "billing", "exams", "library"], is_active: true,
  },
  {
    id: "p2", code: "premium", name: "Premium", monthly_price_paisa: 2000000,
    max_students: 2000, max_campuses: 10, trial_days: 14, display_order: 2, version: 1,
    included_modules: ["core", "rbac", "attendance", "billing", "exams", "library", "transport"], is_active: true,
  },
];

it("lets Platform Admin compare and upgrade a trial plan without issuing an invoice", async () => {
  const sent: { method: string; path: string; body: Record<string, unknown> }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (init?.method && init.method !== "GET") {
      sent.push({ method: init.method, path, body: init.body ? JSON.parse(String(init.body)) : {} });
      return new Response(
        JSON.stringify({
          school_id: "s1", slug: "green-valley", name: "Green Valley School", status: "active",
          subscription_id: "sub1", plan_code: "premium", plan_name: "Premium",
          subscription_status: "trial", subscription_version: 2, billing_cycle: "monthly",
          trial_ends_on: "2027-01-11", current_period_end: null,
        }),
        { status: 200 }
      );
    }
    if (path.startsWith("/platform/plans")) return new Response(JSON.stringify(plans), { status: 200 });
    if (path.includes("/compare")) {
      return new Response(
        JSON.stringify({
          school_id: "s1", school_name: "Green Valley School", subscription_id: "sub1",
          current_status: "trial", current_plan: plans[0], target_plan: plans[1],
          direction: "upgrade", added_modules: ["transport"], removed_modules: [],
          retained_modules: plans[0].included_modules, school_disabled_modules: [],
          current_students: 3, current_campuses: 1, student_limit_ok: true, campus_limit_ok: true,
          can_apply_immediately: true, default_effective_mode: "immediate",
          blocking_reasons: [], warnings: [], trial_ends_on: "2027-01-11",
          current_period_end: null, monthly_price_diff_paisa: 1000000,
        }),
        { status: 200 }
      );
    }
    if (path.startsWith("/platform/subscriptions")) {
      return new Response(
        JSON.stringify({
          summary: {
            total_schools: 1, active_subscriptions: 0, trial_schools: 1, trials_expiring_7d: 0,
            expired_subscriptions: 0, suspended_schools: 0, cancelled_subscriptions: 0,
            pending_upgrade_requests: 0, outstanding_saas_paisa: 0,
          },
          items: [{
            school_id: "s1", slug: "green-valley", name: "Green Valley School", status: "active",
            subscription_id: "sub1", plan_id: "p1", plan_code: "professional", plan_name: "Professional",
            subscription_status: "trial", subscription_version: 1, billing_cycle: "monthly",
            trial_ends_on: "2027-01-11", current_period_end: null, student_count: 3, max_students: 500,
            campus_count: 1, max_campuses: 2, outstanding_paisa: 0, owner_activation_pending: false,
          }],
          total: 1, page: 1, page_size: 20,
        }),
        { status: 200 }
      );
    }
    return new Response(JSON.stringify([]), { status: 200 });
  });

  render(<QueryClientProvider client={new QueryClient()}><PlatformPage /></QueryClientProvider>);
  await screen.findByText("Green Valley School");
  fireEvent.click(screen.getByRole("button", { name: "Manage" }));
  fireEvent.click(await screen.findByRole("button", { name: "Change Plan" }));
  await screen.findByText(/Dynamic Plan Comparison \(upgrade\)/);
  fireEvent.change(screen.getByPlaceholderText(/Testing premium functionality/), {
    target: { value: "Testing premium features" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Confirm Change" }));
  await waitFor(() =>
    expect(
      sent.some(
        (s) =>
          s.path.endsWith("/platform/subscriptions/sub1/change-plan") &&
          s.body.target_plan_code === "premium" &&
          s.body.keep_current_status === true &&
          s.body.billing_method === "no_invoice"
      )
    ).toBe(true)
  );
});

it("renders accurate plan restriction message for excluded module", () => {
  const onNavigate = vi.fn();
  render(
    <SubscriptionRestriction
      code="PLAN_MODULE_NOT_INCLUDED"
      route="/office/transport"
      planCode="professional"
      moduleLabel="Transport Management"
      isOwner={true}
      onNavigate={onNavigate}
    />
  );
  expect(screen.getByText(/Transport Management — Not Included in Your Plan/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Compare Plans & Request Upgrade" }));
  expect(onNavigate).toHaveBeenCalledWith("/my-subscription");
});

it("renders My Subscription page for school owner", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).replace(/^.*\/api\/v1/, "");
    if (path === "/me") return new Response(JSON.stringify({ active_school_id: "s1" }), { status: 200 });
    return new Response(
      JSON.stringify({
        school_id: "s1", school_name: "Green Valley School", subscription_id: "sub1",
        plan_code: "professional", plan_name: "Professional", subscription_status: "trial",
        billing_cycle: "monthly", trial_ends_on: "2027-01-11", current_period_end: null,
        student_count: 3, max_students: 500, campus_count: 1, max_campuses: 2,
        plan_modules: ["core", "library"], enabled_modules: ["core", "library"],
        disabled_by_school: [], available_plans: plans, invoices: [], payments: [],
        pending_requests: [], usage_metrics: [],
      }),
      { status: 200 }
    );
  });
  render(<QueryClientProvider client={new QueryClient()}><MySubscriptionPage /></QueryClientProvider>);
  expect(await screen.findByText("My Subscription")).toBeTruthy();
  expect(screen.getByText("Professional")).toBeTruthy();
  expect(screen.getByText("3 / 500")).toBeTruthy();
});
