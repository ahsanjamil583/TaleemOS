import { useQuery } from "@tanstack/react-query";
import { fetchReadiness } from "./api";

export function HealthPage() {
  const { data, error, isLoading, isFetching, refetch } = useQuery({
    queryKey: ["system-health", "ready"],
    queryFn: fetchReadiness,
  });

  const isReady = data?.httpStatus === 200 && data.payload.status === "ready";
  const isDbUnavailable = data?.httpStatus === 503 || data?.payload.database === "unavailable";

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-12 text-slate-900">
      <div className="mx-auto max-w-2xl rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <header className="flex items-start justify-between gap-4 border-b border-slate-200 pb-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
              TaleemOS Platform
            </p>
            <h1 className="mt-1 text-2xl font-bold text-slate-900">
              System Readiness
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              T01 local foundation check for React, FastAPI, and PostgreSQL.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void refetch()}
            disabled={isFetching}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-emerald-600 disabled:opacity-50"
          >
            {isFetching ? "Checking..." : "Retry Check"}
          </button>
        </header>

        <section aria-live="polite" className="mt-6 space-y-4">
          {isLoading ? (
            <div
              role="status"
              className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700"
            >
              Checking API and database readiness...
            </div>
          ) : error ? (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900"
            >
              <p className="font-semibold">Backend API Unreachable</p>
              <p className="mt-1 text-red-800">
                Could not reach the FastAPI service. Ensure the backend is running on port 8000.
              </p>
            </div>
          ) : isReady && data ? (
            <div
              role="status"
              className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-950"
            >
              <p className="font-semibold">Ready — All Local Services Connected</p>
              <p className="mt-1 text-emerald-900">
                FastAPI responded with HTTP 200 and PostgreSQL is reachable.
              </p>
            </div>
          ) : isDbUnavailable && data ? (
            <div
              role="alert"
              className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
            >
              <p className="font-semibold">Database Unavailable (HTTP 503)</p>
              <p className="mt-1 text-amber-900">
                {data.payload.detail ?? "PostgreSQL could not be reached."}
              </p>
            </div>
          ) : null}

          {data ? (
            <dl className="grid grid-cols-1 gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm sm:grid-cols-2">
              <div>
                <dt className="font-medium text-slate-500">Service</dt>
                <dd className="mt-0.5 font-mono text-slate-900">{data.payload.service}</dd>
              </div>
              <div>
                <dt className="font-medium text-slate-500">Environment</dt>
                <dd className="mt-0.5 font-mono text-slate-900">{data.payload.environment}</dd>
              </div>
              <div>
                <dt className="font-medium text-slate-500">API Status</dt>
                <dd className="mt-0.5 font-mono text-slate-900">{data.payload.status}</dd>
              </div>
              <div>
                <dt className="font-medium text-slate-500">PostgreSQL</dt>
                <dd className="mt-0.5 font-mono text-slate-900">{data.payload.database}</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="font-medium text-slate-500">Checked At (UTC)</dt>
                <dd className="mt-0.5 font-mono text-slate-900">{data.payload.timestamp}</dd>
              </div>
            </dl>
          ) : null}
        </section>
      </div>
    </main>
  );
}
