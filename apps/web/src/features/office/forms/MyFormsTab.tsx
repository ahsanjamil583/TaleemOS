import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  deleteFormV2,
  formActionV2,
  getFormsDashboard,
  getFormTemplates,
  listFormsV2,
  type CustomFormItem,
  type FormTemplateItem,
} from "./formsApi";

const STATUS_BADGE: Record<string, string> = {
  draft: "bg-edge text-ink-secondary",
  scheduled: "bg-status-info-bg text-status-info-text",
  published: "bg-status-success-bg text-status-success-text",
  closed: "bg-status-warning-bg text-status-warning-text",
  archived: "bg-edge text-ink-muted",
};

interface Props {
  schoolId: string;
  canManage: boolean;
  onCreateFromTemplate: (tpl?: FormTemplateItem) => void;
  onEditDraft: (form: CustomFormItem) => void;
  onViewResponses: (form: CustomFormItem) => void;
  onMessage: (ok: string | null, err: string | null) => void;
}

export function MyFormsTab({
  schoolId,
  canManage,
  onCreateFromTemplate,
  onEditDraft,
  onViewResponses,
  onMessage,
}: Props) {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [audienceFilter, setAudienceFilter] = useState("all");
  const [showTemplates, setShowTemplates] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState<CustomFormItem | null>(null);

  const dashQuery = useQuery({
    queryKey: ["forms", "dashboard", schoolId],
    queryFn: () => getFormsDashboard(schoolId),
  });
  const formsQuery = useQuery({
    queryKey: ["forms", "list", schoolId, q, statusFilter, audienceFilter],
    queryFn: () => listFormsV2(schoolId, { q, status: statusFilter, audience: audienceFilter }),
  });
  const templatesQuery = useQuery({
    queryKey: ["forms", "templates", schoolId],
    queryFn: () => getFormTemplates(schoolId),
    enabled: showTemplates,
  });

  const actionMut = useMutation({
    mutationFn: (vars: { id: string; action: "publish" | "close" | "reopen" | "archive" | "duplicate" }) =>
      formActionV2(schoolId, vars.id, vars.action),
    onSuccess: (updated, vars) => {
      onMessage(`Form "${updated.title}" updated (${vars.action}).`, null);
      void qc.invalidateQueries({ queryKey: ["forms"] });
    },
    onError: (err) => onMessage(null, err instanceof Error ? err.message : "Action failed"),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteFormV2(schoolId, id),
    onSuccess: () => {
      setConfirmDelete(null);
      onMessage("Unused draft form deleted.", null);
      void qc.invalidateQueries({ queryKey: ["forms"] });
    },
    onError: (err) => onMessage(null, err instanceof Error ? err.message : "Delete failed"),
  });

  const dash = dashQuery.data;

  return (
    <div className="space-y-5">
      {dash ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {[
            ["Total Forms", dash.total_forms],
            ["Draft", dash.draft_forms],
            ["Published", dash.published_forms],
            ["Closed", dash.closed_forms],
            ["Archived", dash.archived_forms],
            ["Responses", dash.total_responses],
          ].map(([label, val]) => (
            <div key={String(label)} className="rounded-[var(--radius-card)] border border-edge bg-white p-3.5 shadow-sm">
              <div className="text-xs text-ink-secondary">{label}</div>
              <div className="mt-1 text-xl font-bold text-ink">{val}</div>
            </div>
          ))}
        </div>
      ) : null}

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 flex-1">
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search forms..."
              aria-label="Search forms"
              className="min-w-[180px] flex-1 rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm"
            />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm"
            >
              <option value="all">All Statuses</option>
              <option value="draft">Draft</option>
              <option value="scheduled">Scheduled</option>
              <option value="published">Published</option>
              <option value="closed">Closed</option>
              <option value="archived">Archived</option>
            </select>
            <select
              value={audienceFilter}
              onChange={(e) => setAudienceFilter(e.target.value)}
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-sm"
            >
              <option value="all">All Audiences</option>
              <option value="parents">Parents</option>
              <option value="staff">Staff</option>
              <option value="both">Parents &amp; Staff</option>
              <option value="internal">Internal Office</option>
            </select>
          </div>
          {canManage ? (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setShowTemplates((v) => !v)}
                className="rounded-[var(--radius-button)] border border-edge px-3 py-1.5 text-xs font-medium text-ink"
              >
                {showTemplates ? "Hide Templates" : "Use Template"}
              </button>
              <button
                type="button"
                onClick={() => onCreateFromTemplate(undefined)}
                className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-semibold text-white"
              >
                Create New Form
              </button>
            </div>
          ) : null}
        </div>

        {showTemplates ? (
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 rounded border border-edge bg-surface-secondary p-3">
            {(templatesQuery.data ?? []).map((tpl) => (
              <button
                key={tpl.key}
                type="button"
                onClick={() => {
                  setShowTemplates(false);
                  onCreateFromTemplate(tpl);
                }}
                className="rounded border border-edge bg-white p-3 text-left text-xs hover:border-primary"
              >
                <div className="font-semibold text-ink">{tpl.title}</div>
                <div className="mt-0.5 text-ink-secondary">{tpl.description}</div>
              </button>
            ))}
          </div>
        ) : null}

        {formsQuery.isLoading ? (
          <p className="text-sm text-ink-secondary">Loading forms...</p>
        ) : (formsQuery.data ?? []).length === 0 ? (
          <p className="text-sm text-ink-secondary">No forms match your filters. Create a form or pick a template to get started.</p>
        ) : (
          <div className="space-y-3">
            {(formsQuery.data ?? []).map((f) => (
              <div key={f.id} className="rounded-[var(--radius-button)] border border-edge p-4 text-xs space-y-2">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <strong className="text-sm text-ink">{f.title}</strong>
                      <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase ${STATUS_BADGE[f.status] ?? "bg-edge text-ink-secondary"}`}>
                        {f.status}
                      </span>
                      <span className="text-ink-secondary">v{f.version}</span>
                      {f.is_sensitive ? (
                        <span className="rounded bg-status-warning-bg px-1.5 py-0.5 text-[10px] font-semibold text-status-warning-text">
                          Sensitive
                        </span>
                      ) : null}
                    </div>
                    {f.description ? <p className="text-ink-secondary">{f.description}</p> : null}
                    <p className="text-ink-secondary">
                      Category: <span className="capitalize">{f.category.replace(/_/g, " ")}</span> •
                      Audience: <span className="capitalize">{f.audience_type}</span> •
                      Questions: {f.fields_json.length} •
                      Responses: <strong>{f.response_count}</strong>
                      {f.created_by_name ? ` • By: ${f.created_by_name}` : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      onClick={() => onViewResponses(f)}
                      className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                    >
                      Responses ({f.response_count})
                    </button>
                    {canManage && f.status === "draft" ? (
                      <>
                        <button
                          type="button"
                          onClick={() => onEditDraft(f)}
                          className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => actionMut.mutate({ id: f.id, action: "publish" })}
                          className="rounded bg-primary px-2.5 py-1 font-medium text-white"
                        >
                          Publish
                        </button>
                      </>
                    ) : null}
                    {canManage && (f.status === "published" || f.status === "scheduled") ? (
                      <button
                        type="button"
                        onClick={() => actionMut.mutate({ id: f.id, action: "close" })}
                        className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                      >
                        Close
                      </button>
                    ) : null}
                    {canManage && f.status === "closed" ? (
                      <button
                        type="button"
                        onClick={() => actionMut.mutate({ id: f.id, action: "reopen" })}
                        className="rounded bg-primary px-2.5 py-1 font-medium text-white"
                      >
                        Reopen
                      </button>
                    ) : null}
                    {canManage ? (
                      <button
                        type="button"
                        onClick={() => actionMut.mutate({ id: f.id, action: "duplicate" })}
                        className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
                      >
                        Duplicate
                      </button>
                    ) : null}
                    {canManage && f.status !== "archived" ? (
                      <button
                        type="button"
                        onClick={() => actionMut.mutate({ id: f.id, action: "archive" })}
                        className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink-secondary"
                      >
                        Archive
                      </button>
                    ) : null}
                    {canManage && f.status === "draft" && f.response_count === 0 ? (
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(f)}
                        className="rounded border border-status-error bg-white px-2.5 py-1 font-medium text-status-error-text"
                      >
                        Delete
                      </button>
                    ) : null}
                  </div>
                </div>
                {confirmDelete?.id === f.id ? (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-status-error bg-surface-secondary px-3 py-2">
                    <span className="text-ink">Permanently delete unused draft &ldquo;{f.title}&rdquo;?</span>
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        onClick={() => deleteMut.mutate(f.id)}
                        className="rounded bg-status-error-text px-2.5 py-1 font-medium text-white"
                      >
                        Confirm Delete
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(null)}
                        className="rounded border border-edge bg-white px-2.5 py-1"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
