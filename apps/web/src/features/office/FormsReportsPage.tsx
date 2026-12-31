import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import { fetchSchoolContext } from "../rbac/api";
import { FormBuilderTab } from "./forms/FormBuilderTab";
import { MyFormsTab } from "./forms/MyFormsTab";
import { ReportBuilderTab } from "./forms/ReportBuilderTab";
import { ResponsesTab } from "./forms/ResponsesTab";
import { SavedReportsTab } from "./forms/SavedReportsTab";
import type { CustomFormItem, FormTemplateItem, ReportRunRequest } from "./forms/formsApi";

type TabKey = "forms" | "builder" | "responses" | "reports" | "saved";

export function FormsReportsPage() {
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const ctxQuery = useQuery({
    queryKey: ["school", schoolId, "context", meQuery.data?.user_id, meQuery.data?.active_context_type],
    queryFn: () => fetchSchoolContext(schoolId!),
    enabled: Boolean(schoolId),
  });
  const perms = new Set(ctxQuery.data?.permissions ?? []);
  const canManage = perms.has("setup.manage") || perms.has("forms.manage");

  const [tab, setTab] = useState<TabKey>("forms");
  const [editingDraft, setEditingDraft] = useState<CustomFormItem | null>(null);
  const [selectedTemplate, setSelectedTemplate] = useState<FormTemplateItem | null>(null);
  const [responseForm, setResponseForm] = useState<CustomFormItem | null>(null);
  const [reportPreset, setReportPreset] = useState<ReportRunRequest | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  function handleMessage(ok: string | null, err: string | null) {
    setOkMsg(ok);
    setErrMsg(err);
  }

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">
          Select an active school context to manage Forms &amp; Reports.
        </p>
      </main>
    );
  }

  const tabs: Array<[TabKey, string]> = [
    ["forms", "My Forms"],
    ["builder", "Form Builder"],
    ["responses", "Responses"],
    ["reports", "Report Builder"],
    ["saved", "Saved Reports"],
  ];

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-semibold text-ink">Forms &amp; Reports</h1>
          <p className="text-sm text-ink-secondary">
            Build custom school forms, review submitted responses, and run authorized reports.
          </p>
        </div>
        <nav className="flex flex-wrap gap-2" aria-label="Forms and Reports sections">
          {tabs.map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setTab(key);
                setOkMsg(null);
                setErrMsg(null);
              }}
              className={`rounded-[var(--radius-button)] px-3 py-1.5 text-sm font-medium ${
                tab === key
                  ? "bg-primary text-white"
                  : "border border-edge bg-white text-ink-secondary hover:bg-surface-secondary"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      {errMsg ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-status-error-bg px-4 py-2.5 text-sm text-status-error-text">
          {errMsg}
        </div>
      ) : null}
      {okMsg ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-2.5 text-sm text-[var(--success-text)]">
          {okMsg}
        </div>
      ) : null}

      {tab === "forms" ? (
        <MyFormsTab
          schoolId={schoolId}
          canManage={canManage}
          onCreateFromTemplate={(tpl) => {
            setEditingDraft(null);
            setSelectedTemplate(tpl ?? null);
            setTab("builder");
          }}
          onEditDraft={(f) => {
            setSelectedTemplate(null);
            setEditingDraft(f);
            setTab("builder");
          }}
          onViewResponses={(f) => {
            setResponseForm(f);
            setTab("responses");
          }}
          onMessage={handleMessage}
        />
      ) : null}

      {tab === "builder" ? (
        <FormBuilderTab
          key={editingDraft?.id ?? selectedTemplate?.key ?? "new"}
          schoolId={schoolId}
          initialDraft={editingDraft}
          initialTemplate={selectedTemplate}
          onSaved={() => setTab("forms")}
          onMessage={handleMessage}
        />
      ) : null}

      {tab === "responses" ? (
        <ResponsesTab schoolId={schoolId} initialForm={responseForm} />
      ) : null}

      {tab === "reports" ? (
        <ReportBuilderTab
          key={reportPreset?.dataset ?? "default"}
          schoolId={schoolId}
          initialRequest={reportPreset}
          onMessage={handleMessage}
        />
      ) : null}

      {tab === "saved" ? (
        <SavedReportsTab
          schoolId={schoolId}
          onRunSaved={(req) => {
            setReportPreset(req);
            setTab("reports");
          }}
          onMessage={handleMessage}
        />
      ) : null}
    </main>
  );
}
