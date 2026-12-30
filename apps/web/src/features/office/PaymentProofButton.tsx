import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { PORTAL_MESSAGES, type PortalMessages } from "../../i18n/messages";
import { Modal } from "../../shared/ui";
import { fetchPaymentProof } from "./api";

type Props = { schoolId: string; submissionId: string; t?: PortalMessages };

export function PaymentProofButton({ schoolId, submissionId, t = PORTAL_MESSAGES.en }: Props) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  return (
    <>
      <button
        type="button"
        className="rounded border border-edge bg-white px-2.5 py-1 font-medium text-ink"
        onClick={() => setOpen(true)}
      >
        {t.viewProof}
      </button>
      {open && createPortal(
        <Modal open title={t.viewProof} onClose={close} className="max-w-3xl">
          <ProofPreview key={`${schoolId}:${submissionId}`} schoolId={schoolId} submissionId={submissionId} t={t} />
        </Modal>,
        document.body
      )}
    </>
  );
}

function ProofPreview({ schoolId, submissionId, t }: Required<Props>) {
  const [preview, setPreview] = useState<{ url: string; extension: string }>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    fetchPaymentProof(schoolId, submissionId, controller.signal)
      .then((file) => {
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(file);
        setPreview({ url, extension: file.type.split("/")[1] });
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [schoolId, submissionId]);

  if (failed) return <p role="alert">{t.proofUnavailable}</p>;
  if (!preview) return <p role="status">{t.loading}</p>;
  return (
    <>
      {preview.extension === "pdf" ? (
        <iframe src={preview.url} title={t.viewProof} className="h-[65vh] w-full" />
      ) : (
        <img src={preview.url} alt={t.viewProof} className="mx-auto max-h-[65vh] max-w-full object-contain" />
      )}
      <a className="mt-3 inline-block underline" href={preview.url} download={`payment-proof-${submissionId}.${preview.extension}`}>
        {t.saveProof}
      </a>
    </>
  );
}
