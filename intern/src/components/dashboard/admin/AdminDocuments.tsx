"use client";

// Document verification for the placement office.
//
// Built for volume: every upload is checked automatically (readable text,
// document type, name/university/CGPA against the profile, editing traces in
// the file, expiry, the same file on another account, and — once connected —
// external registries). The queue lists the riskiest documents first; the
// review window shows the file beside its report so the admin reads the
// findings and makes the final decision. Clean documents can be verified in
// bulk; anything the checks marked "likely invalid" must be opened.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { ApiError, fetchAdminStudentDocumentFile, isApiEnabled, toggleDocumentPublic, verifyStudentDocument } from "../../../lib/api";
import {
  CheckStatus,
  DocQueue,
  DocQueueItem,
  DocRecommendation,
  DocReport,
  bulkDocumentDecision,
  checkPendingDocuments,
  errorText,
  fetchDocumentQueue,
  fetchDocumentReport,
  rerunDocumentReport,
} from "../../../lib/talent";
import { PdfViewer } from "./PdfViewer";

type StatusFilter = "pending" | "verified" | "rejected" | "all";

const TYPE_LABEL: Record<string, string> = {
  transcript: "Academic transcript",
  student_id: "Student ID",
  national_id: "National ID",
  recommendation: "Recommendation letter",
  portfolio: "Portfolio",
  testimonial: "Testimonial",
  cv: "CV",
  writing_sample: "Writing sample",
};
const REC: Record<DocRecommendation, { label: string; tone: string; note: string }> = {
  likely_valid: { label: "Likely valid", tone: "green", note: "ok" },
  needs_review: { label: "Needs review", tone: "gold", note: "warn" },
  likely_invalid: { label: "Likely invalid", tone: "red", note: "err" },
};
const CHECK_ORDER: CheckStatus[] = ["fail", "warn", "pass", "info"];
const CHECK_ICON: Record<CheckStatus, string> = { pass: "✓", warn: "!", fail: "✕", info: "i" };
const REASONS = [
  "Wrong document uploaded for this type",
  "Name does not match the profile",
  "File is unreadable — please upload a clear scan",
  "Document has expired",
  "Details do not match your profile",
];
const ID_LABEL: Record<string, string> = { nin: "NIN", student_number: "Student no.", registration_number: "Reg. no." };

