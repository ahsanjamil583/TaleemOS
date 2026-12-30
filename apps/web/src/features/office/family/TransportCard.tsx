import { useQuery } from "@tanstack/react-query";
import { getFamilyChildTransport } from "../operationsApi";
import { formatDay } from "./shared";

export function TransportCard({
  schoolId,
  studentId,
  enabled,
}: {
  schoolId: string;
  studentId: string;
  enabled: boolean;
}) {
  const query = useQuery({
    queryKey: ["family", "transport", schoolId, studentId],
    queryFn: () => getFamilyChildTransport(schoolId, studentId),
    enabled: Boolean(enabled && schoolId && studentId),
    retry: false,
  });

  // Silently hide when the school does not have the transport module or no route is assigned.
  if (query.isLoading || query.isError || !query.data) return null;
  const info = query.data;

  return (
    <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-3">
      <div>
        <h2 className="text-base font-semibold text-ink">My Transport</h2>
        <p className="text-xs text-ink-secondary">
          Current school bus assignment for {info.student_name}.
        </p>
      </div>
      <dl className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded border border-edge bg-surface-secondary p-2.5">
          <dt className="text-xs text-ink-secondary">Route</dt>
          <dd className="font-medium text-ink">{info.route_name}</dd>
        </div>
        <div className="rounded border border-edge bg-surface-secondary p-2.5">
          <dt className="text-xs text-ink-secondary">Vehicle</dt>
          <dd className="font-medium text-ink">{info.vehicle_no}</dd>
        </div>
        <div className="rounded border border-edge bg-surface-secondary p-2.5">
          <dt className="text-xs text-ink-secondary">Driver</dt>
          <dd className="font-medium text-ink">{info.driver_name}</dd>
        </div>
        <div className="rounded border border-edge bg-surface-secondary p-2.5">
          <dt className="text-xs text-ink-secondary">Assigned Stop</dt>
          <dd className="font-medium text-ink">
            {info.stop_name}
            <span className="block text-xs font-normal text-ink-secondary">
              Since {formatDay(info.starts_on, "en")}
            </span>
          </dd>
        </div>
      </dl>

      {info.recent_delay_alerts.length > 0 ? (
        <div className="space-y-2 border-t border-edge pt-3">
          <div className="text-xs font-semibold text-ink">Recent Delay Notices</div>
          <ul className="space-y-1.5">
            {info.recent_delay_alerts.slice(0, 3).map((alert) => (
              <li
                key={alert.id}
                className="rounded border border-edge bg-status-warning-bg p-2.5 text-xs text-status-warning-text"
              >
                <div className="font-medium">{alert.message}</div>
                <div className="mt-0.5 opacity-80">
                  {alert.delay_minutes ? `Approx. ${alert.delay_minutes} min delay • ` : ""}
                  {new Date(alert.sent_at).toLocaleString()}
                </div>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
