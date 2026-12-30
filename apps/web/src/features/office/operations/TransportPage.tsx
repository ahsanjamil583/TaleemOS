import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../../auth/api";
import { fetchSchoolContext } from "../../rbac/api";
import {
  assignTransportRider,
  createTransportRoute,
  listTransportRoutes,
} from "../api";
import { searchOperationStudents } from "../operationsApi";
import {
  OPS_BTN_PRIMARY,
  OPS_CARD,
  OPS_INPUT,
  OPS_LABEL,
  OpsBanner,
  QueryStateNotice,
} from "./OpsShared";

export function TransportPage() {
  const qc = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const ctxQuery = useQuery({
    queryKey: ["rbac", "context", schoolId],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(ctxQuery.data?.permissions ?? []);
  const canCreateRoute = perms.has("setup.manage");
  const canAssignRider = perms.has("students.manage") || perms.has("setup.manage");

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [routeName, setRouteName] = useState("");
  const [vehicleNo, setVehicleNo] = useState("");
  const [driverName, setDriverName] = useState("");
  const [riderRouteId, setRiderRouteId] = useState("");
  const [studentSearch, setStudentSearch] = useState("");
  const [riderStudentId, setRiderStudentId] = useState("");
  const [riderStop, setRiderStop] = useState("");

  const routesQuery = useQuery({
    queryKey: ["ops", "transport", "routes", schoolId],
    queryFn: () => listTransportRoutes(schoolId!),
    enabled: Boolean(schoolId),
  });
  const studentsQuery = useQuery({
    queryKey: ["ops", "students", schoolId, studentSearch],
    queryFn: () => searchOperationStudents(schoolId!, studentSearch, 100),
    enabled: Boolean(schoolId && canAssignRider),
  });

  const routeMut = useMutation({
    mutationFn: () =>
      createTransportRoute(schoolId!, {
        route_name: routeName.trim(),
        vehicle_no: vehicleNo.trim(),
        driver_name: driverName.trim(),
      }),
    onSuccess: () => {
      setRouteName("");
      setVehicleNo("");
      setDriverName("");
      setError(null);
      setBanner("Transport route created.");
      void qc.invalidateQueries({ queryKey: ["ops", "transport"] });
    },
    onError: (e) => {
      setBanner(null);
      setError(e instanceof Error ? e.message : "Failed to create route");
    },
  });

  const riderMut = useMutation({
    mutationFn: () =>
      assignTransportRider(schoolId!, {
        route_id: riderRouteId,
        student_id: riderStudentId,
        stop_name: riderStop.trim(),
        starts_on: new Date().toISOString().slice(0, 10),
      }),
    onSuccess: () => {
      setRiderStop("");
      setError(null);
      setBanner("Student assigned to transport route.");
    },
    onError: (e) => {
      setBanner(null);
      setError(e instanceof Error ? e.message : "Failed to assign rider");
    },
  });

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:py-8">
      <header className={OPS_CARD}>
        <h1 className="text-xl font-semibold text-ink">Transport Management</h1>
        <p className="text-sm text-ink-secondary">
          Configure school bus routes, vehicles, drivers, and student rider assignments.
        </p>
      </header>

      <OpsBanner banner={banner} error={error} />

      {canCreateRoute ? (
        <section className={`${OPS_CARD} space-y-3`}>
          <h2 className="text-base font-semibold text-ink">Add Transport Route</h2>
          <div className="grid gap-3 sm:grid-cols-3">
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
          </div>
          <button
            type="button"
            disabled={!routeName.trim() || !vehicleNo.trim() || !driverName.trim() || routeMut.isPending}
            onClick={() => routeMut.mutate()}
            className={OPS_BTN_PRIMARY}
          >
            Add Route
          </button>
        </section>
      ) : null}

      {canAssignRider ? (
        <section className={`${OPS_CARD} space-y-3`}>
          <h2 className="text-base font-semibold text-ink">Assign Student Rider</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className={OPS_LABEL}>
              Route
              <select value={riderRouteId} onChange={(e) => setRiderRouteId(e.target.value)} className={OPS_INPUT}>
                <option value="">Select route…</option>
                {(routesQuery.data ?? []).map((r) => (
                  <option key={r.id} value={r.id}>{r.route_name} ({r.vehicle_no})</option>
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
          </div>
          <button
            type="button"
            disabled={!riderRouteId || !riderStudentId || !riderStop.trim() || riderMut.isPending}
            onClick={() => riderMut.mutate()}
            className={OPS_BTN_PRIMARY}
          >
            Assign Student Rider
          </button>
        </section>
      ) : null}

      <section className={`${OPS_CARD} space-y-3`}>
        <h2 className="text-base font-semibold text-ink">Active Routes</h2>
        <QueryStateNotice
          isLoading={routesQuery.isLoading}
          isError={routesQuery.isError}
          error={routesQuery.error}
          empty={(routesQuery.data ?? []).length === 0}
          emptyText="No transport routes configured."
        >
          <div className="space-y-2 text-xs">
            {(routesQuery.data ?? []).map((r) => (
              <div key={r.id} className="rounded border border-edge bg-surface-secondary p-3">
                <strong className="text-ink">{r.route_name}</strong> • Vehicle: {r.vehicle_no} • Driver: {r.driver_name}
              </div>
            ))}
          </div>
        </QueryStateNotice>
      </section>
    </main>
  );
}
