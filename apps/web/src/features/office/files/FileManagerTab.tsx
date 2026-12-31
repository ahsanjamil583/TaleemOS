import { useState, type ChangeEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  archiveSchoolFile,
  browseSchoolFiles,
  deleteSchoolFile,
  downloadFileBlobV2,
  getSchoolFileDetails,
  restoreSchoolFile,
  updateSchoolFileMetadata,
  uploadSchoolFileV2,
  type StoredFileItemV2,
} from "./filesApi";
import {
  FILE_CATEGORIES,
  FILE_CLASSIFICATIONS,
  formatBytes,
  formatDateTime,
  friendlyError,
  statusBadgeClass,
} from "./FilesShared";

interface FileManagerTabProps {
  schoolId: string;
}

export function FileManagerTab({ schoolId }: FileManagerTabProps) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [classification, setClassification] = useState("");
  const [scanStatus, setScanStatus] = useState("");
  const [viewMode, setViewMode] = useState<"active" | "archived" | "all">("active");
  const [sort, setSort] = useState("created_desc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Upload dialog state
  const [showUpload, setShowUpload] = useState(false);
  const [upFile, setUpFile] = useState<File | null>(null);
  const [upDisplayName, setUpDisplayName] = useState("");
  const [upCategory, setUpCategory] = useState("general");
  const [upClassification, setUpClassification] = useState("internal");
  const [upDescription, setUpDescription] = useState("");

  // Details & Preview state
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewTitle, setPreviewTitle] = useState<string>("");
  const [previewMime, setPreviewMime] = useState<string>("");

  // Edit metadata state
  const [editing, setEditing] = useState<StoredFileItemV2 | null>(null);
  const [editName, setEditName] = useState("");
  const [editCat, setEditCat] = useState("general");
  const [editDesc, setEditDesc] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["files", "browse", schoolId, search, category, classification, scanStatus, viewMode, sort, page, pageSize],
    queryFn: () =>
      browseSchoolFiles(schoolId, {
        search: search || undefined,
        category: category || undefined,
        classification: classification || undefined,
        scan_status: scanStatus || undefined,
        include_archived: viewMode === "all",
        archived_only: viewMode === "archived",
        sort,
        page,
        page_size: pageSize,
      }),
    enabled: Boolean(schoolId),
  });

  const detailQuery = useQuery({
    queryKey: ["files", "detail", schoolId, selectedFileId],
    queryFn: () => getSchoolFileDetails(schoolId, selectedFileId!),
    enabled: Boolean(schoolId && selectedFileId),
  });

  function refreshAll() {
    void queryClient.invalidateQueries({ queryKey: ["files", "browse", schoolId] });
    void queryClient.invalidateQueries({ queryKey: ["files", "overview", schoolId] });
    if (selectedFileId) {
      void queryClient.invalidateQueries({ queryKey: ["files", "detail", schoolId, selectedFileId] });
    }
  }

  const uploadMut = useMutation({
    mutationFn: async () => {
      if (!upFile) throw new Error("Choose a file first.");
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result ?? ""));
        reader.onerror = () => reject(new Error("Could not read selected file."));
        reader.readAsDataURL(upFile);
      });
      const base64 = dataUrl.includes(",") ? dataUrl.split(",")[1] : dataUrl;
      return uploadSchoolFileV2(schoolId, {
        filename: upFile.name,
        content_type: upFile.type || "application/octet-stream",
        content_base64: base64,
        display_name: upDisplayName.trim() || upFile.name,
        description: upDescription.trim() || undefined,
        category: upCategory,
        classification: upClassification,
      });
    },
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (f) => {
      setBanner(`Uploaded "${f.display_name || f.original_filename}" (${f.scan_status}).`);
      setShowUpload(false);
      setUpFile(null);
      setUpDisplayName("");
      setUpDescription("");
      refreshAll();
    },
    onError: (err) => {
      setBanner(null);
      setError(friendlyError(err, "Unable to upload file."));
    },
  });

  const editMut = useMutation({
    mutationFn: () =>
      updateSchoolFileMetadata(schoolId, editing!.id, {
        display_name: editName.trim(),
        category: editCat,
        description: editDesc.trim(),
      }),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (f) => {
      setBanner(`Updated "${f.display_name || f.original_filename}".`);
      setEditing(null);
      refreshAll();
    },
    onError: (err) => setError(friendlyError(err, "Unable to update file details.")),
  });

  const archiveMut = useMutation({
    mutationFn: (id: string) => archiveSchoolFile(schoolId, id, "Archived via File Manager"),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: () => {
      setBanner("File archived. It can be restored anytime from the Archived filter.");
      refreshAll();
    },
    onError: (err) => setError(friendlyError(err, "Unable to archive file.")),
  });

  const restoreMut = useMutation({
    mutationFn: (id: string) => restoreSchoolFile(schoolId, id),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: () => {
      setBanner("File restored to active list.");
      refreshAll();
    },
    onError: (err) => setError(friendlyError(err, "Unable to restore file.")),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteSchoolFile(schoolId, id),
    onMutate: () => {
      setError(null);
      setBanner(null);
    },
    onSuccess: (res) => {
      setConfirmDeleteId(null);
      setBanner(
        res.cleanup_status === "cleaned"
          ? "File deleted and removed from active list."
          : "File removed from active list and queued for safe cleanup."
      );
      setSelectedFileId(null);
      refreshAll();
    },
    onError: (err) => setError(friendlyError(err, "Unable to delete file.")),
  });

  async function handleDownload(f: StoredFileItemV2) {
    setError(null);
    setBanner(null);
    try {
      const blob = await downloadFileBlobV2(schoolId, f.id, false);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = f.display_name || f.original_filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(friendlyError(err, "Unable to download file."));
    }
  }

  async function handlePreview(f: StoredFileItemV2) {
    setError(null);
    try {
      const blob = await downloadFileBlobV2(schoolId, f.id, true);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      const url = URL.createObjectURL(blob);
      setPreviewUrl(url);
      setPreviewTitle(f.display_name || f.original_filename);
      setPreviewMime(f.detected_content_type);
    } catch (err) {
      setError(friendlyError(err, "Preview is unavailable for this file."));
    }
  }

  function closePreview() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setPreviewTitle("");
    setPreviewMime("");
  }

  function handlePickFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0] ?? null;
    setUpFile(file);
    if (file && !upDisplayName) setUpDisplayName(file.name);
  }

  const totalPages = listQuery.data ? Math.max(1, Math.ceil(listQuery.data.total / listQuery.data.page_size)) : 1;

  return (
    <div className="space-y-4">
      {error ? (
        <div role="alert" className="rounded-[var(--radius-button)] border border-status-error bg-[var(--error-bg)] px-4 py-2 text-xs text-[var(--error-text)]">
          {error}
        </div>
      ) : null}
      {banner ? (
        <div role="status" className="rounded-[var(--radius-button)] border border-light-sage bg-[var(--success-bg)] px-4 py-2 text-xs text-[var(--success-text)]">
          {banner}
        </div>
      ) : null}

      {/* Toolbar */}
      <div className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search filename or description..."
              className="w-56 rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs"
            />
            <select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setPage(1);
              }}
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
            >
              <option value="">All Categories</option>
              {FILE_CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
            <select
              value={classification}
              onChange={(e) => {
                setClassification(e.target.value);
                setPage(1);
              }}
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
            >
              <option value="">All Classifications</option>
              {FILE_CLASSIFICATIONS.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
            <select
              value={scanStatus}
              onChange={(e) => {
                setScanStatus(e.target.value);
                setPage(1);
              }}
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
            >
              <option value="">All Statuses</option>
              <option value="approved">Approved</option>
              <option value="quarantined">Quarantined</option>
              <option value="rejected">Rejected</option>
            </select>
            <select
              value={viewMode}
              onChange={(e) => {
                setViewMode(e.target.value as "active" | "archived" | "all");
                setPage(1);
              }}
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
            >
              <option value="active">Active Only</option>
              <option value="archived">Archived Only</option>
              <option value="all">Active &amp; Archived</option>
            </select>
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5 text-xs"
            >
              <option value="created_desc">Newest First</option>
              <option value="created_asc">Oldest First</option>
              <option value="name_asc">Name (A–Z)</option>
              <option value="size_desc">Largest First</option>
            </select>
          </div>
          <button
            type="button"
            onClick={() => setShowUpload((s) => !s)}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-semibold text-white"
          >
            {showUpload ? "Close Upload" : "Upload File"}
          </button>
        </div>

        {/* Upload Dialog */}
        {showUpload ? (
          <div className="grid gap-3 rounded-[var(--radius-button)] border border-edge bg-surface-secondary p-4 sm:grid-cols-2">
            <div className="space-y-1">
              <label className="text-[11px] font-medium text-ink-secondary">Choose File</label>
              <input type="file" onChange={handlePickFile} className="block w-full text-xs" />
            </div>
            <div className="space-y-1">
              <label className="text-[11px] font-medium text-ink-secondary">Display Name</label>
              <input
                type="text"
                value={upDisplayName}
                onChange={(e) => setUpDisplayName(e.target.value)}
                placeholder="Friendly file title"
                className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
              />
            </div>
            <div className="space-y-1">
              <label className="text-[11px] font-medium text-ink-secondary">Category</label>
              <select
                value={upCategory}
                onChange={(e) => setUpCategory(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
              >
                {FILE_CATEGORIES.filter((c) => !c.value.startsWith("payment_")).map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label className="text-[11px] font-medium text-ink-secondary">Classification</label>
              <select
                value={upClassification}
                onChange={(e) => setUpClassification(e.target.value)}
                className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
              >
                {FILE_CLASSIFICATIONS.filter((c) => c.value !== "financial_evidence").map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1 sm:col-span-2">
              <label className="text-[11px] font-medium text-ink-secondary">Description (optional)</label>
              <input
                type="text"
                value={upDescription}
                onChange={(e) => setUpDescription(e.target.value)}
                placeholder="Brief note about this document"
                className="w-full rounded-[var(--radius-input)] border border-edge bg-white px-2.5 py-1.5 text-xs"
              />
            </div>
            <div className="flex justify-end gap-2 sm:col-span-2">
              <button
                type="button"
                onClick={() => setShowUpload(false)}
                className="rounded border border-edge bg-white px-3 py-1.5 text-xs text-ink"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!upFile || uploadMut.isPending}
                onClick={() => uploadMut.mutate()}
                className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
              >
                {uploadMut.isPending ? "Uploading..." : "Upload & Validate"}
              </button>
            </div>
          </div>
        ) : null}
      </div>

      {/* Main list + Detail drawer */}
      <div className={`grid gap-4 ${selectedFileId ? "lg:grid-cols-[1fr_340px]" : ""}`}>
        <div className="rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
          {listQuery.isLoading ? (
            <p className="text-xs text-ink-secondary">Loading files...</p>
          ) : listQuery.error ? (
            <p role="alert" className="text-xs text-status-error-text">
              {friendlyError(listQuery.error, "Unable to load files.")}
            </p>
          ) : (listQuery.data?.items ?? []).length === 0 ? (
            <p className="py-6 text-center text-xs text-ink-muted">
              No files match your current filters.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-edge text-ink-secondary">
                    <th className="py-2 pr-3 font-medium">File</th>
                    <th className="py-2 pr-3 font-medium">Category</th>
                    <th className="py-2 pr-3 font-medium">Size</th>
                    <th className="py-2 pr-3 font-medium">Status</th>
                    <th className="py-2 pr-3 font-medium">Uploaded</th>
                    <th className="py-2 font-medium text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-edge/60">
                  {listQuery.data!.items.map((f) => {
                    const canPreview =
                      f.scan_status === "approved" &&
                      ["application/pdf", "image/png", "image/jpeg"].includes(f.detected_content_type);
                    return (
                      <tr key={f.id} className={selectedFileId === f.id ? "bg-surface-secondary/70" : ""}>
                        <td className="py-2.5 pr-3">
                          <button
                            type="button"
                            onClick={() => setSelectedFileId(f.id)}
                            className="text-left font-medium text-ink hover:text-primary hover:underline"
                          >
                            {f.display_name || f.original_filename}
                          </button>
                          <div className="text-[11px] text-ink-secondary">
                            {f.detected_content_type} • {f.classification}
                            {f.archived_at ? " • Archived" : ""}
                          </div>
                        </td>
                        <td className="py-2.5 pr-3 text-ink-secondary">{f.category}</td>
                        <td className="py-2.5 pr-3 text-ink-secondary whitespace-nowrap">
                          {formatBytes(f.size_bytes)}
                        </td>
                        <td className="py-2.5 pr-3">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${statusBadgeClass(f.scan_status)}`}
                          >
                            {f.scan_status}
                          </span>
                        </td>
                        <td className="py-2.5 pr-3 text-ink-secondary whitespace-nowrap">
                          {formatDateTime(f.created_at)}
                        </td>
                        <td className="py-2.5 text-right whitespace-nowrap">
                          <div className="inline-flex gap-1.5">
                            {canPreview ? (
                              <button
                                type="button"
                                onClick={() => void handlePreview(f)}
                                className="rounded border border-edge bg-white px-2 py-1 text-[11px]"
                              >
                                Preview
                              </button>
                            ) : null}
                            {f.scan_status === "approved" ? (
                              <button
                                type="button"
                                onClick={() => void handleDownload(f)}
                                className="rounded border border-edge bg-white px-2 py-1 text-[11px]"
                              >
                                Download
                              </button>
                            ) : null}
                            <button
                              type="button"
                              onClick={() => {
                                setEditing(f);
                                setEditName(f.display_name || f.original_filename);
                                setEditCat(f.category);
                                setEditDesc(f.description || "");
                              }}
                              className="rounded border border-edge bg-white px-2 py-1 text-[11px]"
                            >
                              Edit
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination */}
          {listQuery.data && listQuery.data.total > 0 ? (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-edge pt-3 text-xs text-ink-secondary">
              <div className="flex items-center gap-2">
                <span>
                  Page {listQuery.data.page} of {totalPages} ({listQuery.data.total} file(s))
                </span>
                <select
                  value={pageSize}
                  onChange={(e) => {
                    setPageSize(Number(e.target.value));
                    setPage(1);
                  }}
                  className="rounded border border-edge bg-white px-1.5 py-0.5 text-[11px]"
                >
                  <option value={25}>25 / page</option>
                  <option value={50}>50 / page</option>
                  <option value={100}>100 / page</option>
                </select>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="rounded border border-edge bg-white px-2.5 py-1 disabled:opacity-50"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded border border-edge bg-white px-2.5 py-1 disabled:opacity-50"
                >
                  Next
                </button>
              </div>
            </div>
          ) : null}
        </div>

        {/* File Details & Dependencies Panel */}
        {selectedFileId ? (
          <aside className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-ink">File Details</h3>
              <button
                type="button"
                onClick={() => setSelectedFileId(null)}
                className="text-xs text-ink-secondary hover:text-ink"
              >
                Close
              </button>
            </div>
            {detailQuery.isLoading ? (
              <p className="text-xs text-ink-secondary">Loading details...</p>
            ) : detailQuery.error || !detailQuery.data ? (
              <p className="text-xs text-status-error-text">
                {friendlyError(detailQuery.error, "Unable to load details.")}
              </p>
            ) : (
              <div className="space-y-3 text-xs">
                <div>
                  <p className="font-semibold text-ink break-words">
                    {detailQuery.data.display_name || detailQuery.data.original_filename}
                  </p>
                  <p className="text-[11px] text-ink-secondary">
                    Original: {detailQuery.data.original_filename}
                  </p>
                </div>
                <dl className="space-y-1 text-[11px]">
                  <div className="flex justify-between">
                    <dt className="text-ink-secondary">Classification:</dt>
                    <dd className="font-medium text-ink">{detailQuery.data.classification}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-ink-secondary">Source Module:</dt>
                    <dd className="font-medium text-ink">{detailQuery.data.source_module}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-ink-secondary">Size:</dt>
                    <dd className="font-medium text-ink">{formatBytes(detailQuery.data.size_bytes)}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-ink-secondary">Malware Scan:</dt>
                    <dd className="font-medium text-ink">
                      {detailQuery.data.malware_scan_status}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-ink-secondary">SHA-256:</dt>
                    <dd className="font-mono text-[10px] text-ink-secondary">
                      {detailQuery.data.sha256_hex.slice(0, 14)}…
                    </dd>
                  </div>
                </dl>

                <div className="space-y-1.5 border-t border-edge pt-2.5">
                  <p className="font-semibold text-ink">Linked Records ({detailQuery.data.dependencies.length})</p>
                  {detailQuery.data.dependencies.length === 0 ? (
                    <p className="text-[11px] text-ink-muted">No active record links found.</p>
                  ) : (
                    <ul className="space-y-1">
                      {detailQuery.data.dependencies.map((dep) => (
                        <li key={dep.record_id} className="rounded bg-surface-secondary px-2 py-1 text-[11px]">
                          <strong className="uppercase">{dep.module}:</strong> {dep.label}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="flex flex-wrap gap-2 border-t border-edge pt-2.5">
                  {detailQuery.data.archived_at ? (
                    <button
                      type="button"
                      disabled={restoreMut.isPending}
                      onClick={() => restoreMut.mutate(detailQuery.data!.id)}
                      className="rounded border border-edge bg-white px-2.5 py-1 text-[11px] font-medium"
                    >
                      Restore
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={archiveMut.isPending}
                      onClick={() => archiveMut.mutate(detailQuery.data!.id)}
                      className="rounded border border-edge bg-white px-2.5 py-1 text-[11px] font-medium"
                    >
                      Archive
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={!detailQuery.data.can_delete || deleteMut.isPending}
                    onClick={() => setConfirmDeleteId(detailQuery.data!.id)}
                    title={detailQuery.data.delete_blocked_reason || "Delete this file"}
                    className="rounded border border-status-error bg-white px-2.5 py-1 text-[11px] font-medium text-status-error-text disabled:opacity-40"
                  >
                    Delete
                  </button>
                </div>
                {confirmDeleteId === detailQuery.data.id ? (
                  <div className="space-y-2 rounded border border-status-error bg-surface-secondary p-2.5 text-[11px]">
                    <p className="text-ink">
                      Delete <strong>{detailQuery.data.display_name || detailQuery.data.original_filename}</strong>?
                      It will immediately disappear from the active list and be removed safely.
                    </p>
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        disabled={deleteMut.isPending}
                        onClick={() => deleteMut.mutate(detailQuery.data!.id)}
                        className="rounded bg-status-error-text px-2 py-1 text-white disabled:opacity-50"
                      >
                        {deleteMut.isPending ? "Deleting..." : "Confirm Delete"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded border border-edge bg-white px-2 py-1"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}
                {!detailQuery.data.can_delete && detailQuery.data.delete_blocked_reason ? (
                  <p className="text-[11px] text-ink-secondary">{detailQuery.data.delete_blocked_reason}</p>
                ) : null}
              </div>
            )}
          </aside>
        ) : null}
      </div>

      {/* Edit Metadata Modal */}
      {editing ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-lg">
            <h3 className="text-sm font-semibold text-ink">Edit File Details</h3>
            <div className="space-y-2 text-xs">
              <label className="block space-y-1">
                <span className="text-ink-secondary">Display Name</span>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-ink-secondary">Category</span>
                <select
                  value={editCat}
                  onChange={(e) => setEditCat(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5"
                >
                  {FILE_CATEGORIES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1">
                <span className="text-ink-secondary">Description</span>
                <input
                  type="text"
                  value={editDesc}
                  onChange={(e) => setEditDesc(e.target.value)}
                  className="w-full rounded-[var(--radius-input)] border border-edge px-2.5 py-1.5"
                />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="rounded border border-edge bg-white px-3 py-1.5 text-xs"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!editName.trim() || editMut.isPending}
                onClick={() => editMut.mutate()}
                className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
              >
                {editMut.isPending ? "Saving..." : "Save Changes"}
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {/* Safe Preview Modal */}
      {previewUrl ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="flex h-[80vh] w-full max-w-3xl flex-col rounded-[var(--radius-card)] bg-white shadow-xl">
            <div className="flex items-center justify-between border-b border-edge px-4 py-3">
              <h3 className="truncate text-sm font-semibold text-ink">{previewTitle}</h3>
              <button
                type="button"
                onClick={closePreview}
                className="rounded border border-edge px-2.5 py-1 text-xs"
              >
                Close
              </button>
            </div>
            <div className="flex-1 overflow-auto bg-surface-secondary p-4">
              {previewMime.startsWith("image/") ? (
                <img src={previewUrl} alt={previewTitle} className="mx-auto max-h-full rounded object-contain" />
              ) : (
                <iframe src={previewUrl} title={previewTitle} className="h-full w-full rounded bg-white" />
              )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
