import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { ActivityTab } from "./files/ActivityTab";
import { DataExportsTab } from "./files/DataExportsTab";
import { FileManagerTab } from "./files/FileManagerTab";
import { OverviewTab } from "./files/OverviewTab";
import { RetentionTab } from "./files/RetentionTab";

type FilesTab = "overview" | "files" | "exports" | "retention" | "activity";

const TABS: Array<{ id: FilesTab; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "files", label: "File Manager" },
  { id: "exports", label: "Data Exports" },
  { id: "retention", label: "Retention Policies" },
  { id: "activity", label: "Activity History" },
];

export function FilesGovernancePage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;
  const userId = meQuery.data?.user_id;
  const [activeTab, setActiveTab] = useState<FilesTab>("overview");

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">
          Select an active school context to manage Files &amp; Exports.
        </p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-5 px-4 py-6 sm:py-8">
      <header className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-ink">Files, Exports &amp; Retention</h1>
          <p className="text-sm text-ink-secondary">
            Secure school document manager, verified data exports, safe retention controls, and audit history.
          </p>
        </div>
        <nav aria-label="Files and exports sections" className="flex flex-wrap gap-1.5 border-t border-edge pt-3">
          {TABS.map((t) => {
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => setActiveTab(t.id)}
                className={`rounded-[var(--radius-button)] px-3 py-1.5 text-xs font-semibold transition-colors ${
                  active
                    ? "bg-primary text-white"
                    : "bg-surface-secondary text-ink-secondary hover:text-ink"
                }`}
              >
                {t.label}
              </button>
            );
          })}
        </nav>
      </header>

      {activeTab === "overview" ? (
        <OverviewTab schoolId={schoolId} onNavigateTab={(tab) => setActiveTab(tab)} />
      ) : null}
      {activeTab === "files" ? <FileManagerTab schoolId={schoolId} /> : null}
      {activeTab === "exports" ? <DataExportsTab schoolId={schoolId} userId={userId} /> : null}
      {activeTab === "retention" ? <RetentionTab schoolId={schoolId} /> : null}
      {activeTab === "activity" ? <ActivityTab schoolId={schoolId} /> : null}
    </main>
  );
}
