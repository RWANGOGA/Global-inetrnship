"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { Offer, OfferStatus, daysUntil, errorText, fetchOrgOffers, formatDate, withdrawOffer } from "../../../lib/talent";
import { OFFER_LABEL, OFFER_TONE } from "../common/OffersView";

type Filter = "all" | OfferStatus;

export function EmployerOffers() {
  const { session, toast, dashGo, openModal, isApiEnabled } = useApp();
  const [offers, setOffers] = useState<Offer[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(async () => {
    setState("loading");
    try {
      setOffers((await fetchOrgOffers()).items);
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Could not load offers."));
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled && session?.role === "employer") void load();
  }, [isApiEnabled, session, load]);

  const count = (s: OfferStatus) => offers.filter((o) => o.status === s).length;
  const answered = count("accepted") + count("declined");
  const rate = answered ? Math.round((count("accepted") / answered) * 100) : null;
  const visible = useMemo(() => (filter === "all" ? offers : offers.filter((o) => o.status === filter)), [offers, filter]);

  function confirmWithdraw(offer: Offer) {
    let note = "";
    openModal(
      "Withdraw offer",
      <div className="form">
        <p style={{ fontSize: "var(--fs-md)", lineHeight: 1.6 }}>
          {offer.candidate_name || "The candidate"} will be notified that the {offer.role_title} offer is withdrawn. You can make a new offer later.
        </p>
        <div className="field">
          <label htmlFor="wdNote">Reason shared with the candidate (optional)</label>
          <textarea id="wdNote" maxLength={1000} placeholder="The role has been paused until next quarter." onChange={(e) => { note = e.target.value; }} />
        </div>
      </div>,
      "Withdraw",
      async () => {
        setBusyId(offer.id);
        try {
          const updated = await withdrawOffer(offer.id, note);
          setOffers((list) => list.map((o) => (o.id === updated.id ? updated : o)));
          toast("Offer withdrawn");
        } catch (e) {
          toast(errorText(e, "Could not withdraw the offer."));
        } finally {
          setBusyId("");
        }
      }
    );
  }

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Offers</h2>
          <p>Every offer your organisation has sent, and how candidates answered. Make offers from an applicant's Evaluation tab.</p>
        </div>
        <button type="button" className="btn btn-sm btn-blue" onClick={() => dashGo("applicants")}>
          <Icon name="user" size={13} /> Go to applicants
        </button>
      </div>

      {!isApiEnabled && <div className="catalog-state">Offers need the BrighterWorks API. Connect the backend to use them.</div>}

      {isApiEnabled && (
        <>
          <div className="kpis">
            <div className="kpi"><b>{count("sent")}</b><span className="lbl">Awaiting reply</span></div>
            <div className="kpi"><b>{count("accepted")}</b><span className="lbl">Accepted</span></div>
            <div className="kpi"><b>{count("declined") + count("expired")}</b><span className="lbl">Declined or expired</span></div>
            <div className="kpi"><b>{rate === null ? "—" : `${rate}%`}</b><span className="lbl">Acceptance rate</span></div>
          </div>

          <div className="otabs" role="tablist">
            {(["all", "sent", "accepted", "declined", "expired", "withdrawn"] as Filter[]).map((f) => (
              <button key={f} type="button" role="tab" aria-selected={filter === f} className={`otab ${filter === f ? "on" : ""}`} onClick={() => setFilter(f)}>
                {f === "all" ? `All (${offers.length})` : `${OFFER_LABEL[f]} (${count(f as OfferStatus)})`}
              </button>
            ))}
          </div>

          <div className="panel">
            {state === "loading" && <div className="pb muted" style={{ padding: "40px", textAlign: "center" }}>Loading offers…</div>}
            {state === "error" && (
              <div className="pb" style={{ padding: "40px", textAlign: "center", color: "var(--red)" }}>
                {error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button>
              </div>
            )}
            {state === "ready" && visible.length === 0 && (
              <div className="pb" style={{ padding: "40px", textAlign: "center" }}>
                <p className="muted">
                  {offers.length ? "No offers with this status." : "No offers yet. Open an applicant, score them, then choose “Make an offer”."}
                </p>
              </div>
            )}
            {state === "ready" && visible.length > 0 && (
              <div style={{ overflowX: "auto" }}>
                <table className="dtable" style={{ width: "100%", borderCollapse: "collapse" }}>
                  <thead>
                    <tr>
                      <th>Candidate</th>
                      <th>Role</th>
                      <th>Compensation</th>
                      <th>Start</th>
                      <th>Reply by</th>
                      <th>Status</th>
                      <th className="act" />
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((o) => {
                      const left = daysUntil(o.expires_at);
                      return (
                        <tr key={o.id}>
                          <td className="who">
                            <b>{o.candidate_name || "Candidate"}</b>
                            <span>{o.candidate_email}</span>
                          </td>
                          <td className="who">
                            <b>{o.role_title}</b>
                            <span>{o.application_type === "job" ? "Job" : "Internship"}</span>
                          </td>
                          <td>{o.compensation || "—"}</td>
                          <td className="num">{formatDate(o.start_date)}</td>
                          <td className="num">
                            {formatDate(o.expires_at)}
                            {o.status === "sent" && (
                              <div style={{ color: left <= 2 ? "var(--red)" : "var(--muted)" }}>{left <= 0 ? "today" : `${left}d left`}</div>
                            )}
                          </td>
                          <td>
                            <span className={`tg ${OFFER_TONE[o.status]}`}>{OFFER_LABEL[o.status]}</span>
                            {o.response_note && <div className="tsub" style={{ marginTop: "4px", maxWidth: "220px" }}>“{o.response_note}”</div>}
                          </td>
                          <td className="act">
                            {o.status === "sent" && (
                              <button type="button" className="btn btn-sm btn-ghost" disabled={busyId === o.id} onClick={() => confirmWithdraw(o)}>
                                Withdraw
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