function size(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
function when(iso: string) {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
function statusTag(s: string) {
  return s === "verified" ? "green" : s === "rejected" ? "red" : "";
}

function RecTag({ item }: { item: { recommendation: DocRecommendation | null; score: number | null } }) {
  if (!item.recommendation) return <span className="tg">Not checked</span>;
  const r = REC[item.recommendation];
  return <span className={`tg ${r.tone}`}>{r.label} · {item.score}</span>;
}

/* ------------------------------------------------------------------ review */

export function ReportPanel({ report, busy = false, onRerun, footnote }: { report: DocReport | null; busy?: boolean; onRerun?: () => void; footnote?: string }) {
  if (!report) return <div className="catalog-state"><Icon name="spinner" size={14} /> Running automatic checks…</div>;
  const r = REC[report.recommendation];
  const checks = [...report.checks].sort((a, b) => CHECK_ORDER.indexOf(a.status) - CHECK_ORDER.indexOf(b.status));
  const ids = Object.entries(report.extracted.identifiers || {}).filter(([, v]) => v?.length);
  const dates = Object.entries(report.extracted.dates || {});
  const meta = Object.entries(report.extracted.metadata || {});
  const excerpt = (report.extracted.text_excerpt || "").trim();
  return (
    <div className="tstack" style={{ gap: "14px" }}>
      <div className={`tnote ${r.note} dv-verdict`}>
        <div className={`ring ${r.tone === "green" ? "green" : r.tone === "red" ? "red" : ""}`} style={{ ["--p" as any]: report.score }}>
          <span>{report.score}</span>
        </div>
        <div>
          <span className="lbl">Automatic check</span>
          <b className="dv-verdict-h">{r.label}</b>
          <p>{report.summary}</p>
        </div>
      </div>

      <div>
        <div className="trow" style={{ justifyContent: "space-between", marginBottom: "6px" }}>
          <span className="lbl">What was checked</span>
          {onRerun && (
            <button type="button" className="btn btn-sm btn-ghost" onClick={onRerun} disabled={busy}>
              <Icon name={busy ? "spinner" : "arrow"} size={12} /> Re-run
            </button>
          )}
        </div>
        <ul className="dv-checks">
          {checks.map((c) => (
            <li key={c.key} className={`dv-check ${c.status}`}>
              <i aria-hidden="true">{CHECK_ICON[c.status]}</i>
              <div>
                <b>{c.label}{c.critical && c.status === "fail" ? <span className="tg red" style={{ marginLeft: 6 }}>Critical</span> : null}</b>
                <span>{c.detail}</span>
                {c.source !== "built-in" && <em>Source: {c.source}</em>}
              </div>
            </li>
          ))}
        </ul>
      </div>

      <div className="dgrid2 dv-facts">
        <div>
          <span className="lbl">Profile on file</span>
          <dl className="kv">
            <dt>Name</dt><dd>{report.expected.name || "—"}</dd>
            <dt>University</dt><dd>{report.expected.university || "—"}</dd>
            <dt>Course</dt><dd>{report.expected.course || "—"}</dd>
            <dt>CGPA</dt><dd>{report.expected.cgpa ?? "—"}{report.extracted.cgpa_in_document != null ? ` · document says ${report.extracted.cgpa_in_document}` : ""}</dd>
          </dl>
        </div>
        <div>
          <span className="lbl">Found in the document</span>
          <dl className="kv">
            {ids.map(([k, v]) => <React.Fragment key={k}><dt>{ID_LABEL[k] || k}</dt><dd>{v.join(", ")}</dd></React.Fragment>)}
            {dates.map(([k, v]) => <React.Fragment key={k}><dt style={{ textTransform: "capitalize" }}>{k}</dt><dd>{v}</dd></React.Fragment>)}
            {meta.map(([k, v]) => <React.Fragment key={k}><dt>{k}</dt><dd>{String(v)}</dd></React.Fragment>)}
            {!ids.length && !dates.length && !meta.length && <><dt>—</dt><dd>Nothing extracted</dd></>}
          </dl>
        </div>
      </div>

      {excerpt && (
        <details className="dv-excerpt">
          <summary className="lbl">Text read from the file</summary>
          <pre>{excerpt}</pre>
        </details>
      )}
      <p className="tsub">Checked {when(report.run_at)}. {footnote || "These checks are advice — you make the final decision."}</p>
    </div>
  );
}

function ReviewModal({
  item, index, total, onClose, onMove, onDecided,
}: {
  item: DocQueueItem;
  index: number;
  total: number;
  onClose: () => void;
  onMove: (step: number) => void;
  onDecided: (id: string, patch: Partial<DocQueueItem>, advance: boolean) => void;
}) {
  const { toast } = useApp();
  const [file, setFile] = useState<{ blob: Blob; type: string; url: string; text: string } | null>(null);
  const [fileError, setFileError] = useState("");
  const [report, setReport] = useState<DocReport | null>(null);
  const [rerunning, setRerunning] = useState(false);
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [saving, setSaving] = useState("");
  const reasonRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    let live = true;
    let url = "";
    setFile(null); setFileError(""); setReport(null); setRejecting(false); setReason("");
    fetchAdminStudentDocumentFile(item.id)
      .then(async ({ blob, contentType }) => {
        const type = contentType.split(";")[0].trim().toLowerCase();
        const text = type.startsWith("text/") ? await blob.text() : "";
        url = type.startsWith("image/") ? URL.createObjectURL(blob) : "";
        if (live) setFile({ blob, type, url, text });
      })
      .catch((e) => live && setFileError(e instanceof ApiError ? e.message : "Unable to open this document."));
    fetchDocumentReport(item.id).then((r) => live && setReport(r)).catch(() => undefined);
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [item.id]);

  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement)?.tagName === "TEXTAREA" || (e.target as HTMLElement)?.tagName === "INPUT";
      if (e.key === "Escape") onClose();
      else if (!typing && e.key === "ArrowRight") onMove(1);
      else if (!typing && e.key === "ArrowLeft") onMove(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => { document.body.style.overflow = prev; window.removeEventListener("keydown", onKey); };
  }, [onClose, onMove]);

  const onPdfError = useCallback((m: string) => setFileError(m), []);

  function startReject() {
    setRejecting(true);
    const failed = report?.checks.find((c) => c.status === "fail");
    if (!reason && failed) setReason(failed.detail);
    setTimeout(() => reasonRef.current?.focus(), 0);
  }

  async function decide(decision: "verified" | "rejected") {
    if (decision === "rejected" && !reason.trim()) { startReject(); return; }
    setSaving(decision);
    try {
      await verifyStudentDocument(item.id, decision, decision === "rejected" ? reason.trim() : "");
      toast(decision === "verified" ? "Document verified." : "Document rejected — the owner has been notified.");
      onDecided(item.id, { status: decision, rejection_reason: decision === "rejected" ? reason.trim() : "" }, true);
    } catch (e) {
      toast(errorText(e, "Could not save the decision."));
    } finally {
      setSaving("");
    }
  }

  async function rerun() {
    setRerunning(true);
    try {
      const r = await rerunDocumentReport(item.id);
      setReport(r);
      onDecided(item.id, { recommendation: r.recommendation, score: r.score, summary: r.summary }, false);
    } catch (e) {
      toast(errorText(e, "Could not re-run the checks."));
    } finally {
      setRerunning(false);
    }
  }

  async function download() {
    try {
      const { blob } = await fetchAdminStudentDocumentFile(item.id, true);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = item.filename; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      toast(errorText(e, "Unable to download the document."));
    }
  }

  async function togglePublic() {
    try {
      await toggleDocumentPublic(item.id, !item.is_public);
      onDecided(item.id, { is_public: !item.is_public }, false);
    } catch (e) {
      toast(errorText(e, "Could not change visibility."));
    }
  }

  const blocked = report?.recommendation === "likely_invalid";

  return (
    <div className="modal on" role="dialog" aria-modal="true" aria-label={`Review ${item.filename}`} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="mcard dv-modal">
        <div className="mh">
          <div style={{ minWidth: 0 }}>
            <span className="lbl">{TYPE_LABEL[item.document_type] || item.document_type} · {index + 1} of {total}</span>
            <h3 className="dv-title">{item.owner_name || item.owner_email || "Unknown owner"}</h3>
            <span className="tsub">{item.owner_email}{item.university ? ` · ${item.university}` : ""} · {item.filename} · {size(item.size_bytes)}</span>
          </div>
          <div className="trow" style={{ gap: "6px" }}>
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => onMove(-1)} disabled={index === 0} aria-label="Previous document"><Icon name="chevron-left" size={13} /></button>
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => onMove(1)} disabled={index >= total - 1} aria-label="Next document"><Icon name="chevron-right" size={13} /></button>
            <button type="button" className="btn btn-sm" onClick={download}><Icon name="download" size={13} /> Download</button>
            <button type="button" className="btn btn-sm btn-ghost" onClick={onClose} aria-label="Close"><Icon name="x" size={14} /></button>
          </div>
        </div>

        <div className="dv-body">
          <div className="dv-viewer">
            {fileError && <div className="catalog-state catalog-state-error">{fileError}</div>}
            {!file && !fileError && <div className="catalog-state"><Icon name="spinner" size={14} /> Opening document…</div>}
            {file && file.type === "application/pdf" && <PdfViewer blob={file.blob} onError={onPdfError} />}
            {file && file.type.startsWith("image/") && <div className="dv-image"><img src={file.url} alt={item.filename} /></div>}
            {file && file.type.startsWith("text/") && <pre className="dv-text">{file.text || "This file has no readable text."}</pre>}
            {file && !["application/pdf"].includes(file.type) && !file.type.startsWith("image/") && !file.type.startsWith("text/") && (
              <div className="catalog-state">No preview for this file type. Download it to open it.</div>
            )}
          </div>
          <aside className="dv-report">
            <ReportPanel report={report} busy={rerunning} onRerun={rerun} />
          </aside>
        </div>

        <div className="mf dv-foot">
          {item.status !== "pending" ? (
            <div className={`tnote ${item.status === "verified" ? "ok" : "err"}`} style={{ flex: 1 }}>
              {item.status === "verified" ? "Verified." : `Rejected: ${item.rejection_reason || "no reason given"}`}
            </div>
          ) : rejecting ? (
            <div className="dv-reject">
              <div className="trow" style={{ flexWrap: "wrap", gap: "6px" }}>
                {REASONS.map((r) => <button key={r} type="button" className={`otab ${reason === r ? "on" : ""}`} onClick={() => setReason(r)}>{r}</button>)}
              </div>
              <textarea ref={reasonRef} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000}
                placeholder="Tell the owner what is wrong and what to upload instead" rows={2} />
            </div>
          ) : (
            <span className="tsub" style={{ flex: 1 }}>
              {blocked ? "Automatic checks found a serious problem. Look at the file before deciding." : "Read the findings, look at the file, then decide."}
            </span>
          )}
          <div className="trow" style={{ gap: "8px" }}>
            {(item.document_type === "testimonial" || item.document_type === "recommendation" || item.document_type === "portfolio") && (
              <button type="button" className="btn btn-sm btn-ghost" onClick={togglePublic}>{item.is_public ? "Hide from profile" : "Show on profile"}</button>
            )}
            {item.status === "pending" && (rejecting ? (
              <>
                <button type="button" className="btn btn-sm btn-ghost" onClick={() => setRejecting(false)}>Cancel</button>
                <button type="button" className="btn btn-sm btn-red" onClick={() => decide("rejected")} disabled={!!saving || !reason.trim()}>
                  {saving === "rejected" ? "Rejecting…" : "Reject & next"}
                </button>
              </>
            ) : (
              <>
                <button type="button" className="btn btn-sm" onClick={startReject} disabled={!!saving}>Reject…</button>
                <button type="button" className="btn btn-sm btn-green" onClick={() => decide("verified")} disabled={!!saving}>
                  <Icon name="check" size={13} /> {saving === "verified" ? "Verifying…" : "Verify & next"}
                </button>
              </>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------- queue */

export function AdminDocuments() {
  const { authReady, session, toast } = useApp();
  const [status, setStatus] = useState<StatusFilter>("pending");
  const [rec, setRec] = useState<DocRecommendation | "">("");
  const [query, setQuery] = useState("");
  const [queue, setQueue] = useState<DocQueue | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [openId, setOpenId] = useState("");
  const [busy, setBusy] = useState("");
  const [bulkReason, setBulkReason] = useState("");
  const [bulkRejecting, setBulkRejecting] = useState(false);

  const load = useCallback(async () => {
    setState((s) => (s === "ready" ? s : "loading"));
    try {
      const q = await fetchDocumentQueue({ status, recommendation: rec, q: query.trim() });
      setQueue(q);
      setSelected((sel) => new Set(Array.from(sel).filter((id) => q.items.some((i) => i.id === id && i.status === "pending"))));
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Unable to load documents."));
      setState("error");
    }
  }, [status, rec, query]);

  useEffect(() => {
    if (!authReady || !isApiEnabled || session?.role !== "admin") return;
    const t = setTimeout(load, query ? 300 : 0);
    return () => clearTimeout(t);
  }, [authReady, session, load, query]);

  const items = queue?.items || [];
  const openIndex = items.findIndex((i) => i.id === openId);
  const pendingVisible = items.filter((i) => i.status === "pending");
  const validVisible = pendingVisible.filter((i) => i.recommendation === "likely_valid");

  const patchItem = useCallback((id: string, patch: Partial<DocQueueItem>, advance: boolean) => {
    setQueue((q) => (q ? { ...q, items: q.items.map((i) => (i.id === id ? { ...i, ...patch } : i)) } : q));
    if (advance) {
      setSelected((s) => { const n = new Set(s); n.delete(id); return n; });
      const next = items.slice(openIndex + 1).find((i) => i.status === "pending" && i.id !== id);
      setOpenId(next ? next.id : "");
      if (!next) { toast("That was the last pending document in this list."); void load(); }
    }
  }, [items, openIndex, toast, load]);

  const move = useCallback((step: number) => {
    const n = openIndex + step;
    if (n >= 0 && n < items.length) setOpenId(items[n].id);
  }, [items, openIndex]);

  function toggle(id: string) {
    setSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  }

  async function runChecks() {
    setBusy("checks");
    try {
      const r = await checkPendingDocuments();
      toast(r.checked ? `Checked ${r.checked} document${r.checked === 1 ? "" : "s"}${r.remaining ? ` · ${r.remaining} left — run again` : ""}.` : "Every pending document already has a current report.");
      await load();
    } catch (e) {
      toast(errorText(e, "Could not run the checks."));
    } finally {
      setBusy("");
    }
  }

  async function bulk(decision: "verified" | "rejected") {
    if (decision === "rejected" && !bulkReason.trim()) return;
    setBusy(decision);
    try {
      const r = await bulkDocumentDecision(Array.from(selected), decision, bulkReason.trim());
      const verb = decision === "verified" ? "Verified" : "Rejected";
      toast(`${verb} ${r.updated.length}${r.skipped.length ? ` · ${r.skipped.length} skipped (need a closer look)` : ""}.`);
      setSelected(new Set(r.skipped.map((s) => s.id)));
      setBulkRejecting(false);
      setBulkReason("");
      await load();
    } catch (e) {
      toast(errorText(e, "Could not save the decisions."));
    } finally {
      setBusy("");
    }
  }

  const counts = queue?.recommendation_counts;
  const sc = queue?.status_counts;
  const allChecked = pendingVisible.length > 0 && pendingVisible.every((i) => selected.has(i.id));
  const selectedInvalid = useMemo(
    () => items.filter((i) => selected.has(i.id) && i.recommendation === "likely_invalid").length,
    [items, selected]
  );

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Document verification</h2>
        <p>Every upload is checked automatically. Read the findings, look at the file, and make the final decision.</p>
      </div>
      {state === "ready" && (
        <div className="trow">
          <button type="button" className="btn btn-sm" onClick={runChecks} disabled={!!busy}>
            <Icon name={busy === "checks" ? "spinner" : "shield-check"} size={13} /> {busy === "checks" ? "Checking…" : "Run automatic checks"}
          </button>
          <button type="button" className="btn btn-sm btn-blue" onClick={load} disabled={!!busy}>
            <Icon name="arrow" size={13} /> Refresh
          </button>
        </div>
      )}
    </div>
  );

  if (!isApiEnabled || (authReady && session?.role !== "admin")) {
    return (
      <div>
        {header}
        <div className="catalog-state">
          {!isApiEnabled ? "Document review needs the BrighterWorks API. Connect the backend to use it." : "Administrator access is required to review documents."}
        </div>
      </div>
    );
  }

  return (
    <div>
      {header}
      {state === "loading" && <div className="catalog-state">Loading documents…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">{error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}

      {state === "ready" && queue && (
        <>
          <div className="kpis">
            <button type="button" className={`kpi dv-kpi ${status === "pending" && !rec ? "on" : ""}`} onClick={() => { setStatus("pending"); setRec(""); }}>
              <b>{sc?.pending ?? 0}</b><span className="lbl">Waiting for a decision</span>
            </button>
            {(["likely_valid", "needs_review", "likely_invalid"] as DocRecommendation[]).map((k) => (
              <button type="button" key={k} className={`kpi dv-kpi ${rec === k ? "on" : ""} ${k === "likely_invalid" && counts?.[k] ? "alert" : ""}`}
                onClick={() => { setStatus("pending"); setRec(rec === k ? "" : k); }}>
                <b style={{ color: `var(--${REC[k].tone})` }}>{counts?.[k] ?? 0}</b>
                <span className="lbl">{REC[k].label} · pending</span>
              </button>
            ))}
          </div>

          {queue.unchecked > 0 && (
            <div className="tnote warn trow" style={{ justifyContent: "space-between", marginBottom: "14px" }}>
              <span>{queue.unchecked} pending document{queue.unchecked === 1 ? " has" : "s have"} not been checked yet.</span>
              <button type="button" className="btn btn-sm" onClick={runChecks} disabled={!!busy}>Check now</button>
            </div>
          )}

          <div className="trow dv-filters">
            <div className="trow" style={{ gap: "6px", flexWrap: "wrap" }}>
              {(["pending", "verified", "rejected", "all"] as StatusFilter[]).map((s) => (
                <button key={s} type="button" className={`otab ${status === s ? "on" : ""}`} onClick={() => setStatus(s)} style={{ textTransform: "capitalize" }}>
                  {s}{s !== "all" && sc ? ` · ${sc[s]}` : ""}
                </button>
              ))}
            </div>
            <div className="trow" style={{ gap: "8px" }}>
              <div className="fld">
                <select value={rec} onChange={(e) => setRec(e.target.value as DocRecommendation | "")} aria-label="Automatic check result">
                  <option value="">Any check result</option>
                  <option value="likely_valid">Likely valid</option>
                  <option value="needs_review">Needs review</option>
                  <option value="likely_invalid">Likely invalid</option>
                </select>
              </div>
              <div className="fld">
                <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search name, email, file…" aria-label="Search documents" />
              </div>
            </div>
          </div>

          {selected.size > 0 && (
            <div className="dv-bulk">
              <b>{selected.size} selected</b>
              {bulkRejecting ? (
                <>
                  <div className="fld" style={{ flex: 1 }}>
                    <input value={bulkReason} onChange={(e) => setBulkReason(e.target.value)} placeholder="Reason sent to every owner" maxLength={1000} autoFocus />
                  </div>
                  <button type="button" className="btn btn-sm btn-ghost" onClick={() => setBulkRejecting(false)}>Cancel</button>
                  <button type="button" className="btn btn-sm btn-red" onClick={() => bulk("rejected")} disabled={!!busy || !bulkReason.trim()}>Reject {selected.size}</button>
                </>
              ) : (
                <>
                  {selectedInvalid > 0 && <span className="tsub">{selectedInvalid} marked likely invalid will be skipped — open them to decide.</span>}
                  <span style={{ flex: 1 }} />
                  <button type="button" className="btn btn-sm btn-ghost" onClick={() => setSelected(new Set())}>Clear</button>
                  <button type="button" className="btn btn-sm" onClick={() => setBulkRejecting(true)} disabled={!!busy}>Reject…</button>
                  <button type="button" className="btn btn-sm btn-green" onClick={() => bulk("verified")} disabled={!!busy}>
                    <Icon name="check" size={13} /> {busy === "verified" ? "Verifying…" : `Verify ${selected.size}`}
                  </button>
                </>
              )}
            </div>
          )}

          <div className="panel">
            <div className="ph">
              <span className="lbl">{items.length} document{items.length === 1 ? "" : "s"}{status === "pending" ? " · riskiest first" : ""}</span>
              {validVisible.length > 0 && (
                <button type="button" className="btn btn-sm btn-ghost" onClick={() => setSelected(new Set(validVisible.map((i) => i.id)))}>
                  Select all likely valid ({validVisible.length})
                </button>
              )}
            </div>
            {items.length === 0 ? (
              <div className="catalog-state">{status === "pending" && !rec && !query ? "Nothing waiting — every document has a decision." : "No documents match these filters."}</div>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table className="dtable">
                  <thead>
                    <tr>
                      <th style={{ width: 34 }}>
                        <input type="checkbox" aria-label="Select all pending" checked={allChecked} disabled={!pendingVisible.length}
                          onChange={() => setSelected(allChecked ? new Set() : new Set(pendingVisible.map((i) => i.id)))} />
                      </th>
                      <th>Owner</th>
                      <th>Document</th>
                      <th>Uploaded</th>
                      <th>Automatic check</th>
                      <th>Status</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((i) => (
                      <tr key={i.id} className={selected.has(i.id) ? "dv-sel" : ""}>
                        <td>
                          <input type="checkbox" aria-label={`Select ${i.filename}`} checked={selected.has(i.id)} disabled={i.status !== "pending"} onChange={() => toggle(i.id)} />
                        </td>
                        <td className="who"><b>{i.owner_name || "—"}</b><span>{i.owner_email}</span></td>
                        <td className="who"><b>{TYPE_LABEL[i.document_type] || i.document_type}</b><span>{i.filename} · {size(i.size_bytes)}</span></td>
                        <td>{when(i.uploaded_at)}</td>
                        <td className="dv-auto">
                          <RecTag item={i} />
                          {(i.summary || i.issues[0]) && <span className="tsub">{i.summary || i.issues[0]}</span>}
                        </td>
                        <td><span className={`tg ${statusTag(i.status)}`} style={{ textTransform: "capitalize" }}>{i.status}</span></td>
                        <td style={{ textAlign: "right" }}>
                          <button type="button" className="btn btn-sm" onClick={() => setOpenId(i.id)}>
                            <Icon name="eye" size={13} /> {i.status === "pending" ? "Review" : "View"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {openIndex >= 0 && (
        <ReviewModal item={items[openIndex]} index={openIndex} total={items.length}
          onClose={() => { setOpenId(""); void load(); }} onMove={move} onDecided={patchItem} />
      )}
    </div>
  );
}
