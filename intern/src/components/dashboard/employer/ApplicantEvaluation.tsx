"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import {
  Offer,
  Recommendation,
  ScorecardList,
  TalentPool,
  VerifiedSkill,
  addPoolMember,
  createOffer,
  createPool,
  errorText,
  fetchCandidatePools,
  fetchOrgOffers,
  fetchPools,
  fetchScorecards,
  formatDate,
  removePoolMember,
  saveMyScorecard,
  withdrawOffer,
} from "../../../lib/talent";
import { OFFER_LABEL, OFFER_TONE } from "../common/OffersView";

const RECS: { key: Recommendation; label: string; tone: string }[] = [
  { key: "strong_yes", label: "Strong yes", tone: "var(--green)" },
  { key: "yes", label: "Yes", tone: "var(--green)" },
  { key: "no", label: "No", tone: "var(--red)" },
  { key: "strong_no", label: "Strong no", tone: "var(--red)" },
];
const VERDICT_TONE: Record<string, string> = {
  Advance: "green",
  "Lean advance": "green",
  Split: "gold",
  "Lean decline": "red",
  Decline: "red",
};
const CLOSED = ["hired", "rejected", "withdrawn"];

function plusDays(n: number) {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
}

export function ApplicantEvaluation({
  applicationId,
  candidateId,
  candidateName,
  postingTitle,
  stage,
  verifiedSkills,
  onChanged,
  startOffer = false,
}: {
  applicationId: string;
  candidateId: string;
  candidateName: string;
  postingTitle: string;
  stage: string;
  verifiedSkills: VerifiedSkill[];
  onChanged?: () => void;
  /** Open the offer form straight away (from "Make an offer"). */
  startOffer?: boolean;
}) {
  const { toast } = useApp();
  const [cards, setCards] = useState<ScorecardList | null>(null);
  const [ratings, setRatings] = useState<Record<string, number>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [rec, setRec] = useState<Recommendation | "">("");
  const [summary, setSummary] = useState("");
  const [saving, setSaving] = useState(false);
  const [offer, setOffer] = useState<Offer | null>(null);
  const [offerOpen, setOfferOpen] = useState(startOffer);
  const offerRef = React.useRef<HTMLDivElement | null>(null);
  React.useEffect(() => {
    if (startOffer) window.setTimeout(() => offerRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 300);
  }, [startOffer]);
  const [draft, setDraft] = useState({ role_title: postingTitle, compensation: "", start_date: "", expires_at: plusDays(7), location: "", message: "", terms: "" });
  const [offerBusy, setOfferBusy] = useState(false);
  const [offerError, setOfferError] = useState("");
  const [pools, setPools] = useState<TalentPool[]>([]);
  const [memberOf, setMemberOf] = useState<Set<string>>(new Set());
  const [newPool, setNewPool] = useState("");

  const load = useCallback(async () => {
    const [sc, offers, poolList, mine] = await Promise.allSettled([
      fetchScorecards(applicationId),
      fetchOrgOffers(),
      fetchPools(),
      fetchCandidatePools(candidateId),
    ]);
    if (sc.status === "fulfilled") {
      setCards(sc.value);
      const own = sc.value.items.find((c) => c.is_mine);
      if (own) {
        setRatings(Object.fromEntries(own.ratings.map((r) => [r.criterion, r.rating])));
        setNotes(Object.fromEntries(own.ratings.map((r) => [r.criterion, r.note])));
        setRec(own.recommendation);
        setSummary(own.summary);
      }
    }
    if (offers.status === "fulfilled") {
      const forApp = offers.value.items.filter((o) => o.application_id === applicationId);
      setOffer(forApp.find((o) => o.status === "sent" || o.status === "accepted") || forApp[0] || null);
    }
    if (poolList.status === "fulfilled") setPools(poolList.value.items);
    if (mine.status === "fulfilled") setMemberOf(new Set(mine.value.pool_ids));
  }, [applicationId, candidateId]);

  useEffect(() => {
    void load();
  }, [load]);

  const template = cards?.template || [];
  const rated = template.filter((c) => ratings[c]);
  const overall = rated.length ? rated.reduce((s, c) => s + ratings[c], 0) / rated.length : 0;
  const counts = cards?.summary.recommendations;
  const maxCount = useMemo(() => Math.max(1, ...Object.values(counts || { a: 0 })), [counts]);

  async function saveCard() {
    if (!rated.length || !rec) {
      toast("Rate at least one criterion and choose a recommendation");
      return;
    }
    setSaving(true);
    try {
      await saveMyScorecard(applicationId, {
        stage: stage || "screening",
        ratings: rated.map((c) => ({ criterion: c, rating: ratings[c], note: (notes[c] || "").trim() })),
        recommendation: rec,
        summary: summary.trim(),
      });
      toast("Scorecard saved");
      setCards(await fetchScorecards(applicationId));
    } catch (e) {
      toast(errorText(e, "Could not save the scorecard."));
    } finally {
      setSaving(false);
    }
  }

  async function sendOffer(e: React.FormEvent) {
    e.preventDefault();
    setOfferBusy(true);
    setOfferError("");
    try {
      const created = await createOffer({
        application_id: applicationId,
        role_title: draft.role_title,
        compensation: draft.compensation,
        start_date: draft.start_date,
        expires_at: draft.expires_at,
        location: draft.location,
        message: draft.message,
        terms: draft.terms.split("\n").map((t) => t.trim()).filter(Boolean),
      });
      setOffer(created);
      setOfferOpen(false);
      toast(`Offer sent to ${candidateName || "the candidate"}`);
      onChanged?.();
    } catch (err) {
      setOfferError(errorText(err, "Could not send the offer."));
    } finally {
      setOfferBusy(false);
    }
  }

  async function withdraw() {
    if (!offer) return;
    setOfferBusy(true);
    try {
      setOffer(await withdrawOffer(offer.id));
      toast("Offer withdrawn");
    } catch (e) {
      toast(errorText(e, "Could not withdraw the offer."));
    } finally {
      setOfferBusy(false);
    }
  }

  async function togglePool(pool: TalentPool) {
    const inPool = memberOf.has(pool.id);
    try {
      if (inPool) await removePoolMember(pool.id, candidateId);
      else await addPoolMember(pool.id, candidateId, "applicant");
      setMemberOf((prev) => {
        const next = new Set(prev);
        if (inPool) next.delete(pool.id);
        else next.add(pool.id);
        return next;
      });
      toast(inPool ? `Removed from ${pool.name}` : `Added to ${pool.name}`);
    } catch (e) {
      toast(errorText(e, "Could not update the pool."));
    }
  }

  async function addNewPool(e: React.FormEvent) {
    e.preventDefault();
    const name = newPool.trim();
    if (!name) return;
    try {
      const pool = await createPool(name, "");
      await addPoolMember(pool.id, candidateId, "applicant");
      setPools((p) => [...p, { ...pool, member_count: 1 }].sort((a, b) => a.name.localeCompare(b.name)));
      setMemberOf((prev) => new Set(prev).add(pool.id));
      setNewPool("");
      toast(`Created ${pool.name} and added ${candidateName || "candidate"}`);
    } catch (err) {
      toast(errorText(err, "Could not create the pool."));
    }
  }

  const closed = CLOSED.includes(stage);
  const canOffer = !closed && (!offer || !["sent", "accepted"].includes(offer.status));

  return (
    <div className="dsplit">
      <div className="tstack">
        <div className="panel">
          <div className="ph">
            <span className="lbl ink">Your scorecard</span>
            <span className="tsub">{rated.length ? `Overall ${overall.toFixed(1)} / 5` : "1 = weak · 5 = excellent"}</span>
          </div>
          <div className="pb tstack">
            {template.map((criterion) => (
              <div key={criterion} style={{ display: "grid", gap: "6px", paddingBottom: "10px", borderBottom: "1px solid var(--rule)" }}>
                <div className="trow" style={{ justifyContent: "space-between" }}>
                  <b style={{ fontSize: "var(--fs-md)", fontWeight: 600 }}>{criterion}</b>
                  <div className="rating" role="radiogroup" aria-label={criterion}>
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button
                        key={n}
                        type="button"
                        role="radio"
                        aria-checked={ratings[criterion] === n}
                        className={ratings[criterion] === n ? "on" : ""}
                        onClick={() => setRatings((r) => ({ ...r, [criterion]: r[criterion] === n ? 0 : n }))}
                      >
                        {n}
                      </button>
                    ))}
                  </div>
                </div>
                <input
                  className="input"
                  placeholder="Evidence (optional)"
                  value={notes[criterion] || ""}
                  maxLength={600}
                  onChange={(e) => setNotes((x) => ({ ...x, [criterion]: e.target.value }))}
                  style={{ height: "34px", fontSize: "var(--fs-sm)" }}
                />
              </div>
            ))}
            <div>
              <div className="lbl" style={{ marginBottom: "8px" }}>Recommendation</div>
              <div className="trow" style={{ gap: "6px" }}>
                {RECS.map((r) => (
                  <button
                    key={r.key}
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setRec(r.key)}
                    style={rec === r.key ? { background: r.tone, borderColor: r.tone, color: "#fff" } : undefined}
                    aria-pressed={rec === r.key}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="field">
              <label htmlFor="scSummary">Summary</label>
              <textarea id="scSummary" value={summary} maxLength={2000} onChange={(e) => setSummary(e.target.value)} placeholder="What stood out, and what would you probe next?" />
            </div>
            <div className="trow" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-sm btn-blue" disabled={saving} onClick={saveCard}>
                {saving ? "Saving…" : cards?.items.some((c) => c.is_mine) ? "Update scorecard" : "Save scorecard"}
              </button>
            </div>
          </div>
        </div>

        <div className="panel">
          <div className="ph">
            <span className="lbl ink">Team view · {cards?.summary.count || 0} scorecard{cards?.summary.count === 1 ? "" : "s"}</span>
            {cards?.summary.verdict && <span className={`tg ${VERDICT_TONE[cards.summary.verdict] || ""}`}>{cards.summary.verdict}</span>}
          </div>
          <div className="pb tstack">
            {!cards || cards.summary.count === 0 ? (
              <p className="muted">No scorecards yet. Each interviewer scores independently; the team view combines them.</p>
            ) : (
              <>
                <div className="bars">
                  {RECS.map((r) => (
                    <div className="bar-row" key={r.key}>
                      <span>{r.label}</span>
                      <div className="bar-track">
                        <div className="bar-fill" style={{ width: `${((counts?.[r.key] || 0) / maxCount) * 100}%`, background: r.tone }} />
                      </div>
                      <b>{counts?.[r.key] || 0}</b>
                    </div>
                  ))}
                </div>
                <div className="bars" style={{ borderTop: "1px solid var(--rule)", paddingTop: "12px" }}>
                  {Object.entries(cards.summary.criteria).map(([c, avg]) => (
                    <div className="bar-row" key={c}>
                      <span>{c}</span>
                      <div className="bar-track"><div className="bar-fill" style={{ width: `${(avg / 5) * 100}%` }} /></div>
                      <b>{avg.toFixed(1)}</b>
                    </div>
                  ))}
                </div>
                <div style={{ display: "grid", gap: "8px", borderTop: "1px solid var(--rule)", paddingTop: "12px" }}>
                  {cards.items.map((c) => (
                    <div key={c.id} style={{ display: "grid", gap: "2px" }}>
                      <div className="trow" style={{ justifyContent: "space-between" }}>
                        <b style={{ fontSize: "var(--fs-base)" }}>{c.reviewer_name}{c.is_mine ? " (you)" : ""}</b>
                        <span className="tsub mono">{c.overall.toFixed(1)} · {RECS.find((r) => r.key === c.recommendation)?.label}</span>
                      </div>
                      {c.summary && <span className="tsub" style={{ color: "var(--ink-2)" }}>{c.summary}</span>}
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="tstack">
        <div className="panel">
          <div className="ph"><span className="lbl ink">Verified skills</span><span className="tsub">From assessments</span></div>
          <div className="pb">
            {verifiedSkills.length === 0 ? (
              <p className="muted">No verified skills yet. Candidates earn badges by passing timed assessments.</p>
            ) : (
              <div className="skill-chips">
                {verifiedSkills.map((b) => (
                  <span key={b.skill} className="tg green" title={`Verified ${formatDate(b.verified_at)}`}>
                    <Icon name="shield-check" size={10} /> {b.skill} · {b.score}%
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="panel" ref={offerRef}>
          <div className="ph">
            <span className="lbl ink">Offer</span>
            {offer && <span className={`tg ${OFFER_TONE[offer.status]}`}>{OFFER_LABEL[offer.status]}</span>}
          </div>
          <div className="pb tstack">
            {offer && !offerOpen && (
              <div className="kv">
                <div><span className="lbl">Role</span><b>{offer.role_title}</b></div>
                <div><span className="lbl">Compensation</span><b>{offer.compensation || "—"}</b></div>
                <div><span className="lbl">Reply by</span><b>{formatDate(offer.expires_at)}</b></div>
                {offer.responded_at && <div><span className="lbl">Answered</span><b>{formatDate(offer.responded_at)}</b></div>}
              </div>
            )}
            {offer?.response_note && <div className="tnote">“{offer.response_note}”</div>}
            {offer?.status === "sent" && (
              <button type="button" className="btn btn-sm" disabled={offerBusy} onClick={withdraw}>Withdraw offer</button>
            )}
            {closed && !offer && <p className="muted">This application is closed.</p>}
            {canOffer && !offerOpen && (
              <button type="button" className="btn btn-sm btn-green" onClick={() => setOfferOpen(true)}>
                <Icon name="send" size={13} /> {offer ? "Make a new offer" : "Make an offer"}
              </button>
            )}
            {offerOpen && (
              <form className="form" onSubmit={sendOffer}>
                <div className="field">
                  <label htmlFor="ofRole">Role title</label>
                  <input id="ofRole" value={draft.role_title} maxLength={140} onChange={(e) => setDraft({ ...draft, role_title: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="ofPay">Compensation</label>
                  <input id="ofPay" value={draft.compensation} maxLength={140} placeholder="UGX 1,200,000 / month" onChange={(e) => setDraft({ ...draft, compensation: e.target.value })} />
                </div>
                <div className="row2">
                  <div className="field">
                    <label htmlFor="ofStart">Start date</label>
                    <input id="ofStart" type="date" min={plusDays(0)} value={draft.start_date} onChange={(e) => setDraft({ ...draft, start_date: e.target.value })} />
                  </div>
                  <div className="field">
                    <label htmlFor="ofExp">Reply by</label>
                    <input id="ofExp" type="date" required min={plusDays(0)} value={draft.expires_at} onChange={(e) => setDraft({ ...draft, expires_at: e.target.value })} />
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="ofLoc">Location</label>
                  <input id="ofLoc" value={draft.location} maxLength={140} placeholder="Kampala · hybrid" onChange={(e) => setDraft({ ...draft, location: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="ofMsg">Message</label>
                  <textarea id="ofMsg" value={draft.message} maxLength={4000} placeholder={`Hi ${candidateName || "there"}, we'd love you to join us…`} onChange={(e) => setDraft({ ...draft, message: e.target.value })} />
                </div>
                <div className="field">
                  <label htmlFor="ofTerms">Terms (one per line)</label>
                  <textarea id="ofTerms" value={draft.terms} placeholder={"12 weeks, Monday–Friday\nNamed mentor\nLaptop provided"} onChange={(e) => setDraft({ ...draft, terms: e.target.value })} />
                </div>
                {offerError && <div className="tnote err" role="alert">{offerError}</div>}
                <div className="trow" style={{ justifyContent: "flex-end" }}>
                  <button type="button" className="btn btn-sm btn-ghost" onClick={() => setOfferOpen(false)}>Cancel</button>
                  <button type="submit" className="btn btn-sm btn-green" disabled={offerBusy}>{offerBusy ? "Sending…" : "Send offer"}</button>
                </div>
                <p className="tsub">The candidate is notified and can accept or decline from their dashboard. Sending moves the application to Offer.</p>
              </form>
            )}
          </div>
        </div>

        <div className="panel">
          <div className="ph"><span className="lbl ink">Talent pools</span><span className="tsub">{memberOf.size} of {pools.length}</span></div>
          <div className="pb tstack">
            {pools.length === 0 && <p className="muted">Keep strong candidates for future roles — create your first pool.</p>}
            {pools.length > 0 && (
              <div className="checks">
                {pools.map((p) => (
                  <label key={p.id}>
                    <input type="checkbox" checked={memberOf.has(p.id)} onChange={() => togglePool(p)} /> {p.name}
                  </label>
                ))}
              </div>
            )}
            <form className="trow" onSubmit={addNewPool}>
              <input className="input" style={{ flex: 1 }} value={newPool} maxLength={80} placeholder="New pool, e.g. Design 2027" onChange={(e) => setNewPool(e.target.value)} />
              <button type="submit" className="btn btn-sm" disabled={!newPool.trim()}><Icon name="plus" size={13} /> Add</button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
