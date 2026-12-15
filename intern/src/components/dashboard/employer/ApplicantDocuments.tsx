"use client";

// An applicant's documents for the employer: open any file in the browser,
// download it, and read what the automatic reading found (the same report the
// placement office uses). Verifying stays with the placement office, so there
// are no verify/reject controls here — only the status they set.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import {
  ApiError,
  EmployerApplicantDocument,
  fetchEmployerApplicantDocumentFile,
  fetchEmployerApplicantDocumentReading,
  fetchEmployerApplicantDocuments,
} from "../../../lib/api";
import type { DocReport } from "../../../lib/talent";
import { PdfViewer } from "../admin/PdfViewer";
import { ReportPanel } from "../admin/AdminDocuments";

function size(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
function day(iso: string) {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

async function save(applicationId: string, doc: EmployerApplicantDocument) {
  const { blob } = await fetchEmployerApplicantDocumentFile(applicationId, doc.id, true);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = doc.filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Viewer({ applicationId, doc, onClose }: { applicationId: string; doc: EmployerApplicantDocument; onClose: () => void }) {
  const { toast } = useApp();
  const [file, setFile] = useState<{ blob: Blob; type: string; url: string; text: string } | null>(null);
  const [fileError, setFileError] = useState("");
  const [report, setReport] = useState<DocReport | null>(null);
  const [reportError, setReportError] = useState("");

  useEffect(() => {
    let live = true;
    let url = "";
    fetchEmployerApplicantDocumentFile(applicationId, doc.id)
      .then(async ({ blob, contentType }) => {
        const type = contentType.split(";")[0].trim().toLowerCase();
        const text = type.startsWith("text/") ? await blob.text() : "";
        url = type.startsWith("image/") ? URL.createObjectURL(blob) : "";
        if (live) setFile({ blob, type, url, text });
      })
      .catch((e) => live && setFileError(e instanceof ApiError ? e.message : "Unable to open this document."));
    fetchEmployerApplicantDocumentReading(applicationId, doc.id)
      .then((r) => live && setReport(r))
      .catch(() => live && setReportError("The automatic reading isn't available for this file."));
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [applicationId, doc.id]);

  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => { document.body.style.overflow = prev; window.removeEventListener("keydown", onKey); };
  }, [onClose]);

  const onPdfError = useCallback((m: string) => setFileError(m), []);

  return (
    <div className="modal on" role="dialog" aria-modal="true" aria-label={`Open ${doc.filename}`} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="mcard dv-modal">
        <div className="mh">
          <div style={{ minWidth: 0 }}>
            <span className="lbl">{doc.label}</span>
            <h3 className="dv-title">{doc.filename}</h3>
            <span className="tsub">{size(doc.size_bytes)} · uploaded {day(doc.uploaded_at)}</span>
          </div>
          <div className="trow" style={{ gap: 6 }}>
            <span className={`tg ${doc.status === "verified" ? "green" : "gold"}`}>
              <Icon name={doc.status === "verified" ? "shield-check" : "clock"} size={10} /> {doc.status_text}
            </span>
            <button type="button" className="btn btn-sm" onClick={() => save(applicationId, doc).catch((e) => toast(e instanceof Error ? e.message : "Could not download."))}>
              <Icon name="download" size={13} /> Download
            </button>
            <button type="button" className="btn btn-sm btn-ghost" onClick={onClose} aria-label="Close"><Icon name="x" size={14} /></button>
          </div>
        </div>
        <div className="dv-body">
          <div className="dv-viewer">
            {fileError && <div className="catalog-state catalog-state-error">{fileError}</div>}
            {!file && !fileError && <div className="catalog-state"><Icon name="spinner" size={14} /> Opening document…</div>}
            {file && file.type === "application/pdf" && <PdfViewer blob={file.blob} onError={onPdfError} />}
            {file && file.type.startsWith("image/") && <div className="dv-image"><img src={file.url} alt={doc.filename} /></div>}
            {file && file.type.startsWith("text/") && <pre className="dv-text">{file.text || "This file has no readable text."}</pre>}
            {file && file.type !== "application/pdf" && !file.type.startsWith("image/") && !file.type.startsWith("text/") && (
              <div className="catalog-state">No preview for this file type. Download it to open it.</div>
            )}
          </div>
          <aside className="dv-report">
            {reportError ? (
              <div className="tnote warn">{reportError}</div>
            ) : (
              <ReportPanel
                report={report}
                footnote={doc.status === "verified"
                  ? "The placement office has verified this document."
                  : "The placement office verifies documents — this reading only helps you understand the file."}
              />
            )}
          </aside>
        </div>
      </div>
    </div>
  );
}

export function ApplicantDocuments({ applicationId, onCount }: { applicationId: string; onCount?: (n: number) => void }) {
  const { toast } = useApp();
  const [items, setItems] = useState<EmployerApplicantDocument[] | null>(null);
  const [missing, setMissing] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<EmployerApplicantDocument | null>(null);

  useEffect(() => {
    fetchEmployerApplicantDocuments(applicationId)
      .then((r) => { setItems(r.items); setMissing(r.missing_required); onCount?.(r.items.length); })
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load documents"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [applicationId]);

  if (error) return <div className="tnote err">{error}</div>;
  if (!items) return <div className="tsub"><Icon name="spinner" size={12} /> Loading documents…</div>;

  const verified = items.filter((d) => d.status === "verified").length;

  return (
    <div style={{ display: "grid", gap: 14 }}>
      <div className="trow" style={{ justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
        <div>
          <h3 style={{ margin: 0 }}>Documents</h3>
          <p className="tsub" style={{ margin: "4px 0 0", fontSize: "var(--fs-sm)" }}>
            Open any file to read it. The placement office verifies documents; you'll see their status here.
          </p>
        </div>
        <span className="trow" style={{ gap: 6 }}>
          <span className="tg green">{verified} verified</span>
          {items.length - verified > 0 && <span className="tg gold">{items.length - verified} waiting</span>}
        </span>
      </div>

      {missing.length > 0 && (
        <div className="tnote warn">This posting asks for: <b>{missing.join(", ")}</b> — not uploaded yet (or rejected and waiting to be replaced).</div>
      )}

      {items.length === 0 ? (
        <div className="catalog-state">This applicant hasn't uploaded any documents yet.</div>
      ) : (
        <div className="ivl-grid" style={{ marginBottom: 0 }}>
          {items.map((d) => (
            <div key={d.id} className="ivl-card col doc-card">
              <div className="ivl-card-top">
                <span className="ivl-ico" style={{ background: d.status === "verified" ? "var(--green-tint)" : "var(--cream)", color: d.status === "verified" ? "var(--green)" : "var(--gold)" }}>
                  <Icon name={d.status === "verified" ? "shield-check" : "doc"} size={16} />
                </span>
                <span className={`tg ${d.status === "verified" ? "green" : "gold"}`}>{d.status === "verified" ? "Verified" : "Not yet verified"}</span>
              </div>
              <b className="ivl-title">{d.label}{d.required && <span className="tg blue" style={{ marginLeft: 6 }}>Required</span>}</b>
              <span className="ivl-sub">{d.filename} · {size(d.size_bytes)} · {day(d.uploaded_at)}</span>
              {d.summary && <span className="ivl-sub doc-sum">{d.summary}</span>}
              <div className="ivl-foot">
                <button type="button" className="btn btn-sm btn-ghost" onClick={() => save(applicationId, d).catch((e) => toast(e instanceof Error ? e.message : "Could not download."))}>
                  <Icon name="download" size={12} /> Download
                </button>
                <button type="button" className="btn btn-sm btn-blue" onClick={() => setOpen(d)}>
                  <Icon name="eye" size={12} /> Open &amp; read
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      {open && <Viewer applicationId={applicationId} doc={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

export default ApplicantDocuments;
