import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { listLibraryCopies, listSchoolAssets, listStockItems } from "./api";

export function OperationsPage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const copiesQuery = useQuery({
    queryKey: ["operations", "library", schoolId],
    queryFn: () => listLibraryCopies(schoolId!),
    enabled: Boolean(schoolId),
  });
  const stockQuery = useQuery({
    queryKey: ["operations", "stock", schoolId],
    queryFn: () => listStockItems(schoolId!),
    enabled: Boolean(schoolId),
  });
  const assetsQuery = useQuery({
    queryKey: ["operations", "assets", schoolId],
    queryFn: () => listSchoolAssets(schoolId!),
    enabled: Boolean(schoolId),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-slate-600">Select an active school context to view Library, Stock &amp; Assets.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">Library, Stock &amp; Assets</h1>
        <p className="text-sm text-slate-600">
          Copy-level library loans, room-tracked stock transfers, and asset maintenance history.
        </p>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <section className="space-y-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Library Copies</h2>
          {(copiesQuery.data ?? []).map((c) => (
            <div key={c.id} className="flex justify-between rounded bg-slate-50 px-3 py-1.5 text-xs">
              <span>{c.barcode}</span>
              <span className="uppercase font-semibold">{c.status}</span>
            </div>
          ))}
          {(copiesQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No library copies catalogued.</p>
          ) : null}
        </section>

        <section className="space-y-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Inventory &amp; Stock</h2>
          {(stockQuery.data ?? []).map((s) => (
            <div key={s.id} className="flex justify-between rounded bg-slate-50 px-3 py-1.5 text-xs">
              <span>{s.name} ({s.category})</span>
              <span className="font-semibold">{s.total_quantity}</span>
            </div>
          ))}
          {(stockQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No stock items registered.</p>
          ) : null}
        </section>

        <section className="space-y-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Assets &amp; Maintenance</h2>
          {(assetsQuery.data ?? []).map((a) => (
            <div key={a.id} className="flex justify-between rounded bg-slate-50 px-3 py-1.5 text-xs">
              <span>{a.asset_tag} • {a.name}</span>
              <span className="font-semibold">{a.status} ({a.maintenance_logs.length} logs)</span>
            </div>
          ))}
          {(assetsQuery.data ?? []).length === 0 ? (
            <p className="text-xs text-slate-500">No tracked assets registered.</p>
          ) : null}
        </section>
      </div>
    </main>
  );
}
