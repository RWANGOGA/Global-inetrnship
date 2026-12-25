"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import {
  createReferral,
  fetchReferrals,
  isApiEnabled,
  updateReferral,
} from "../../../lib/api";
import type { ReferralDto } from "../../../types";
import { Icon } from "../../icons/Icons";

const STATUSES = ["invited", "applied", "hired", "rewarded", "declined"];

export function ReferralsView() {
  const { toast } = useApp();
  const [items, setItems] = useState<ReferralDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    candidate_name: "",
    candidate_email: "",
    opportunity_title: "",
    opportunity_type: "internship",
    note: "",
  });
  const [busy, setBusy] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const data = await fetchReferrals();
      setItems(data.items || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load referrals");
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

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!form.candidate_name.trim()) return;
    setBusy(true);
    try {
      await createReferral({
        candidate_name: form.candidate_name.trim(),
        candidate_email: form.candidate_email.trim(),
        opportunity_title: form.opportunity_title.trim(),
        opportunity_type: form.opportunity_type,
        note: form.note.trim(),
      });
      setForm({
        candidate_name: "",
        candidate_email: "",
        opportunity_title: "",
        opportunity_type: "internship",
        note: "",
      });
      await load();
      toast("Referral created");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not create the referral");
    } finally {
      setBusy(false);
    }
  }

  async function setStatus(referral: ReferralDto, status: string) {
    try {
      const updated = await updateReferral(referral.id, status);
      setItems((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not update the referral");
    }
  }

  async function copyCode(code: string) {
    try {
      await navigator.clipboard.writeText(code);
      toast("Referral code copied");
    } catch {
      toast(`Referral code: ${code}`);
    }
  }

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Referrals</h2>
          <p>Invite people you already trust and track them to hire.</p>
        </div>
        <span className="lbl">{items.length} referrals</span>
      </div>

      <div style={{ display: "grid", gap: 16 }}>
        <div className="panel">
          <div className="ph">
            <span className="lbl">Refer a candidate</span>
            <span className="lbl">Name required</span>
          </div>
          <form className="pb" onSubmit={create} style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 10 }}>
              <input
                className="input"
                placeholder="Candidate name"
                value={form.candidate_name}
                onChange={(e) => setForm({ ...form, candidate_name: e.target.value })}
              />
              <input
                className="input"
                type="email"
                placeholder="Email (optional)"
                value={form.candidate_email}
                onChange={(e) => setForm({ ...form, candidate_email: e.target.value })}
              />
              <input
                className="input"
                placeholder="Opportunity (optional)"
                value={form.opportunity_title}
                onChange={(e) => setForm({ ...form, opportunity_title: e.target.value })}
              />
              <select
                className="input"
                value={form.opportunity_type}
                onChange={(e) => setForm({ ...form, opportunity_type: e.target.value })}
              >
                <option value="internship">Internship</option>
                <option value="job">Job</option>
              </select>
            </div>
            <textarea
              className="input"
              style={{ height: 70, paddingTop: 10, paddingBottom: 10 }}
              placeholder="Why are you referring them? (optional)"
              value={form.note}
              onChange={(e) => setForm({ ...form, note: e.target.value })}
            />
            <div>
              <button
                className="btn btn-sm btn-blue"
                type="submit"
                disabled={busy || !form.candidate_name.trim()}
              >
                <Icon name="user-check" size={13} /> Create referral
              </button>
            </div>
          </form>
        </div>

        <div className="panel">
          <div className="ph">
            <span className="lbl">Referral pipeline</span>
            <span className="lbl">{items.filter((r) => r.status === "hired").length} hired</span>
          </div>
          {loading ? (
            <div className="pb" style={{ color: "var(--muted)" }}>Loading…</div>
          ) : error ? (
            <div className="pb" style={{ color: "var(--red)" }}>{error}</div>
          ) : items.length === 0 ? (
            <div className="pb" style={{ textAlign: "center", padding: "34px 20px" }}>
              <div style={{ fontSize: "var(--fs-lg)", fontWeight: 600 }}>No referrals yet</div>
              <div style={{ marginTop: 4, color: "var(--muted)" }}>
                Refer someone above and share their invite code.
              </div>
            </div>
          ) : (
            items.map((referral) => (
              <div
                key={referral.id}
                style={{
                  padding: "12px 14px",
                  borderTop: "1px solid var(--rule)",
                  display: "flex",
                  justifyContent: "space-between",
                  gap: 12,
                  flexWrap: "wrap",
                  alignItems: "center",
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600 }}>{referral.candidate_name}</div>
                  <div style={{ fontSize: "var(--fs-xs)", color: "var(--muted)", marginTop: 2 }}>
                    {[referral.opportunity_title, referral.candidate_email]
                      .filter(Boolean)
                      .join(" · ") || "General referral"}
                  </div>
                  {referral.note && (
                    <div style={{ fontSize: "var(--fs-sm)", color: "var(--ink-2)", marginTop: 4 }}>
                      {referral.note}
                    </div>
                  )}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => copyCode(referral.code)}
                    title="Copy referral code"
                  >
                    <Icon name="doc" size={12} /> {referral.code}
                  </button>
                  <select
                    className="input"
                    style={{ width: "auto", height: 34 }}
                    value={referral.status}
                    onChange={(e) => setStatus(referral, e.target.value)}
                  >
                    {STATUSES.map((status) => (
                      <option key={status} value={status}>
                        {status}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </>
  );
}
