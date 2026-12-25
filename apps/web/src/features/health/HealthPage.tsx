import { useQuery } from "@tanstack/react-query";
import { Button, Card, StatusBadge } from "../../shared/ui";
import { fetchReadiness } from "./api";

export function HealthPage() {
  const { data, error, isLoading, isFetching, refetch } = useQuery({
    queryKey: ["system-health", "ready"],
    queryFn: fetchReadiness,
  });

  const isReady = data?.httpStatus === 200 && data.payload.status === "ready";
  const isDbUnavailable = data?.httpStatus === 503 || data?.payload.database === "unavailable";

  return (
    <div className="mx-auto max-w-3xl">
      <Card>
        <header className="flex flex-wrap items-start justify-between gap-4 border-b border-edge pb-5">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-sage">
              TaleemOS Platform
            </p>
            <h2 className="mt-1 text-2xl font-bold text-ink">
              System Readiness
            </h2>
            <p className="mt-1 text-sm text-ink-secondary">
              Local foundation check for React, FastAPI, and PostgreSQL.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void refetch()}
            loading={isFetching}
          >
            {isFetching ? "Checking..." : "Retry Check"}
          </Button>
        </header>

        <section aria-live="polite" className="mt-6 space-y-4">
          {isLoading ? (
            <div
              role="status"
              className="rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-4 text-sm text-ink-secondary"
            >
              Checking API and database readiness...
            </div>
          ) : error ? (
            <div
              role="alert"
              className="rounded-[var(--radius-input)] border border-[var(--error)]/30 bg-[var(--error-bg)] p-4 text-sm text-[var(--error-text)]"
            >
              <p className="font-semibold">Backend API Unreachable</p>
              <p className="mt-1 opacity-90">
                Could not reach the FastAPI service. Ensure the backend is running on port 8000.
              </p>
            </div>
          ) : isReady && data ? (
            <div
              role="status"
              className="rounded-[var(--radius-input)] border border-[var(--success)]/30 bg-[var(--success-bg)] p-4 text-sm text-[var(--success-text)]"
            >
              <div className="flex items-center justify-between gap-2">
                <p className="font-semibold">Ready — All Local Services Connected</p>
                <StatusBadge tone="success">Healthy</StatusBadge>
              </div>
              <p className="mt-1 opacity-90">
                FastAPI responded with HTTP 200 and PostgreSQL is reachable.
              </p>
            </div>
          ) : isDbUnavailable && data ? (
            <div
              role="alert"
              className="rounded-[var(--radius-input)] border border-[var(--warning)]/30 bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning-text)]"
            >
              <p className="font-semibold">Database Unavailable (HTTP 503)</p>
              <p className="mt-1 opacity-90">
                {data.payload.detail ?? "PostgreSQL could not be reached."}
              </p>
            </div>
          ) : null}

          {data ? (
            <dl className="grid grid-cols-1 gap-4 rounded-[var(--radius-input)] border border-edge bg-surface-secondary p-4 text-sm md:grid-cols-2">
              <div>
                <dt className="font-medium text-ink-muted">Service</dt>
                <dd className="mt-0.5 font-mono text-ink">{data.payload.service}</dd>
              </div>
              <div>
                <dt className="font-medium text-ink-muted">Environment</dt>
                <dd className="mt-0.5 font-mono text-ink">{data.payload.environment}</dd>
              </div>
              <div>
                <dt className="font-medium text-ink-muted">API Status</dt>
                <dd className="mt-0.5 font-mono text-ink">{data.payload.status}</dd>
              </div>
              <div>
                <dt className="font-medium text-ink-muted">PostgreSQL</dt>
                <dd className="mt-0.5 font-mono text-ink">{data.payload.database}</dd>
              </div>
              <div className="md:col-span-2">
                <dt className="font-medium text-ink-muted">Checked At (UTC)</dt>
                <dd className="mt-0.5 font-mono text-ink">{data.payload.timestamp}</dd>
              </div>
            </dl>
          ) : null}
        </section>
      </Card>
    </div>
  );
}
