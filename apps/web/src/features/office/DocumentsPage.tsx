import { useState } from "react";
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
  runBulkDocumentBatch,
} from "./api";

export function DocumentsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [docType, setDocType] = useState<"id_card" | "leaving_certificate" | "character_certificate" | "admission_letter" | "report_card">("id_card");
  const [tmplName, setTmplName] = useState("");
  const [headerText, setHeaderText] = useState("");
  const [logoUrl, setLogoUrl] = useState("");
  const [signerName, setSignerName] = useState("");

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

  const saveTemplateMut = useMutation({
    mutationFn: () =>
      createPrintTemplate(schoolId!, {
        doc_type: docType,
        name: tmplName,
        header_text: headerText,
        logo_url: logoUrl || undefined,
        authorized_signer_name: signerName || undefined,
      }),
    onSuccess: (t) => {
      setTmplName("");
      setBanner(`Template "${t.name}" v${t.version} saved.`);
      void queryClient.invalidateQueries({ queryKey: ["documents", "templates", schoolId] });
    },
  });

  const idBatchMut = useMutation({
    mutationFn: (subjectType: "student" | "staff") =>
      issueIdCardBatch(schoolId!, { subject_type: subjectType }),
    onSuccess: (rows) => {
      setBanner(`Issued ${rows.length} ID card(s).`);
      void queryClient.invalidateQueries({ queryKey: ["documents", "issued", schoolId] });
    },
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
        <p className="text-sm text-slate-600">Select an active school context to manage templates and certificates.</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">Templates, ID Cards &amp; Certificates</h1>
        <p className="text-sm text-slate-600">
          Versioned print templates preserving historic logos and signatures on issued PDFs.
        </p>
      </header>

      {banner ? (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Create / Version Print Template</h2>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value as typeof docType)}
              className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
            >
              <option value="id_card">ID Card</option>
              <option value="report_card">Report Card</option>
              <option value="leaving_certificate">Leaving Certificate</option>
              <option value="character_certificate">Character Certificate</option>
              <option value="admission_letter">Admission Letter</option>
            </select>
            <input
              value={tmplName}
              onChange={(e) => setTmplName(e.target.value)}
              placeholder="Template name"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <input
              value={headerText}
              onChange={(e) => setHeaderText(e.target.value)}
              placeholder="Header text"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm sm:col-span-2"
            />
            <input
              value={logoUrl}
              onChange={(e) => setLogoUrl(e.target.value)}
              placeholder="Logo URL (optional)"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
            <input
              value={signerName}
              onChange={(e) => setSignerName(e.target.value)}
              placeholder="Authorized signer name"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <button
            type="button"
            disabled={!tmplName || !headerText}
            onClick={() => saveTemplateMut.mutate()}
            className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
          >
            Save Template Version
          </button>
          <div className="space-y-1.5 pt-2">
            {(templatesQuery.data ?? []).map((t) => (
              <div key={t.id} className="flex justify-between rounded bg-slate-50 px-3 py-1.5 text-xs">
                <span>
                  <strong>{t.name}</strong> ({t.doc_type}) • v{t.version}
                </span>
                <span className={t.is_active ? "font-semibold text-emerald-700" : "text-slate-500"}>
                  {t.is_active ? "Active" : "Archived"}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="space-y-2 border-b border-slate-100 pb-4">
            <h2 className="text-base font-semibold text-slate-900">Batch ID Cards</h2>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => idBatchMut.mutate("student")}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white"
              >
                Issue Active Student ID Cards
              </button>
              <button
                type="button"
                onClick={() => idBatchMut.mutate("staff")}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                Issue Staff ID Cards
              </button>
            </div>
          </div>

          <div className="space-y-2">
            <h2 className="text-base font-semibold text-slate-900">Issue Certificate / Letter</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <select
                value={certType}
                onChange={(e) => setCertType(e.target.value as typeof certType)}
                className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
              >
                <option value="character_certificate">Character Certificate</option>
                <option value="leaving_certificate">Leaving Certificate (Exit Required)</option>
                <option value="admission_letter">Admission Letter</option>
                <option value="achievement_award">Achievement Award</option>
              </select>
              <select
                value={studentId}
                onChange={(e) => setStudentId(e.target.value)}
                className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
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
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm sm:col-span-2"
              />
            </div>
            <button
              type="button"
              disabled={!studentId}
              onClick={() => certMut.mutate()}
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              Issue Certificate
            </button>
          </div>
        </section>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900">Issued Documents Archive</h2>
          <button
            type="button"
            disabled={(studentsQuery.data?.items ?? []).length === 0 || bulkBatchMut.isPending}
            onClick={() => bulkBatchMut.mutate(`BULK-${new Date().toISOString().slice(0, 19)}`)}
            className="rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Run Bulk ID Card Batch
          </button>
        </div>
        <div className="mt-3 space-y-2">
          {(issuedQuery.data ?? []).map((d) => (
            <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-50 px-3 py-2 text-xs">
              <div>
                <strong>{d.document_number}</strong> • {d.subject_name} ({d.doc_type}, template v{d.template_version})
              </div>
              <button
                type="button"
                onClick={() => void downloadIssuedDocumentPdf(schoolId, d.id, d.document_number)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium"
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
