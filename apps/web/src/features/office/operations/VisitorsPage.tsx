import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../../auth/api";
import { checkInVisitor, checkOutVisitor, listVisitors } from "../api";
import {
  OPS_BTN_PRIMARY,
  OPS_BTN_SECONDARY,
  OPS_CARD,
  OPS_INPUT,
  OPS_LABEL,
  OpsBanner,
  OpsStatusBadge,
  QueryStateNotice,
} from "./OpsShared";

export function VisitorsPage() {
  const qc = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [visitorName, setVisitorName] = useState("");
  const [purpose, setPurpose] = useState("");

  const visitorsQuery = useQuery({
    queryKey: ["ops", "visitors", schoolId],
    queryFn: () => listVisitors(schoolId!),
    enabled: Boolean(schoolId),
  });

  const checkInMut = useMutation({
    mutationFn: () =>
      checkInVisitor(schoolId!, {
        visitor_name: visitorName.trim(),
        purpose: purpose.trim(),
      }),
    onSuccess: () => {
      setVisitorName("");
      setPurpose("");
      setError(null);
      setBanner("Visitor checked in.");
      void qc.invalidateQueries({ queryKey: ["ops", "visitors"] });
    },
    onError: (e) => {
      setBanner(null);
      setError(e instanceof Error ? e.message : "Check-in failed");
    },
  });

  const checkOutMut = useMutation({
    mutationFn: (id: string) => checkOutVisitor(schoolId!, id),
    onSuccess: () => {
      setError(null);
      setBanner("Visitor checked out.");
      void qc.invalidateQueries({ queryKey: ["ops", "visitors"] });
    },
    onError: (e) => {
      setBanner(null);
      setError(e instanceof Error ? e.message : "Check-out failed");
    },
  });

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-6 sm:py-8">
      <header className={OPS_CARD}>
        <h1 className="text-xl font-semibold text-ink">Visitor Register</h1>
        <p className="text-sm text-ink-secondary">
          Record school visitor arrivals and departures.
        </p>
      </header>

      <OpsBanner banner={banner} error={error} />

      <section className={`${OPS_CARD} space-y-3`}>
        <h2 className="text-base font-semibold text-ink">Check In Visitor</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className={OPS_LABEL}>
            Visitor name
            <input value={visitorName} onChange={(e) => setVisitorName(e.target.value)} className={OPS_INPUT} placeholder="Faisal Mahmood" />
          </label>
          <label className={OPS_LABEL}>
            Purpose of visit
            <input value={purpose} onChange={(e) => setPurpose(e.target.value)} className={OPS_INPUT} placeholder="Admission inquiry" />
          </label>
        </div>
        <button
          type="button"
          disabled={visitorName.trim().length < 2 || purpose.trim().length < 2 || checkInMut.isPending}
          onClick={() => checkInMut.mutate()}
          className={OPS_BTN_PRIMARY}
        >
          Check In Visitor
        </button>
      </section>

      <section className={`${OPS_CARD} space-y-3`}>
        <h2 className="text-base font-semibold text-ink">Visitor Log</h2>
        <QueryStateNotice
          isLoading={visitorsQuery.isLoading}
          isError={visitorsQuery.isError}
          error={visitorsQuery.error}
          empty={(visitorsQuery.data ?? []).length === 0}
          emptyText="No visitors logged yet."
        >
          <div className="space-y-2 text-xs">
            {(visitorsQuery.data ?? []).map((v) => (
              <div key={v.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-edge bg-surface-secondary p-3">
                <div>
                  <strong className="text-ink">{v.visitor_name}</strong> — {v.purpose}
                  <div className="text-ink-secondary">
                    In: {v.checked_in_at.slice(0, 16).replace("T", " ")}
                    {v.checked_out_at ? ` • Out: ${v.checked_out_at.slice(0, 16).replace("T", " ")}` : ""}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <OpsStatusBadge status={v.checked_out_at ? "completed" : "active"} />
                  {!v.checked_out_at ? (
                    <button
                      type="button"
                      disabled={checkOutMut.isPending}
                      onClick={() => checkOutMut.mutate(v.id)}
                      className={OPS_BTN_SECONDARY}
                    >
                      Check Out
                    </button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        </QueryStateNotice>
      </section>
    </main>
  );
}
