import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../../auth/api";
import { fetchSchoolContext } from "../../rbac/api";
import {
  createStockAdjustment,
  createStockItem,
  createSupplyRequest,
  decideStockAdjustment,
  fulfilSupplyRequest,
  getStockDashboard,
  issueStockOut,
  listOperationCashbookExpenses,
  listOperationFinancialAccounts,
  listOperationRooms,
  listStockAdjustments,
  listStockItems,
  listStockMovements,
  listSupplyCatalogue,
  listSupplyRequests,
  receiveStock,
  reverseStockMovement,
  reviewSupplyRequest,
  searchOperationStaff,
  transferStockBetweenRooms,
  type FinanceLinkInput,
  type SupplyRequest,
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
} from "./OpsShared";

type InvTab = "register" | "transactions" | "adjustments" | "requests" | "history";

export function InventoryPage() {
  const qc = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const ctxQuery = useQuery({
    queryKey: ["rbac", "context", schoolId],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(ctxQuery.data?.permissions ?? []);
  const canRead = perms.has("inventory.read") || perms.has("inventory.manage") || perms.has("setup.manage");
  const canPay = perms.has("fees.collect");
  const canManage = perms.has("inventory.manage") || perms.has("setup.manage");
  const canReceive = perms.has("inventory.receive") || canManage;
  const canIssue = perms.has("inventory.issue") || canManage;
  const canTransfer = perms.has("inventory.transfer") || canManage;
  const canAdjust = perms.has("inventory.adjust") || canManage;
  const canApprove = perms.has("inventory.approve") || perms.has("setup.manage");
  const canRequest = perms.has("inventory.request") || canManage;

  const [tab, setTab] = useState<InvTab | null>(null);
  const activeTab: InvTab = tab ?? (canRead ? "register" : "requests");
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Register state
  const [searchQ, setSearchQ] = useState("");
  const [stockFilter, setStockFilter] = useState("all");
  const [itemCode, setItemCode] = useState("");
  const [itemName, setItemName] = useState("");
  const [itemCat, setItemCat] = useState("stationery");
  const [itemUnit, setItemUnit] = useState("pieces");
  const [minLevel, setMinLevel] = useState("5");
  const [initQty, setInitQty] = useState("0");
  const [initRoomId, setInitRoomId] = useState("");

  // Stock In state
  const [inItemId, setInItemId] = useState("");
  const [inRoomId, setInRoomId] = useState("");
  const [inQty, setInQty] = useState("10");
  const [inSource, setInSource] = useState("purchase");
  const [inSupplier, setInSupplier] = useState("");
  const [inCostPkr, setInCostPkr] = useState("");
  const [inRef, setInRef] = useState("");
  const [inNotes, setInNotes] = useState("Stock received");
  const [inFinance, setInFinance] = useState<FinanceLinkInput>({ mode: "none" });

  // Stock Out state
  const [outItemId, setOutItemId] = useState("");
  const [outRoomId, setOutRoomId] = useState("");
  const [outQty, setOutQty] = useState("1");
  const [outReason, setOutReason] = useState("consumption");
  const [outStaffId, setOutStaffId] = useState("");
  const [outDept, setOutDept] = useState("");
  const [outNotes, setOutNotes] = useState("");

  // Transfer state
  const [trItemId, setTrItemId] = useState("");
  const [trFromRoomId, setTrFromRoomId] = useState("");
  const [trToRoomId, setTrToRoomId] = useState("");
  const [trQty, setTrQty] = useState("1");
  const [trReason, setTrReason] = useState("Room transfer");

  // Adjustment state
  const [adjItemId, setAdjItemId] = useState("");
  const [adjRoomId, setAdjRoomId] = useState("");
  const [adjCounted, setAdjCounted] = useState("0");
  const [adjReason, setAdjReason] = useState("");

  // Supply Request state
  const [reqDept, setReqDept] = useState("");
  const [reqDate, setReqDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [reqPurpose, setReqPurpose] = useState("");
  const [reqItemId, setReqItemId] = useState("");
  const [reqQty, setReqQty] = useState("5");
  const [fulfilTarget, setFulfilTarget] = useState<SupplyRequest | null>(null);
  const [fulfilRoomId, setFulfilRoomId] = useState("");
  const [fulfilQtyMap, setFulfilQtyMap] = useState<Record<string, string>>({});

  // History state
  const [movTypeFilter, setMovTypeFilter] = useState("");

  const dashQuery = useQuery({
    queryKey: ["ops", "inv", "dash", schoolId],
    queryFn: () => getStockDashboard(schoolId!),
    enabled: Boolean(schoolId && canRead),
  });
  const itemsQuery = useQuery({
    queryKey: ["ops", "inv", "items", schoolId, searchQ, stockFilter],
    queryFn: () => listStockItems(schoolId!, { q: searchQ, stockStatus: stockFilter }),
    enabled: Boolean(schoolId && canRead),
  });
  const catalogueQuery = useQuery({
    queryKey: ["ops", "inv", "catalogue", schoolId],
    queryFn: () => listSupplyCatalogue(schoolId!),
    enabled: Boolean(schoolId && canRequest && !canRead),
  });
  const roomsQuery = useQuery({
    queryKey: ["ops", "rooms", schoolId],
    queryFn: () => listOperationRooms(schoolId!),
    enabled: Boolean(schoolId && (canRead || canManage || canReceive || canIssue || canTransfer)),
  });
  const staffQuery = useQuery({
    queryKey: ["ops", "staff", schoolId],
    queryFn: () => searchOperationStaff(schoolId!, "", 100),
    enabled: Boolean(schoolId && canIssue),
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
  const adjQuery = useQuery({
    queryKey: ["ops", "inv", "adjustments", schoolId],
    queryFn: () => listStockAdjustments(schoolId!),
    enabled: Boolean(schoolId && activeTab === "adjustments"),
  });
  const reqQuery = useQuery({
    queryKey: ["ops", "inv", "requests", schoolId],
    queryFn: () => listSupplyRequests(schoolId!),
    enabled: Boolean(schoolId && activeTab === "requests"),
  });
  const movQuery = useQuery({
    queryKey: ["ops", "inv", "movements", schoolId, movTypeFilter],
    queryFn: () => listStockMovements(schoolId!, { movementType: movTypeFilter }),
    enabled: Boolean(schoolId && activeTab === "history"),
  });

  const refreshInv = () => {
    void qc.invalidateQueries({ queryKey: ["ops", "inv"] });
  };
  const ok = (msg: string) => {
    setError(null);
    setBanner(msg);
    for (const queryKey of [["finance"], ["ops", "accounts"], ["ops", "expenses"], ["ops", "payments"], ["approvals"]]) {
      void qc.invalidateQueries({ queryKey });
    }
    refreshInv();
  };
  const fail = (err: unknown) => {
    setBanner(null);
    setError(err instanceof Error ? err.message : "Operation failed");
  };

  const items = useMemo(() => itemsQuery.data ?? [], [itemsQuery.data]);
  const rooms = useMemo(() => roomsQuery.data ?? [], [roomsQuery.data]);

  const roomQtyFor = (itemId: string, roomId: string): number => {
    const it = items.find((i) => i.id === itemId);
    const rb = it?.room_balances.find((b) => b.room_id === roomId);
    return rb ? Number(rb.quantity) : 0;
  };

  const createItemMut = useMutation({
    mutationFn: () =>
      createStockItem(schoolId!, {
        item_code: itemCode.trim() || null,
        category: itemCat,
        name: itemName.trim(),
        unit: itemUnit,
        min_stock_level: Number(minLevel) || 0,
        room_id: initRoomId,
        initial_quantity: Number(initQty) || 0,
      }),
    onSuccess: (it) => {
      setItemName("");
      setItemCode("");
      ok(`Stock item "${it.name}" (${it.item_code}) registered with ${it.total_quantity} ${it.unit}.`);
    },
    onError: fail,
  });

  const stockInMut = useMutation({
    mutationFn: () =>
      receiveStock(schoolId!, {
        item_id: inItemId,
        room_id: inRoomId,
        quantity: Number(inQty),
        source_type: inSource,
        supplier: inSupplier.trim() || null,
        unit_cost_paisa: inCostPkr ? Math.round(Number(inCostPkr) * 100) : null,
        reference_no: inRef.trim() || null,
        notes: inNotes.trim() || "Stock received",
        finance: inSource === "purchase" ? inFinance : { mode: "none" },
      }),
    onSuccess: (m) => {
      setInRef("");
      setInFinance({ mode: "none" });
      ok(`Received ${m.quantity} ${m.unit} of ${m.item_name}. New total: ${m.new_balance}.`);
    },
    onError: fail,
  });

  const stockOutMut = useMutation({
    mutationFn: () =>
      issueStockOut(schoolId!, {
        item_id: outItemId,
        room_id: outRoomId,
        quantity: Number(outQty),
        reason_type: outReason,
        recipient_staff_id: outStaffId || null,
        department_or_class: outDept.trim() || null,
        notes: outNotes.trim(),
      }),
    onSuccess: (m) => {
      setOutNotes("");
      if ("approval_pending" in m) return ok("Sent for approval. Stock balances remain unchanged.");
      ok(`Issued ${m.quantity} ${m.unit} of ${m.item_name} (${m.movement_type}). Remaining total: ${m.new_balance}.`);
    },
    onError: fail,
  });

  const transferMut = useMutation({
    mutationFn: () =>
      transferStockBetweenRooms(schoolId!, {
        item_id: trItemId,
        from_room_id: trFromRoomId,
        to_room_id: trToRoomId,
        quantity: Number(trQty),
        reason: trReason.trim(),
      }),
    onSuccess: (m) => ok(`Transferred ${m.quantity} ${m.unit} of ${m.item_name} from ${m.from_room_name} to ${m.to_room_name}.`),
    onError: fail,
  });

  const adjCreateMut = useMutation({
    mutationFn: () =>
      createStockAdjustment(schoolId!, {
        item_id: adjItemId,
        room_id: adjRoomId,
        counted_qty: Number(adjCounted),
        reason: adjReason.trim(),
      }),
    onSuccess: () => {
      setAdjReason("");
      ok("Stock adjustment submitted for approval (balances unchanged until approved).");
    },
    onError: fail,
  });

  const adjDecideMut = useMutation({
    mutationFn: (input: { id: string; decision: "approved" | "rejected" }) =>
      decideStockAdjustment(schoolId!, input.id, {
        decision: input.decision,
        decision_note: `${input.decision} after review`,
      }),
    onSuccess: (a) => ok(`Adjustment for ${a.item_name} ${a.status}.`),
    onError: fail,
  });

  const reqCreateMut = useMutation({
    mutationFn: () =>
      createSupplyRequest(schoolId!, {
        department_or_class: reqDept.trim(),
        required_date: reqDate,
        purpose: reqPurpose.trim(),
        items: [{ item_id: reqItemId, requested_qty: Number(reqQty) }],
      }),
    onSuccess: () => {
      setReqDept("");
      setReqPurpose("");
      ok("Supply request submitted.");
    },
    onError: fail,
  });

  const reqReviewMut = useMutation({
    mutationFn: (input: { id: string; decision: "approved" | "rejected" }) =>
      reviewSupplyRequest(schoolId!, input.id, {
        decision: input.decision,
        review_note: `${input.decision} by reviewer`,
      }),
    onSuccess: (r) => ok(`Supply request ${r.status}.`),
    onError: fail,
  });

  const reqFulfilMut = useMutation({
    mutationFn: () => {
      if (!fulfilTarget) throw new Error("No request selected");
      const lines = fulfilTarget.items
        .map((ri) => ({
          request_item_id: ri.id,
          room_id: fulfilRoomId,
          quantity: Number(fulfilQtyMap[ri.id] ?? ri.remaining_qty),
        }))
        .filter((l) => l.quantity > 0);
      return fulfilSupplyRequest(schoolId!, fulfilTarget.id, { items: lines });
    },
    onSuccess: (r) => {
      setFulfilTarget(null);
      ok(`Supply request updated to ${r.status.replace("_", " ")}.`);
    },
    onError: fail,
  });

  const revMovMut = useMutation({
    mutationFn: (movId: string) => reverseStockMovement(schoolId!, movId, "Authorized stock correction"),
    onSuccess: () => ok("Stock movement reversed with compensating entry."),
    onError: fail,
  });

  const dash = dashQuery.data;
  const trSrcAvail = trItemId && trFromRoomId ? roomQtyFor(trItemId, trFromRoomId) : 0;
  const trDestAvail = trItemId && trToRoomId ? roomQtyFor(trItemId, trToRoomId) : 0;
  const trQtyNum = Number(trQty) || 0;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className={`${OPS_CARD} flex flex-wrap items-center justify-between gap-3`}>
        <div>
          <h1 className="text-xl font-semibold text-ink">Stock & Inventory Management</h1>
          <p className="text-sm text-ink-secondary">
            Track consumable supplies across rooms with receipts, consumption, transfers, adjustments, and supply requests.
          </p>
        </div>
        {schoolId && canRead ? (
          <button
            type="button"
            onClick={() =>
              void downloadOpsCsv(
                `/schools/${schoolId}/operations/stock/reports/export.csv?report_type=room_wise`,
                "inventory_room_wise.csv"
              ).catch(fail)
            }
            className={OPS_BTN_SECONDARY}
          >
            Export Room Inventory CSV
          </button>
        ) : null}
      </header>

      <OpsBanner banner={banner} error={error} />

      {canRead ? (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard label="Stock Items" value={dash?.total_items ?? 0} />
          <StatCard label="Low-Stock Items" value={dash?.low_stock_items ?? 0} tone={(dash?.low_stock_items ?? 0) > 0 ? "warning" : "neutral"} />
          <StatCard label="Out-of-Stock Items" value={dash?.out_of_stock_items ?? 0} tone={(dash?.out_of_stock_items ?? 0) > 0 ? "error" : "neutral"} />
          <StatCard label="Pending Adjustments" value={dash?.pending_adjustments_count ?? 0} />
          <StatCard label="Recent Receipts (30d)" value={dash?.recent_receipts_count ?? 0} tone="success" />
          <StatCard label="Recent Consumption (30d)" value={dash?.recent_consumption_count ?? 0} />
          <StatCard label="Recent Transfers (30d)" value={dash?.recent_transfers_count ?? 0} />
          <StatCard label="Open Supply Requests" value={dash?.pending_supply_requests_count ?? 0} tone="info" />
        </section>
      ) : null}

      <nav className="flex flex-wrap gap-2">
        {(
          [
            ...(canRead ? [["register", "Stock Register & Rooms"]] : []),
            ...(canReceive || canIssue || canTransfer ? [["transactions", "Stock In / Out / Transfer"]] : []),
            ...(canAdjust || canApprove ? [["adjustments", "Adjustments"]] : []),
            ...(canRequest || canApprove || canIssue ? [["requests", "Supply Requests"]] : []),
            ...(canRead ? [["history", "Movement History"]] : []),
          ] as [InvTab, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-[var(--radius-button)] px-3.5 py-1.5 text-xs font-medium ${
              activeTab === key ? "bg-primary text-white" : "border border-edge bg-white text-ink-secondary"
            }`}
          >
            {label}
          </button>
        ))}
      </nav>

      {activeTab === "register" && canRead ? (
        <div className="space-y-6">
          {canManage ? (
            <section className={`${OPS_CARD} space-y-3`}>
              <h2 className="text-base font-semibold text-ink">Register New Stock Item</h2>
              {rooms.length === 0 && !roomsQuery.isLoading ? (
                <p className="rounded bg-status-warning-bg p-3 text-xs text-status-warning-text">
                  No rooms available. Create a room in Timetable setup first.
                </p>
              ) : null}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className={OPS_LABEL}>
                  Item name
                  <input value={itemName} onChange={(e) => setItemName(e.target.value)} className={OPS_INPUT} placeholder="Whiteboard Markers" />
                </label>
                <label className={OPS_LABEL}>
                  Item code (blank = auto)
                  <input value={itemCode} onChange={(e) => setItemCode(e.target.value)} className={OPS_INPUT} placeholder="STK-0001" />
                </label>
                <label className={OPS_LABEL}>
                  Category
                  <input value={itemCat} onChange={(e) => setItemCat(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Unit of measurement
                  <select value={itemUnit} onChange={(e) => setItemUnit(e.target.value)} className={OPS_INPUT}>
                    <option value="pieces">Pieces</option>
                    <option value="boxes">Boxes</option>
                    <option value="packets">Packets</option>
                    <option value="reams">Reams</option>
                    <option value="kilograms">Kilograms</option>
                    <option value="litres">Litres</option>
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Storage room
                  <select value={initRoomId} onChange={(e) => setInitRoomId(e.target.value)} className={OPS_INPUT}>
                    <option value="">{roomsQuery.isLoading ? "Loading rooms…" : "Select room…"}</option>
                    {rooms.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} {r.campus_name ? `(${r.campus_name})` : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Opening quantity
                  <input type="number" min="0" step="0.001" value={initQty} onChange={(e) => setInitQty(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Minimum stock level
                  <input type="number" min="0" step="0.001" value={minLevel} onChange={(e) => setMinLevel(e.target.value)} className={OPS_INPUT} />
                </label>
              </div>
              <button
                type="button"
                disabled={!itemName.trim() || !initRoomId || createItemMut.isPending}
                onClick={() => createItemMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                {createItemMut.isPending ? "Registering..." : "Register Stock Item"}
              </button>
            </section>
          ) : null}

          <section className={`${OPS_CARD} space-y-4`}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-ink">Stock Register & Room Balances</h2>
              <div className="flex flex-wrap gap-2">
                <input
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder="Search item name or code..."
                  className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs text-ink"
                />
                <select
                  value={stockFilter}
                  onChange={(e) => setStockFilter(e.target.value)}
                  className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs text-ink"
                >
                  <option value="all">All statuses</option>
                  <option value="low_stock">Low stock</option>
                  <option value="out_of_stock">Out of stock</option>
                  <option value="normal">Normal</option>
                </select>
              </div>
            </div>

            <QueryStateNotice
              isLoading={itemsQuery.isLoading}
              isError={itemsQuery.isError}
              error={itemsQuery.error}
              empty={items.length === 0}
              emptyText="No stock items found."
            >
              <div className="space-y-3">
                {items.map((it) => (
                  <div key={it.id} className="rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <strong className="text-sm text-ink">{it.name}</strong>{" "}
                        <span className="font-mono text-ink-secondary">({it.item_code || "No code"})</span>
                        <span className="ml-2 text-ink-secondary">• {it.category}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-ink">
                          Total: {it.total_quantity} {it.unit}
                        </span>
                        <span className="text-ink-secondary">(Min: {it.min_stock_level})</span>
                        <OpsStatusBadge status={it.stock_status} />
                      </div>
                    </div>
                    {it.room_balances.length > 0 ? (
                      <div className="mt-2 flex flex-wrap gap-2">
                        {it.room_balances.map((rb) => (
                          <span
                            key={rb.room_id}
                            className="rounded border border-edge bg-white px-2.5 py-1 text-[11px] text-ink"
                          >
                            {rb.room_name}
                            {rb.campus_name ? ` (${rb.campus_name})` : ""}: <strong>{rb.quantity}</strong>
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            </QueryStateNotice>
          </section>
        </div>
      ) : null}

      {activeTab === "transactions" ? (
        <div className="space-y-6">
          {canReceive ? (
            <section className={`${OPS_CARD} space-y-3`}>
              <h2 className="text-base font-semibold text-ink">Stock In (Restock / Receipt)</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className={OPS_LABEL}>
                  Item
                  <select value={inItemId} onChange={(e) => setInItemId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select item…</option>
                    {items.map((it) => (
                      <option key={it.id} value={it.id}>
                        {it.name} ({it.total_quantity} {it.unit})
                      </option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Receiving room
                  <select value={inRoomId} onChange={(e) => setInRoomId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select room…</option>
                    {rooms.map((r) => (
                      <option key={r.id} value={r.id}>{r.name}</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Quantity
                  <input type="number" min="0.001" step="0.001" value={inQty} onChange={(e) => setInQty(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Source
                  <select value={inSource} onChange={(e) => setInSource(e.target.value)} className={OPS_INPUT}>
                    <option value="purchase">Purchase</option>
                    <option value="donation">Donation</option>
                    <option value="opening_balance">Opening balance</option>
                    <option value="returned_unused">Returned unused stock</option>
                    <option value="approved_correction">Approved correction</option>
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Supplier (optional)
                  <input value={inSupplier} onChange={(e) => setInSupplier(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Unit cost (PKR, optional)
                  <input type="number" min="0" step="0.01" value={inCostPkr} onChange={(e) => setInCostPkr(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Invoice / reference (optional)
                  <input value={inRef} onChange={(e) => setInRef(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Notes
                  <input value={inNotes} onChange={(e) => setInNotes(e.target.value)} className={OPS_INPUT} />
                </label>
              </div>
              {inSource === "purchase" ? (
                <FinanceLinkFields canPay={canPay}
                  defaultAmountPkr={inCostPkr ? (Number(inQty) * Number(inCostPkr)).toFixed(2) : undefined}
                  value={inFinance}
                  onChange={setInFinance}
                  accounts={accountsQuery.data ?? []}
                  accountsLoading={accountsQuery.isLoading}
                  accountsError={accountsQuery.isError}
                  expenses={expensesQuery.data ?? []}
                  expensesLoading={expensesQuery.isLoading}
                  expensesError={expensesQuery.isError}
                />
              ) : null}
              <button
                type="button"
                disabled={!inItemId || !inRoomId || !(Number(inQty) > 0) || stockInMut.isPending}
                onClick={() => stockInMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                {stockInMut.isPending ? "Recording..." : "Record Stock Receipt"}
              </button>
            </section>
          ) : null}

          {canIssue ? (
            <section className={`${OPS_CARD} space-y-3`}>
              <h2 className="text-base font-semibold text-ink">Stock Out (Consumption / Issue / Loss)</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className={OPS_LABEL}>
                  Item
                  <select value={outItemId} onChange={(e) => setOutItemId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select item…</option>
                    {items.map((it) => (
                      <option key={it.id} value={it.id}>{it.name}</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Source room
                  <select value={outRoomId} onChange={(e) => setOutRoomId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select room…</option>
                    {rooms.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} {outItemId ? `(Avail: ${roomQtyFor(outItemId, r.id)})` : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Quantity
                  <input type="number" min="0.001" step="0.001" value={outQty} onChange={(e) => setOutQty(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Movement reason
                  <select value={outReason} onChange={(e) => setOutReason(e.target.value)} className={OPS_INPUT}>
                    <option value="consumption">Consumption</option>
                    <option value="issued_classroom">Issued for classroom use</option>
                    <option value="issued_staff">Issued to staff</option>
                    <option value="damage">Damage (requires approval)</option>
                    <option value="loss">Loss (requires approval)</option>
                    <option value="disposal">Disposal (requires approval)</option>
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Recipient staff (optional)
                  <select value={outStaffId} onChange={(e) => setOutStaffId(e.target.value)} className={OPS_INPUT}>
                    <option value="">None</option>
                    {(staffQuery.data ?? []).map((st) => (
                      <option key={st.id} value={st.id}>{st.full_name}</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Class / department (optional)
                  <input value={outDept} onChange={(e) => setOutDept(e.target.value)} className={OPS_INPUT} placeholder="Grade 7-A" />
                </label>
                <label className={`${OPS_LABEL} sm:col-span-2`}>
                  Notes (required)
                  <input value={outNotes} onChange={(e) => setOutNotes(e.target.value)} className={OPS_INPUT} placeholder="Used in classroom lessons" />
                </label>
              </div>
              <button
                type="button"
                disabled={!outItemId || !outRoomId || !(Number(outQty) > 0) || outNotes.trim().length < 2 || stockOutMut.isPending}
                onClick={() => stockOutMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                {stockOutMut.isPending ? "Recording..." : "Record Stock Out"}
              </button>
            </section>
          ) : null}

          {canTransfer ? (
            <section className={`${OPS_CARD} space-y-3`}>
              <h2 className="text-base font-semibold text-ink">Room-to-Room Stock Transfer</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <label className={OPS_LABEL}>
                  Stock item
                  <select value={trItemId} onChange={(e) => setTrItemId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select item…</option>
                    {items.map((it) => (
                      <option key={it.id} value={it.id}>{it.name}</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Source room
                  <select value={trFromRoomId} onChange={(e) => setTrFromRoomId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select source room…</option>
                    {rooms.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} {trItemId ? `(Avail: ${roomQtyFor(trItemId, r.id)})` : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Destination room
                  <select value={trToRoomId} onChange={(e) => setTrToRoomId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select destination room…</option>
                    {rooms
                      .filter((r) => r.id !== trFromRoomId)
                      .map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name} {trItemId ? `(Current: ${roomQtyFor(trItemId, r.id)})` : ""}
                        </option>
                      ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Quantity to transfer
                  <input type="number" min="0.001" step="0.001" value={trQty} onChange={(e) => setTrQty(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={`${OPS_LABEL} sm:col-span-2`}>
                  Reason / remarks
                  <input value={trReason} onChange={(e) => setTrReason(e.target.value)} className={OPS_INPUT} />
                </label>
              </div>
              {trItemId && trFromRoomId && trToRoomId && trQtyNum > 0 ? (
                <div className="rounded border border-edge bg-surface-secondary p-3 text-xs text-ink">
                  Transfer preview: Source <strong>{trSrcAvail} → {Math.max(0, trSrcAvail - trQtyNum)}</strong> • Destination{" "}
                  <strong>{trDestAvail} → {trDestAvail + trQtyNum}</strong> (School total unchanged)
                </div>
              ) : null}
              <button
                type="button"
                disabled={!trItemId || !trFromRoomId || !trToRoomId || trFromRoomId === trToRoomId || trQtyNum <= 0 || transferMut.isPending}
                onClick={() => transferMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                {transferMut.isPending ? "Transferring..." : "Confirm Transfer"}
              </button>
            </section>
          ) : null}
        </div>
      ) : null}

      {activeTab === "adjustments" ? (
        <div className="space-y-6">
          {canAdjust ? (
            <section className={`${OPS_CARD} space-y-3`}>
              <h2 className="text-base font-semibold text-ink">Submit Physical Inventory Adjustment</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <label className={OPS_LABEL}>
                  Item
                  <select value={adjItemId} onChange={(e) => setAdjItemId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select item…</option>
                    {items.map((it) => (
                      <option key={it.id} value={it.id}>{it.name}</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Room
                  <select value={adjRoomId} onChange={(e) => setAdjRoomId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select room…</option>
                    {rooms.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name} {adjItemId ? `(Recorded: ${roomQtyFor(adjItemId, r.id)})` : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Physically counted quantity
                  <input type="number" min="0" step="0.001" value={adjCounted} onChange={(e) => setAdjCounted(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Reason (required)
                  <input value={adjReason} onChange={(e) => setAdjReason(e.target.value)} className={OPS_INPUT} placeholder="Monthly physical stock count" />
                </label>
              </div>
              <button
                type="button"
                disabled={!adjItemId || !adjRoomId || adjReason.trim().length < 3 || adjCreateMut.isPending}
                onClick={() => adjCreateMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                Submit Adjustment Request
              </button>
            </section>
          ) : null}

          <section className={`${OPS_CARD} space-y-3`}>
            <h2 className="text-base font-semibold text-ink">Inventory Adjustments</h2>
            <QueryStateNotice
              isLoading={adjQuery.isLoading}
              isError={adjQuery.isError}
              error={adjQuery.error}
              empty={(adjQuery.data ?? []).length === 0}
              emptyText="No inventory adjustments found."
            >
              <div className="space-y-2">
                {(adjQuery.data ?? []).map((a) => (
                  <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge bg-surface-secondary p-3 text-xs">
                    <div>
                      <strong className="text-ink">{a.item_name}</strong> ({a.room_name}) • Recorded: {a.recorded_qty} → Counted: {a.counted_qty} (Diff: {a.difference_qty})
                      <div className="text-ink-secondary">Reason: {a.reason} • Requested by {a.requested_by_name}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <OpsStatusBadge status={a.status} />
                      {a.status === "pending" && canApprove ? (
                        <>
                          <button type="button" onClick={() => adjDecideMut.mutate({ id: a.id, decision: "approved" })} className={OPS_BTN_PRIMARY}>
                            Approve
                          </button>
                          <button type="button" onClick={() => adjDecideMut.mutate({ id: a.id, decision: "rejected" })} className={OPS_BTN_SECONDARY}>
                            Reject
                          </button>
                        </>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            </QueryStateNotice>
          </section>
        </div>
      ) : null}

      {activeTab === "requests" ? (
        <div className="space-y-6">
          {canRequest ? (
            <section className={`${OPS_CARD} space-y-3`}>
              <h2 className="text-base font-semibold text-ink">Submit Classroom / Department Supply Request</h2>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <label className={OPS_LABEL}>
                  Item
                  <select value={reqItemId} onChange={(e) => setReqItemId(e.target.value)} className={OPS_INPUT}>
                    <option value="">Select item…</option>
                    {(canRead ? items : (catalogueQuery.data ?? [])).map((it) => (
                      <option key={it.id} value={it.id}>{it.name} ({it.unit})</option>
                    ))}
                  </select>
                </label>
                <label className={OPS_LABEL}>
                  Quantity
                  <input type="number" min="0.001" step="0.001" value={reqQty} onChange={(e) => setReqQty(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Class / department
                  <input value={reqDept} onChange={(e) => setReqDept(e.target.value)} className={OPS_INPUT} placeholder="Grade 7-A" />
                </label>
                <label className={OPS_LABEL}>
                  Required date
                  <input type="date" value={reqDate} onChange={(e) => setReqDate(e.target.value)} className={OPS_INPUT} />
                </label>
                <label className={OPS_LABEL}>
                  Purpose
                  <input value={reqPurpose} onChange={(e) => setReqPurpose(e.target.value)} className={OPS_INPUT} placeholder="Weekly board teaching" />
                </label>
              </div>
              <button
                type="button"
                disabled={!reqItemId || !(Number(reqQty) > 0) || reqDept.trim().length < 2 || reqPurpose.trim().length < 3 || reqCreateMut.isPending}
                onClick={() => reqCreateMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                Submit Supply Request
              </button>
            </section>
          ) : null}

          <section className={`${OPS_CARD} space-y-3`}>
            <h2 className="text-base font-semibold text-ink">Supply Requests</h2>
            <QueryStateNotice
              isLoading={reqQuery.isLoading}
              isError={reqQuery.isError}
              error={reqQuery.error}
              empty={(reqQuery.data ?? []).length === 0}
              emptyText="No supply requests found."
            >
              <div className="space-y-3">
                {(reqQuery.data ?? []).map((r) => (
                  <div key={r.id} className="space-y-2 rounded border border-edge bg-surface-secondary p-3.5 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <strong className="text-ink">{r.department_or_class}</strong> • Requested by {r.requester_name} for {r.required_date}
                        <div className="text-ink-secondary">Purpose: {r.purpose}</div>
                      </div>
                      <div className="flex items-center gap-2">
                        <OpsStatusBadge status={r.status} />
                        {r.status === "submitted" && canApprove ? (
                          <>
                            <button type="button" onClick={() => reqReviewMut.mutate({ id: r.id, decision: "approved" })} className={OPS_BTN_PRIMARY}>
                              Approve
                            </button>
                            <button type="button" onClick={() => reqReviewMut.mutate({ id: r.id, decision: "rejected" })} className={OPS_BTN_SECONDARY}>
                              Reject
                            </button>
                          </>
                        ) : null}
                        {(r.status === "approved" || r.status === "partially_issued") && canIssue ? (
                          <button
                            type="button"
                            onClick={() => {
                              setFulfilTarget(r);
                              setFulfilQtyMap(
                                Object.fromEntries(r.items.map((it) => [it.id, String(it.remaining_qty)]))
                              );
                            }}
                            className={OPS_BTN_PRIMARY}
                          >
                            Fulfil / Issue
                          </button>
                        ) : null}
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {r.items.map((it) => (
                        <span key={it.id} className="rounded border border-edge bg-white px-2.5 py-1">
                          {it.item_name}: issued <strong>{it.issued_qty}</strong> / {it.requested_qty} {it.unit}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </QueryStateNotice>

            {fulfilTarget ? (
              <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4">
                <div className="text-sm font-semibold text-ink">
                  Fulfil Supply Request: {fulfilTarget.department_or_class}
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className={OPS_LABEL}>
                    Source room
                    <select value={fulfilRoomId} onChange={(e) => setFulfilRoomId(e.target.value)} className={OPS_INPUT}>
                      <option value="">Select room…</option>
                      {rooms.map((rm) => (
                        <option key={rm.id} value={rm.id}>{rm.name}</option>
                      ))}
                    </select>
                  </label>
                  {fulfilTarget.items.map((it) => (
                    <label key={it.id} className={OPS_LABEL}>
                      {it.item_name} (Remaining: {it.remaining_qty} {it.unit})
                      <input
                        type="number"
                        min="0"
                        max={Number(it.remaining_qty)}
                        step="0.001"
                        value={fulfilQtyMap[it.id] ?? String(it.remaining_qty)}
                        onChange={(e) => setFulfilQtyMap({ ...fulfilQtyMap, [it.id]: e.target.value })}
                        className={OPS_INPUT}
                      />
                    </label>
                  ))}
                </div>
                <div className="flex gap-2">
                  <button type="button" disabled={!fulfilRoomId || reqFulfilMut.isPending} onClick={() => reqFulfilMut.mutate()} className={OPS_BTN_PRIMARY}>
                    Confirm Issuance
                  </button>
                  <button type="button" onClick={() => setFulfilTarget(null)} className={OPS_BTN_SECONDARY}>
                    Cancel
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>
      ) : null}

      {activeTab === "history" && canRead ? (
        <section className={`${OPS_CARD} space-y-4`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">Stock Movement History</h2>
            <select
              value={movTypeFilter}
              onChange={(e) => setMovTypeFilter(e.target.value)}
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs text-ink"
            >
              <option value="">All movement types</option>
              <option value="opening_balance">Opening balance</option>
              <option value="stock_in">Stock in</option>
              <option value="stock_out">Stock out</option>
              <option value="consumption">Consumption</option>
              <option value="transfer">Transfer</option>
              <option value="adjustment">Adjustment</option>
              <option value="damage">Damage</option>
              <option value="loss">Loss</option>
              <option value="reversal">Reversal</option>
            </select>
          </div>
          <QueryStateNotice
            isLoading={movQuery.isLoading}
            isError={movQuery.isError}
            error={movQuery.error}
            empty={(movQuery.data ?? []).length === 0}
            emptyText="No stock movements recorded yet."
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-edge text-ink-secondary">
                    <th className="py-2 pr-3">Reference</th>
                    <th className="py-2 pr-3">Item</th>
                    <th className="py-2 pr-3">Type</th>
                    <th className="py-2 pr-3">Qty</th>
                    <th className="py-2 pr-3">Rooms</th>
                    <th className="py-2 pr-3">Balance</th>
                    <th className="py-2 pr-3">Reason / By</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge">
                  {(movQuery.data ?? []).map((m) => (
                    <tr key={m.id}>
                      <td className="py-2 pr-3 font-mono text-[11px] text-ink">{m.reference_no || "—"} {m.payment_status && m.payment_status !== "not_required" && <OpsStatusBadge status={m.payment_status} />}</td>
                      <td className="py-2 pr-3 font-medium text-ink">{m.item_name}</td>
                      <td className="py-2 pr-3"><OpsStatusBadge status={m.movement_type} /></td>
                      <td className="py-2 pr-3">{m.quantity} {m.unit}</td>
                      <td className="py-2 pr-3 text-ink-secondary">
                        {[m.from_room_name, m.to_room_name].filter(Boolean).join(" → ") || "—"}
                      </td>
                      <td className="py-2 pr-3 text-ink-secondary">
                        {m.previous_balance ?? "—"} → {m.new_balance ?? "—"}
                      </td>
                      <td className="py-2 pr-3 text-ink-secondary">
                        {m.reason} ({m.performed_by_name})
                      </td>
                      <td className="py-2">
                        {canApprove && !["reversal", "opening_balance"].includes(m.movement_type) ? (
                          <button type="button" onClick={() => revMovMut.mutate(m.id)} className={OPS_BTN_SECONDARY}>
                            Reverse
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </QueryStateNotice>
        </section>
      ) : null}
    </main>
  );
}
