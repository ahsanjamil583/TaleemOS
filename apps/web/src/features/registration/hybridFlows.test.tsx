import type { ReactElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AdminLoginPage } from "../admin/AdminLoginPage";
import { LoginPage } from "../auth/LoginPage";
import { LandingPage } from "../marketing/LandingPage";
import { RegistrationRequestsSection } from "../platform/RegistrationRequestsSection";
import { ActivateAccountPage } from "./ActivateAccountPage";
import { RegisterSchoolPage } from "./RegisterSchoolPage";
import { RegistrationStatusPage } from "./RegistrationStatusPage";

type Reply = { status?: number; body: unknown };
type Call = { method: string; path: string; body: Record<string, unknown> };

let calls: Call[] = [];

function mockApi(routes: Record<string, Reply>) {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input).replace("/api/v1", "");
    const method = init?.method ?? "GET";
    calls.push({ method, path, body: init?.body ? JSON.parse(String(init.body)) : {} });
    const reply = routes[`${method} ${path}`];
    if (!reply) throw new Error(`Unexpected request: ${method} ${path}`);
    return new Response(JSON.stringify(reply.body), {
      status: reply.status ?? 200,
      headers: { "Content-Type": "application/json" },
    });
  });
}

function show(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const type = (label: RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name: RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const sent = (path: string) => calls.find((c) => c.path === path);

const TRACKING = { tracking_ref: "REG-1A2B3C4D", tracking_token: "t".repeat(43) };
const PLAN = { code: "starter", name: "Starter", monthly_price_paisa: 500000, currency: "PKR" };
const STATUS = {
  ...TRACKING,
  tracking_token: undefined,
  status: "pending_review",
  school_name: "Crescent",
  requested_slug: "crescent",
  plan_code: "starter",
  owner_full_name: "Ayesha",
  owner_email: "a@example.test",
  contact_channel: "email",
  review_note: null,
  applicant_response: null,
  contact_verified: true,
  submitted_at: "2026-12-26T00:00:00Z",
  reviewed_at: null,
  activation_pending: false,
};

beforeEach(() => {
  calls = [];
  sessionStorage.clear();
  window.history.replaceState({}, "", "/");
});
afterEach(() => vi.restoreAllMocks());

describe("public registration", () => {
  it("is reachable from the landing page", () => {
    const onNavigate = vi.fn();
    render(<LandingPage onNavigate={onNavigate} />);
    fireEvent.click(screen.getAllByRole("button", { name: /register your school/i })[0]);
    expect(onNavigate).toHaveBeenCalledWith("/register-school");
  });

  async function fillAndSubmit(byPhone: boolean, sendCode: Reply, verify: Reply = { body: STATUS }) {
    mockApi({
      "GET /registration/options": {
        body: {
          plans: [PLAN],
          channels: [
            { channel: "email", mode: "external" },
            { channel: "phone", mode: "development" },
          ],
        },
      },
      "POST /registration/requests": {
        status: 201,
        body: {
          request_id: "r1",
          ...TRACKING,
          status: "pending_verification",
          contact_channel: byPhone ? "phone" : "email",
        },
      },
      "POST /registration/requests/send-code": sendCode,
      "POST /registration/requests/verify": verify,
    });
    show(<RegisterSchoolPage onNavigate={vi.fn()} />);
    if (byPhone) fireEvent.click(await screen.findByRole("radio", { name: "Phone" }));
    type(/school name/i, "Crescent Grammar");
    type(/your full name/i, "Ayesha Khan");
    type(/your email/i, "a@example.test");
    type(/your phone/i, "0300 1234567");
    click(/continue/i);
    fireEvent.click(await screen.findByRole("radio", { name: /starter/i }));
    click(/submit application/i);
    await screen.findByLabelText(/verification code/i);
  }

  const CODE_SENT = {
    contact_channel: "email",
    delivery: "sent",
    expires_in_seconds: 600,
    resend_after_seconds: 30,
    dev_verification_code: null,
  };

  it("applies, verifies and keeps the tracking token out of URLs", async () => {
    await fillAndSubmit(true, {
      body: {
        ...CODE_SENT,
        contact_channel: "phone",
        delivery: "development",
        dev_verification_code: "482913",
      },
    });
    expect(sent("/registration/requests/send-code")).toBeUndefined();
    click(/send verification code/i);
    expect(sent("/registration/requests")!.body).toMatchObject({
      requested_slug: "crescent-grammar",
      contact_channel: "phone",
      locale: "en",
    });
    expect(await screen.findByText(/no message was sent/i)).toBeInTheDocument();

    type(/verification code/i, "482913");
    click(/^verify phone$/i);
    await screen.findByRole("heading", { name: /application submitted/i });
    expect(sent("/registration/requests/verify")!.body).toMatchObject(TRACKING);
    expect(calls.every((c) => !c.path.includes(TRACKING.tracking_token))).toBe(true);
    expect(window.location.href).not.toContain(TRACKING.tracking_token);
  });

  it("sends an email code, holds back resending, and shows why a code was refused", async () => {
    await fillAndSubmit(
      false,
      { body: CODE_SENT },
      { status: 400, body: { detail: "That code is incorrect. 4 attempts left." } }
    );
    expect(screen.getByRole("button", { name: /^verify email$/i })).toBeDisabled();
    click(/send verification code/i);
    expect(await screen.findByText(/code sent to your email/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /resend code in \d+s/i })).toBeDisabled();

    type(/verification code/i, "12 34-56");
    click(/^verify email$/i);
    expect(await screen.findByText(/4 attempts left/i)).toBeInTheDocument();
    expect(sent("/registration/requests/verify")!.body).toMatchObject({ code: "123456" });
  });

  it("does not claim a code was sent when delivery failed, and allows a retry", async () => {
    await fillAndSubmit(false, {
      status: 502,
      body: { detail: "We could not send your code. Check the address and try again." },
    });
    click(/send verification code/i);
    expect(await screen.findByRole("alert")).toHaveTextContent(/could not send your code/i);
    expect(screen.queryByText(/code sent to/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /send verification code/i })).toBeEnabled();
  });

  it("closes the form when no contact can be verified", async () => {
    mockApi({ "GET /registration/options": { body: { plans: [PLAN], channels: [] } } });
    show(<RegisterSchoolPage onNavigate={vi.fn()} />);
    expect(await screen.findByText(/registration is closed/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/school name/i)).not.toBeInTheDocument();
  });

  it("lets the applicant answer a request for information", async () => {
    sessionStorage.setItem("taleemos.registration", JSON.stringify(TRACKING));
    mockApi({
      "POST /registration/requests/status": {
        body: { ...STATUS, status: "info_requested", review_note: "Which board?" },
      },
      "POST /registration/requests/respond": {
        body: { ...STATUS, applicant_response: "Punjab board" },
      },
    });
    show(<RegistrationStatusPage onNavigate={vi.fn()} />);
    click(/check status/i);
    expect(await screen.findByText("Which board?")).toBeInTheDocument();
    type(/your reply/i, "Punjab board");
    click(/send reply/i);
    expect(await screen.findByText("Under review")).toBeInTheDocument();
    expect(sent("/registration/requests/respond")!.body).toEqual({
      ...TRACKING,
      message: "Punjab board",
    });
  });

  it("activates from the link, removes the token from the address bar, then goes to setup", async () => {
    window.history.replaceState({}, "", "/activate#token=secret-activation-token-value");
    mockApi({
      "POST /registration/activate": {
        body: { activated: true, login_identifier: "a@example.test", school_slug: "crescent" },
      },
    });
    const onNavigate = vi.fn();
    show(<ActivateAccountPage onNavigate={onNavigate} />);
    await waitFor(() => expect(window.location.hash).toBe(""));
    type(/new password/i, "Correct-Horse-9");
    type(/confirm password/i, "different");
    click(/activate account/i);
    expect(screen.getByRole("alert")).toHaveTextContent(/do not match/i);
    expect(calls).toHaveLength(0);

    type(/confirm password/i, "Correct-Horse-9");
    click(/activate account/i);
    fireEvent.click(await screen.findByRole("button", { name: /go to sign in/i }));
    expect(calls[0].body.token).toBe("secret-activation-token-value");
    expect(onNavigate).toHaveBeenCalledWith("/login?next=/setup");
  });
});

