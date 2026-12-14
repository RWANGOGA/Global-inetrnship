"use client";

// Career guidance for students and graduates: career paths for their course
// first, and for each path what they already have, what to learn, where to
// practise it, and where graduates of those courses actually ended up.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { isApiEnabled } from "../../../lib/api";
import { errorText, fetchCareerPath, fetchCareerPaths, type CareerPath, type CareerPathDetail } from "../../../lib/talent";

function PathCard({ p, onOpen }: { p: CareerPath; onOpen: () => void }) {
  return (
    <button type="button" className="panel" onClick={onOpen}
      style={{ textAlign: "left", cursor: "pointer", padding: 0, width: "100%", font: "inherit", color: "inherit" }}>
      <div className="ph">
        <span className="lbl">{p.courses.slice(0, 3).join(" · ") || "Any course"}</span>
        {p.for_you && <span className="tg green">Your course</span>}
      </div>
      <div className="pb">
        <h3 style={{ margin: 0, fontSize: "var(--fs-md)" }}>{p.title}</h3>
        <p className="tsub" style={{ margin: "6px 0 10px", fontSize: "var(--fs-sm)" }}>{p.summary}</p>
        <div className="doclist">
          {p.skills.slice(0, 5).map((s) => <span key={s} className="doc">{s}</span>)}
        </div>
      </div>
    </button>
  );
}

