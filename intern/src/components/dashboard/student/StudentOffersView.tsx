"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { fetchMyOffers, isApiEnabled, respondToOffer } from "../../../lib/api";
import type { OfferDto } from "../../../types";
import { Icon } from "../../icons/Icons";

const STATUS_COPY: Record<string, string> = {
  sent: "Awaiting your response",
  accepted: "Accepted",
  declined: "Declined",
  withdrawn: "Withdrawn by employer",
};

export function StudentOffersView() {
  const { toast } = useApp();
  const [items, setItems] = useState<OfferDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const data = await fetchMyOffers();
      setItems(data.items || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load offers");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!isApiEnabled) {
      setLoading(false);
      return;
    }
    load();
  }, []);

  async function respond(offer: OfferDto, decision: "accept" | "decline") {
    setBusy(offer.id);
    try {
      const updated = await respondToOffer(offer.id, decision);
      setItems((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      toast(decision === "accept" ? "Offer accepted" : "Offer declined");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not respond to the offer");
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Offers</h2>
          <p>Review and respond to offers from employers.</p>
        </div>
        <span className="lbl">{items.length} total</span>
      </div>

      <div className="panel">
        <div className="ph">
          <span className="lbl">Your offers</span>
          <span className="lbl">
            {items.filter((o) => o.status === "sent").length} awaiting response
          </span>
        </div>
        {loading ? (
          <div className="pb" style={{ color: "var(--muted)" }}>Loading…</div>
        ) : error ? (
          <div className="pb" style={{ color: "var(--red)" }}>{error}</div>
        ) : items.length === 0 ? (
          <div className="pb" style={{ textAlign: "center", padding: "34px 20px" }}>
            <div style={{ fontSize: "var(--fs-lg)", fontWeight: 600 }}>No offers yet</div>
            <div style={{ marginTop: 4, color: "var(--muted)" }}>
              Offers arrive here after an employer makes a decision on your application.
            </div>
          </div>
        ) : (
          <div>
            {items.map((offer, index) => (
              <div
                key={offer.id}
                style={{
                  padding: "13px 14px",
                  borderTop: index === 0 ? "none" : "1px solid var(--rule)",
                  display: "grid",
                  gap: 8,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    gap: 10,
                    flexWrap: "wrap",
                    alignItems: "center",
                  }}
                >
                  <div>
                    <div style={{ fontWeight: 600 }}>{offer.role_title || "Offer"}</div>
                    <div style={{ fontSize: "var(--fs-xs)", color: "var(--muted)", marginTop: 2 }}>
                      {offer.org_name} · {offer.salary || "Salary not stated"}
                      {offer.start_date ? ` · starts ${offer.start_date}` : ""}
                    </div>
                  </div>
                  <span
                    className={`tg ${
                      offer.status === "accepted"
                        ? "green"
                        : offer.status === "declined" || offer.status === "withdrawn"
                        ? "red"
                        : "blue"
                    }`}
                  >
                    {STATUS_COPY[offer.status] || offer.status}
                  </span>
                </div>
                {offer.message && (
                  <div
                    style={{
                      background: "var(--paper-2)",
                      borderRadius: "var(--r-sm)",
                      padding: "10px 12px",
                      color: "var(--ink-2)",
                      fontSize: "var(--fs-sm)",
                    }}
                  >
                    {offer.message}
                  </div>
                )}
                <div style={{ display: "flex", gap: 8 }}>
                  {offer.status === "sent" ? (
                    <>
                      <button
                        type="button"
                        className="btn btn-sm btn-green"
                        onClick={() => respond(offer, "accept")}
                        disabled={busy === offer.id}
                      >
                        <Icon name="check" size={12} /> Accept
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm btn-ghost"
                        onClick={() => respond(offer, "decline")}
                        disabled={busy === offer.id}
                      >
                        <Icon name="x" size={12} /> Decline
                      </button>
                    </>
                  ) : (
                    <span style={{ fontSize: "var(--fs-xs)", color: "var(--muted)" }}>
                      {offer.updated_at
                        ? `Updated ${new Date(offer.updated_at).toLocaleString()}`
                        : ""}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
