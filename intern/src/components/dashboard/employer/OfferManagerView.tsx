"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { fetchEmployerOffers, isApiEnabled, withdrawOffer } from "../../../lib/api";
import type { OfferDto } from "../../../types";
import { Icon } from "../../icons/Icons";

const STATUS_CLASS: Record<string, string> = {
  sent: "blue",
  accepted: "green",
  declined: "red",
  withdrawn: "gold",
};

export function OfferManagerView() {
  const { toast } = useApp();
  const [items, setItems] = useState<OfferDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const data = await fetchEmployerOffers();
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

  async function withdraw(offer: OfferDto) {
    setBusy(offer.id);
    try {
      const updated = await withdrawOffer(offer.id);
      setItems((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      toast("Offer withdrawn");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not withdraw the offer");
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Offers</h2>
          <p>Track every offer your team has sent and the candidate's response.</p>
        </div>
        <span className="lbl">{items.filter((o) => o.status === "sent").length} open</span>
      </div>

      <div className="panel">
        <div className="ph">
          <span className="lbl">Sent offers</span>
          <span className="lbl">{items.length} total</span>
        </div>
        {loading ? (
          <div className="pb" style={{ color: "var(--muted)" }}>Loading…</div>
        ) : error ? (
          <div className="pb" style={{ color: "var(--red)" }}>{error}</div>
        ) : items.length === 0 ? (
          <div className="pb" style={{ textAlign: "center", padding: "34px 20px" }}>
            <div style={{ fontSize: "var(--fs-lg)", fontWeight: 600 }}>No offers sent</div>
            <div style={{ marginTop: 4, color: "var(--muted)" }}>
              Open an applicant and use “Make an offer” to start one.
            </div>
          </div>
        ) : (
          <div>
            {items.map((offer, index) => (
              <div
                key={offer.id}
                style={{
                  padding: "12px 14px",
                  borderTop: index === 0 ? "none" : "1px solid var(--rule)",
                  display: "flex",
                  justifyContent: "space-between",
                  gap: 12,
                  flexWrap: "wrap",
                  alignItems: "center",
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600 }}>
                    {offer.student_name || offer.student_email} · {offer.role_title}
                  </div>
                  <div style={{ fontSize: "var(--fs-xs)", color: "var(--muted)", marginTop: 2 }}>
                    {offer.salary || "Salary not stated"}
                    {offer.start_date ? ` · starts ${offer.start_date}` : ""} · sent{" "}
                    {offer.created_at ? new Date(offer.created_at).toLocaleDateString() : ""}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span className={`tg ${STATUS_CLASS[offer.status] || "blue"}`}>
                    {offer.status}
                  </span>
                  {offer.status === "sent" && (
                    <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      onClick={() => withdraw(offer)}
                      disabled={busy === offer.id}
                    >
                      <Icon name="x" size={12} /> Withdraw
                    </button>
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