export function CareerGuidance() {
  const { role, toast } = useApp();
  const [paths, setPaths] = useState<CareerPath[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [open, setOpen] = useState<CareerPathDetail | null>(null);
  const [opening, setOpening] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setPaths(await fetchCareerPaths());
      setState("ready");
    } catch {
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled) void load();
  }, [load]);

  async function openPath(id: string) {
    setOpening(id);
    try {
      setOpen(await fetchCareerPath(id));
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      toast(errorText(e, "Could not open this guide."));
    } finally {
      setOpening(null);
    }
  }

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Career guidance</h2>
        <p>Where your course can lead, the skills each path needs, and where to start.</p>
      </div>
      {open && (
        <button type="button" className="btn btn-sm" onClick={() => setOpen(null)}>
          <Icon name="chevron-left" size={13} /> All career paths
        </button>
      )}
    </div>
  );

  if (!isApiEnabled) return <div>{header}<div className="catalog-state">Career guidance needs the BrighterWorks API.</div></div>;

  if (open) {
    const d = open;
    const total = d.skills.length || 1;
    return (
      <div>
        {header}
        <div className="panel" style={{ marginBottom: "18px" }}>
          <div className="ph">
            <span className="lbl">{d.courses.join(" · ") || "Any course"}</span>
            {d.for_you && <span className="tg green">Your course</span>}
          </div>
          <div className="pb">
            <h3 style={{ margin: 0, fontSize: "var(--fs-lg, 22px)" }}>{d.title}</h3>
            <p className="tsub" style={{ margin: "8px 0 0" }}>{d.summary}</p>
          </div>
        </div>

        <div className="kpis" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
          <div className="kpi"><b>{d.skills_have.length}/{d.skills.length}</b><span className="lbl">Skills you already have</span></div>
          <div className="kpi"><b>{d.placements.length + (role === "student" ? 0 : d.jobs.length)}</b><span className="lbl">Open {role === "student" ? "placements" : "opportunities"} on this path</span></div>
          <div className="kpi">
            <b>{d.graduate_insight ? `${d.graduate_insight.working_percent}%` : "—"}</b>
            <span className="lbl">{d.graduate_insight ? `Graduates working · ${d.graduate_insight.responses} answers` : "Graduate data coming soon"}</span>
          </div>
        </div>

        <div className="dgrid2" style={{ marginBottom: "18px" }}>
          <div className="panel">
            <div className="ph"><span className="lbl">Skills for this path</span><span className="lbl">{Math.round((100 * d.skills_have.length) / total)}% covered</span></div>
            <div className="pb">
              <div className="bar-track" style={{ height: "8px", marginBottom: "14px" }}>
                <div className="bar-fill" style={{ width: `${(100 * d.skills_have.length) / total}%` }} />
              </div>
              <div className="doclist">
                {d.skills_have.map((s) => <span key={s} className="tg green"><Icon name="check" size={10} /> {s}</span>)}
                {d.skills_missing.map((s) => <span key={s} className="doc">{s}</span>)}
              </div>
              {d.skills_missing.length > 0 && (
                <p className="tsub" style={{ fontSize: "var(--fs-xs)", margin: "10px 0 0" }}>
                  Grey skills are still to learn.{role === "student" ? <> Add skills you have from your <a href="#dashboard-student-skills">skills profile</a>.</> : null}
                </p>
              )}
            </div>
          </div>
          <div className="panel">
            <div className="ph"><span className="lbl">Roles and sectors</span></div>
            <div className="pb">
              <p style={{ margin: "0 0 6px", fontSize: "var(--fs-sm)" }}><b>Typical first jobs:</b> {d.roles.join(", ") || "—"}</p>
              <p style={{ margin: 0, fontSize: "var(--fs-sm)" }}><b>Where they work:</b> {d.sectors.join(", ") || "—"}</p>
              {d.graduate_insight && d.graduate_insight.top_sectors.length > 0 && (
                <p className="tsub" style={{ margin: "10px 0 0", fontSize: "var(--fs-xs)" }}>
                  From our graduate survey: graduates of these courses mostly work in {d.graduate_insight.top_sectors.join(", ")}.
                </p>
              )}
            </div>
          </div>
        </div>

        {d.steps.length > 0 && (
          <div className="panel" style={{ marginBottom: "18px" }}>
            <div className="ph"><span className="lbl">How to get there</span></div>
            <ol className="pb" style={{ margin: 0, paddingLeft: "36px", listStyle: "decimal", display: "grid", gap: "10px", fontSize: "var(--fs-sm)" }}>
              {d.steps.map((s, i) => <li key={i}>{s}</li>)}
            </ol>
          </div>
        )}

        <div className="dgrid2">
          <div className="panel">
            <div className="ph"><span className="lbl">Open placements on this path</span><span className="lbl">{d.placements.length}</span></div>
            {d.placements.length ? (
              <table className="dtable"><tbody>
                {d.placements.map((p) => (
                  <tr key={p.id}>
                    <td className="who"><b>{p.title}</b><span>{p.organisation}{p.closes_at ? ` · closes ${p.closes_at}` : ""}</span></td>
                    <td style={{ textAlign: "right" }}><a className="btn btn-sm btn-ghost" href={`#placement-${p.id}`}>View</a></td>
                  </tr>
                ))}
              </tbody></table>
            ) : <div className="pb tsub" style={{ fontSize: "var(--fs-sm)" }}>No open placements right now — check back soon.</div>}
            {role !== "student" && d.jobs.length > 0 && (
              <div className="pb" style={{ borderTop: "1px solid var(--rule)", fontSize: "var(--fs-sm)" }}>
                <b>Jobs:</b> {d.jobs.map((j) => j.title).join(", ")} · <a href="#dashboard-jobseeker-roles">See graduate roles</a>
              </div>
            )}
          </div>
          <div className="panel">
            <div className="ph"><span className="lbl">Learn the missing skills</span><span className="lbl">{d.learning.length}</span></div>
            {d.learning.length ? (
              <table className="dtable"><tbody>
                {d.learning.map((r) => (
                  <tr key={r.id}>
                    <td className="who"><b>{r.title}</b><span>{[r.skill, r.provider, r.duration].filter(Boolean).join(" · ")}</span></td>
                    <td style={{ textAlign: "right" }}>
                      <a className="btn btn-sm btn-ghost" href={r.url} target="_blank" rel="noopener noreferrer">Open</a>
                    </td>
                  </tr>
                ))}
              </tbody></table>
            ) : <div className="pb tsub" style={{ fontSize: "var(--fs-sm)" }}>No learning resources for these skills yet.{role === "student" ? <> See <a href="#dashboard-student-learning">Learning</a>.</> : null}</div>}
          </div>
        </div>
      </div>
    );
  }

  const mine = paths.filter((p) => p.for_you);
  const others = paths.filter((p) => !p.for_you);
  return (
    <div>
      {header}
      {state === "loading" && <div className="catalog-state">Loading…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">Could not load career guides. <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}
      {state === "ready" && paths.length === 0 && <div className="catalog-state">No career guides yet.</div>}
      {mine.length > 0 && (
        <>
          <p className="lbl" style={{ margin: "0 0 10px" }}>For your course</p>
          <div className="dgrid2" style={{ marginBottom: "22px" }}>
            {mine.map((p) => <PathCard key={p.id} p={p} onOpen={() => openPath(p.id)} />)}
          </div>
        </>
      )}
      {others.length > 0 && (
        <>
          <p className="lbl" style={{ margin: "0 0 10px" }}>{mine.length ? "Other paths" : "Career paths"}</p>
          <div className="dgrid2">
            {others.map((p) => <PathCard key={p.id} p={p} onOpen={() => openPath(p.id)} />)}
          </div>
        </>
      )}
      {opening && <div className="tsub" style={{ marginTop: "10px" }}>Opening…</div>}
    </div>
  );
}

export default CareerGuidance;
