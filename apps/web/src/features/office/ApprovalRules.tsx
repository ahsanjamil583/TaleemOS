import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "../../shared/ui";
import { AREAS, areaName, FIELD, messageOf, PANEL, type Area } from "./approvalAreas";
import {
  createApprovalPolicy,
  getLessonReviewPolicy,
  getApprovalSetup,
  listApprovalPolicies,
  turnOffApprovalPolicy,
  type ApproverRole,
} from "./api";
import { updateSchoolSetting } from "../setup/api";
import { Field } from "./Field";

const people = (role: ApproverRole | undefined) =>
  role?.people.length ? role.people.join(", ") : "nobody has this role yet";

/** Which areas need approval, and who gives it. */
export function ApprovalRules({ schoolId, start = "results", actorId }: { schoolId: string; actorId?: string; start?: Area }) {
  const queryClient = useQueryClient();
  const lessonPolicy = useQuery({
    queryKey: ["planning", "review-policy", schoolId, actorId],
    queryFn: () => getLessonReviewPolicy(schoolId),
  });
  const changeLessonPolicy = useMutation({
    mutationFn: (required: boolean) => updateSchoolSetting(schoolId, "lesson_plan_policy", {
      expected_version: lessonPolicy.data!.version,
      value: { principal_requires_owner: required },
      reason: "Lesson plan review rule changed in Approval rules",
    }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["planning", "review-policy", schoolId] }),
  });
  const [area, setArea] = useState<Area>(start);
  const [stages, setStages] = useState<1 | 2>(1);
  const [picked, setPicked] = useState<{ first?: string; final?: string }>({});
  const [selfAllowed, setSelfAllowed] = useState(false);

  const setup = useQuery({
    queryKey: ["approvals", "setup", schoolId],
    queryFn: () => getApprovalSetup(schoolId),
  });
  const policies = useQuery({
    queryKey: ["approvals", "policies", schoolId],
    queryFn: () => listApprovalPolicies(schoolId),
  });
  const operational = ["inventory", "stock_writeoff", "asset_writeoff"].includes(area);
  const roles = (setup.data?.roles ?? []).filter((role) =>
    !operational || ["owner", "principal"].includes(role.role_code));
  const active = (policies.data ?? []).filter((p) => p.is_active);
  const [principalReview, setPrincipalReview] = useState<boolean | null>(null);
  const circularRule = active.find((p) => p.domain === "announcement");
  const ownerReview = principalReview ?? (circularRule?.steps[0]?.principal_requires_owner !== false);
  const canConfigureCirculars = lessonPolicy.data?.can_configure === true;
  const roleOf = (code: unknown) => roles.find((r) => r.role_code === code);

  const byCode = (code: string) => roles.find((r) => r.role_code === code)?.role_code;
  const first = picked.first ?? byCode("principal") ?? roles[0]?.role_code ?? "";
  const final =
    picked.final ?? (stages === 1 ? first : (byCode("owner") ?? roles.find((r) => r.role_code !== first)?.role_code ?? ""));
  const chosen = stages === 1 ? [final] : [first, final];
  const same = stages === 2 && first === final;

  const save = useMutation({
    mutationFn: () =>
      createApprovalPolicy(schoolId, {
        domain: area,
        name: `${areaName(area)} approval`,
        mode: stages === 1 ? "direct" : "multi_stage",
        allow_self_approval: !operational && area !== "announcement" && selfAllowed,
        ...(area === "announcement" ? { principal_requires_owner: ownerReview } : {}),
        expiry_hours: 72,
        steps: chosen.map((code, i) => ({
          step_order: i + 1,
          role_code: code,
          permission_key: operational ? "setup.manage" : roleOf(code)?.permission_key ?? "setup.manage",
        })),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["approvals"] }),
  });
  const turnOff = useMutation({
    mutationFn: (id: string) => turnOffApprovalPolicy(schoolId, id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["approvals"] }),
  });

  const holders = chosen.map((code) => roleOf(code)?.people ?? []);
  const everyone = [...new Set(holders.flat())];
  const warning = !setup.data
    ? ""
    : same
      ? "Choose two different approvers for two stages."
      : holders.some((h) => !h.length)
        ? "Nobody has one of the chosen roles yet, so requests would wait until someone is given it."
        : !operational && area !== "announcement" && !selfAllowed && everyone.length < 2
          ? `Only ${everyone[0]} has ${stages === 1 ? "this role" : "these roles"}, and nobody can approve what they sent themselves. If ${everyone[0]} also sends these, tick the box below.`
          : "";
  const without = Object.entries(setup.data?.waiting_without_rule ?? {});

  const pick = (label: string, value: string, key: "first" | "final") => (
    <Field label={label} hint={`Now: ${people(roleOf(value))}`}>
      <select value={value} onChange={(e) => setPicked((p) => ({ ...p, [key]: e.target.value }))} className={FIELD}>
        {roles.map((r) => (
          <option key={r.role_code} value={r.role_code}>
            {r.role_name}
          </option>
        ))}
      </select>
    </Field>
  );

  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <section className={`${PANEL} space-y-2 lg:col-span-2`}>
        <h2 className="font-semibold text-ink">Lesson plans</h2>
        <p className="text-sm text-ink-secondary">
          A principal or owner reviews teacher submissions in Planning &amp; Support. Owners finalize their own plans.
        </p>
        {lessonPolicy.data ? (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={lessonPolicy.data.principal_requires_owner}
              disabled={!lessonPolicy.data.can_configure || changeLessonPolicy.isPending}
              onChange={(e) => changeLessonPolicy.mutate(e.target.checked)} />
            Require owner review for new principal submissions
          </label>
        ) : lessonPolicy.isError ? <p role="alert">Could not load the lesson plan rule.</p> : null}
        <p className="text-xs text-ink-secondary">Only the school owner can change this rule. Pending requests keep their reviewer.</p>
        {changeLessonPolicy.isError && <p role="alert">{messageOf(changeLessonPolicy.error)}</p>}
        {changeLessonPolicy.isSuccess && <p role="status">Lesson plan rule saved.</p>}
      </section>
      <section className={`${PANEL} space-y-4`}>
        <h2 className="text-base font-semibold text-ink">Approval rules in use</h2>
        {without.map(([key, count]) => (
          <p key={key} className="rounded bg-status-warning-bg px-3 py-2 text-sm text-status-warning-text">
            {areaName(key)}: {String(count)} waiting, but no approver is chosen yet. Add a rule and they appear in the requests.
          </p>
        ))}
        {policies.data && !active.length ? <p className="text-sm text-ink-secondary">No area needs approval yet.</p> : null}
        <ul className="divide-y divide-edge">
          {active.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div className="min-w-0 text-sm">
                <p className="font-semibold text-ink">{areaName(p.domain)}</p>
                <p className="text-ink-secondary">
                  {p.domain === "announcement" && (
                    <>Owners publish directly. {p.steps[0]?.principal_requires_owner === false
                      ? "Principals publish directly." : "Owners review principal circulars."} Other authorized writers submit to </>
                  )}
                  {p.steps
                    .map((s) => `${roleOf(s.role_code)?.role_name ?? String(s.role_code)} (${people(roleOf(s.role_code))})`)
                    .join(", then ")}
                </p>
                <p className="text-xs text-ink-secondary">
                  {p.domain !== "announcement" && p.allow_self_approval ? "May approve what they sent themselves" : "Nobody approves what they sent themselves"}
                </p>
              </div>
              <Button
                variant="secondary"
                size="sm"
                disabled={turnOff.isPending || (["announcement", "inventory", "stock_writeoff", "asset_writeoff"].includes(p.domain) && !canConfigureCirculars)}
                aria-label={`Turn off ${areaName(p.domain)} approval`}
                onClick={() => {
                  if (window.confirm(`Turn off approval for ${areaName(p.domain)}? New ones will follow the normal process of that page.`))
                    turnOff.mutate(p.id);
                }}
              >
                Turn off
              </Button>
            </li>
          ))}
        </ul>
        {turnOff.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(turnOff.error)}</p> : null}
      </section>

      <form
        className={`${PANEL} space-y-4`}
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <h2 className="text-base font-semibold text-ink">Add or change a rule</h2>
        <Field label="What needs approval" hint={AREAS[area][1]}>
          <select value={area} onChange={(e) => { setArea(e.target.value as Area); setPicked({}); }} className={FIELD}>
            {Object.entries(AREAS).map(([key, [name]]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Number of approvals">
          <select
            value={stages}
            onChange={(e) => {
              setStages(Number(e.target.value) as 1 | 2);
              setPicked({});
            }}
            className={FIELD}
          >
            <option value={1}>One person approves</option>
            <option value={2}>Two people approve, one after the other</option>
          </select>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          {stages === 2 ? pick("First approver", first, "first") : null}
          {pick(stages === 2 ? "Final approver" : "Approver", final, "final")}
        </div>
        {warning ? (
          <p className="rounded bg-status-warning-bg px-3 py-2 text-sm text-status-warning-text">{warning}</p>
        ) : null}
        {operational ? (
          <p className="text-sm text-ink-secondary">
            Principals submit to a school owner. Other staff follow the selected stages.
            Only school owners can change this rule.
          </p>
        ) : area === "announcement" ? (
          <div className="space-y-2 text-sm text-ink-secondary">
            <p>Owners publish directly. The selected approvers review other authorized staff writers.</p>
            <label className="flex items-start gap-2">
              <input type="checkbox" checked={ownerReview} disabled={!canConfigureCirculars}
                onChange={(e) => setPrincipalReview(e.target.checked)} />
              Require owner approval for principal circulars
            </label>
            <p>{canConfigureCirculars ? "Clear this to let principals publish directly." : "Only a school owner can change this rule."}</p>
          </div>
        ) : (
          <label className="flex items-start gap-2 text-sm text-ink-secondary">
            <input
              type="checkbox"
              checked={selfAllowed}
              onChange={(e) => setSelfAllowed(e.target.checked)}
              className="mt-1"
            />
            An approver may also approve what they sent themselves. Tick this if one person does both jobs.
          </label>
        )}
        {active.some((p) => p.domain === area) ? (
          <p className="text-sm text-ink-secondary">
            This replaces the present rule for {areaName(area)}. Requests already waiting keep the old approvers.
          </p>
        ) : null}
        {save.error ? <p role="alert" className="text-sm text-status-error-text">{messageOf(save.error)}</p> : null}
        {save.isSuccess ? <p role="status" className="text-sm text-status-success-text">Rule saved.</p> : null}
        <Button type="submit" disabled={save.isPending || !final || same || ((operational || area === "announcement") && !canConfigureCirculars)}>
          {save.isPending ? "Saving…" : "Save rule"}
        </Button>
      </form>
    </div>
  );
}
