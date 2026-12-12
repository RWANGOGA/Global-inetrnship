"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { Invitation, answerInvitation, errorText, fetchMyInvitations, formatDate } from "../../../lib/talent";
import { TestimonialStatus, useEmployeeRecord } from "./EmployeeTestimonial";

export function EmployeeOverview() {
  const { session, toast, dashGo, isApiEnabled } = useApp();
  const { doc, membership, reload } = useEmployeeRecord();
  const [invites, setInvites] = useState<Invitation[]>([]);
  const [busy, setBusy] = useState("");

  const loadInvites = useCallback(async () => {
    if (!isApiEnabled || !session) return;
    try {
      setInvites(await fetchMyInvitations());
    } catch {
      setInvites([]);
    }
  }, [isApiEnabled, session]);

  useEffect(() => {
    void loadInvites();
  }, [loadInvites]);

  async function answer(invite: Invitation, decision: "accept" | "decline") {
    setBusy(invite.id);
    try {
      await answerInvitation(invite.id, decision);
      toast(decision === "accept" ? `You joined ${invite.org_name}` : "Invitation declined");
      await Promise.all([loadInvites(), reload()]);
    } catch (e) {
      toast(errorText(e, "Could not answer the invitation."));
    } finally {
      setBusy("");
    }
  }

  const steps = [
    { done: !!membership, title: "Join your organisation", hint: membership ? `Member of ${membership.org_name}` : "Accept your employer's invitation below" },
    { done: !!doc, title: "Share your testimonial", hint: doc ? "Submitted" : "Tell students what working there is like" },
    { done: doc?.status === "verified", title: "Get it verified", hint: doc?.status === "verified" ? "Published on the public site" : "The placement office reviews each one" },
  ];

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Welcome{session?.name ? `, ${session.name.split(" ")[0]}` : ""}</h2>
          <p>Staff help students choose well by describing real work. Join your organisation, then share your experience.</p>
        </div>
        <button type="button" className="btn btn-sm btn-blue" onClick={() => dashGo("testimonial")}>
          <Icon name="doc" size={13} /> {doc ? "Update testimonial" : "Write testimonial"}
        </button>
      </div>

      {!isApiEnabled && <div className="catalog-state" style={{ marginBottom: "18px" }}>Connect the BrighterWorks API to see your organisation and invitations.</div>}

      {invites.length > 0 && (
        <div className="panel" style={{ marginBottom: "18px", borderColor: "var(--blue)" }}>
          <div className="ph"><span className="lbl ink">Invitations · {invites.length}</span></div>
          <div className="pb tstack">
            {invites.map((inv) => (
              <div key={inv.id} className="trow" style={{ justifyContent: "space-between" }}>
                <div>
                  <b style={{ fontSize: "var(--fs-md)" }}>{inv.org_name}</b>
                  <div className="tsub">
                    Invited as {inv.role}{inv.invited_by_name ? ` by ${inv.invited_by_name}` : ""} · {formatDate(inv.invited_at)}
                  </div>
                </div>
                <div className="trow">
                  <button type="button" className="btn btn-sm" disabled={busy === inv.id} onClick={() => answer(inv, "decline")}>Decline</button>
                  <button type="button" className="btn btn-sm btn-green" disabled={busy === inv.id} onClick={() => answer(inv, "accept")}>
                    <Icon name="check" size={13} /> Accept
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="dsplit">
        <div className="panel">
          <div className="ph"><span className="lbl ink">Getting started</span><span className="tsub">{steps.filter((s) => s.done).length} of {steps.length}</span></div>
          <div className="pb">
            <div className="check">
              {steps.map((s) => (
                <div key={s.title} className={`ci ${s.done ? "done" : "todo"}`}>
                  <span className="box">{s.done && <Icon name="check" size={10} />}</span>
                  <div className="t"><b>{s.title}</b><span>{s.hint}</span></div>
                  <span className="st">{s.done ? "Done" : "To do"}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
        <div className="tstack">
          <div className="panel">
            <div className="ph"><span className="lbl ink">Organisation</span></div>
            <div className="pb">
              {membership ? (
                <div className="kv">
                  <div><span className="lbl">Name</span><b>{membership.org_name}</b></div>
                  <div><span className="lbl">Your role</span><b style={{ textTransform: "capitalize" }}>{membership.role}</b></div>
                  {membership.invited_at && <div><span className="lbl">Joined</span><b>{formatDate(membership.invited_at)}</b></div>}
                </div>
              ) : (
                <p className="muted">Not linked yet. Your employer invites you from their Team page using {session?.email || "your account email"}.</p>
              )}
            </div>
          </div>
          <div className="panel">
            <div className="ph"><span className="lbl ink">Your testimonial</span></div>
            <div className="pb"><TestimonialStatus doc={doc} /></div>
          </div>
        </div>
      </div>
    </div>
  );
}
