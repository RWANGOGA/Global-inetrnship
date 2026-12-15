"use client";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useApp } from "../../../context/AppContext";
import {
  ApiError,
  ApplicantRow,
  EmployerPosting,
  exportOrgJobApplicantsCsv,
  exportOrgPlacementApplicantsCsv,
  fetchApplicantRows,
  fetchEmployerPostings,
  isApiEnabled,
  toggleInternshipApplicationShortlist,
  toggleJobApplicationShortlist,
  transitionApplication,
} from "../../../lib/api";
import { Icon, IconName } from "../../icons/Icons";
import { ApplicantDetailView } from "./ApplicantDetailView";
import { BOARD_STAGES, MOVE_LABEL, STAGE_LABEL, STAGE_TAG, employerMoves, initials, shortDate } from "./stages";

type Tab = "internship" | "job" | "shortlisted";
type View = "list" | "board";

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function Empty({ icon, title, text, action }: { icon: IconName; title: string; text: string; action?: React.ReactNode }) {
  return (
    <div style={{ textAlign: "center", padding: "48px 24px", color: "var(--muted)" }}>
      <div style={{ opacity: 0.3, marginBottom: 12 }}><Icon name={icon} size={40} /></div>
      <h3 style={{ fontWeight: 700, fontSize: 16, color: "var(--ink)", marginBottom: 6 }}>{title}</h3>
      <p style={{ fontSize: 13, maxWidth: 340, margin: "0 auto" }}>{text}</p>
      {action && <div style={{ marginTop: 16 }}>{action}</div>}
    </div>
  );
}

function Fit({ value }: { value: number | null }) {
  if (value === null || value === undefined) return <span style={{ color: "var(--faint)" }}>—</span>;
  const cls = value >= 70 ? "" : value >= 40 ? "mid" : "low";
  return (
    <span className={`ap-fit ${cls}`} title="Skills, course and grade match">
      <i><s style={{ width: `${Math.max(4, Math.min(100, value))}%` }} /></i>
      {value}%
    </span>
  );
}

function Signals({ r }: { r: ApplicantRow }) {
  const ai = r.ai_interview;
  return (
    <div className="ap-flags">
      <span className="tg" title="Documents attached"><Icon name="doc" size={10} /> {r.documents}</span>
      {r.has_cv && <span className="tg" title="CV attached">CV</span>}
      {ai && (
        <span
          className={`tg ${ai.decision ? (ai.decision === "reject" ? "red" : ai.decision === "hold" ? "gold" : "green") : ai.score !== null ? "gold" : "blue"}`}
          title="AI interview"
        >
          <Icon name="mic" size={10} /> {ai.decision ? ({ advance: "Moved forward", hold: "On hold", reject: "Not selected" } as Record<string, string>)[ai.decision] : ai.score !== null ? `AI ${ai.score}/10 · decide` : ai.status === "completed" ? "Scoring" : ai.status === "in_progress" ? "In progress" : "Invited"}
        </span>
      )}
      {r.requirements_flag && <span className="tg red" title={`No longer meets: ${r.requirements_flag}`}><Icon name="alert-triangle" size={10} /> Rules changed</span>}
    </div>
  );
}

