"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { fetchOrganizationInternships, fetchOrganizationJobs } from "../../../lib/api";
import {
  Referral,
  ReferralDraft,
  ReferralStatus,
  TalentPool,
  addPoolMember,
  createReferral,
  errorText,
  fetchPools,
  fetchReferrals,
  formatDate,
  updateReferral,
} from "../../../lib/talent";

const STATUSES: ReferralStatus[] = ["submitted", "reviewing", "interviewing", "hired", "declined"];
const STATUS_LABEL: Record<ReferralStatus, string> = {
  submitted: "New",
  reviewing: "Reviewing",
  interviewing: "Interviewing",
  hired: "Hired",
  declined: "Not a fit",
};
const STATUS_TONE: Record<ReferralStatus, string> = {
  submitted: "blue",
  reviewing: "gold",
  interviewing: "purple",
  hired: "green",
  declined: "red",
};
const EMPTY: ReferralDraft = { candidate_name: "", candidate_email: "", posting_type: "", posting_id: "", relationship: "", note: "" };

export function EmployerReferrals() {
  const { session, toast, isApiEnabled } = useApp();
  const [items, setItems] = useState<Referral[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<"all" | ReferralStatus>("all");
  const [draft, setDraft] = useState<ReferralDraft>(EMPTY);
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const [postings, setPostings] = useState<{ key: string; type: "internship" | "job"; id: string; title: string }[]>([]);
  const [pools, setPools] = useState<TalentPool[]>([]);

  const load = useCallback(async () => {
    setState("loading");
    try {
      const data = await fetchReferrals();
      setItems(data.items);
      setCounts(data.counts);
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Could not load referrals."));
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (!isApiEnabled || session?.role !== "employer") return;
    void load();
    Promise.allSettled([fetchOrganizationInternships(), fetchOrganizationJobs(), fetchPools()]).then(([p, j, pl]) => {
      const list: { key: string; type: "internship" | "job"; id: string; title: string }[] = [];
      if (p.status === "fulfilled") p.value.forEach((x) => list.push({ key: `internship:${x.id}`, type: "internship", id: x.id, title: x.title }));
      if (j.status === "fulfilled") j.value.forEach((x) => list.push({ key: `job:${x.id}`, type: "job", id: x.id, title: x.title }));
      setPostings(list);
      if (pl.status === "fulfilled") setPools(pl.value.items);
    });
  }, [isApiEnabled, session, load]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setFormError("");
    if (!draft.candidate_name.trim() || !draft.candidate_email.trim()) {
      setFormError("Add the person's name and email.");
      return;
    }
    setSaving(true);
    try {
      const created = await createReferral(draft);
      setItems((list) => [created, ...list]);
      setCounts((c) => ({ ...c, submitted: (c.submitted || 0) + 1 }));
      setDraft(EMPTY);
      toast(created.candidate_on_platform ? `Referred ${created.candidate_name} — they've been notified` : `Referred ${created.candidate_name}`);
    } catch (err) {
      setFormError(errorText(err, "Could not save the referral."));
    } finally {
      setSaving(false);
    }
  }

  async function setStatus(ref: Referral, status: ReferralStatus) {
    try {
      const updated = await updateReferral(ref.id, status);
      setItems((list) => list.map((r) => (r.id === updated.id ? updated : r)));
      setCounts((c) => ({ ...c, [ref.status]: Math.max(0, (c[ref.status] || 0) - 1), [status]: (c[status] || 0) + 1 }));
      toast(`${ref.candidate_name}: ${STATUS_LABEL[status]}`);
    } catch (err) {
      toast(errorText(err, "Could not update the referral."));
    }
  }

  async function pool(ref: Referral, poolId: string) {
    if (!ref.candidate_id || !poolId) return;
    try {
      await addPoolMember(poolId, ref.candidate_id, "referral", `Referred by ${ref.referrer_name}`);
      toast(`Added ${ref.candidate_name} to ${pools.find((p) => p.id === poolId)?.name || "pool"}`);
    } catch (err) {
      toast(errorText(err, "Could not add to the pool."));
    }
  }

  const visible = useMemo(() => (filter === "all" ? items : items.filter((r) => r.status === filter)), [items, filter]);
  const total = STATUSES.reduce((s, k) => s + (counts[k] || 0), 0);
  const hireRate = total ? Math.round(((counts.hired || 0) / total) * 100) : null;

  if (!isApiEnabled) {
    return (
      <div>
        <div className="dpane-h"><div><h2>Referrals</h2><p>Let your team refer people they trust.</p></div></div>
        <div className="catalog-state">Referrals need the BrighterWorks API. Connect the backend to use them.</div>
      </div>
    );
  }

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Referrals</h2>
          <p>Your team refers people they trust; you track each one from first look to hire.</p>
        </div>
      </div>

      <div className="kpis">
        <div className="kpi"><b>{total}</b><span className="lbl">Referrals</span></div>
        <div className="kpi"><b>{(counts.submitted || 0) + (counts.reviewing || 0)}</b><span className="lbl">To review</span></div>
        <div className="kpi"><b>{counts.interviewing || 0}</b><span className="lbl">Interviewing</span></div>
        <div className="kpi"><b>{hireRate === null ? "—" : `${hireRate}%`}</b><span className="lbl">Hired from referrals</span></div>
      </div>

      <div className="dsplit trail">
        <div className="tstack">
          <div className="otabs" role="tablist" style={{ marginBottom: 0 }}>
            <button type="button" role="tab" aria-selected={filter === "all"} className={`otab ${filter === "all" ? "on" : ""}`} onClick={() => setFilter("all")}>All ({total})</button>
            {STATUSES.map((s) => (
              <button key={s} type="button" role="tab" aria-selected={filter === s} className={`otab ${filter === s ? "on" : ""}`} onClick={() => setFilter(s)}>
                {STATUS_LABEL[s]} ({counts[s] || 0})
              </button>
            ))}
          </div>

          <div className="panel">
            {state === "loading" && <div className="pb muted" style={{ padding: "40px", textAlign: "center" }}>Loading referrals…</div>}
            {state === "error" && (
              <div className="pb" style={{ padding: "40px", textAlign: "center", color: "var(--red)" }}>
                {error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button>
              </div>
            )}
            {state === "ready" && visible.length === 0 && (
              <div className="pb" style={{ padding: "40px", textAlign: "center" }}>
                <p className="muted">{items.length ? "No referrals with this status." : "No referrals yet. Use the form to refer someone you'd vouch for."}</p>
              </div>
            )}
            {state === "ready" && visible.length > 0 && (
              <div style={{ overflowX: "auto" }}>
                <table className="dtable" style={{ width: "100%", borderCollapse: "collapse" }}>
                  <thead>
                    <tr>
                      <th>Candidate</th>
                      <th>For</th>
                      <th>Referred by</th>
                      <th>Status</th>
                      <th className="act" />
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((r) => (
                      <tr key={r.id}>
                        <td className="who">
                          <b>{r.candidate_name}</b>
                          <span>{r.candidate_email}</span>
                          {r.candidate_on_platform && <div style={{ marginTop: "4px" }}><span className="tg green">On BrighterWorks</span></div>}
                        </td>
                        <td className="who">
                          <b style={{ fontWeight: 500 }}>{r.posting_title || "General"}</b>
                          <span>{r.relationship || (r.posting_type ? (r.posting_type === "job" ? "Job" : "Internship") : "Any role")}</span>
                        </td>
                        <td className="who">
                          <b style={{ fontWeight: 500 }}>{r.referrer_name}</b>
                          <span>{formatDate(r.created_at)}</span>
                          {r.note && <span style={{ display: "block", marginTop: "2px", maxWidth: "240px" }}>“{r.note}”</span>}
                        </td>
                        <td>
                          <select
                            className="input"
                            value={r.status}
                            onChange={(e) => setStatus(r, e.target.value as ReferralStatus)}
                            aria-label={`Status for ${r.candidate_name}`}
                            style={{ height: "32px", fontSize: "var(--fs-sm)", borderColor: `var(--${STATUS_TONE[r.status] === "purple" ? "purple" : STATUS_TONE[r.status]})` }}
                          >
                            {STATUSES.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
                          </select>
                        </td>
                        <td className="act">
                          {r.candidate_id && pools.length > 0 && (
                            <select
                              className="input"
                              value=""
                              onChange={(e) => pool(r, e.target.value)}
                              aria-label={`Add ${r.candidate_name} to a talent pool`}
                              style={{ height: "32px", fontSize: "var(--fs-sm)", maxWidth: "150px" }}
                            >
                              <option value="">Add to pool…</option>
                              {pools.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                            </select>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        <form className="panel" onSubmit={submit}>
          <div className="ph"><span className="lbl ink">Refer someone</span><Icon name="user-check" size={14} /></div>
          <div className="pb form">
            <div className="field">
              <label htmlFor="rfName">Full name</label>
              <input id="rfName" value={draft.candidate_name} maxLength={120} placeholder="Grace Achieng" onChange={(e) => setDraft({ ...draft, candidate_name: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="rfEmail">Email</label>
              <input id="rfEmail" type="email" value={draft.candidate_email} maxLength={200} placeholder="grace@example.com" onChange={(e) => setDraft({ ...draft, candidate_email: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="rfPost">Role</label>
              <select
                id="rfPost"
                value={draft.posting_id ? `${draft.posting_type}:${draft.posting_id}` : ""}
                onChange={(e) => {
                  const hit = postings.find((p) => p.key === e.target.value);
                  setDraft({ ...draft, posting_type: hit ? hit.type : "", posting_id: hit ? hit.id : "" });
                }}
              >
                <option value="">Any suitable role</option>
                {postings.map((p) => <option key={p.key} value={p.key}>{p.title} · {p.type === "job" ? "Job" : "Internship"}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="rfRel">How you know them</label>
              <input id="rfRel" value={draft.relationship} maxLength={120} placeholder="Former classmate, supervised their project…" onChange={(e) => setDraft({ ...draft, relationship: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor="rfNote">Why they'd be great</label>
              <textarea id="rfNote" value={draft.note} maxLength={1500} placeholder="Shipped a dashboard used by 3 offices; clear writer." onChange={(e) => setDraft({ ...draft, note: e.target.value })} />
            </div>
            {formError && <div className="tnote err" role="alert">{formError}</div>}
            <button type="submit" className="btn btn-sm btn-blue" disabled={saving}>
              <Icon name="send" size={13} /> {saving ? "Saving…" : "Submit referral"}
            </button>
            <p className="tsub">If they already have a BrighterWorks account, they're notified and linked automatically.</p>
          </div>
        </form>
      </div>
    </div>
  );
}
