import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { AssetsPage } from "./operations/AssetsPage";
import { InventoryPage } from "./operations/InventoryPage";
import { LibraryPage } from "./operations/LibraryPage";
import { PickupPage } from "./operations/PickupPage";
import { TransportPage } from "./operations/TransportPage";
import { VisitorsPage } from "./operations/VisitorsPage";

type OpsHubTab = "library" | "inventory" | "assets" | "transport" | "pickup" | "visitors";

export function OperationsPage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const ctxQuery = useQuery({
    queryKey: ["rbac", "context", schoolId],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(ctxQuery.data?.permissions ?? []);
  const modules = new Set(ctxQuery.data?.enabled_modules ?? []);

  const tabs: { key: OpsHubTab; label: string; allowed: boolean }[] = [
    {
      key: "library",
      label: "Library",
      allowed:
        modules.has("library") &&
        ["library.read", "library.manage_catalogue", "library.issue", "setup.manage"].some((p) => perms.has(p)),
    },
    {
      key: "inventory",
      label: "Stock & Inventory",
      allowed: ["inventory.read", "inventory.manage", "inventory.request", "setup.manage"].some((p) => perms.has(p)),
    },
    {
      key: "assets",
      label: "Assets",
      allowed: ["assets.read", "assets.manage", "assets.assign", "setup.manage"].some((p) => perms.has(p)),
    },
    {
      key: "transport",
      label: "Transport",
      allowed: modules.has("transport") && ["students.read", "students.manage", "setup.manage"].some((p) => perms.has(p)),
    },
    {
      key: "pickup",
      label: "Authorised Pickup",
      allowed: ["students.read", "students.manage", "setup.manage"].some((p) => perms.has(p)),
    },
    {
      key: "visitors",
      label: "Visitor Register",
      allowed: ["students.read", "students.manage", "setup.manage"].some((p) => perms.has(p)),
    },
  ];
  const visible = tabs.filter((t) => t.allowed);
  const [active, setActive] = useState<OpsHubTab>("library");
  const effective = visible.some((t) => t.key === active) ? active : visible[0]?.key ?? "library";

  return (
    <div>
      <div className="mx-auto max-w-6xl px-4 pt-4">
        <div className="flex flex-wrap gap-2 rounded-[var(--radius-card)] border border-edge bg-white p-2 shadow-sm">
          {visible.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setActive(t.key)}
              className={`rounded-[var(--radius-button)] px-3 py-1.5 text-xs font-medium ${
                effective === t.key ? "bg-primary text-white" : "text-ink-secondary hover:bg-surface-secondary"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>
      {effective === "library" ? <LibraryPage /> : null}
      {effective === "inventory" ? <InventoryPage /> : null}
      {effective === "assets" ? <AssetsPage /> : null}
      {effective === "transport" ? <TransportPage /> : null}
      {effective === "pickup" ? <PickupPage /> : null}
      {effective === "visitors" ? <VisitorsPage /> : null}
    </div>
  );
}
