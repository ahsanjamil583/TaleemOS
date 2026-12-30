import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe, fetchSchoolCampuses } from "../../auth/api";
import { fetchSchoolContext } from "../../rbac/api";
import {
  assignTransportRiderV2,
  cancelScheduledTransportRider,
  createTransportRouteV2,
  endTransportRiderV2,
  getTransportRoutePrintData,
  listTransportDelayAlerts,
  listTransportFeeRules,
  listTransportRouteRiders,
  listTransportRoutesV2,
  searchOperationStudents,
  sendTransportDelayAlertV2,
  transferTransportRider,
  updateTransportRiderStop,
  updateTransportRoute,
  updateTransportRouteStatus,
  type TransportRider,
  type TransportRoutePrintData,
  type TransportRouteV2,
} from "../operationsApi";
import {
  OPS_BTN_PRIMARY,
  OPS_BTN_SECONDARY,
  OPS_CARD,
  OPS_INPUT,
  OPS_LABEL,
  OpsBanner,
  OpsStatusBadge,
  QueryStateNotice,
  formatPkr,
} from "./OpsShared";

const RIDER_PAGE_SIZE = 50;

function localDateStr(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function RoutePassengersPanel({
  schoolId,
  route,
  allActiveRoutes,
  canManageRiders,
  schoolToday,
  onSuccess,
  onError,
}: {
  schoolId: string;
  route: TransportRouteV2;
  allActiveRoutes: TransportRouteV2[];
  canManageRiders: boolean;
  schoolToday: string;
  onSuccess: (msg: string) => void;
  onError: (err: unknown) => void;
}) {
  const qc = useQueryClient();
  const [includeHistory, setIncludeHistory] = useState(false);
  const [searchQ, setSearchQ] = useState("");
  const [stopFilter, setStopFilter] = useState("");
  const [page, setPage] = useState(0);

  const [editTarget, setEditTarget] = useState<TransportRider | null>(null);
  const [editStop, setEditStop] = useState("");

  const [transferTarget, setTransferTarget] = useState<TransportRider | null>(null);
  const [dstRouteId, setDstRouteId] = useState("");
  const [transferStop, setTransferStop] = useState("");
  const [transferDate, setTransferDate] = useState(schoolToday);
  const [transferReason, setTransferReason] = useState("");

  const [removeTarget, setRemoveTarget] = useState<TransportRider | null>(null);
  const [removeDate, setRemoveDate] = useState(schoolToday);
  const [removeReason, setRemoveReason] = useState("");

  const [cancelTarget, setCancelTarget] = useState<TransportRider | null>(null);
  const [cancelReason, setCancelReason] = useState("");

  const ridersQuery = useQuery({
    queryKey: ["ops", "transport", "riders", schoolId, route.id, includeHistory, searchQ, stopFilter, page],
    queryFn: () =>
      listTransportRouteRiders(schoolId, route.id, {
        includeHistory,
        q: searchQ,
        stop: stopFilter,
        limit: RIDER_PAGE_SIZE,
        offset: page * RIDER_PAGE_SIZE,
      }),
  });

  const riders = ridersQuery.data ?? [];
  const distinctStops =
    route.distinct_stops && route.distinct_stops.length > 0
      ? route.distinct_stops
      : Array.from(new Set(riders.map((r) => r.stop_name))).sort((a, b) => a.localeCompare(b));
  const transferDestinations = allActiveRoutes.filter((r) => r.id !== route.id && r.status === "active");

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["ops", "transport"] });
  };

  const stopMut = useMutation({
    mutationFn: () => updateTransportRiderStop(schoolId, editTarget!.id, editStop.trim()),
    onSuccess: () => {
      setEditTarget(null);
      setEditStop("");
      invalidate();
      onSuccess("Student stop updated.");
    },
    onError,
  });

  const transferMut = useMutation({
    mutationFn: () =>
      transferTransportRider(schoolId, transferTarget!.id, {
        destination_route_id: dstRouteId,
        new_stop_name: transferStop.trim(),
        effective_date: transferDate || null,
        reason: transferReason.trim() || null,
      }),
    onSuccess: (row) => {
      setTransferTarget(null);
      setDstRouteId("");
      setTransferStop("");
      setTransferReason("");
      invalidate();
      onSuccess(`${row.student_name} transferred to ${row.route_name}.`);
    },
    onError,
  });

  const removeMut = useMutation({
    mutationFn: () =>
      endTransportRiderV2(schoolId, removeTarget!.id, {
        ends_on: removeDate || null,
        reason: removeReason.trim() || null,
      }),
    onSuccess: (row) => {
      setRemoveTarget(null);
      setRemoveReason("");
      invalidate();
      onSuccess(`${row.student_name} removed from ${route.route_name}.`);
    },
    onError,
  });

  const cancelMut = useMutation({
    mutationFn: () =>
      cancelScheduledTransportRider(schoolId, cancelTarget!.id, {
        reason: cancelReason.trim() || null,
      }),
    onSuccess: (row) => {
      setCancelTarget(null);
      setCancelReason("");
      invalidate();
      onSuccess(`Scheduled assignment for ${row.student_name} cancelled.`);
    },
    onError,
  });

  return (
    <div className="mt-3 space-y-3 border-t border-edge pt-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <input
            value={searchQ}
            onChange={(e) => {
              setSearchQ(e.target.value);
              setPage(0);
            }}
            placeholder="Search name or admission no..."
            className="rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs text-ink"
          />
          <select
            value={stopFilter}
            onChange={(e) => {
              setStopFilter(e.target.value);
              setPage(0);
            }}
            className="rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs text-ink"
          >
            <option value="">All stops</option>
            {distinctStops.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>
        </div>
        <label className="flex items-center gap-1.5 text-xs text-ink-secondary">
          <input
            type="checkbox"
            checked={includeHistory}
            onChange={(e) => {
              setIncludeHistory(e.target.checked);
              setPage(0);
            }}
          />
          Show previous assignments (history)
        </label>
      </div>

      <QueryStateNotice
        isLoading={ridersQuery.isLoading}
        isError={ridersQuery.isError}
        error={ridersQuery.error}
        empty={riders.length === 0}
        emptyText={
          includeHistory
            ? "No assignment records found for this route."
            : "No students are currently assigned to this route."
        }
      >
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-edge text-left text-xs">
            <thead>
              <tr className="text-ink-secondary">
                <th className="py-2 pr-3 font-medium">Student</th>
                <th className="py-2 pr-3 font-medium">Admission No.</th>
                <th className="py-2 pr-3 font-medium">Class</th>
                <th className="py-2 pr-3 font-medium">Stop</th>
                <th className="py-2 pr-3 font-medium">Since</th>
                <th className="py-2 pr-3 font-medium">Status</th>
                {canManageRiders ? <th className="py-2 font-medium">Actions</th> : null}
              </tr>
            </thead>
            <tbody className="divide-y divide-edge">
              {riders.map((r) => (
                <tr key={r.id}>
                  <td className="py-2 pr-3 font-medium text-ink">{r.student_name}</td>
                  <td className="py-2 pr-3 text-ink-secondary">{r.admission_no || "—"}</td>
                  <td className="py-2 pr-3 text-ink-secondary">
                    {r.class_name ? `${r.class_name}${r.section_name ? ` - ${r.section_name}` : ""}` : "—"}
                  </td>
                  <td className="py-2 pr-3 text-ink">{r.stop_name}</td>
                  <td className="py-2 pr-3 text-ink-secondary">
                    {r.starts_on}
                    {r.ends_on ? ` → ${r.ends_on}` : ""}
                  </td>
                  <td className="py-2 pr-3">
                    <OpsStatusBadge status={r.is_scheduled ? "scheduled" : r.status} />
                    {r.transferred_to_route_name ? (
                      <div className="mt-0.5 text-[11px] text-ink-secondary">
                        To: {r.transferred_to_route_name}
                      </div>
                    ) : null}
                    {r.end_reason ? (
                      <div className="mt-0.5 text-[11px] text-ink-secondary">{r.end_reason}</div>
                    ) : null}
                  </td>
                  {canManageRiders ? (
                    <td className="py-2">
                      {r.status === "active" ? (
                        <div className="flex flex-wrap gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setEditTarget(r);
                              setEditStop(r.stop_name);
                              setTransferTarget(null);
                              setRemoveTarget(null);
                            }}
                            className={OPS_BTN_SECONDARY}
                          >
                            Edit Stop
                          </button>
                          {r.is_scheduled ? (
                            <button
                              type="button"
                              onClick={() => {
                                setCancelTarget(r);
                                setCancelReason("");
                                setEditTarget(null);
                                setTransferTarget(null);
                                setRemoveTarget(null);
                              }}
                              className={OPS_BTN_SECONDARY}
                            >
                              Cancel Scheduled
                            </button>
                          ) : (
                            <>
                              <button
                                type="button"
                                onClick={() => {
                                  setTransferTarget(r);
                                  setDstRouteId("");
                                  setTransferStop(r.stop_name);
                                  setTransferReason("");
                                  setEditTarget(null);
                                  setRemoveTarget(null);
                                  setCancelTarget(null);
                                }}
                                className={OPS_BTN_SECONDARY}
                              >
                                Transfer
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setRemoveTarget(r);
                                  setRemoveReason("");
                                  setEditTarget(null);
                                  setTransferTarget(null);
                                  setCancelTarget(null);
                                }}
                                className={OPS_BTN_SECONDARY}
                              >
                                Remove
                              </button>
                            </>
                          )}
                        </div>
                      ) : (
                        <span className="text-ink-secondary">—</span>
                      )}
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </QueryStateNotice>

      {page > 0 || riders.length >= RIDER_PAGE_SIZE ? (
        <div className="flex items-center justify-end gap-2 text-xs text-ink-secondary">
          <button
            type="button"
            disabled={page === 0}
            onClick={() => setPage((p) => Math.max(0, p - 1))}
            className={OPS_BTN_SECONDARY}
          >
            Previous
          </button>
          <span>Page {page + 1}</span>
          <button
            type="button"
            disabled={riders.length < RIDER_PAGE_SIZE}
            onClick={() => setPage((p) => p + 1)}
            className={OPS_BTN_SECONDARY}
          >
            Next
          </button>
        </div>
      ) : null}

      {cancelTarget ? (
        <div className="space-y-2 rounded border border-edge bg-white p-3">
          <div className="text-xs font-semibold text-ink">
            Cancel scheduled assignment for {cancelTarget.student_name}?
          </div>
          <p className="text-xs text-ink-secondary">
            Scheduled to start on {cancelTarget.starts_on} at {cancelTarget.stop_name}. Cancelling releases the reserved seat and preserves history.
          </p>
          <label className={OPS_LABEL}>
            Reason (optional)
            <input
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              placeholder="Selected wrong route"
              className={OPS_INPUT}
            />
          </label>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={cancelMut.isPending}
              onClick={() => cancelMut.mutate()}
              className={OPS_BTN_PRIMARY}
            >
              Confirm Cancellation
            </button>
            <button type="button" onClick={() => setCancelTarget(null)} className={OPS_BTN_SECONDARY}>
              Keep Scheduled
            </button>
          </div>
        </div>
      ) : null}

      {editTarget ? (
        <div className="space-y-2 rounded border border-edge bg-white p-3">
          <div className="text-xs font-semibold text-ink">
            Edit Stop for {editTarget.student_name} (current: {editTarget.stop_name})
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <label className={`${OPS_LABEL} min-w-48 flex-1`}>
              New stop name
              <input
                value={editStop}
                onChange={(e) => setEditStop(e.target.value)}
                className={OPS_INPUT}
              />
            </label>
            <button
              type="button"
              disabled={editStop.trim().length < 2 || stopMut.isPending}
              onClick={() => stopMut.mutate()}
              className={OPS_BTN_PRIMARY}
            >
              Save Stop
            </button>
            <button type="button" onClick={() => setEditTarget(null)} className={OPS_BTN_SECONDARY}>
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {transferTarget ? (
        <div className="space-y-2 rounded border border-edge bg-white p-3">
          <div className="text-xs font-semibold text-ink">
            Transfer {transferTarget.student_name} from {route.route_name} ({transferTarget.stop_name})
          </div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <label className={OPS_LABEL}>
              Destination route
              <select
                value={dstRouteId}
                onChange={(e) => setDstRouteId(e.target.value)}
                className={OPS_INPUT}
              >
                <option value="">
                  {transferDestinations.length === 0 ? "No other active routes" : "Select route…"}
                </option>
                {transferDestinations.map((dr) => (
                  <option key={dr.id} value={dr.id}>
                    {dr.route_name} ({dr.vehicle_no}
                    {dr.available_seats !== null ? ` • ${dr.available_seats} seats free` : ""})
                  </option>
                ))}
              </select>
            </label>
            <label className={OPS_LABEL}>
              New stop name
              <input
                value={transferStop}
                onChange={(e) => setTransferStop(e.target.value)}
                className={OPS_INPUT}
              />
            </label>
            <label className={OPS_LABEL}>
              Effective date
              <input
                type="date"
                value={transferDate}
                onChange={(e) => setTransferDate(e.target.value)}
                className={OPS_INPUT}
              />
            </label>
            <label className={OPS_LABEL}>
              Reason (optional)
              <input
                value={transferReason}
                onChange={(e) => setTransferReason(e.target.value)}
                placeholder="Moved residence"
                className={OPS_INPUT}
              />
            </label>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={!dstRouteId || transferStop.trim().length < 2 || transferMut.isPending}
              onClick={() => transferMut.mutate()}
              className={OPS_BTN_PRIMARY}
            >
              Confirm Transfer
            </button>
            <button type="button" onClick={() => setTransferTarget(null)} className={OPS_BTN_SECONDARY}>
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {removeTarget ? (
        <div className="space-y-2 rounded border border-edge bg-white p-3">
          <div className="text-xs font-semibold text-ink">
            Remove {removeTarget.student_name} from {route.route_name}?
          </div>
          <p className="text-xs text-ink-secondary">
            Current stop: {removeTarget.stop_name}. This ends the assignment while preserving history.
          </p>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className={OPS_LABEL}>
              Effective end date
              <input
                type="date"
                value={removeDate}
                onChange={(e) => setRemoveDate(e.target.value)}
                className={OPS_INPUT}
              />
            </label>
            <label className={OPS_LABEL}>
              Reason (optional)
              <input
                value={removeReason}
                onChange={(e) => setRemoveReason(e.target.value)}
                placeholder="No longer using school bus"
                className={OPS_INPUT}
              />
            </label>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={removeMut.isPending}
              onClick={() => removeMut.mutate()}
              className={OPS_BTN_PRIMARY}
            >
              Confirm Removal
            </button>
            <button type="button" onClick={() => setRemoveTarget(null)} className={OPS_BTN_SECONDARY}>
              Cancel
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function TransportPage() {
  const qc = useQueryClient();
  const assignRef = useRef<HTMLElement | null>(null);

  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const ctxQuery = useQuery({
    queryKey: ["rbac", "context", schoolId],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(ctxQuery.data?.permissions ?? []);
  const canManageRoutes = perms.has("setup.manage");
  const canAssignRider = perms.has("students.manage") || perms.has("setup.manage");

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<"active" | "inactive" | "all">("active");
  const [expandedRouteId, setExpandedRouteId] = useState<string | null>(null);

  // Create route state
  const [routeName, setRouteName] = useState("");
  const [vehicleNo, setVehicleNo] = useState("");
  const [driverName, setDriverName] = useState("");
  const [routeCampusId, setRouteCampusId] = useState("");
  const [routeCapacity, setRouteCapacity] = useState("");
  const [routeFeeRuleId, setRouteFeeRuleId] = useState("");

  // Edit route state
  const [editRoute, setEditRoute] = useState<TransportRouteV2 | null>(null);
  const [editName, setEditName] = useState("");
  const [editVehicle, setEditVehicle] = useState("");
  const [editDriver, setEditDriver] = useState("");
  const [editCapacity, setEditCapacity] = useState("");
  const [editFeeRuleId, setEditFeeRuleId] = useState("");

  // Assign rider state
  const [riderRouteId, setRiderRouteId] = useState("");
  const [studentSearch, setStudentSearch] = useState("");
  const [riderStudentId, setRiderStudentId] = useState("");
  const [riderStop, setRiderStop] = useState("");
  const [riderStart, setRiderStart] = useState(localDateStr);

  // Delay alert state
  const [alertRoute, setAlertRoute] = useState<TransportRouteV2 | null>(null);
  const [delayMinutes, setDelayMinutes] = useState("20");
  const [delayMessage, setDelayMessage] = useState("");
  const [delayKey, setDelayKey] = useState(() => crypto.randomUUID());

  // Print preview state
  const [printData, setPrintData] = useState<TransportRoutePrintData | null>(null);

  const routesQuery = useQuery({
    queryKey: ["ops", "transport", "routes", schoolId, statusFilter],
    queryFn: () => listTransportRoutesV2(schoolId!, statusFilter),
    enabled: Boolean(schoolId),
  });
  const activeRoutesQuery = useQuery({
    queryKey: ["ops", "transport", "routes", schoolId, "active"],
    queryFn: () => listTransportRoutesV2(schoolId!, "active"),
    enabled: Boolean(schoolId),
  });
  const campusesQuery = useQuery({
    queryKey: ["campuses", schoolId],
    queryFn: () => fetchSchoolCampuses(schoolId!),
    enabled: Boolean(schoolId && canManageRoutes),
  });
  const feeRulesQuery = useQuery({
    queryKey: ["ops", "transport", "fee-rules", schoolId],
    queryFn: () => listTransportFeeRules(schoolId!),
    enabled: Boolean(schoolId && canManageRoutes),
  });
  const studentsQuery = useQuery({
    queryKey: ["ops", "students", schoolId, studentSearch],
    queryFn: () => searchOperationStudents(schoolId!, studentSearch, 100),
    enabled: Boolean(schoolId && canAssignRider),
  });
  const alertsHistoryQuery = useQuery({
    queryKey: ["ops", "transport", "alerts", schoolId, alertRoute?.id],
    queryFn: () => listTransportDelayAlerts(schoolId!, alertRoute!.id),
    enabled: Boolean(schoolId && alertRoute),
  });

  const ok = (msg: string) => {
    setError(null);
    setBanner(msg);
    void qc.invalidateQueries({ queryKey: ["ops", "transport"] });
  };
  const fail = (err: unknown) => {
    setBanner(null);
    setError(err instanceof Error ? err.message : "Operation failed");
  };

  const createRouteMut = useMutation({
    mutationFn: () =>
      createTransportRouteV2(schoolId!, {
        route_name: routeName.trim(),
        vehicle_no: vehicleNo.trim(),
        driver_name: driverName.trim(),
        campus_id: routeCampusId || null,
        seating_capacity: routeCapacity ? Number(routeCapacity) : null,
        fee_rule_id: routeFeeRuleId || null,
      }),
    onSuccess: (r) => {
      setRouteName("");
      setVehicleNo("");
      setDriverName("");
      setRouteCapacity("");
      setRouteFeeRuleId("");
      ok(`Transport route "${r.route_name}" created.`);
    },
    onError: fail,
  });

  const editRouteMut = useMutation({
    mutationFn: () =>
      updateTransportRoute(schoolId!, editRoute!.id, {
        route_name: editName.trim(),
        vehicle_no: editVehicle.trim(),
        driver_name: editDriver.trim(),
        seating_capacity: editCapacity ? Number(editCapacity) : null,
        clear_capacity: !editCapacity,
        fee_rule_id: editFeeRuleId || null,
        clear_fee_rule: !editFeeRuleId,
      }),
    onSuccess: (r) => {
      setEditRoute(null);
      ok(`Route "${r.route_name}" updated.`);
    },
    onError: fail,
  });

  const statusMut = useMutation({
    mutationFn: (input: { routeId: string; status: "active" | "inactive" }) =>
      updateTransportRouteStatus(schoolId!, input.routeId, { status: input.status }),
    onSuccess: (r) => ok(`Route "${r.route_name}" is now ${r.status}.`),
    onError: fail,
  });

  const riderMut = useMutation({
    mutationFn: () =>
      assignTransportRiderV2(schoolId!, {
        route_id: riderRouteId,
        student_id: riderStudentId,
        stop_name: riderStop.trim(),
        starts_on: riderStart,
      }),
    onSuccess: (r) => {
      setRiderStudentId("");
      setRiderStop("");
      setExpandedRouteId(r.route_id);
      ok(`${r.student_name} assigned to ${r.route_name} (${r.stop_name}).`);
    },
    onError: fail,
  });

  const delayMut = useMutation({
    mutationFn: () =>
      sendTransportDelayAlertV2(schoolId!, alertRoute!.id, {
        delay_minutes: delayMinutes ? Number(delayMinutes) : null,
        message: delayMessage.trim(),
        idempotency_key: delayKey,
      }),
    onSuccess: (out) => {
      setDelayKey(crypto.randomUUID());
      void qc.invalidateQueries({ queryKey: ["ops", "transport", "alerts", schoolId, alertRoute?.id] });
      ok(
        `Delay alert status: ${out.delivery_status} — ${out.recipient_guardian_count} guardian(s) for ${out.recipient_student_count} student(s)${
          out.skipped_count > 0 ? ` (${out.skipped_count} skipped)` : ""
        }.`
      );
    },
    onError: fail,
  });

  const openPrint = async (route: TransportRouteV2) => {
    try {
      const data = await getTransportRoutePrintData(schoolId!, route.id);
      setPrintData(data);
    } catch (e) {
      fail(e);
    }
  };

  const routes = routesQuery.data ?? [];
  const activeRoutes = activeRoutesQuery.data ?? [];
  const campuses = campusesQuery.data ?? [];
  const feeRules = feeRulesQuery.data ?? [];
  const serverSchoolToday = activeRoutes[0]?.school_today ?? routes[0]?.school_today ?? null;

  useEffect(() => {
    if (serverSchoolToday) {
      setRiderStart(serverSchoolToday);
    }
  }, [serverSchoolToday]);

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className={`${OPS_CARD} print:hidden`}>
        <h1 className="text-xl font-semibold text-ink">Transport Management</h1>
        <p className="text-sm text-ink-secondary">
          Manage school bus routes, seating capacity, student passengers, stops, transfers, and delay notices.
        </p>
      </header>

      <div className="print:hidden space-y-6">
        <OpsBanner banner={banner} error={error} />

        {canManageRoutes ? (
          <section className={`${OPS_CARD} space-y-3`}>
            <h2 className="text-base font-semibold text-ink">Add Transport Route</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <label className={OPS_LABEL}>
                Route name
                <input value={routeName} onChange={(e) => setRouteName(e.target.value)} className={OPS_INPUT} placeholder="North Gulberg" />
              </label>
              <label className={OPS_LABEL}>
                Vehicle number
                <input value={vehicleNo} onChange={(e) => setVehicleNo(e.target.value)} className={OPS_INPUT} placeholder="LEA-402" />
              </label>
              <label className={OPS_LABEL}>
                Driver name
                <input value={driverName} onChange={(e) => setDriverName(e.target.value)} className={OPS_INPUT} placeholder="Tariq Mehmood" />
              </label>
              <label className={OPS_LABEL}>
                Seating capacity (optional)
                <input type="number" min="1" max="200" value={routeCapacity} onChange={(e) => setRouteCapacity(e.target.value)} className={OPS_INPUT} placeholder="25" />
              </label>
              {campuses.length > 0 ? (
                <label className={OPS_LABEL}>
                  Campus (optional)
                  <select value={routeCampusId} onChange={(e) => setRouteCampusId(e.target.value)} className={OPS_INPUT}>
                    <option value="">All / default campus</option>
                    {campuses.map((c) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </label>
              ) : null}
              <label className={OPS_LABEL}>
                Linked fee rule (optional)
                <select value={routeFeeRuleId} onChange={(e) => setRouteFeeRuleId(e.target.value)} className={OPS_INPUT}>
                  <option value="">No linked fee rule</option>
                  {feeRules.map((fr) => (
                    <option key={fr.id} value={fr.id}>
                      {fr.name} ({formatPkr(fr.amount_paisa)} / {fr.frequency})
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <button
              type="button"
              disabled={!routeName.trim() || !vehicleNo.trim() || !driverName.trim() || createRouteMut.isPending}
              onClick={() => createRouteMut.mutate()}
              className={OPS_BTN_PRIMARY}
            >
              {createRouteMut.isPending ? "Saving..." : "Add Route"}
            </button>
          </section>
        ) : null}

        {canAssignRider ? (
          <section ref={assignRef} className={`${OPS_CARD} space-y-3`}>
            <h2 className="text-base font-semibold text-ink">Assign Student Rider</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <label className={OPS_LABEL}>
                Route
                <select value={riderRouteId} onChange={(e) => setRiderRouteId(e.target.value)} className={OPS_INPUT}>
                  <option value="">Select active route…</option>
                  {activeRoutes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.route_name} ({r.vehicle_no}
                      {r.available_seats !== null ? ` • ${r.available_seats} free` : ""})
                    </option>
                  ))}
                </select>
              </label>
              <label className={OPS_LABEL}>
                Search student
                <input value={studentSearch} onChange={(e) => setStudentSearch(e.target.value)} className={OPS_INPUT} placeholder="Name or admission no..." />
              </label>
              <label className={OPS_LABEL}>
                Student
                <select value={riderStudentId} onChange={(e) => setRiderStudentId(e.target.value)} className={OPS_INPUT}>
                  <option value="">Select student…</option>
                  {(studentsQuery.data ?? []).map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.full_name} ({st.admission_no})
                    </option>
                  ))}
                </select>
              </label>
              <label className={OPS_LABEL}>
                Stop name
                <input value={riderStop} onChange={(e) => setRiderStop(e.target.value)} className={OPS_INPUT} placeholder="Main Market" />
              </label>
              <label className={OPS_LABEL}>
                Start date
                <input type="date" value={riderStart} onChange={(e) => setRiderStart(e.target.value)} className={OPS_INPUT} />
              </label>
            </div>
            <button
              type="button"
              disabled={!riderRouteId || !riderStudentId || !riderStop.trim() || riderMut.isPending}
              onClick={() => riderMut.mutate()}
              className={OPS_BTN_PRIMARY}
            >
              {riderMut.isPending ? "Assigning..." : "Assign Student Rider"}
            </button>
          </section>
        ) : null}

        {editRoute ? (
          <section className={`${OPS_CARD} space-y-3 border-primary`}>
            <h2 className="text-base font-semibold text-ink">Edit Route: {editRoute.route_name}</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <label className={OPS_LABEL}>
                Route name
                <input value={editName} onChange={(e) => setEditName(e.target.value)} className={OPS_INPUT} />
              </label>
              <label className={OPS_LABEL}>
                Vehicle number
                <input value={editVehicle} onChange={(e) => setEditVehicle(e.target.value)} className={OPS_INPUT} />
              </label>
              <label className={OPS_LABEL}>
                Driver name
                <input value={editDriver} onChange={(e) => setEditDriver(e.target.value)} className={OPS_INPUT} />
              </label>
              <label className={OPS_LABEL}>
                Seating capacity (blank = unlimited)
                <input type="number" min="1" max="200" value={editCapacity} onChange={(e) => setEditCapacity(e.target.value)} className={OPS_INPUT} />
              </label>
              <label className={OPS_LABEL}>
                Linked fee rule
                <select value={editFeeRuleId} onChange={(e) => setEditFeeRuleId(e.target.value)} className={OPS_INPUT}>
                  <option value="">No linked fee rule</option>
                  {feeRules.map((fr) => (
                    <option key={fr.id} value={fr.id}>{fr.name} ({formatPkr(fr.amount_paisa)})</option>
                  ))}
                </select>
              </label>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={!editName.trim() || !editVehicle.trim() || !editDriver.trim() || editRouteMut.isPending}
                onClick={() => editRouteMut.mutate()}
                className={OPS_BTN_PRIMARY}
              >
                Save Route Changes
              </button>
              <button type="button" onClick={() => setEditRoute(null)} className={OPS_BTN_SECONDARY}>
                Cancel
              </button>
            </div>
          </section>
        ) : null}

        {alertRoute ? (
          <section className={`${OPS_CARD} space-y-3 border-edge`}>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-ink">
                Send Delay Alert — {alertRoute.route_name} ({alertRoute.vehicle_no})
              </h2>
              <button type="button" onClick={() => setAlertRoute(null)} className={OPS_BTN_SECONDARY}>
                Close
              </button>
            </div>
            <p className="text-xs text-ink-secondary">
              Recipient preview: eligible verified guardians of {alertRoute.active_riders_count} currently assigned student(s).
            </p>
            <div className="grid gap-3 sm:grid-cols-4">
              <label className={OPS_LABEL}>
                Estimated delay (minutes)
                <input
                  type="number"
                  min="1"
                  max="360"
                  value={delayMinutes}
                  onChange={(e) => setDelayMinutes(e.target.value)}
                  className={OPS_INPUT}
                />
              </label>
              <label className={`${OPS_LABEL} sm:col-span-3`}>
                Message
                <input
                  value={delayMessage}
                  onChange={(e) => setDelayMessage(e.target.value)}
                  className={OPS_INPUT}
                />
              </label>
            </div>
            <button
              type="button"
              disabled={delayMessage.trim().length < 3 || delayMut.isPending}
              onClick={() => delayMut.mutate()}
              className={OPS_BTN_PRIMARY}
            >
              {delayMut.isPending ? "Sending..." : "Send Delay Alert"}
            </button>
            {(alertsHistoryQuery.data ?? []).length > 0 ? (
              <div className="space-y-1.5 border-t border-edge pt-2 text-xs">
                <div className="font-semibold text-ink">Recent Delay Alerts</div>
                {(alertsHistoryQuery.data ?? []).slice(0, 5).map((a) => (
                  <div key={a.id} className="rounded border border-edge bg-surface-secondary p-2">
                    <div className="font-medium text-ink">{a.message}</div>
                    <div className="text-ink-secondary">
                      Status: {a.delivery_status} • Guardians: {a.recipient_guardian_count} • Students: {a.recipient_student_count}
                      {a.skipped_count > 0 ? ` • Skipped: ${a.skipped_count}` : ""}
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
          </section>
        ) : null}

        <section className={`${OPS_CARD} space-y-4`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">Routes</h2>
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ["active", "Active Routes"],
                  ["inactive", "Inactive Routes"],
                  ["all", "All Routes"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setStatusFilter(key)}
                  className={statusFilter === key ? OPS_BTN_PRIMARY : OPS_BTN_SECONDARY}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <QueryStateNotice
            isLoading={routesQuery.isLoading}
            isError={routesQuery.isError}
            error={routesQuery.error}
            empty={routes.length === 0}
            emptyText="No transport routes found for this filter."
          >
            <div className="space-y-3">
              {routes.map((r) => {
                const isExpanded = expandedRouteId === r.id;
                const reserved = r.active_riders_count + (r.scheduled_riders_count ?? 0);
                const full = r.seating_capacity !== null && reserved >= r.seating_capacity;
                return (
                  <article key={r.id} className="rounded-[var(--radius-card)] border border-edge bg-surface-secondary p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="space-y-1 text-sm">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="font-semibold text-ink">{r.route_name}</h3>
                          <OpsStatusBadge status={r.status} />
                          {full ? <OpsStatusBadge status="full" /> : null}
                          {r.campus_name ? (
                            <span className="text-xs text-ink-secondary">{r.campus_name}</span>
                          ) : null}
                        </div>
                        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-secondary">
                          <span>Vehicle: <strong className="text-ink">{r.vehicle_no}</strong></span>
                          <span>Driver: <strong className="text-ink">{r.driver_name}</strong></span>
                          <span>Current: <strong className="text-ink">{r.active_riders_count}</strong></span>
                          {(r.scheduled_riders_count ?? 0) > 0 ? (
                            <span>Scheduled: <strong className="text-ink">{r.scheduled_riders_count}</strong></span>
                          ) : null}
                          <span>Stops: <strong className="text-ink">{r.distinct_stops_count}</strong></span>
                          {r.seating_capacity !== null ? (
                            <span>
                              Reserved: <strong className={full ? "text-status-error-text" : "text-ink"}>
                                {reserved} / {r.seating_capacity}
                              </strong>{" "}
                              ({r.available_seats} free)
                            </span>
                          ) : null}
                          {r.fee_rule_name ? (
                            <span>
                              Fee Rule: <strong className="text-ink">{r.fee_rule_name}</strong> ({formatPkr(r.fee_amount_paisa)})
                            </span>
                          ) : null}
                        </div>
                        {r.occupancy_percent !== null ? (
                          <div className="mt-1 h-1.5 w-48 overflow-hidden rounded bg-edge">
                            <div
                              className={`h-full ${full ? "bg-status-error-text" : "bg-primary"}`}
                              style={{ width: `${r.occupancy_percent}%` }}
                            />
                          </div>
                        ) : null}
                      </div>

                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => setExpandedRouteId(isExpanded ? null : r.id)}
                          className={OPS_BTN_PRIMARY}
                        >
                          {isExpanded ? "Hide Students" : "View Students"}
                        </button>
                        {canAssignRider && r.status === "active" ? (
                          <button
                            type="button"
                            onClick={() => {
                              setRiderRouteId(r.id);
                              assignRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
                            }}
                            className={OPS_BTN_SECONDARY}
                          >
                            Assign Student
                          </button>
                        ) : null}
                        {canManageRoutes ? (
                          <button
                            type="button"
                            onClick={() => {
                              setEditRoute(r);
                              setEditName(r.route_name);
                              setEditVehicle(r.vehicle_no);
                              setEditDriver(r.driver_name);
                              setEditCapacity(r.seating_capacity !== null ? String(r.seating_capacity) : "");
                              setEditFeeRuleId(r.fee_rule_id ?? "");
                            }}
                            className={OPS_BTN_SECONDARY}
                          >
                            Edit Route
                          </button>
                        ) : null}
                        {canAssignRider && r.status === "active" ? (
                          <button
                            type="button"
                            onClick={() => {
                              setAlertRoute(r);
                              setDelayKey(crypto.randomUUID());
                              setDelayMessage(
                                `Dear Parent, the ${r.route_name} school bus ${r.vehicle_no} is delayed by approximately ${delayMinutes || 20} minutes due to traffic. Thank you for your patience.`
                              );
                            }}
                            className={OPS_BTN_SECONDARY}
                          >
                            Send Delay Alert
                          </button>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => void openPrint(r)}
                          className={OPS_BTN_SECONDARY}
                        >
                          Print Passenger List
                        </button>
                        {canManageRoutes ? (
                          <button
                            type="button"
                            disabled={statusMut.isPending}
                            onClick={() =>
                              statusMut.mutate({
                                routeId: r.id,
                                status: r.status === "active" ? "inactive" : "active",
                              })
                            }
                            className={OPS_BTN_SECONDARY}
                          >
                            {r.status === "active" ? "Deactivate Route" : "Reactivate Route"}
                          </button>
                        ) : null}
                      </div>
                    </div>

                    {isExpanded ? (
                      <RoutePassengersPanel
                        schoolId={schoolId!}
                        route={r}
                        allActiveRoutes={activeRoutes}
                        canManageRiders={canAssignRider}
                        schoolToday={r.school_today ?? localDateStr()}
                        onSuccess={ok}
                        onError={fail}
                      />
                    ) : null}
                  </article>
                );
              })}
            </div>
          </QueryStateNotice>
        </section>
      </div>

      {printData ? (
        <section className="rounded-[var(--radius-card)] border border-edge bg-white p-6 shadow-sm">
          <div className="mb-4 flex items-center justify-between gap-2 print:hidden">
            <h2 className="text-base font-semibold text-ink">Printable Passenger List Preview</h2>
            <div className="flex gap-2">
              <button type="button" onClick={() => window.print()} className={OPS_BTN_PRIMARY}>
                Print A4
              </button>
              <button type="button" onClick={() => setPrintData(null)} className={OPS_BTN_SECONDARY}>
                Close
              </button>
            </div>
          </div>
          <div className="space-y-3 text-sm text-ink">
            <div className="border-b border-edge pb-2">
              <div className="text-lg font-bold">{printData.school_name}</div>
              <div className="font-semibold">
                Transport Passenger List — {printData.route_name}
              </div>
              <div className="mt-1 flex flex-wrap gap-4 text-xs text-ink-secondary">
                <span>Vehicle: {printData.vehicle_no}</span>
                <span>Driver: {printData.driver_name}</span>
                <span>Date: {printData.print_date}</span>
                <span>
                  Total Students: {printData.total_students}
                  {printData.seating_capacity ? ` / ${printData.seating_capacity}` : ""}
                </span>
              </div>
            </div>
            <table className="min-w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-edge">
                  <th className="py-1.5 pr-3">S#</th>
                  <th className="py-1.5 pr-3">Student Name</th>
                  <th className="py-1.5 pr-3">Admission No.</th>
                  <th className="py-1.5 pr-3">Class</th>
                  <th className="py-1.5">Stop</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-edge">
                {printData.riders.map((pr) => (
                  <tr key={`${pr.serial_no}-${pr.admission_no}`}>
                    <td className="py-1.5 pr-3">{pr.serial_no}</td>
                    <td className="py-1.5 pr-3 font-medium">{pr.student_name}</td>
                    <td className="py-1.5 pr-3">{pr.admission_no}</td>
                    <td className="py-1.5 pr-3">
                      {pr.class_name}
                      {pr.section_name ? ` - ${pr.section_name}` : ""}
                    </td>
                    <td className="py-1.5">{pr.stop_name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </main>
  );
}