describe("hybrid sign-in", () => {
  const session = (over: Record<string, unknown>) => ({
    body: { session_id: "s", mfa_required: true, mfa_verified: false, ...over },
  });

  it("asks for platform access on the admin page and walks through first-time MFA", async () => {
    mockApi({
      "POST /sessions": session({ audience: "platform", mfa_enrollment_required: true }),
      "POST /sessions/mfa/enroll": {
        body: { secret: "ABCD2345", otpauth_uri: "otpauth://totp/x", recovery_codes: ["R1", "R2"] },
      },
      "POST /sessions/mfa/confirm": session({ mfa_verified: true }),
    });
    const onSuccess = vi.fn();
    show(<AdminLoginPage onSuccess={onSuccess} />);
    type(/operator email/i, "op@example.test");
    type(/password/i, "pw-pw-pw");
    click(/continue/i);
    fireEvent.click(await screen.findByRole("button", { name: /set up authenticator/i }));
    expect(await screen.findByTestId("mfa-secret")).toHaveTextContent("ABCD2345");
    expect(sent("/sessions")!.body.audience).toBe("platform");
    expect(onSuccess).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("checkbox"));
    type(/6-digit code/i, "123456");
    click(/finish setup/i);
    await waitFor(() => expect(onSuccess).toHaveBeenCalledOnce());
  });

  it("shows the backend's refusal to a non-operator", async () => {
    mockApi({
      "POST /sessions": { status: 403, body: { detail: "This sign-in page is for platform operators only" } },
    });
    const onSuccess = vi.fn();
    show(<AdminLoginPage onSuccess={onSuccess} />);
    type(/operator email/i, "teacher@example.test");
    type(/password/i, "pw-pw-pw");
    click(/continue/i);
    expect(await screen.findByRole("alert")).toHaveTextContent(/platform operators only/i);
    expect(onSuccess).not.toHaveBeenCalled();
  });

  it("asks an already-enrolled user for a code on the school page", async () => {
    mockApi({ "POST /sessions": session({ audience: "school", mfa_enrollment_required: false }) });
    show(<LoginPage onSuccess={vi.fn()} />);
    type(/email or phone/i, "owner@example.test");
    type(/^password$/i, "pw-pw-pw");
    fireEvent.submit(screen.getByLabelText(/^password$/i).closest("form")!);
    expect(await screen.findByLabelText(/verification code/i)).toBeInTheDocument();
    expect(sent("/sessions")!.body.audience).toBeUndefined();
  });
});

