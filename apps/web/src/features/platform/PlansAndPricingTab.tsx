import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  createPlatformPlan,
  formatPkr,
  updatePlatformPlan,
  type PlanSummary,
} from "./api";

const ALL_MODULES = ["core", "rbac", "attendance", "billing", "exams", "library", "transport"];

export function PlansAndPricingTab({
  plans,
  onFeedback,
}: {
  plans: PlanSummary[];
  onFeedback: (msg: string) => void;
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<PlanSummary | null>(null);
  const [creating, setCreating] = useState(false);

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [monthlyPkr, setMonthlyPkr] = useState("5000");
  const [annualPkr, setAnnualPkr] = useState("");
  const [maxStudents, setMaxStudents] = useState("200");
  const [maxCampuses, setMaxCampuses] = useState("1");
  const [trialDays, setTrialDays] = useState("14");
  const [modules, setModules] = useState<string[]>(["core", "rbac", "attendance", "billing", "exams"]);
  const [reason, setReason] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);

  function openEdit(p: PlanSummary) {
    setCreating(false);
    setEditing(p);
    setCode(p.code);
    setName(p.name);
    setMonthlyPkr(String(p.monthly_price_paisa / 100));
    setAnnualPkr(p.annual_price_paisa ? String(p.annual_price_paisa / 100) : "");
    setMaxStudents(String(p.max_students));
    setMaxCampuses(String(p.max_campuses));
    setTrialDays(String(p.trial_days));
    setModules(p.included_modules);
    setReason("");
    setErrMsg(null);
  }

  function openCreate() {
    setEditing(null);
    setCreating(true);
    setCode("");
    setName("");
    setMonthlyPkr("5000");
    setAnnualPkr("");
    setMaxStudents("200");
    setMaxCampuses("1");
    setTrialDays("14");
    setModules(["core", "rbac", "attendance", "billing", "exams"]);
    setReason("");
    setErrMsg(null);
  }

  const saveMut = useMutation({
    mutationFn: () => {
      if (editing) {
        return updatePlatformPlan(editing.id, {
          name: name.trim(),
          monthly_price_paisa: Math.round(Number(monthlyPkr) * 100),
          annual_price_paisa: annualPkr ? Math.round(Number(annualPkr) * 100) : null,
          max_students: Number(maxStudents),
          max_campuses: Number(maxCampuses),
          trial_days: Number(trialDays),
          included_modules: modules,
          reason: reason.trim(),
        });
      }
      return createPlatformPlan({
        code: code.trim().toLowerCase(),
        name: name.trim(),
        monthly_price_paisa: Math.round(Number(monthlyPkr) * 100),
        annual_price_paisa: annualPkr ? Math.round(Number(annualPkr) * 100) : null,
        max_students: Number(maxStudents),
        max_campuses: Number(maxCampuses),
        trial_days: Number(trialDays),
        included_modules: modules,
      });
    },
    onSuccess: async (saved) => {
      setEditing(null);
      setCreating(false);
      onFeedback(`Plan "${saved.name}" saved (v${saved.version}).`);
      await queryClient.invalidateQueries({ queryKey: ["platform"] });
    },
    onError: (err) => setErrMsg(err instanceof Error ? err.message : "Failed to save plan"),
  });

  const archiveMut = useMutation({
    mutationFn: (p: PlanSummary) =>
      updatePlatformPlan(p.id, {
        is_active: !p.is_active,
        reason: p.is_active ? "Archived from new assignments" : "Reactivated plan",
      }),
    onSuccess: async (saved) => {
      onFeedback(`Plan "${saved.name}" ${saved.is_active ? "reactivated" : "archived"}.`);
      await queryClient.invalidateQueries({ queryKey: ["platform"] });
    },
  });

  function toggleModule(mod: string) {
    if (mod === "core") return;
    setModules((prev) => (prev.includes(mod) ? prev.filter((m) => m !== mod) : [...prev, mod]));
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold text-ink">Plans & Pricing Catalog</h2>
        <button
          type="button"
          onClick={openCreate}
          className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-semibold text-white"
        >
          Create Plan
        </button>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {plans.map((p) => (
          <div key={p.id} className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="font-bold text-ink">{p.name}</h3>
                <p className="font-mono text-xs text-ink-secondary">{p.code} • v{p.version}</p>
              </div>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  p.is_active ? "bg-status-success-bg text-status-success-text" : "bg-edge text-ink-secondary"
                }`}
              >
                {p.is_active ? "Active" : "Archived"}
              </span>
            </div>
            <div className="text-sm font-semibold text-ink">
              {formatPkr(p.monthly_price_paisa)} / mo
              {p.annual_price_paisa ? (
                <div className="text-xs font-normal text-ink-secondary">
                  {formatPkr(p.annual_price_paisa)} / yr
                </div>
              ) : null}
            </div>
            <div className="text-xs text-ink-secondary">
              Max students: {p.max_students} • Max campuses: {p.max_campuses} • Trial: {p.trial_days}d
            </div>
            <div className="flex flex-wrap gap-1">
              {p.included_modules.map((m) => (
                <span key={m} className="rounded bg-surface-secondary px-2 py-0.5 text-[11px] capitalize text-ink">
                  {m}
                </span>
              ))}
            </div>
            <div className="flex gap-2 pt-1 text-xs">
              <button
                type="button"
                onClick={() => openEdit(p)}
                className="rounded border border-edge px-2.5 py-1 font-medium text-ink"
              >
                Edit
              </button>
              <button
                type="button"
                onClick={() => archiveMut.mutate(p)}
                className="rounded border border-edge px-2.5 py-1 font-medium text-ink-secondary"
              >
                {p.is_active ? "Archive" : "Reactivate"}
              </button>
            </div>
          </div>
        ))}
      </div>

      {editing || creating ? (
        <section className="rounded-[var(--radius-card)] border border-primary bg-white p-5 shadow-sm space-y-4">
          <h3 className="text-sm font-bold text-ink">
            {editing ? `Edit Plan: ${editing.name}` : "Create New Plan"}
          </h3>
          <div className="grid gap-3 sm:grid-cols-3 text-xs">
            {creating ? (
              <label className="space-y-1 font-medium text-ink-secondary">
                Code
                <input value={code} onChange={(e) => setCode(e.target.value)} className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink" />
              </label>
            ) : null}
            <label className="space-y-1 font-medium text-ink-secondary">
              Name
              <input value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink" />
            </label>
            <label className="space-y-1 font-medium text-ink-secondary">
              Monthly Price (PKR)
              <input type="number" value={monthlyPkr} onChange={(e) => setMonthlyPkr(e.target.value)} className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink" />
            </label>
            <label className="space-y-1 font-medium text-ink-secondary">
              Annual Price (PKR, optional)
              <input type="number" value={annualPkr} onChange={(e) => setAnnualPkr(e.target.value)} className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink" />
            </label>
            <label className="space-y-1 font-medium text-ink-secondary">
              Student Limit
              <input type="number" value={maxStudents} onChange={(e) => setMaxStudents(e.target.value)} className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink" />
            </label>
            <label className="space-y-1 font-medium text-ink-secondary">
              Campus Limit
              <input type="number" value={maxCampuses} onChange={(e) => setMaxCampuses(e.target.value)} className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink" />
            </label>
            <label className="space-y-1 font-medium text-ink-secondary">
              Default Trial Days
              <input type="number" value={trialDays} onChange={(e) => setTrialDays(e.target.value)} className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink" />
            </label>
          </div>
          <div className="space-y-1 text-xs">
            <p className="font-medium text-ink-secondary">Included Modules</p>
            <div className="flex flex-wrap gap-2">
              {ALL_MODULES.map((m) => (
                <label key={m} className="flex items-center gap-1.5 rounded border border-edge px-2.5 py-1 capitalize">
                  <input
                    type="checkbox"
                    checked={modules.includes(m)}
                    disabled={m === "core"}
                    onChange={() => toggleModule(m)}
                  />
                  {m}
                </label>
              ))}
            </div>
          </div>
          {editing ? (
            <label className="block space-y-1 text-xs font-medium text-ink-secondary">
              Change Reason (required)
              <input value={reason} onChange={(e) => setReason(e.target.value)} className="w-full rounded border border-edge px-2.5 py-1.5 text-sm text-ink" />
            </label>
          ) : null}
          {errMsg ? <p role="alert" className="text-xs text-status-error-text">{errMsg}</p> : null}
          <div className="flex gap-2">
            <button
              type="button"
              disabled={!name.trim() || (editing ? reason.trim().length < 3 : !code.trim()) || saveMut.isPending}
              onClick={() => saveMut.mutate()}
              className="rounded bg-primary px-4 py-1.5 text-sm font-semibold text-white disabled:opacity-50"
            >
              Save Plan
            </button>
            <button
              type="button"
              onClick={() => { setEditing(null); setCreating(false); }}
              className="rounded border border-edge px-4 py-1.5 text-sm"
            >
              Cancel
            </button>
          </div>
        </section>
      ) : null}
    </div>
  );
}
