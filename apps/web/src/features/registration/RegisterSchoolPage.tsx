import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Button, Card, Icon, Input, Select } from "../../shared/ui";
import {
  getRegistrationOptions,
  submitSchoolRegistration,
  type ContactChannel,
  type RegistrationSubmitResponse,
} from "./api";
import { rememberTracking } from "./tracking";
import { VerifyContactForm } from "./VerifyContactForm";

type Step = "details" | "plan" | "verify" | "done";

const STEPS: Array<{ key: Step; label: string }> = [
  { key: "details", label: "Your school" },
  { key: "plan", label: "Choose a plan" },
  { key: "verify", label: "Verify contact" },
  { key: "done", label: "Submitted" },
];

function slugify(value: string): string {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 100);
}

function formatPkr(paisa: number): string {
  return `PKR ${(paisa / 100).toLocaleString("en-PK")}`;
}

/**
 * Method B, steps 1-5: a school owner applies for an account.
 *
 * Nothing is provisioned here. Submitting creates a pending application only;
 * a Platform Operator must approve it before any tenant exists.
 */
export function RegisterSchoolPage({
  onNavigate,
}: {
  onNavigate: (path: string) => void;
}) {
  const [step, setStep] = useState<Step>("details");
  const [schoolName, setSchoolName] = useState("");
  const [slug, setSlug] = useState("");
  const [city, setCity] = useState("");
  const [estimatedStudents, setEstimatedStudents] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [ownerEmail, setOwnerEmail] = useState("");
  const [ownerPhone, setOwnerPhone] = useState("");
  const [planCode, setPlanCode] = useState("");
  const [locale, setLocale] = useState<"en" | "ur">("en");
  const [chosenChannel, setChosenChannel] = useState<ContactChannel>("email");
  const [error, setError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState<RegistrationSubmitResponse | null>(null);

  const optionsQuery = useQuery({
    queryKey: ["registration", "options"],
    queryFn: getRegistrationOptions,
  });
  const channels = optionsQuery.data?.channels ?? [];
  // Falls back to whichever channel this deployment can actually use.
  const channel = channels.some((c) => c.channel === chosenChannel)
    ? chosenChannel
    : (channels[0]?.channel ?? chosenChannel);
  const contact = channel === "phone" ? ownerPhone : ownerEmail;

  const submitMutation = useMutation({
    mutationFn: submitSchoolRegistration,
    onSuccess: (data) => {
      setSubmitted(data);
      rememberTracking(data);
      setStep("verify");
      setError(null);
    },
    onError: (e: unknown) =>
      setError(e instanceof Error ? e.message : "Could not submit your application"),
  });

  function handleDetails(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setStep("plan");
  }

  function handlePlan(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!planCode) {
      setError("Select a plan to continue");
      return;
    }
    submitMutation.mutate({
      school_name: schoolName,
      requested_slug: slugify(slug || schoolName),
      city: city || null,
      estimated_students: estimatedStudents ? Number(estimatedStudents) : null,
      owner_full_name: ownerName,
      owner_email: ownerEmail,
      owner_phone: ownerPhone || null,
      plan_code: planCode,
      locale,
      contact_channel: channel,
    });
  }

  const stepIndex = STEPS.findIndex((s) => s.key === step);

  return (
    <div className="min-h-screen bg-canvas px-4 py-10 sm:py-16">
      <div className="mx-auto max-w-2xl">
        <header className="mb-8 text-center">
          <button
            type="button"
            onClick={() => onNavigate("/")}
            className="mb-4 inline-flex items-center gap-2 text-sm font-medium text-ink-muted hover:text-primary"
          >
            <Icon name="chevronLeft" size={15} />
            Back to TaleemOS
          </button>
          <h1 className="t-page-heading">Register your school</h1>
          <p className="mt-2 text-sm text-ink-secondary">
            Tell us about your school. A member of our team reviews every
            application before your account is created.
          </p>
        </header>

        {/* Progress */}
        <ol className="mb-6 flex items-center gap-2" aria-label="Progress">
          {STEPS.map((s, i) => (
            <li key={s.key} className="flex flex-1 items-center gap-2">
              <span
                aria-current={s.key === step ? "step" : undefined}
                className={[
                  "flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
                  i < stepIndex
                    ? "bg-primary text-white"
                    : i === stepIndex
                      ? "bg-sage text-white"
                      : "bg-surface-secondary text-ink-muted",
                ].join(" ")}
              >
                {i < stepIndex ? <Icon name="approvals" size={14} /> : i + 1}
              </span>
              <span className="hidden text-xs font-medium text-ink-secondary sm:block">
                {s.label}
              </span>
              {i < STEPS.length - 1 ? (
                <span className="h-px flex-1 bg-edge" aria-hidden="true" />
              ) : null}
            </li>
          ))}
        </ol>

        {error ? (
          <p
            role="alert"
            className="mb-4 rounded-[var(--radius-input)] border border-status-error bg-status-error-bg px-4 py-3 text-sm text-status-error-text"
          >
            {error}
          </p>
        ) : null}

        {optionsQuery.data && channels.length === 0 ? (
          <Card className="text-center">
            <h2 className="t-card-heading">Online registration is closed right now</h2>
            <p className="mt-2 text-sm text-ink-secondary">
              We cannot verify contact details at the moment, so we are not taking applications
              online. Please contact our team and we will set up your school for you.
            </p>
          </Card>
        ) : step === "details" ? (
          <Card>
            <form onSubmit={handleDetails} className="space-y-4">
              <h2 className="t-card-heading">School &amp; owner details</h2>
              <Input
                label="School name"
                id="reg-school-name"
                required
                value={schoolName}
                onChange={(e) => setSchoolName(e.target.value)}
                placeholder="Crescent Grammar School"
              />
              <Input
                label="School address (optional — used in your TaleemOS web address)"
                id="reg-slug"
                value={slug}
                onChange={(e) => setSlug(e.target.value)}
                placeholder="crescent-grammar"
              />
              <div className="grid gap-4 sm:grid-cols-2">
                <Input
                  label="City"
                  id="reg-city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="Lahore"
                />
                <Input
                  label="Approximate pupils"
                  id="reg-students"
                  type="number"
                  min={1}
                  value={estimatedStudents}
                  onChange={(e) => setEstimatedStudents(e.target.value)}
                  placeholder="450"
                />
              </div>
              <Select
                label="Main language for parents"
                id="reg-locale"
                value={locale}
                onChange={(e) => setLocale(e.target.value as "en" | "ur")}
              >
                <option value="en">English</option>
                <option value="ur">Urdu</option>
              </Select>
              <hr className="border-edge" />
              <Input
                label="Your full name"
                id="reg-owner-name"
                required
                value={ownerName}
                onChange={(e) => setOwnerName(e.target.value)}
                placeholder="Ayesha Khan"
              />
              <Input
                label="Your email"
                id="reg-owner-email"
                type="email"
                required
                value={ownerEmail}
                onChange={(e) => setOwnerEmail(e.target.value)}
                placeholder="owner@crescent.example"
              />
              <Input
                label={channel === "phone" ? "Your phone" : "Your phone (optional)"}
                id="reg-owner-phone"
                type="tel"
                required={channel === "phone"}
                value={ownerPhone}
                onChange={(e) => setOwnerPhone(e.target.value)}
                placeholder="03001234567"
              />
              {channels.length > 1 ? (
                <fieldset>
                  <legend className="text-xs font-medium text-ink-secondary">
                    How should we verify you? You will also sign in with this.
                  </legend>
                  <div className="mt-2 flex gap-5">
                    {channels.map((c) => (
                      <label key={c.channel} className="flex items-center gap-2 text-sm text-ink">
                        <input
                          type="radio"
                          name="contact-channel"
                          value={c.channel}
                          checked={channel === c.channel}
                          onChange={() => setChosenChannel(c.channel)}
                          className="accent-[var(--primary)]"
                        />
                        {c.channel === "email" ? "Email" : "Phone"}
                      </label>
                    ))}
                  </div>
                </fieldset>
              ) : null}
              <p className="text-xs text-ink-muted">
                You will choose your own password later, after approval. We never
                ask for it here and our staff never see it.
              </p>
              <Button type="submit" className="w-full">
                Continue
              </Button>
            </form>
          </Card>
        ) : null}

        {step === "plan" ? (
          <Card>
            <form onSubmit={handlePlan} className="space-y-4">
              <h2 className="t-card-heading">Choose a plan</h2>
              {optionsQuery.isLoading ? (
                <p className="text-sm text-ink-muted">Loading plans...</p>
              ) : optionsQuery.isError ? (
                <p className="text-sm text-status-error-text">
                  Could not load plans. Please try again.
                </p>
              ) : (
                <div className="space-y-2">
                  {(optionsQuery.data?.plans ?? []).map((p) => (
                    <label
                      key={p.code}
                      className={[
                        "flex cursor-pointer items-center justify-between gap-3 rounded-[var(--radius-input)] border p-4 transition-colors",
                        planCode === p.code
                          ? "border-sage bg-soft-accent"
                          : "border-edge bg-surface hover:bg-soft-accent",
                      ].join(" ")}
                    >
                      <span className="flex items-center gap-3">
                        <input
                          type="radio"
                          name="plan"
                          value={p.code}
                          checked={planCode === p.code}
                          onChange={() => setPlanCode(p.code)}
                          className="accent-[var(--primary)]"
                        />
                        <span>
                          <span className="block text-sm font-semibold text-ink">
                            {p.name}
                          </span>
                          <span className="block text-xs text-ink-muted">{p.code}</span>
                        </span>
                      </span>
                      <span className="t-tabular text-sm font-semibold text-primary">
                        {formatPkr(p.monthly_price_paisa)}
                        <span className="text-xs font-normal text-ink-muted">/mo</span>
                      </span>
                    </label>
                  ))}
                </div>
              )}
              <div className="flex gap-2">
                <Button type="button" variant="outline" onClick={() => setStep("details")}>
                  Back
                </Button>
                <Button type="submit" className="flex-1" loading={submitMutation.isPending}>
                  {submitMutation.isPending ? "Submitting..." : "Submit application"}
                </Button>
              </div>
            </form>
          </Card>
        ) : null}

        {step === "verify" && submitted ? (
          <Card className="space-y-4">
            <VerifyContactForm
              tracking={submitted}
              channel={submitted.contact_channel}
              onVerified={() => setStep("done")}
            />
            <TrackingKeepsafe submitted={submitted} />
          </Card>
        ) : null}

        {step === "done" && submitted ? (
          <Card className="space-y-4 text-center">
            <span className="t-icon-chip mx-auto">
              <Icon name="approvals" size={20} />
            </span>
            <h2 className="t-section-heading">Application submitted</h2>
            <p className="text-sm text-ink-secondary">
              We verified <strong>{contact}</strong> and your application is now
              waiting for review. Your school is created only after it is approved.
              Check the status page for our decision or any questions we have.
            </p>
            <TrackingKeepsafe submitted={submitted} />
            <Button
              variant="outline"
              className="w-full"
              onClick={() => onNavigate("/registration-status")}
            >
              Track my application
            </Button>
          </Card>
        ) : null}
      </div>
    </div>
  );
}

/** The tracking token is shown exactly once; it is stored only as a hash. */
function TrackingKeepsafe({ submitted }: { submitted: RegistrationSubmitResponse }) {
  return (
    <div className="rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-4 text-start">
      <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">
        Keep this safe
      </p>
      <p className="mt-1 text-xs text-ink-secondary">
        You need both values to check your application status. We only store a
        hashed copy, so we cannot show the token again.
      </p>
      <dl className="mt-2.5 space-y-1.5 text-xs">
        <div className="flex items-center justify-between gap-2">
          <dt className="text-ink-muted">Reference</dt>
          <dd className="font-mono font-semibold text-ink">{submitted.tracking_ref}</dd>
        </div>
        <div className="flex items-start justify-between gap-2">
          <dt className="shrink-0 text-ink-muted">Token</dt>
          <dd className="break-all text-end font-mono text-ink">
            {submitted.tracking_token}
          </dd>
        </div>
      </dl>
    </div>
  );
}
