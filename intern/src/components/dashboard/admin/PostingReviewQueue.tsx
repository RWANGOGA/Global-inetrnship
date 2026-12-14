"use client";

// New placements and jobs waiting for the placement office. Nothing is shown
// to students or job seekers until it is approved here; the employer is
// notified of the decision either way.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { ApiError, fetchInternshipReviewQueue, fetchJobReviewQueue, isApiEnabled, reviewInternship, reviewJob } from "../../../lib/api";
import type { Job, Placement } from "../../../types";

type Item =
  | { kind: "placement"; id: string; p: Placement }
  | { kind: "job"; id: string; j: Job };

const TYPE_LABEL: Record<string, string> = { internship: "Internship", gig: "Gig", entry_level: "Entry-level" };

function Row({ label, value }: { label: string; value?: React.ReactNode }) {
  if (value === undefined || value === null || value === "" || (Array.isArray(value) && !value.length)) return null;
  return (
    <div className="reqrow" style={{ padding: "8px 0" }}>
      <div className="k">{label}</div>
      <div>{value}</div>
    </div>
  );
}

export function PostingReviewQueue({ onDecided }: { onDecided?: () => void }) {
  const { toast, getOrg } = useApp();
  const [items, setItems] = useState<Item[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [ps, js] = await Promise.all([fetchInternshipReviewQueue(), fetchJobReviewQueue()]);
      setItems([
        ...ps.map((p) => ({ kind: "placement" as const, id: p.id, p })),
        ...js.map((j) => ({ kind: "job" as const, id: j.id, j })),
      ]);
    } catch {
      setItems([]);
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => { if (isApiEnabled) void load(); }, [load]);

  async function decide(item: Item, decision: "approved" | "rejected") {
    if (decision === "rejected" && !reason.trim()) {
      toast("Give the employer a reason so they can fix it");
      return;
    }
    setBusy(item.id);
    try {
      if (item.kind === "placement") await reviewInternship(item.id, decision, reason.trim());
      else await reviewJob(item.id, decision, reason.trim());
      setItems((prev) => prev.filter((x) => x.id !== item.id));
      setRejecting(null);
      setReason("");
      toast(decision === "approved" ? "Approved — it's live now and the employer was told" : "Rejected — the employer was told why");
      onDecided?.();
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Could not save the decision");
    } finally {
      setBusy(null);
    }
  }

  if (!isApiEnabled || !loaded) return null;

  return (
    <div className="panel" style={{ marginBottom: "18px", borderColor: items.length ? "var(--gold, #d9a400)" : undefined }}>
      <div className="ph">
        <span className="lbl">Waiting for approval</span>
        <span className={`tg ${items.length ? "gold" : "green"}`}>{items.length ? `${items.length} to review` : "All caught up"}</span>
      </div>
      {items.length === 0 ? (
        <div className="pb tsub" style={{ fontSize: "var(--fs-sm)" }}>No new placements or jobs are waiting. New posts appear here before students or job seekers can see them.</div>
      ) : (
        <div>
          {items.map((it) => {
            const title = it.kind === "placement" ? it.p.title : it.j.title;
            const orgId = it.kind === "placement" ? it.p.orgId : it.j.orgId;
            const orgName = getOrg(orgId)?.name || (it.kind === "placement" ? it.p.org?.name : it.j.orgName) || "Employer";
            const sub = it.kind === "placement"
              ? `${TYPE_LABEL[it.p.opportunityType] || "Placement"} for students · ${it.p.loc} · closes ${it.p.closesAt || it.p.deadline}`
              : `Job for graduates · ${it.j.loc} · closes ${it.j.closesAt}`;
            const expanded = open === it.id;
            return (
              <div key={`${it.kind}-${it.id}`} style={{ borderTop: "1px solid var(--rule)", padding: "14px 16px" }}>
                <div className="trow" style={{ justifyContent: "space-between", gap: "12px", flexWrap: "wrap" }}>
                  <div style={{ display: "grid", gap: "2px", minWidth: 0 }}>
                    <b>{title}</b>
                    <span className="tsub" style={{ fontSize: "var(--fs-xs)" }}>{orgName} · {sub}</span>
                  </div>
                  <span className="trow" style={{ gap: "6px" }}>
                    <span className={`tg ${it.kind === "job" ? "blue" : ""}`}>{it.kind === "job" ? "Job" : "Placement"}</span>
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => setOpen(expanded ? null : it.id)}>
                      <Icon name={expanded ? "chevron-up" : "eye"} size={12} /> {expanded ? "Hide" : "Details"}
                    </button>
                    <button type="button" className="btn btn-sm btn-blue" disabled={busy === it.id} onClick={() => decide(it, "approved")}>
                      <Icon name="check" size={12} /> Approve
                    </button>
                    <button type="button" className="btn btn-sm" disabled={busy === it.id} onClick={() => { setRejecting(it.id); setOpen(it.id); }}>
                      <Icon name="x" size={12} /> Reject
                    </button>
                  </span>
                </div>
                {expanded && (
                  <div style={{ marginTop: "10px", border: "1px solid var(--rule)", borderRadius: "var(--r-md)", padding: "4px 14px" }}>
                    {it.kind === "placement" ? (
                      <>
                        <Row label="Courses" value={it.p.courses.join(", ")} />
                        <Row label="Minimum grade" value={it.p.grade || "No minimum"} />
                        <Row label="Documents" value={it.p.docs.join(", ")} />
                        <Row label="Dates" value={`Closes ${it.p.closesAt || it.p.deadline} · starts ${it.p.startsAt}`} />
                        <Row label="Places · pay" value={`${it.p.slots} · ${it.p.stipend || "—"} · ${it.p.duration}`} />
                        <Row label="Requirements" value={it.p.requirements.join(" · ")} />
                        <Row label="Description" value={<span style={{ whiteSpace: "pre-wrap" }}>{it.p.about}</span>} />
                      </>
                    ) : (
                      <>
                        <Row label="Type · mode" value={`${it.j.employmentType} · ${it.j.mode}`} />
                        <Row label="Pay" value={it.j.salary} />
                        <Row label="Skills" value={it.j.requirements.join(", ")} />
                        <Row label="Description" value={<span style={{ whiteSpace: "pre-wrap" }}>{it.j.summary}</span>} />
                      </>
                    )}
                  </div>
                )}
                {rejecting === it.id && (
                  <div className="form" style={{ marginTop: "10px" }}>
                    <div className="field">
                      <label htmlFor={`rej-${it.id}`}>Why it can't go live (the employer sees this)</label>
                      <textarea id={`rej-${it.id}`} rows={2} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)}
                        placeholder="e.g. Add a salary range and the start date" />
                    </div>
                    <div className="trow" style={{ gap: "8px", justifyContent: "flex-end", marginTop: "8px" }}>
                      <button type="button" className="btn btn-sm btn-ghost" onClick={() => { setRejecting(null); setReason(""); }}>Cancel</button>
                      <button type="button" className="btn btn-sm btn-red" disabled={busy === it.id || !reason.trim()} onClick={() => decide(it, "rejected")}>Reject and tell the employer</button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default PostingReviewQueue;
