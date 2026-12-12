"use client";

import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { Offer, daysUntil, errorText, fetchMyOffers, formatDate, respondToOffer } from "../../../lib/talent";

export const OFFER_TONE: Record<string, string> = {
  sent: "blue",
  accepted: "green",
  declined: "red",
  withdrawn: "dark",
  expired: "gold",
};
export const OFFER_LABEL: Record<string, string> = {
  sent: "Awaiting reply",
  accepted: "Accepted",
  declined: "Declined",
  withdrawn: "Withdrawn",
  expired: "Expired",
};

function OfferCard({ offer, onRespond, busy }: { offer: Offer; onRespond?: (o: Offer, d: "accept" | "decline") => void; busy: boolean }) {
  const open = offer.status === "sent";
  const left = daysUntil(offer.expires_at);
  return (
    <div className="panel">
      {/* The employer's accent is a thin strip only, so every offer still reads
          as a BrighterWorks screen. */}
      <div className="brand-strip" style={{ borderRadius: 0, background: offer.accent_color || undefined }} />
      <div className="ph">
        <div className="trow" style={{ gap: "10px" }}>
          <span className="brand-logo" style={offer.logo_url ? { backgroundImage: `url(${offer.logo_url})` } : undefined}>
            {offer.logo_url ? "" : offer.org_name.slice(0, 2).toUpperCase()}
          </span>
          <div>
            <b style={{ fontSize: "var(--fs-lg)", display: "block" }}>{offer.role_title}</b>
            <span className="tsub">{offer.org_name} · {offer.application_type === "job" ? "Job" : "Internship"}</span>
          </div>
        </div>
        <span className={`tg ${OFFER_TONE[offer.status]}`}>{OFFER_LABEL[offer.status]}</span>
      </div>
      <div className="pb tstack">
        <div className="kv">
          <div><span className="lbl">Compensation</span><b>{offer.compensation || "As advertised"}</b></div>
          <div><span className="lbl">Start date</span><b>{formatDate(offer.start_date)}</b></div>
          <div><span className="lbl">Location</span><b>{offer.location || "—"}</b></div>
          <div>
            <span className="lbl">Reply by</span>
            <b style={{ color: open && left <= 2 ? "var(--red)" : undefined }}>
              {formatDate(offer.expires_at)}
              {open && <span className="tsub"> · {left <= 0 ? "today" : `${left} day${left === 1 ? "" : "s"} left`}</span>}
            </b>
          </div>
        </div>
        {offer.message && <div className="tnote" style={{ whiteSpace: "pre-wrap" }}>{offer.message}</div>}
        {offer.terms.length > 0 && (
          <div>
            <div className="lbl" style={{ marginBottom: "6px" }}>Terms</div>
            <ul className="tlist">
              {offer.terms.map((t, i) => <li key={i}>{t}</li>)}
            </ul>
          </div>
        )}
        {offer.response_note && !open && (
          <div className="tsub">Note: “{offer.response_note}”</div>
        )}
        {open && onRespond ? (
          <div className="trow" style={{ justifyContent: "flex-end", borderTop: "1px solid var(--rule)", paddingTop: "12px" }}>
            <span className="tsub" style={{ marginRight: "auto" }}>Sent {formatDate(offer.created_at)}</span>
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => onRespond(offer, "decline")}>Decline</button>
            <button type="button" className="btn btn-sm btn-green" disabled={busy} onClick={() => onRespond(offer, "accept")}>
              <Icon name="check" size={13} /> Accept offer
            </button>
          </div>
        ) : (
          <div className="tsub">
            Sent {formatDate(offer.created_at)}
            {offer.responded_at ? ` · answered ${formatDate(offer.responded_at)}` : ""}
          </div>
        )}
      </div>
    </div>
  );
}

export function OffersView() {
  const { session, toast, openModal, isApiEnabled } = useApp();
  const [offers, setOffers] = useState<Offer[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(async () => {
    setState("loading");
    try {
      setOffers((await fetchMyOffers()).items);
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Could not load offers."));
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled && session) void load();
  }, [isApiEnabled, session, load]);

  async function respond(offer: Offer, decision: "accept" | "decline", note: string) {
    setBusyId(offer.id);
    try {
      const updated = await respondToOffer(offer.id, decision, note);
      setOffers((list) => list.map((o) => (o.id === updated.id ? updated : o)));
      toast(decision === "accept" ? `Congratulations — you accepted ${offer.org_name}'s offer` : "Offer declined");
    } catch (e) {
      toast(errorText(e, "Could not send your reply."));
      void load();
    } finally {
      setBusyId("");
    }
  }

  function confirm(offer: Offer, decision: "accept" | "decline") {
    let note = "";
    openModal(
      decision === "accept" ? `Accept ${offer.role_title}?` : `Decline ${offer.role_title}?`,
      <div className="form">
        <p style={{ fontSize: "var(--fs-md)", lineHeight: 1.6 }}>
          {decision === "accept"
            ? `${offer.org_name} will be told straight away and your application moves to Hired. Other open applications are not affected.`
            : `${offer.org_name} will be told you declined. This can't be undone.`}
        </p>
        <div className="field">
          <label htmlFor="offerNote">Message to the employer (optional)</label>
          <textarea
            id="offerNote"
            maxLength={1000}
            placeholder={decision === "accept" ? "Thank you — I'm looking forward to starting." : "Thank you for the offer. I've accepted another role."}
            onChange={(e) => {
              note = e.target.value;
            }}
          />
        </div>
      </div>,
      decision === "accept" ? "Accept offer" : "Decline offer",
      () => {
        void respond(offer, decision, note);
      }
    );
  }

  const open = offers.filter((o) => o.status === "sent");
  const past = offers.filter((o) => o.status !== "sent");

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Offers</h2>
          <p>Offers from employers you applied to. Reply before the deadline; your answer updates the application instantly.</p>
        </div>
      </div>

      {!isApiEnabled && <div className="catalog-state">Offers need the BrighterWorks API. Connect the backend to use them.</div>}
      {isApiEnabled && state === "loading" && <div className="catalog-state">Loading offers…</div>}
      {isApiEnabled && state === "error" && (
        <div className="catalog-state catalog-state-error">
          {error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button>
        </div>
      )}
      {isApiEnabled && state === "ready" && offers.length === 0 && (
        <div className="catalog-state">
          <Icon name="inbox" size={26} />
          <p style={{ marginTop: "8px" }}>No offers yet. When an employer makes you an offer it appears here and in your notifications.</p>
        </div>
      )}
      {state === "ready" && offers.length > 0 && (
        <div className="tstack">
          {open.length > 0 && <div className="lbl ink">Waiting for your reply · {open.length}</div>}
          {open.map((o) => (
            <OfferCard key={o.id} offer={o} busy={busyId === o.id} onRespond={confirm} />
          ))}
          {past.length > 0 && <div className="lbl" style={{ marginTop: "8px" }}>History · {past.length}</div>}
          {past.map((o) => (
            <OfferCard key={o.id} offer={o} busy={false} />
          ))}
        </div>
      )}
    </div>
  );
}