export function EmployerApplicants() {
  const { session, dashGo, toast } = useApp();
  const [postings, setPostings] = useState<EmployerPosting[]>([]);
  const [tab, setTab] = useState<Tab>("internship");
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [rows, setRows] = useState<ApplicantRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [rowsLoading, setRowsLoading] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState<View>("list");
  const [stageFilter, setStageFilter] = useState<string>("all");
  const [query, setQuery] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [openOffer, setOpenOffer] = useState(false);
  const openApplicant = (id: string, offer = false) => { setOpenOffer(offer); setOpenId(id); };
  const [busy, setBusy] = useState<string | null>(null);
  const [dragId, setDragId] = useState<string | null>(null);
  const [overCol, setOverCol] = useState<string | null>(null);

  const enabled = isApiEnabled && session?.role === "employer";
  const ofKind = useMemo(() => postings.filter((p) => p.kind === tab), [postings, tab]);
  const postingId = tab === "shortlisted" ? "" : picked[tab] || ofKind[0]?.id || "";
  const posting = postings.find((p) => p.id === postingId);

  const loadPostings = useCallback(async () => {
    try {
      setPostings(await fetchEmployerPostings());
      setError("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load your postings");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadRows = useCallback(async () => {
    if (tab !== "shortlisted" && !postingId) {
      setRows([]);
      return;
    }
    setRowsLoading(true);
    try {
      setRows(await fetchApplicantRows(tab, postingId || undefined));
    } catch (e) {
      setRows([]);
      toast(e instanceof Error ? e.message : "Could not load applicants");
    } finally {
      setRowsLoading(false);
    }
  }, [tab, postingId, toast]);

  useEffect(() => {
    if (!enabled) {
      setLoading(false);
      return;
    }
    loadPostings();
  }, [enabled, loadPostings]);

  useEffect(() => {
    if (enabled && !loading) loadRows();
  }, [enabled, loading, loadRows]);

  useEffect(() => {
    setStageFilter("all");
    setQuery("");
  }, [tab, postingId]);

  const refresh = () => {
    loadRows();
    loadPostings();
  };

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    rows.forEach((r) => { c[r.stage] = (c[r.stage] || 0) + 1; });
    return c;
  }, [rows]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return rows.filter((r) =>
      (stageFilter === "all" || r.stage === stageFilter) &&
      (!q || [r.name, r.email, r.course, r.university, r.posting_title].some((v) => (v || "").toLowerCase().includes(q)))
    );
  }, [rows, stageFilter, query]);

  const totals = useMemo(() => {
    const t = { internship: 0, job: 0, shortlisted: 0, fresh: 0 };
    postings.forEach((p) => {
      t[p.kind] += p.total;
      t.shortlisted += p.shortlisted;
      t.fresh += p.by_stage.applied || 0;
    });
    return t;
  }, [postings]);

  async function move(r: ApplicantRow, stage: string) {
    // An offer is a real document the candidate answers — open the offer form.
    if (stage === "offer" && r.next_stages.includes("offer")) { openApplicant(r.id, true); return; }
    if (stage === "hired" && r.next_stages.includes("hired") &&
        !window.confirm(`Record ${r.name} as hired? Use this when they accepted outside the platform — any open offer is marked accepted.`)) return;
    if (!r.next_stages.includes(stage)) {
      toast(`${r.name} can't go from ${STAGE_LABEL[r.stage]} to ${STAGE_LABEL[stage]}`);
      return;
    }
    setBusy(r.id);
    try {
      await transitionApplication(r.id, stage, "");
      toast(`${r.name} → ${STAGE_LABEL[stage]}`);
      refresh();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not move this applicant");
    } finally {
      setBusy(null);
    }
  }

  async function toggleStar(r: ApplicantRow) {
    setBusy(r.id);
    try {
      if (r.kind === "internship") await toggleInternshipApplicationShortlist(r.id);
      else await toggleJobApplicationShortlist(r.id);
      toast(r.shortlisted ? "Removed from shortlist" : "Added to shortlist");
      refresh();
    } catch {
      toast("Could not update the shortlist");
    } finally {
      setBusy(null);
    }
  }

  async function exportCsv() {
    if (!posting) return;
    try {
      const blob = posting.kind === "internship"
        ? await exportOrgPlacementApplicantsCsv(posting.id)
        : await exportOrgJobApplicantsCsv(posting.id);
      downloadBlob(blob, `${posting.title.replace(/[^\w]+/g, "_")}_applicants.csv`);
    } catch {
      toast("Could not export applicants");
    }
  }

  // ---- Detail view replaces the list, with a way back.
  if (openId) {
    return (
      <>
        <button type="button" className="ap-back" onClick={() => { setOpenId(null); refresh(); }}>
          <Icon name="chevron-left" size={14} /> All applicants{posting && tab !== "shortlisted" ? ` · ${posting.title}` : ""}
        </button>
        <ApplicantDetailView applicationId={openId} initialTab={openOffer ? "evaluation" : "overview"} startOffer={openOffer}
          onClose={() => { setOpenId(null); setOpenOffer(false); refresh(); }} />
      </>
    );
  }

  if (!enabled) {
    return <Empty icon="lock" title="Employers only" text="Sign in with an employer account to review applicants." />;
  }

  const quickNext = (r: ApplicantRow) => employerMoves(r.next_stages).find((s) => s !== "rejected");

  const table = (
    <div style={{ overflowX: "auto" }}>
      <table className="dtable ap-table">
        <thead>
          <tr>
            <th>Candidate</th>
            <th className="hide-sm">Applied</th>
            <th>Stage</th>
            <th className="hide-sm">Fit</th>
            <th className="hide-sm">Signals</th>
            <th style={{ textAlign: "right" }}>Actions</th>
          </tr>
        </thead>
        <tbody>
          {visible.map((r) => {
            const next = quickNext(r);
            return (
              <tr key={r.id} className="click" onClick={() => openApplicant(r.id)}>
                <td>
                  <div className="ap-who">
                    <span className="ap-av">{initials(r.name)}</span>
                    <div style={{ minWidth: 0 }}>
                      <b>{r.name}</b>
                      <span>
                        {tab === "shortlisted" ? `${r.posting_title} · ` : ""}
                        {[r.course, r.cgpa ? `CGPA ${r.cgpa.toFixed(2)}` : ""].filter(Boolean).join(" · ") || r.email}
                      </span>
                    </div>
                  </div>
                </td>
                <td className="hide-sm num">{shortDate(r.created_at)}</td>
                <td><span className={STAGE_TAG[r.stage] || "tg"}>{STAGE_LABEL[r.stage] || r.stage_label}</span></td>
                <td className="hide-sm"><Fit value={r.fit} /></td>
                <td className="hide-sm"><Signals r={r} /></td>
                <td onClick={(e) => e.stopPropagation()}>
                  <div className="acts">
                    {next && (
                      <button type="button" className="btn btn-sm" disabled={busy === r.id} onClick={() => move(r, next)}>
                        {next === "offer" ? "Make an offer" : MOVE_LABEL[next]}
                      </button>
                    )}
                    {(r.shortlisted || next !== "shortlist") && <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      disabled={busy === r.id}
                      title={r.shortlisted ? "Remove from shortlist" : "Add to shortlist"}
                      aria-label={r.shortlisted ? "Remove from shortlist" : "Add to shortlist"}
                      onClick={() => toggleStar(r)}
                    >
                      <Icon name={r.shortlisted ? "check" : "plus"} size={12} /> {r.shortlisted ? "On shortlist" : "Shortlist"}
                    </button>}
                    <button type="button" className="btn btn-sm btn-blue" onClick={() => openApplicant(r.id)}>
                      Open <Icon name="arrow" size={12} />
                    </button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );

  const board = (
    <div className="ap-board">
      {BOARD_STAGES.map((stage) => {
        const cards = visible.filter((r) => r.stage === stage);
        return (
          <div
            key={stage}
            className={`ap-col ${overCol === stage ? "over" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setOverCol(stage); }}
            onDragLeave={() => setOverCol(null)}
            onDrop={(e) => {
              e.preventDefault();
              setOverCol(null);
              const r = rows.find((x) => x.id === dragId);
              setDragId(null);
              if (r && r.stage !== stage) move(r, stage);
            }}
          >
            <h4>{STAGE_LABEL[stage]} <span>{cards.length}</span></h4>
            <div className="cards">
              {cards.length === 0 && <div className="ap-empty">Drop here</div>}
              {cards.map((r) => (
                <div
                  key={r.id}
                  className="ap-card"
                  draggable
                  onDragStart={() => setDragId(r.id)}
                  onClick={() => openApplicant(r.id)}
                >
                  <div className="ap-who">
                    <span className="ap-av">{initials(r.name)}</span>
                    <div style={{ minWidth: 0 }}>
                      <b>{r.name}</b>
                      <span>{r.course || r.email}</span>
                    </div>
                  </div>
                  <Signals r={r} />
                  <div className="meta">
                    <span>{shortDate(r.created_at)}</span>
                    <Fit value={r.fit} />
                  </div>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Applicants</h2>
          <p>
            {totals.internship + totals.job} applicants across {postings.length} posting{postings.length === 1 ? "" : "s"}
            {totals.fresh > 0 ? ` · ${totals.fresh} new to review` : ""}
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          {posting && tab !== "shortlisted" && (
            <button type="button" className="btn btn-sm btn-ghost" onClick={exportCsv}>
              <Icon name="download" size={13} /> Export CSV
            </button>
          )}
          <div className="ap-toggle" role="group" aria-label="Layout">
            <button type="button" className={view === "list" ? "on" : ""} onClick={() => setView("list")}>
              <Icon name="menu" size={12} /> List
            </button>
            <button type="button" className={view === "board" ? "on" : ""} onClick={() => setView("board")}>
              <Icon name="inbox" size={12} /> Board
            </button>
          </div>
        </div>
      </div>

      <div className="seg">
        <button type="button" className={tab === "internship" ? "on" : ""} onClick={() => setTab("internship")}>
          <Icon name="brief" size={14} /> Placements <span className="n">{totals.internship}</span>
        </button>
        <button type="button" className={tab === "job" ? "on" : ""} onClick={() => setTab("job")}>
          <Icon name="bldg" size={14} /> Jobs <span className="n">{totals.job}</span>
        </button>
        <button type="button" className={tab === "shortlisted" ? "on" : ""} onClick={() => setTab("shortlisted")}>
          <Icon name="user-check" size={14} /> Shortlisted <span className="n">{totals.shortlisted}</span>
        </button>
      </div>

      {error && <div className="tnote warn" role="alert" style={{ marginBottom: 14 }}>{error}</div>}

      {loading ? (
        <Empty icon="spinner" title="Loading applicants…" text="" />
      ) : tab !== "shortlisted" && ofKind.length === 0 ? (
        <div className="panel">
          <Empty
            icon="brief"
            title={`No ${tab === "internship" ? "placements" : "jobs"} yet`}
            text={`Post a ${tab === "internship" ? "placement" : "job"}; applicants will show up here.`}
            action={
              <button type="button" className="btn btn-blue" onClick={() => dashGo(tab === "internship" ? "placements" : "jobs")}>
                <Icon name="plus" size={13} /> Post a {tab === "internship" ? "placement" : "job"}
              </button>
            }
          />
        </div>
      ) : (
        <>
          <div className="ap-bar">
            {tab !== "shortlisted" && (
              <select
                aria-label={tab === "internship" ? "Placement" : "Job"}
                value={postingId}
                onChange={(e) => setPicked((p) => ({ ...p, [tab]: e.target.value }))}
              >
                {ofKind.map((p) => {
                  const fresh = p.by_stage.applied || 0;
                  const state = p.review_status === "pending_review" ? " · waiting for approval" : p.status === "Closed" ? " · closed" : "";
                  return (
                    <option key={p.id} value={p.id}>
                      {p.title} — {p.total} applicant{p.total === 1 ? "" : "s"}{fresh ? `, ${fresh} new` : ""}{state}
                    </option>
                  );
                })}
              </select>
            )}
            <input
              type="search"
              placeholder="Search name, email, course…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search applicants"
            />
          </div>

          {view === "list" && rows.length > 0 && (
            <div className="ap-chips">
              <button type="button" className={`ap-chip ${stageFilter === "all" ? "on" : ""}`} onClick={() => setStageFilter("all")}>
                All <b>{rows.length}</b>
              </button>
              {BOARD_STAGES.filter((s) => counts[s]).map((s) => (
                <button key={s} type="button" className={`ap-chip ${stageFilter === s ? "on" : ""}`} onClick={() => setStageFilter(s)}>
                  {STAGE_LABEL[s]} <b>{counts[s]}</b>
                </button>
              ))}
              {counts.withdrawn ? (
                <button type="button" className={`ap-chip ${stageFilter === "withdrawn" ? "on" : ""}`} onClick={() => setStageFilter("withdrawn")}>
                  Withdrawn <b>{counts.withdrawn}</b>
                </button>
              ) : null}
            </div>
          )}

          {rowsLoading && rows.length === 0 ? (
            <div className="panel"><Empty icon="spinner" title="Loading…" text="" /></div>
          ) : rows.length === 0 ? (
            <div className="panel">
              <Empty
                icon={tab === "shortlisted" ? "user-check" : "user"}
                title={tab === "shortlisted" ? "Nobody shortlisted yet" : "No applicants yet"}
                text={
                  tab === "shortlisted"
                    ? "Use the + button on an applicant to keep them here."
                    : posting?.review_status === "pending_review"
                    ? "This posting is waiting for admin approval. Students can apply once it is approved."
                    : "When candidates apply, they will appear here."
                }
              />
            </div>
          ) : view === "board" ? (
            board
          ) : visible.length === 0 ? (
            <div className="panel"><Empty icon="search" title="No matches" text="Try another name or stage." /></div>
          ) : (
            <div className="panel">{table}</div>
          )}
        </>
      )}
    </>
  );
}