describe("operator review", () => {
  const row = {
    id: "r1",
    school_name: "Crescent",
    requested_slug: "crescent",
    city: "Lahore",
    estimated_students: 400,
    owner_full_name: "Ayesha",
    owner_email: "a@example.test",
    owner_phone: null,
    plan_code: "starter",
    locale: "en",
    status: "pending_review",
    contact_channel: "email",
    contact_verified_at: "2026-12-26T00:00:00Z",
    existing_account: true,
    review_note: null,
    applicant_response: null,
    applicant_responded_at: null,
    reviewed_at: null,
    provisioned_school_id: null,
    activated_at: null,
    created_at: "2026-12-26T00:00:00Z",
  };
  const plans = [
    { ...PLAN, id: "p1", max_students: 1, max_campuses: 1, included_modules: [], is_active: true },
  ];

  it("approves with an explicit opt-in for an existing account", async () => {
    mockApi({
      "GET /platform/registration-requests?status_filter=pending_review": { body: [row] },
      "POST /platform/registration-requests/r1/approve": {
        body: {
          request_id: "r1",
          school_id: "s1",
          slug: "crescent",
          subscription_status: "trial",
          owner_activation: {
            delivery: "unavailable",
            channel: "email",
            destination: "a@example.test",
            expires_at: "2026-12-29T00:00:00Z",
            dev_activation_url: null,
          },
        },
      },
    });
    show(<RegistrationRequestsSection plans={plans} />);
    fireEvent.click(await screen.findByRole("button", { name: /^approve$/i }));
    const optIn = screen.getByRole("checkbox", { name: /already has a taleemos account/i });
    expect(optIn).toBeRequired();
    fireEvent.click(optIn);
    click(/approve and create school/i);
    expect(await screen.findByRole("alert")).toHaveTextContent(/was not delivered/i);
    expect(sent("/platform/registration-requests/r1/approve")!.body).toMatchObject({
      reuse_existing_user: true,
      subscription_status: "trial",
    });
  });
});
