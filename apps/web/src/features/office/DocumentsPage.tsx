import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  createPrintTemplate,
  downloadIssuedDocumentPdf,
  issueCertificate,
  issueIdCardBatch,
  listIssuedDocuments,
  listPrintTemplates,
  listStudents,
  previewPrintTemplate,
  runBulkDocumentBatch,
  uploadSchoolFile,
} from "./api";
import { fileToBase64 } from "./fileToBase64";

const TEMPLATE_TYPES = {
  id_card: "ID Card",
  report_card: "Report Card",
  leaving_certificate: "Leaving Certificate",
  character_certificate: "Character Certificate",
  admission_letter: "Admission Letter",
  achievement_award: "Achievement Award",
  exam_slip: "Exam Roll Slip",
  challan: "Fee Challan",
} as const;
type TemplateType = keyof typeof TEMPLATE_TYPES;

const FIELD = "min-w-0 w-full rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm";
const LABEL = "block min-w-0 text-xs font-medium text-ink-secondary";
const message = (err: unknown, fallback: string) => (err instanceof Error ? err.message : fallback);

export function DocumentsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [docType, setDocType] = useState<TemplateType>("id_card");
  const [tmplName, setTmplName] = useState("");
  // null means "not touched": the field then shows what the active template says.
  const [typedHeader, setHeaderText] = useState<string | null>(null);
  const [typedWording, setWording] = useState<string | null>(null);
  const [logo, setLogo] = useState<{ url: string; name: string } | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [typedSigner, setSignerName] = useState<string | null>(null);

  const [certType, setCertType] = useState<"leaving_certificate" | "character_certificate" | "admission_letter" | "achievement_award">("character_certificate");
  const [studentId, setStudentId] = useState("");
  const [remarks, setRemarks] = useState("");
  const [banner, setBanner] = useState<string | null>(null);

  const bulkBatchMut = useMutation({
    mutationFn: (batchKey: string) =>
      runBulkDocumentBatch(schoolId!, {
        batch_key: batchKey,
        doc_type: "id_card",
      }),
    onSuccess: () => {
      setBanner("Bulk ID card batch generated.");
      void queryClient.invalidateQueries({ queryKey: ["documents", "issued", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Bulk batch failed"),
  });

  const templatesQuery = useQuery({
    queryKey: ["documents", "templates", schoolId],
    queryFn: () => listPrintTemplates(schoolId!),
    enabled: Boolean(schoolId),
  });

  const issuedQuery = useQuery({
    queryKey: ["documents", "issued", schoolId],
    queryFn: () => listIssuedDocuments(schoolId!),
    enabled: Boolean(schoolId),
  });

  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId],
    queryFn: () => listStudents(schoolId!),
    enabled: Boolean(schoolId),
  });

  useEffect(() => () => void (previewUrl && URL.revokeObjectURL(previewUrl)), [previewUrl]);

  const active = (templatesQuery.data ?? []).find((t) => t.doc_type === docType && t.is_active);
  const headerText = typedHeader ?? active?.header_text ?? "";
  const signerName = typedSigner ?? active?.authorized_signer_name?.trim() ?? "";
  const wording = typedWording ?? active?.body_wording ?? "";
  const resetFields = () => {
    setHeaderText(null);
    setSignerName(null);
    setWording(null);
    setPreviewUrl(null);
  };
  const newestLogo = active?.logo_url ?? (templatesQuery.data ?? []).find((t) => t.is_active && t.logo_url)?.logo_url;
  const logoUrl = logo?.url ?? newestLogo ?? undefined;

  const logoMut = useMutation({
    mutationFn: async (file: File) => {
      if (!["image/png", "image/jpeg"].includes(file.type)) throw new Error("Please choose a PNG or JPG picture.");
      const stored = await uploadSchoolFile(schoolId!, {
        filename: file.name,
        content_type: file.type,
        content_base64: await fileToBase64(file),
      });
      return { url: `file:${stored.id}`, name: file.name };
    },
    onSuccess: (saved) => {
      setLogo(saved);
      setBanner("Logo uploaded. Save the template to use it.");
    },
    onError: (err) => setBanner(message(err, "Logo upload failed")),
  });

  const previewMut = useMutation({
    mutationFn: () =>
      previewPrintTemplate(schoolId!, {
        doc_type: docType,
        header_text: headerText,
        body_wording: wording,
        authorized_signer_name: signerName,
        logo_url: logoUrl,
      }),
    onSuccess: (blob) => setPreviewUrl(URL.createObjectURL(blob)),
    onError: (err) => setBanner(message(err, "Preview failed")),
  });

  const saveTemplateMut = useMutation({
    mutationFn: () =>
      createPrintTemplate(schoolId!, {
        doc_type: docType,
        name: tmplName,
        header_text: headerText,
        logo_url: logoUrl,
        body_wording: wording.trim(),
        authorized_signer_name: signerName || undefined,
      }),
    onSuccess: (t) => {
      setTmplName("");
      resetFields();
      setLogo(null);
      setBanner(`Template "${t.name}" v${t.version} saved.`);
      void queryClient.invalidateQueries({ queryKey: ["documents", "templates", schoolId] });
    },
    onError: (err) => setBanner(message(err, "Template was not saved")),
  });

  const idBatchMut = useMutation({
    mutationFn: (subjectType: "student" | "staff") =>
      issueIdCardBatch(schoolId!, { subject_type: subjectType }),
    onSuccess: (rows) => {
      setBanner(`Issued ${rows.length} ID card(s).`);
      void queryClient.invalidateQueries({ queryKey: ["documents", "issued", schoolId] });
    },
    onError: (err) => setBanner(message(err, "ID cards were not issued")),
  });

  const certMut = useMutation({
    mutationFn: () =>
      issueCertificate(schoolId!, {
        doc_type: certType,
        subject_type: "student",
        subject_id: studentId,
        remarks,
      }),
    onSuccess: (doc) => {
      setRemarks("");
      setBanner(`Certificate ${doc.document_number} issued.`);
      void queryClient.invalidateQueries({ queryKey: ["documents", "issued", schoolId] });
    },
    onError: (err) => setBanner(err instanceof Error ? err.message : "Certificate issuance failed"),
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-ink-secondary">Select an active school context to manage templates and certificates.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-ink">Templates, ID Cards &amp; Certificates</h1>
        <p className="text-sm text-ink-secondary">
          Versioned print templates preserving historic logos and signatures on issued PDFs.
        </p>
      </header>

      {banner ? (
        <div className="rounded-[var(--radius-button)] border border-status-info bg-status-info-bg px-4 py-2.5 text-sm text-status-info-text">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-ink">Create / Version Print Template</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className={LABEL}>
              Document
              <select
                value={docType}
                onChange={(e) => {
                  setDocType(e.target.value as TemplateType);
                  resetFields();
                }}
                className={FIELD}
              >
                {Object.entries(TEMPLATE_TYPES).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className={LABEL}>
              Template name
              <input value={tmplName} onChange={(e) => setTmplName(e.target.value)} className={FIELD} />
            </label>
            <label className={`${LABEL} sm:col-span-2`}>
              School name on the document
              <input
                value={headerText}
                onChange={(e) => setHeaderText(e.target.value)}
                placeholder="For example: Light School Attock"
                className={FIELD}
              />
            </label>
            {docType !== "challan" ? (
              <label className={LABEL}>
                Signed by
                <input
                  value={signerName}
                  onChange={(e) => setSignerName(e.target.value)}
                  placeholder="Name of the principal"
                  className={FIELD}
                />
              </label>
            ) : null}
            <label className={LABEL}>
              School logo (PNG or JPG)
              <input
                type="file"
                accept="image/png,image/jpeg"
                disabled={logoMut.isPending}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) logoMut.mutate(file);
                }}
                className={FIELD}
              />
              <span className="font-normal text-ink-muted">
                {logo
                  ? `Using ${logo.name}`
                  : newestLogo?.startsWith("file:")
                    ? "Using the logo saved earlier"
                    : "Without a logo, a crest with the school's initials is drawn"}
              </span>
            </label>
            {docType !== "report_card" ? (
              <label className={`${LABEL} sm:col-span-2`}>
                {docType === "challan" ? "How to pay, for example your bank account (optional)" : "Your own wording (optional)"}
                <textarea
                  value={wording}
                  maxLength={docType === "challan" ? 300 : 2000}
                  rows={2}
                  onChange={(e) => setWording(e.target.value)}
                  placeholder="Leave empty to use the ready-made wording"
                  className={FIELD}
                />
                <span className="font-normal text-ink-muted">
                  {docType === "id_card"
                    ? "Printed on the back of the card."
                    : docType === "challan"
                      ? "Printed under the total. Write the bank name, account title and account number."
                      : "You can use {name}, {father}, {class}, {roll_no} and {admission_no}."}
                </span>
              </label>
            ) : null}
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!tmplName || !headerText || saveTemplateMut.isPending}
              onClick={() => saveTemplateMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              Save Template Version
            </button>
            <button
              type="button"
              disabled={previewMut.isPending}
              onClick={() => previewMut.mutate()}
              className="rounded-[var(--radius-button)] border border-edge px-3 py-1.5 text-sm font-medium text-ink disabled:opacity-50"
            >
              {previewMut.isPending ? "Drawing…" : "Preview Design"}
            </button>
          </div>
          {previewUrl ? (
            <div className="space-y-1.5">
              <img
                src={previewUrl}
                alt={`${TEMPLATE_TYPES[docType]} preview`}
                className="mx-auto max-h-[36rem] max-w-full rounded-[var(--radius-input)] border border-edge"
              />
              <a href={previewUrl} target="_blank" rel="noreferrer" className="text-xs font-medium text-sage underline">
                Open the preview full size
              </a>
            </div>
          ) : null}
          <div className="space-y-1.5 pt-2">
            {(templatesQuery.data ?? []).map((t) => (
              <div key={t.id} className="flex justify-between rounded bg-surface-secondary px-3 py-1.5 text-xs">
                <span>
                  <strong>{t.name}</strong> ({t.doc_type}) • v{t.version}
                </span>
                <span className={t.is_active ? "font-semibold text-sage" : "text-ink-muted"}>
                  {t.is_active ? "Active" : "Archived"}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="space-y-4 rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
          <div className="space-y-2 border-b border-edge pb-4">
            <h2 className="text-base font-semibold text-ink">Batch ID Cards</h2>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => idBatchMut.mutate("student")}
                className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white"
              >
                Issue Active Student ID Cards
              </button>
              <button
                type="button"
                onClick={() => idBatchMut.mutate("staff")}
                className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-xs font-medium text-ink-secondary"
              >
                Issue Staff ID Cards
              </button>
            </div>
          </div>

          <div className="space-y-2">
            <h2 className="text-base font-semibold text-ink">Issue Certificate / Letter</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <select
                value={certType}
                onChange={(e) => setCertType(e.target.value as typeof certType)}
                className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm"
              >
                <option value="character_certificate">Character Certificate</option>
                <option value="leaving_certificate">Leaving Certificate (Exit Required)</option>
                <option value="admission_letter">Admission Letter</option>
                <option value="achievement_award">Achievement Award</option>
              </select>
              <select
                value={studentId}
                onChange={(e) => setStudentId(e.target.value)}
                className="rounded-[var(--radius-input)] border border-edge px-2 py-1.5 text-sm"
              >
                <option value="">Select student...</option>
                {(studentsQuery.data?.items ?? []).map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.full_name} ({st.admission_no})
                  </option>
                ))}
              </select>
              <input
                value={remarks}
                onChange={(e) => setRemarks(e.target.value)}
                placeholder="Remarks"
                className="rounded-[var(--radius-input)] border border-edge px-3 py-1.5 text-sm sm:col-span-2"
              />
            </div>
            <button
              type="button"
              disabled={!studentId}
              onClick={() => certMut.mutate()}
              className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              Issue Certificate
            </button>
          </div>
        </section>
      </div>

      <section className="rounded-[var(--radius-card)] border border-edge bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink">Issued Documents Archive</h2>
          <button
            type="button"
            disabled={(studentsQuery.data?.items ?? []).length === 0 || bulkBatchMut.isPending}
            onClick={() => bulkBatchMut.mutate(`BULK-${new Date().toISOString().slice(0, 19)}`)}
            className="rounded-[var(--radius-button)] bg-primary px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Run Bulk ID Card Batch
          </button>
        </div>
        <div className="mt-3 space-y-2">
          {(issuedQuery.data ?? []).map((d) => (
            <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-surface-secondary px-3 py-2 text-xs">
              <div>
                <strong>{d.document_number}</strong> • {d.subject_name} ({d.doc_type}, template v{d.template_version})
              </div>
              <button
                type="button"
                onClick={() => void downloadIssuedDocumentPdf(schoolId, d.id, d.document_number)}
                className="rounded border border-edge bg-white px-2.5 py-1 font-medium"
              >
                Download PDF
              </button>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
