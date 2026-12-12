"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { Invitation, OwnDocument, errorText, fetchMyDocuments, fetchMyMembership, formatDate, submitTestimonialText } from "../../../lib/talent";

const MAX = 4000;
const STATUS: Record<string, { tone: string; label: string; note: string }> = {
  pending: { tone: "gold", label: "Waiting for review", note: "The placement office reviews testimonials within a few working days." },
  verified: { tone: "green", label: "Published", note: "Verified and shown on the public site." },
  rejected: { tone: "red", label: "Needs changes", note: "Edit and resubmit using the form." },
};

/** Loads the caller's testimonial and organisation; shared with the overview. */
export function useEmployeeRecord() {
  const { isApiEnabled, session } = useApp();
  const [doc, setDoc] = useState<OwnDocument | null>(null);
  const [membership, setMembership] = useState<Invitation | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const reload = useCallback(async () => {
    if (!isApiEnabled || !session) {
      setState("ready");
      return;
    }
    try {
      const [docs, member] = await Promise.all([fetchMyDocuments(), fetchMyMembership()]);
      setDoc(docs.items.find((d) => d.document_type === "testimonial") || null);
      setMembership(member);
      setState("ready");
    } catch {
      setState("error");
    }
  }, [isApiEnabled, session]);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { doc, membership, state, reload };
}

export function TestimonialStatus({ doc }: { doc: OwnDocument | null }) {
  if (!doc) {
    return (
      <div className="check">
        <div className="ci todo">
          <span className="box" />
          <div className="t"><b>Not submitted</b><span>Share your workplace experience</span></div>
          <span className="st">To do</span>
        </div>
      </div>
    );
  }
  const s = STATUS[doc.status] || STATUS.pending;
  return (
    <div className="tstack">
      <div className="trow" style={{ justifyContent: "space-between" }}>
        <span className={`tg ${s.tone}`}>{s.label}</span>
        <span className="tsub">Submitted {formatDate(doc.uploaded_at)}</span>
      </div>
      <p className="tsub">{s.note}</p>
      {doc.status === "rejected" && doc.rejection_reason && <div className="tnote err">Reviewer: “{doc.rejection_reason}”</div>}
    </div>
  );
}

export function EmployeeTestimonial() {
  const { toast, isApiEnabled } = useApp();
  const { doc, membership, reload } = useEmployeeRecord();
  const [supervisor, setSupervisor] = useState("");
  const [role, setRole] = useState("");
  const [project, setProject] = useState("");
  const [testimonial, setTestimonial] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const orgName = membership?.org_name || "";
  const composed = `Employee testimonial${orgName ? ` — ${orgName}` : ""}${project ? ` · ${project}` : ""}\n\nSupervisor: ${supervisor}\nRole: ${role}\n\n${testimonial.trim()}`;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!supervisor.trim() || !role.trim() || !project.trim() || !testimonial.trim()) {
      setError("Fill in every field so the reviewer can confirm your experience.");
      return;
    }
    if (testimonial.trim().length < 80) {
      setError("Write a little more — at least two or three sentences (80+ characters).");
      return;
    }
    if (composed.length > MAX) {
      setError(`Keep it under ${MAX.toLocaleString()} characters in total.`);
      return;
    }
    if (!isApiEnabled) {
      toast("Testimonials need the BrighterWorks API.");
      return;
    }
    setSubmitting(true);
    try {
      await submitTestimonialText(composed);
      toast(doc ? "Updated testimonial sent for review" : "Testimonial submitted for review");
      setSupervisor("");
      setRole("");
      setProject("");
      setTestimonial("");
      await reload();
    } catch (err) {
      setError(errorText(err, "Could not submit the testimonial."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Employee testimonial</h2>
          <p>Share what working here is like. The placement office verifies it before it appears on the public site.</p>
        </div>
      </div>

      <div className="dsplit">
        <form className="panel" onSubmit={handleSubmit}>
          <div className="ph">
            <span className="lbl ink">{doc ? "Update your testimonial" : "Submit a testimonial"}</span>
            {orgName && <span className="tg blue">{orgName}</span>}
          </div>
          <div className="pb form">
            {doc && <div className="tnote warn">Submitting again replaces your current testimonial and sends it back for review.</div>}
            <div className="row2">
              <div className="field">
                <label htmlFor="etSup">Supervisor / manager</label>
                <input id="etSup" maxLength={120} placeholder="James Okello" value={supervisor} onChange={(e) => setSupervisor(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="etRole">Your role</label>
                <input id="etRole" maxLength={120} placeholder="Software engineer" value={role} onChange={(e) => setRole(e.target.value)} />
              </div>
            </div>
            <div className="field">
              <label htmlFor="etProj">Team or department</label>
              <input id="etProj" maxLength={160} placeholder="Backend engineering — payments" value={project} onChange={(e) => setProject(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="etText">Testimonial</label>
              <textarea id="etText" style={{ height: "150px" }} maxLength={3600} placeholder="What you worked on, how you were supported, and what you learned." value={testimonial} onChange={(e) => setTestimonial(e.target.value)} />
              <span className="tsub">{testimonial.trim().length} / 3,600 characters · at least 80</span>
            </div>
            {error && <div className="tnote err" role="alert">{error}</div>}
            <div className="trow" style={{ justifyContent: "flex-end" }}>
              <button className="btn btn-sm btn-blue" type="submit" disabled={submitting}>
                <Icon name="send" size={13} /> {submitting ? "Submitting…" : doc ? "Resubmit for review" : "Submit for review"}
              </button>
            </div>
          </div>
        </form>

        <div className="tstack">
          <div className="panel">
            <div className="ph"><span className="lbl ink">Status</span></div>
            <div className="pb"><TestimonialStatus doc={doc} /></div>
          </div>
          {!orgName && (
            <div className="tnote">
              You're not linked to an organisation yet. Ask your employer to invite you from their Team page — the invitation appears on your Overview.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
