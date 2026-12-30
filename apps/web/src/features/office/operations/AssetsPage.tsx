import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../../auth/api";
import { fetchSchoolContext } from "../../rbac/api";
import {
  addAssetMaintenance,
  createSchoolAsset,
  getAssetDashboard,
  listOperationCashbookExpenses,
  listOperationFinancialAccounts,
  listOperationRooms,
  listSchoolAssets,
  reassignSchoolAsset,
  searchOperationStaff,
  updateAssetLifecycle,
  updateAssetMaintenance,
  type AssetMaintenance,
  type FinanceLinkInput,
} from "../operationsApi";
import {
  FinanceLinkFields,
  OPS_BTN_PRIMARY,
  OPS_BTN_SECONDARY,
  OPS_CARD,
  OPS_INPUT,
  OPS_LABEL,
  OpsBanner,
  OpsStatusBadge,
  QueryStateNotice,
  StatCard,
  downloadOpsCsv,
  formatPkr,
} from "./OpsShared";

type AssetTab = "register" | "assign" | "maintenance" | "history";

export function AssetsPage() {
  const qc = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const ctxQuery = useQuery({
    queryKey: ["rbac", "context", schoolId],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(ctxQuery.data?.permissions ?? []);
  const canPay = perms.has("fees.collect");
  const canManage = perms.has("assets.manage") || perms.has("setup.manage");
  const canAssign = perms.has("assets.assign") || canManage;
  const canMaint = perms.has("assets.maintenance") || canManage;
  const canReportIssue = perms.has("assets.report_issue") || canMaint;
  const canRetire = perms.has("assets.retire") || perms.has("assets.approve") || perms.has("setup.manage");

  const [tab, setTab] = useState<AssetTab>("register");
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Register state
  const [searchQ, setSearchQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [tag, setTag] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState("equipment");
  const [serial, setSerial] = useState("");
  const [brand, setBrand] = useState("");
  const [model, setModel] = useState("");
  const [purchaseDate, setPurchaseDate] = useState("");
  const [purchaseCostPkr, setPurchaseCostPkr] = useState("");
  const [supplier, setSupplier] = useState("");
  const [warranty, setWarranty] = useState("");
  const [roomId, setRoomId] = useState("");
  const [staffId, setStaffId] = useState("");
  const [finance, setFinance] = useState<FinanceLinkInput>({ mode: "none" });

  // Assign state
  const [assignAssetId, setAssignAssetId] = useState("");
  const [assignRoomId, setAssignRoomId] = useState("");
  const [assignStaffId, setAssignStaffId] = useState("");
  const [assignDept, setAssignDept] = useState("");
  const [assignReason, setAssignReason] = useState("Assigned for use");
  const [returnToStore, setReturnToStore] = useState(false);

  // Maintenance state
  const [maintAssetId, setMaintAssetId] = useState("");
  const [maintIssue, setMaintIssue] = useState("");
  const [maintEstPkr, setMaintEstPkr] = useState("");
  const [maintProvider, setMaintProvider] = useState("");
  const [startRepairNow, setStartRepairNow] = useState(true);
  const [completeTarget, setCompleteTarget] = useState<AssetMaintenance | null>(null);
  const [completeResolution, setCompleteResolution] = useState("");
  const [completeCostPkr, setCompleteCostPkr] = useState("");
  const [completeFinance, setCompleteFinance] = useState<FinanceLinkInput>({ mode: "none" });

  // Lifecycle state
  const [lifeAssetId, setLifeAssetId] = useState("");
  const [lifeAction, setLifeAction] = useState<"mark_damaged" | "mark_lost" | "retire" | "dispose" | "recover">("retire");
  const [lifeReason, setLifeReason] = useState("");

  const dashQuery = useQuery({
    queryKey: ["ops", "assets", "dash", schoolId],
    queryFn: () => getAssetDashboard(schoolId!),
    enabled: Boolean(schoolId),
  });
  const assetsQuery = useQuery({
    queryKey: ["ops", "assets", "list", schoolId, searchQ, statusFilter],
    queryFn: () => listSchoolAssets(schoolId!, { q: searchQ, status: statusFilter }),
    enabled: Boolean(schoolId),
  });
  const roomsQuery = useQuery({
    queryKey: ["ops", "rooms", schoolId],
    queryFn: () => listOperationRooms(schoolId!),
    enabled: Boolean(schoolId && (canManage || canAssign)),
  });
  const staffQuery = useQuery({
    queryKey: ["ops", "staff", schoolId],
    queryFn: () => searchOperationStaff(schoolId!, "", 100),
    enabled: Boolean(schoolId && (canManage || canAssign)),
  });
  const accountsQuery = useQuery({
    queryKey: ["ops", "accounts", schoolId],
    queryFn: () => listOperationFinancialAccounts(schoolId!),
    enabled: Boolean(schoolId && canPay),
  });
  const expensesQuery = useQuery({
    queryKey: ["ops", "expenses", schoolId],
    queryFn: () => listOperationCashbookExpenses(schoolId!),
    enabled: Boolean(schoolId && canPay),
  });

  const refreshAssets = () => {
    void qc.invalidateQueries({ queryKey: ["ops", "assets"] });
  };
  const ok = (msg: string) => {
    setError(null);
    setBanner(msg);
    for (const queryKey of [["finance"], ["ops", "accounts"], ["ops", "expenses"], ["ops", "payments"], ["approvals"]]) {
      void qc.invalidateQueries({ queryKey });
    }
    refreshAssets();
  };
  const fail = (err: unknown) => {
    setBanner(null);
    setError(err instanceof Error ? err.message : "Operation failed");
  };

  const createMut = useMutation({
    mutationFn: () =>
      createSchoolAsset(schoolId!, {
        asset_tag: tag.trim() || null,
        name: name.trim(),
        category,
        serial_number: serial.trim() || null,
        brand: brand.trim() || null,
        model: model.trim() || null,
        purchase_date: purchaseDate || null,
        purchase_cost_paisa: purchaseCostPkr ? Math.round(Number(purchaseCostPkr) * 100) : null,
        supplier: supplier.trim() || null,
        warranty_expiry: warranty || null,
        room_id: roomId || null,
        assigned_staff_id: staffId || null,
        finance,
      }),
    onSuccess: (a) => {
      setTag("");
      setFinance({ mode: "none" });
      setName("");
      setSerial("");
      ok(`Asset "${a.name}" (${a.asset_tag}) registered.`);
    },
    onError: fail,
  });

  const assignMut = useMutation({
    mutationFn: () =>
      reassignSchoolAsset(schoolId!, assignAssetId, {
        room_id: returnToStore ? null : assignRoomId || null,
        assigned_staff_id: returnToStore ? null : assignStaffId || null,
        department: returnToStore ? null : assignDept.trim() || null,
        reason: assignReason.trim() || "Assigned",
        return_to_store: returnToStore,
      }),
    onSuccess: (a) => ok(`Asset "${a.name}" (${a.asset_tag}) updated.`),
    onError: fail,
  });

  const addMaintMut = useMutation({
    mutationFn: () =>
      addAssetMaintenance(schoolId!, maintAssetId, {
        issue: maintIssue.trim(),
        estimated_cost_paisa: canMaint && maintEstPkr ? Math.round(Number(maintEstPkr) * 100) : null,
        repair_provider: canMaint ? maintProvider.trim() || null : null,
        start_repair_now: canMaint ? startRepairNow : false,
      }),
    onSuccess: () => {
      setMaintIssue("");
      setMaintEstPkr("");
      ok("Maintenance issue recorded.");
    },
    onError: fail,
  });

  const updateMaintMut = useMutation({
    mutationFn: (input: { logId: string; status: "under_repair" | "completed" | "cancelled" }) =>
      updateAssetMaintenance(schoolId!, input.logId, {
        status: input.status,
        resolution: input.status === "completed" ? completeResolution.trim() : null,
        actual_cost_paisa:
          input.status === "completed" && completeCostPkr
            ? Math.round(Number(completeCostPkr) * 100)
            : null,
        finance: input.status === "completed" ? completeFinance : { mode: "none" },
      }),
    onSuccess: (lg) => {
      setCompleteTarget(null);
      setCompleteResolution("");
      setCompleteCostPkr("");
      ok(`Maintenance log updated to ${lg.status.replace("_", " ")}.`);
    },
    onError: fail,
  });

  const lifeMut = useMutation({
    mutationFn: () =>
      updateAssetLifecycle(schoolId!, lifeAssetId, {
        action: lifeAction,
        reason: lifeReason.trim(),
      }),
    onSuccess: (a) => {
      setLifeReason("");
      if ("approval_pending" in a) return ok("Sent for approval. The asset remains unchanged.");
      ok(`Asset "${a.name}" (${a.asset_tag}) is now ${a.status}.`);
    },
    onError: fail,
  });

  const dash = dashQuery.data;
  const assets = assetsQuery.data ?? [];
  const rooms = roomsQuery.data ?? [];
  const staff = staffQuery.data ?? [];
  const selectedAssignAsset = assets.find((a) => a.id === assignAssetId);

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className={`${OPS_CARD} flex flex-wrap items-center justify-between gap-3`}>
        <div>
          <h1 className="text-xl font-semibold text-ink">Asset Management</h1>
          <p className="text-sm text-ink-secondary">
            Track fixed school equipment, room/staff custody, maintenance repairs, warranties, and asset lifecycle history.
          </p>
        </div>
        {schoolId ? (
          <button
            type="button"
            onClick={() =>
              void downloadOpsCsv(
                `/schools/${schoolId}/operations/assets/reports/export.csv?report_type=register`,
                "assets_register.csv"
              ).catch(fail)
            }
            className={OPS_BTN_SECONDARY}
          >
            Export Assets CSV
          </button>
        ) : null}
      </header>

      <OpsBanner banner={banner} error={error} />

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Total Assets" value={dash?.total_assets ?? 0} />
        <StatCard label="Active Assets" value={dash?.active_assets ?? 0} tone="success" />
        <StatCard label="Assigned Assets" value={dash?.assigned_assets ?? 0} tone="info" />
        <StatCard label="Unassigned (In Store)" value={dash?.unassigned_assets ?? 0} />
        <StatCard label="Under Repair" value={dash?.in_repair_assets ?? 0} tone={(dash?.in_repair_assets ?? 0) > 0 ? "warning" : "neutral"} />
        <StatCard label="Retired / Disposed" value={dash?.retired_assets ?? 0} />
        <StatCard label="Lost Assets" value={dash?.lost_assets ?? 0} tone={(dash?.lost_assets ?? 0) > 0 ? "error" : "neutral"} />
        <StatCard label="Warranty Expiring (60d)" value={dash?.upcoming_warranty_expiries ?? 0} tone={(dash?.upcoming_warranty_expiries ?? 0) > 0 ? "warning" : "neutral"} />
      </section>

      <nav className="flex flex-wrap gap-2">
        {(
          [
            ["register", "Asset Register"],
            ...(canAssign ? [["assign", "Assignment & Transfer"]] : []),
            ...(canReportIssue ? [["maintenance", "Maintenance & Repairs"]] : []),
            ["history", "Lifecycle & History"],
          ] as [AssetTab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-[var(--radius-button)] px-3.5 py-1.5 text-xs font-medium ${
              tab === key ? "bg-primary text-white" : "border border-edge bg-white text-ink-secondary"
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {tab === "register" ? (
        <div className="space-y-6">
          {canManage ? (
            <section className={`${OPS_CARD} space-y-3`}>
              <h2 className="text-base font-semibold text-ink">Register Fixed Asset</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className={OPS_LABEL}>
                  Asset name
                  <input value={name} onChange={(e) => setName(e.target.value)} className={OPS_INPUT} placeholder="Epson Projector" />
                </label>
                <label className={OPS_LABEL}>
                  Asset tag (blank = auto)
                  <input value={tag} onChange={(e) => setTag(e.target.value)} className={OPS_INPUT} placeholder="AST-0001" />
                </label>
                <label className={OPS_LABEL}>
                  Category
                  <input value={category} onChange={(e) => setCategory(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Serial number (optional)
                  <input value={serial} onChange={(e) => setSerial(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Brand (optional)
                  <input value={brand} onChange={(e) => setBrand(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Model (optional)
                  <input value={model} onChange={(e) => setModel(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Purchase date
                  <input type="date" value={purchaseDate} onChange={(e) => setPurchaseDate(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Purchase cost (PKR)
                  <input type="number" min="0" step="0.01" value={purchaseCostPkr} onChange={(e) => setPurchaseCostPkr(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Supplier (optional)
                  <input value={supplier} onChange={(e) => setSupplier(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Warranty expiry
                  <input type="date" value={warranty} onChange={(e) => setWarranty(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Room (optional)
                  <select value={roomId} onChange={(e) => setRoomId(e.target.value)} className={OPS_INPUT}>
                    <option value="">In store / unassigned</option>
                    {rooms.map((r) => (
                      <option key={r.id} value={r.id}>{r.name}</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Assigned staff (optional)
                  <select value={staffId} onChange={(e) => setStaffId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Unassigned</option>
                    {staff.map((st) => (
                      <option key={st.id} value={st.id}>{st.full_name}</option>
                    ))}
                  </select>
                </label>
              </div>
              <FinanceLinkFields canPay={canPay}
                value={finance}
                onChange={setFinance}
                accounts={accountsQuery.data ?? []}
                accountsLoading={accountsQuery.isLoading}
                accountsError={accountsQuery.isError}
                expenses={expensesQuery.data ?? []}
                expensesLoading={expensesQuery.isLoading}
                expensesError={expensesQuery.isError}
                defaultAmountPkr={purchaseCostPkr}
              />
              <button
                type="button"
                disabled={name.trim().length < 2 || createMut.isPending}
                onClick={() => createMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                {createMut.isPending ? "Registering..." : "Register Asset"}
              </button>
            </section>
          ) : null}

          <section className={`${OPS_CARD} space-y-4`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-ink">Asset Register</h2>
              <div className="flex flex-wrap gap-2">
                <input
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder="Search tag, name, serial, brand..."
                  className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs text-ink"
                />
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="all">All statuses</option>
                  <option value="active">Active</option>
                  <option value="in_repair">Under repair</option>
                  <option value="damaged">Damaged</option>
                  <option value="lost">Lost</option>
                  <option value="retired">Retired</option>
                </select>
              </div>
            </div>

            <QueryStateNotice
              isLoading={assetsQuery.isLoading}
              isError={assetsQuery.isError}
              error={assetsQuery.error}
              empty={assets.length === 0}
              emptyText="No school assets found."
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-edge text-ink-secondary">
                      <th className="py-2 pr-3">Tag</th>
                      <th className="py-2 pr-3">Asset</th>
                      <th className="py-2 pr-3">Location / Custodian</th>
                      <th className="py-2 pr-3">Warranty</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-edge">
                    {assets.map((a) => (
                      <tr key={a.id}>
                        <td className="py-2 pr-3 font-mono font-medium text-ink">{a.asset_tag}</td>
                        <td className="py-2 pr-3">
                          <div className="font-medium text-ink">{a.name}</div>
                          <div className="text-[11px] text-ink-secondary">
                            {[a.category, a.brand, a.model].filter(Boolean).join(" • ")}
                          </div>
                        </td>
                        <td className="py-2 pr-3 text-ink-secondary">
                          {[a.room_name || "Store", a.assigned_staff_name].filter(Boolean).join(" • ")}
                        </td>
                        <td className="py-2 pr-3 text-ink-secondary">{a.warranty_expiry || "—"}</td>
                        <td className="py-2"><OpsStatusBadge status={a.status} /> {a.payment_status && a.payment_status !== "not_required" && <OpsStatusBadge status={a.payment_status} />}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </QueryStateNotice>
          </section>
        </div>
      ) : null}

      {tab === "assign" && canAssign ? (
        <section className={`${OPS_CARD} space-y-4`}>
          <h2 className="text-base font-semibold text-ink">Assign / Transfer / Return Asset</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className={OPS_LABEL}>
              Select asset
              <select value={assignAssetId} onChange={(e) => setAssignAssetId(e.target.value)} className={OPS_INPUT}>
                <option value="">Select asset…</option>
                {assets.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.asset_tag} — {a.name} ({a.status})
                  </option>
                ))}
              </select>
            </label>
            <div className="flex items-end pb-2 text-xs text-ink-secondary">
              {selectedAssignAsset ? (
                <span>
                  Current: <strong>{selectedAssignAsset.room_name || "Store"}</strong>
                  {selectedAssignAsset.assigned_staff_name ? ` • ${selectedAssignAsset.assigned_staff_name}` : ""}
                </span>
              ) : null}
            </div>
            <label className="flex items-center gap-2 text-xs text-ink sm:col-span-2">
              <input type="checkbox" checked={returnToStore} onChange={(e) => setReturnToStore(e.target.checked)} />
              Return asset to school store (unassign room and staff)
            </label>
            {!returnToStore ? (
              <>
                <label className={OPS_LABEL}>
                  New room
                  <select value={assignRoomId} onChange={(e) => setAssignRoomId(e.target.value)} className={OPS_INPUT}>
                    <option value="">No specific room</option>
                    {rooms.map((r) => (
                      <option key={r.id} value={r.id}>{r.name}</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  New custodian (staff)
                  <select value={assignStaffId} onChange={(e) => setAssignStaffId(e.target.value)} className={OPS_INPUT}>
                    <option value="">No specific staff</option>
                    {staff.map((st) => (
                      <option key={st.id} value={st.id}>{st.full_name}</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Department (optional)
                  <input value={assignDept} onChange={(e) => setAssignDept(e.target.value)} className={OPS_INPUT} placeholder="Science Department" />
                </label>
              </>
            ) : null}
            <label className={OPS_LABEL}>
              Reason
              <input value={assignReason} onChange={(e) => setAssignReason(e.target.value)} className={OPS_INPUT} />
            </label>
          </div>
          <button
            type="button"
            disabled={!assignAssetId || assignMut.isPending}
            onClick={() => assignMut.mutate()}
            className={OPS_BTN_PRIMARY}
          >
            {assignMut.isPending ? "Updating..." : returnToStore ? "Return to Store" : "Confirm Assignment"}
          </button>
        </section>
      ) : null}

      {tab === "maintenance" && canReportIssue ? (
        <div className="space-y-6">
          <section className={`${OPS_CARD} space-y-3`}>
            <h2 className="text-base font-semibold text-ink">Report Maintenance Issue</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <label className={OPS_LABEL}>
                Asset
                <select value={maintAssetId} onChange={(e) => setMaintAssetId(e.target.value)} className={OPS_INPUT}>
                  <option value="">Select asset…</option>
                  {assets.map((a) => (
                    <option key={a.id} value={a.id}>{a.asset_tag} — {a.name}</option>
                  ))}
                </select>
              </label>
              <label className={`${OPS_LABEL} sm:col-span-2`}>
                Reported issue
                <input value={maintIssue} onChange={(e) => setMaintIssue(e.target.value)} className={OPS_INPUT} placeholder="Lamp replacement needed" />
              </label>
              {canMaint ? (
                <>
                  <label className={OPS_LABEL}>
                    Estimated cost (PKR, optional)
                    <input type="number" min="0" step="0.01" value={maintEstPkr} onChange={(e) => setMaintEstPkr(e.target.value)} className={OPS_INPUT} />
                  </label>
                  <label className={OPS_LABEL}>
                    Repair provider (optional)
                    <input value={maintProvider} onChange={(e) => setMaintProvider(e.target.value)} className={OPS_INPUT} />
                  </label>
                  <label className="flex items-center gap-2 pt-4 text-xs text-ink sm:col-span-2">
                    <input type="checkbox" checked={startRepairNow} onChange={(e) => setStartRepairNow(e.target.checked)} />
                    Mark asset Under Repair immediately
                  </label>
                </>
              ) : null}
            </div>
            <button
              type="button"
              disabled={!maintAssetId || maintIssue.trim().length < 3 || addMaintMut.isPending}
              onClick={() => addMaintMut.mutate()}
              className={OPS_BTN_PRIMARY}
            >
              Report Maintenance
            </button>
          </section>

          <section className={`${OPS_CARD} space-y-3`}>
            <h2 className="text-base font-semibold text-ink">Maintenance Logs</h2>
            <div className="space-y-2">
              {assets.flatMap((a) =>
                a.maintenance_logs.map((lg) => (
                  <div key={lg.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge bg-surface-secondary p-3 text-xs">
                    <div>
                      <strong className="text-ink">{a.asset_tag} — {a.name}</strong>: {lg.issue}
                      <div className="text-ink-secondary">
                        {lg.repair_provider ? `Provider: ${lg.repair_provider} • ` : ""}
                        Actual cost: {formatPkr(lg.actual_cost_paisa)}
                        {lg.resolution ? ` • Resolution: ${lg.resolution}` : ""}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <OpsStatusBadge status={lg.status} />
                      {lg.payment_status && lg.payment_status !== "not_required" ? (
                        <OpsStatusBadge status={lg.payment_status} />
                      ) : null}
                      {canMaint && lg.status === "reported" ? (
                        <button
                          type="button"
                          onClick={() => updateMaintMut.mutate({ logId: lg.id, status: "under_repair" })}
                          className={OPS_BTN_SECONDARY}
                        >
                          Start Repair
                        </button>
                      ) : null}
                      {canMaint && (lg.status === "reported" || lg.status === "under_repair") ? (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setCompleteTarget(lg);
                              setCompleteResolution("");
                              setCompleteCostPkr("");
                              setCompleteFinance({ mode: "none" });
                            }}
                            className={OPS_BTN_PRIMARY}
                          >
                            Complete Repair
                          </button>
                          <button
                            type="button"
                            onClick={() => updateMaintMut.mutate({ logId: lg.id, status: "cancelled" })}
                            className={OPS_BTN_SECONDARY}
                          >
                            Cancel
                          </button>
                        </>
                      ) : null}
                    </div>
                  </div>
                ))
              )}
            </div>

            {completeTarget ? (
              <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4">
                <div className="text-sm font-semibold text-ink">Complete Maintenance: {completeTarget.issue}</div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className={OPS_LABEL}>
                    Resolution (required)
                    <input value={completeResolution} onChange={(e) => setCompleteResolution(e.target.value)} className={OPS_INPUT} placeholder="Replaced lamp and tested" />
                  </label>
                  <label className={OPS_LABEL}>
                    Actual repair cost (PKR, optional)
                    <input type="number" min="0" step="0.01" value={completeCostPkr} onChange={(e) => setCompleteCostPkr(e.target.value)} className={OPS_INPUT} />
                  </label>
                </div>
                <FinanceLinkFields canPay={canPay}
                  value={completeFinance}
                  onChange={setCompleteFinance}
                  accounts={accountsQuery.data ?? []}
                  accountsLoading={accountsQuery.isLoading}
                  accountsError={accountsQuery.isError}
                  expenses={expensesQuery.data ?? []}
                  expensesLoading={expensesQuery.isLoading}
                  expensesError={expensesQuery.isError}
                  defaultAmountPkr={completeCostPkr}
                />
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={completeResolution.trim().length < 3 || updateMaintMut.isPending}
                    onClick={() => updateMaintMut.mutate({ logId: completeTarget.id, status: "completed" })}
                    className={OPS_BTN_PRIMARY}
                  >
                    Confirm Completion
                  </button>
                  <button type="button" onClick={() => setCompleteTarget(null)} className={OPS_BTN_SECONDARY}>
                    Cancel
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>
      ) : null}

      {tab === "history" ? (
        <div className="space-y-6">
          {canRetire ? (
            <section className={`${OPS_CARD} space-y-3`}>
              <h2 className="text-base font-semibold text-ink">Asset Damage, Loss, Retirement & Recovery</h2>
              <div className="grid gap-3 sm:grid-cols-3">
                <label className={OPS_LABEL}>
                  Asset
                  <select value={lifeAssetId} onChange={(e) => setLifeAssetId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select asset…</option>
                    {assets.map((a) => (
                      <option key={a.id} value={a.id}>{a.asset_tag} — {a.name} ({a.status})</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Action
                  <select value={lifeAction} onChange={(e) => setLifeAction(e.target.value as typeof lifeAction)} className={OPS_INPUT}>
                    <option value="mark_damaged">Mark Damaged</option>
                    <option value="mark_lost">Mark Lost</option>
                    <option value="retire">Retire</option>
                    <option value="dispose">Dispose</option>
                    <option value="recover">Recover to Active</option>
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Reason (required)
                  <input value={lifeReason} onChange={(e) => setLifeReason(e.target.value)} className={OPS_INPUT} placeholder="End of useful life" />
                </label>
              </div>
              <button
                type="button"
                disabled={!lifeAssetId || lifeReason.trim().length < 3 || lifeMut.isPending}
                onClick={() => lifeMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                Update Asset Status
              </button>
            </section>
          ) : null}

          <section className={`${OPS_CARD} space-y-3`}>
            <h2 className="text-base font-semibold text-ink">Asset Timeline History</h2>
            <div className="space-y-2 text-xs">
              {assets.flatMap((a) =>
                a.history.map((h) => (
                  <div key={h.id} className="rounded border border-edge bg-surface-secondary p-2.5">
                    <strong>{a.asset_tag} ({a.name})</strong> • {h.event_type.replace(/_/g, " ")} by {h.actor_name} on{" "}
                    {h.occurred_at.slice(0, 10)}
                    {h.reason ? ` — ${h.reason}` : ""}
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      ) : null}
    </main>
  );
}
