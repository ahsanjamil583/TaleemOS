import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../../auth/api";
import { fetchSchoolContext } from "../../rbac/api";
import { createPickupGrant, recordPickupHandover } from "../api";
import { listPickupGrants, searchOperationStudents } from "../operationsApi";
import {
  OPS_BTN_PRIMARY,
  OPS_CARD,
  OPS_INPUT,
  OPS_LABEL,
  OpsBanner,
  OpsStatusBadge,
  QueryStateNotice,
} from "./OpsShared";

export function PickupPage() {
  const qc = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const ctxQuery = useQuery({
    queryKey: ["rbac", "context", schoolId],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(ctxQuery.data?.permissions ?? []);
  const canGrant = perms.has("students.manage") || perms.has("setup.manage");

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [studentSearch, setStudentSearch] = useState("");
  const [studentId, setStudentId] = useState("");
  const [personName, setPersonName] = useState("");
  const [relationship, setRelationship] = useState("Uncle");
  const [idCheckedByGrant, setIdCheckedByGrant] = useState<Record<string, boolean>>({});

  const grantsQuery = useQuery({
    queryKey: ["ops", "pickup", "grants", schoolId],
    queryFn: () => listPickupGrants(schoolId!),
    enabled: Boolean(schoolId),
  });
  const studentsQuery = useQuery({
    queryKey: ["ops", "students", schoolId, studentSearch],
    queryFn: () => searchOperationStudents(schoolId!, studentSearch, 100),
    enabled: Boolean(schoolId && canGrant),
  });

  const grantMut = useMutation({
    mutationFn: () => {
      const exp = new Date();
      exp.setHours(exp.getHours() + 12);
      return createPickupGrant(schoolId!, {
        student_id: studentId,
        authorized_person_name: personName.trim(),
        relationship: relationship.trim(),
        expires_at: exp.toISOString(),
      });
    },
    onSuccess: () => {
      setPersonName("");
      setError(null);
      setBanner("Authorised pickup grant recorded.");
      void qc.invalidateQueries({ queryKey: ["ops", "pickup"] });
    },
    onError: (e) => {
      setBanner(null);
      setError(e instanceof Error ? e.message : "Failed to create pickup grant");
    },
  });

  const handoverMut = useMutation({
    mutationFn: (grantId: string) =>
      recordPickupHandover(schoolId!, grantId, Boolean(idCheckedByGrant[grantId])),
    onSuccess: (_, grantId) => {
      setIdCheckedByGrant((prev) => ({ ...prev, [grantId]: false }));
      setError(null);
      setBanner("Student handover recorded with verified physical ID.");
    },
    onError: (e) => {
      setBanner(null);
      setError(e instanceof Error ? e.message : "Handover failed");
    },
  });

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:py-8">
      <header className={OPS_CARD}>
        <h1 className="text-xl font-semibold text-ink">Authorised Pickup</h1>
        <p className="text-sm text-ink-secondary">
          Manage temporary or authorised pickup grants and verify physical ID before student handover.
        </p>
      </header>

      <OpsBanner banner={banner} error={error} />

      {canGrant ? (
        <section className={`${OPS_CARD} space-y-3`}>
          <h2 className="text-base font-semibold text-ink">Grant Authorised Pickup</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className={OPS_LABEL}>
              Search student
              <input value={studentSearch} onChange={(e) => setStudentSearch(e.target.value)} className={OPS_INPUT} placeholder="Name or admission no..." />
            </label>
            <label className={OPS_LABEL}>
              Student
              <select value={studentId} onChange={(e) => setStudentId(e.target.value)} className={OPS_INPUT}>
                <option value="">Select student…</option>
                {(studentsQuery.data ?? []).map((st) => (
                  <option key={st.id} value={st.id}>{st.full_name} ({st.admission_no})</option>
                ))}
              </select>
            </label>
            <label className={OPS_LABEL}>
              Authorised person name
              <input value={personName} onChange={(e) => setPersonName(e.target.value)} className={OPS_INPUT} placeholder="Imran Ali" />
            </label>
            <label className={OPS_LABEL}>
              Relationship
              <input value={relationship} onChange={(e) => setRelationship(e.target.value)} className={OPS_INPUT} />
            </label>
          </div>
          <button
            type="button"
            disabled={!studentId || personName.trim().length < 2 || grantMut.isPending}
            onClick={() => grantMut.mutate()}
            className={OPS_BTN_PRIMARY}
          >
            Grant Pickup
          </button>
        </section>
      ) : null}

      <section className={`${OPS_CARD} space-y-3`}>
        <h2 className="text-base font-semibold text-ink">Pickup Grants & Handover</h2>
        <QueryStateNotice
          isLoading={grantsQuery.isLoading}
          isError={grantsQuery.isError}
          error={grantsQuery.error}
          empty={(grantsQuery.data ?? []).length === 0}
          emptyText="No pickup grants recorded."
        >
          <div className="space-y-3">
            {(grantsQuery.data ?? []).map((g) => {
              const checked = Boolean(idCheckedByGrant[g.id]);
              return (
                <div key={g.id} className="flex flex-wrap items-center justify-between gap-3 rounded border border-edge bg-surface-secondary p-3.5 text-xs">
                  <div>
                    <strong className="text-ink">{g.student_name}</strong> ({g.admission_no})
                    {g.class_name ? ` • ${g.class_name} ${g.section_name}` : ""}
                    <div className="text-ink-secondary">
                      Authorised: <strong>{g.authorized_person_name}</strong> ({g.relationship}) • Expires: {g.expires_at.slice(0, 16).replace("T", " ")}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    <OpsStatusBadge status={g.status} />
                    {g.status === "active" ? (
                      <>
                        <label className="flex items-center gap-1.5 text-ink">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => setIdCheckedByGrant({ ...idCheckedByGrant, [g.id]: e.target.checked })}
                          />
                          Physical ID verified
                        </label>
                        <button
                          type="button"
                          disabled={!checked || handoverMut.isPending}
                          onClick={() => handoverMut.mutate(g.id)}
                          className={OPS_BTN_PRIMARY}
                        >
                          Confirm Handover
                        </button>
                      </>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>
        </QueryStateNotice>
      </section>
    </main>
  );
}
