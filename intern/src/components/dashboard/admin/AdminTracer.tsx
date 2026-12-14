"use client";

// Graduate tracer studies: the placement office surveys a graduating cohort
// (years + courses) and sees where they ended up. Answers are reported in
// totals only; small course groups are hidden so nobody can be picked out.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { NotesPanel } from "../NotesPanel";
import { isApiEnabled } from "../../../lib/api";
import {
  createTracerStudy,
  downloadTracerCsv,
  errorText,
  fetchTracerMeta,
  fetchTracerResults,
  fetchTracerStudies,
  remindTracerStudy,
  updateTracerStudy,
  type TracerCount,
  type TracerMeta,
  type TracerResults,
  type TracerStudy,
} from "../../../lib/talent";

const EMPTY = { title: "", description: "", closes_at: "", years: [] as string[], courses: [] as string[] };
const STATUS_TONE: Record<string, string> = { draft: "", open: "green", closed: "gold" };

function cohort(s: Pick<TracerStudy, "graduation_years" | "courses">): string {
  const years = s.graduation_years.length ? `Class of ${s.graduation_years.join(", ")}` : "All graduation years";
  const courses = s.courses.length ? s.courses.join(", ") : "all courses";
  return `${years} · ${courses}`;
}

function Bars({ items, empty = "No answers yet." }: { items: TracerCount[]; empty?: string }) {
  if (!items.length) return <div className="tsub" style={{ fontSize: "var(--fs-sm)" }}>{empty}</div>;
  return (
    <div style={{ display: "grid", gap: "10px" }}>
      {items.map((i) => (
        <div key={i.key} className="bar-row" style={{ gridTemplateColumns: "minmax(120px, 200px) 1fr 70px" }}>
          <span>{i.label}</span>
          <div className="bar-track"><div className="bar-fill" style={{ width: `${i.percent}%` }} /></div>
          <span style={{ textAlign: "right" }}>{i.count} · {i.percent}%</span>
        </div>
      ))}
    </div>
  );
}

function Checks({ options, value, onChange, idPrefix }: { options: string[]; value: string[]; onChange: (v: string[]) => void; idPrefix: string }) {
  return (
    <div className="checks">
      {options.map((o) => (
        <label key={o} htmlFor={`${idPrefix}-${o}`}>
          <input id={`${idPrefix}-${o}`} type="checkbox" checked={value.includes(o)}
            onChange={() => onChange(value.includes(o) ? value.filter((x) => x !== o) : [...value, o])} />
          {o}
        </label>
      ))}
    </div>
  );
}

export function AdminTracer() {
  const { toast, openModal, closeModal } = useApp();
  const [studies, setStudies] = useState<TracerStudy[]>([]);
  const [meta, setMeta] = useState<TracerMeta | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [results, setResults] = useState<TracerResults | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, m] = await Promise.all([fetchTracerStudies(), fetchTracerMeta()]);
      setStudies(list);
      setMeta(m);
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Unable to load tracer studies."));
      setState("error");
    }
  }, []);

  const loadResults = useCallback(async (id: string) => {
    try {
      setResults(await fetchTracerResults(id));
    } catch (e) {
      toast(errorText(e, "Could not load the results."));
    }
  }, [toast]);

  useEffect(() => {
    if (isApiEnabled) void load();
  }, [load]);

  useEffect(() => {
    if (selected) void loadResults(selected);
    else setResults(null);
  }, [selected, loadResults]);

  async function create(openNow: boolean) {
    if (form.title.trim().length < 3) {
      setFormError("Give the study a title, e.g. “Class of 2025 — six months on”.");
      return;
    }
    setBusy(true);
    setFormError("");
    try {
      const study = await createTracerStudy({
        title: form.title.trim(),
        description: form.description.trim(),
        graduation_years: form.years,
        courses: form.courses,
        closes_at: form.closes_at || null,
        open_now: openNow,
      });
      toast(openNow ? `Opened · ${study.invited} graduates notified` : "Saved as a draft");
      setForm(EMPTY);
      setShowForm(false);
      await load();
    } catch (e) {
      setFormError(errorText(e, "Could not save the study."));
    } finally {
      setBusy(false);
    }
  }

  function setStatus(s: TracerStudy, status: "open" | "closed") {
    const opening = status === "open";
    openModal(
      opening ? `Open “${s.title}”?` : `Close “${s.title}”?`,
      <p className="tsub" style={{ fontSize: "var(--fs-sm)" }}>
        {opening
          ? `Every graduate in ${cohort(s)} gets a notification and can answer from their dashboard${s.closes_at ? ` until ${s.closes_at}` : ""}.`
          : "Graduates can no longer answer. Results stay available."}
      </p>,
      opening ? "Open and notify" : "Close study",
      async () => {
        try {
          const updated = await updateTracerStudy(s.id, { status });
          toast(opening ? `Opened · ${updated.invited} graduates notified` : "Study closed");
          closeModal();
          await load();
          if (selected === s.id) await loadResults(s.id);
        } catch (e) {
          toast(errorText(e, "Could not update the study."));
        }
      }
    );
  }

  async function remind(id: string) {
    try {
      const { sent } = await remindTracerStudy(id);
      toast(sent ? `Reminder sent to ${sent} graduate${sent === 1 ? "" : "s"}` : "Everyone has answered or was reminded today");
    } catch (e) {
      toast(errorText(e, "Could not send reminders."));
    }
  }

  async function exportCsv(s: TracerStudy) {
    try {
      const blob = await downloadTracerCsv(s.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `tracer-${s.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "study"}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      toast(errorText(e, "Could not export."));
    }
  }

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Tracer studies</h2>
        <p>Survey graduates on where they are now. Answers are reported in totals only.</p>
      </div>
      {state === "ready" && !selected && (
        <button type="button" className="btn btn-sm btn-blue" onClick={() => setShowForm((v) => !v)}>
          <Icon name={showForm ? "x" : "plus"} size={13} /> {showForm ? "Close form" : "New tracer study"}
        </button>
      )}
      {selected && (
        <button type="button" className="btn btn-sm" onClick={() => setSelected(null)}>
          <Icon name="chevron-left" size={13} /> All studies
        </button>
      )}
    </div>
  );

  if (!isApiEnabled) {
    return (
      <div>
        {header}
        <div className="catalog-state">Tracer studies need the BrighterWorks API.</div>
      </div>
    );
  }

  // ---------- results of one study ----------
  if (selected) {
    const s = studies.find((x) => x.id === selected);
    const r = results;
    return (
      <div>
        {header}
        {!r || !s ? (
          <div className="catalog-state">Loading results…</div>
        ) : (
          <>
            <div className="panel" style={{ marginBottom: "18px" }}>
              <div className="ph">
                <span className="lbl">{cohort(r.study)}</span>
                <span className={`tg ${STATUS_TONE[r.study.status]}`}>{r.study.status}</span>
              </div>
              <div className="pb" style={{ display: "flex", justifyContent: "space-between", gap: "16px", flexWrap: "wrap", alignItems: "center" }}>
                <div>
                  <h3 style={{ margin: 0 }}>{r.study.title}</h3>
                  {r.study.description && <p className="tsub" style={{ margin: "6px 0 0" }}>{r.study.description}</p>}
                  <p className="tsub" style={{ margin: "6px 0 0", fontSize: "var(--fs-xs)" }}>
                    {r.study.closes_at ? `Closes ${r.study.closes_at}` : "No closing date"}
                  </p>
                </div>
                <div className="trow" style={{ gap: "8px" }}>
                  {r.study.status === "open" && (
                    <button type="button" className="btn btn-sm" onClick={() => remind(r.study.id)}>
                      <Icon name="bell" size={13} /> Remind non-respondents
                    </button>
                  )}
                  <button type="button" className="btn btn-sm" onClick={() => exportCsv(r.study)} disabled={!r.responses}>
                    <Icon name="download" size={13} /> Export CSV
                  </button>
                  {r.study.status !== "open" ? (
                    <button type="button" className="btn btn-sm btn-blue" onClick={() => setStatus(r.study, "open")}>Open</button>
                  ) : (
                    <button type="button" className="btn btn-sm" onClick={() => setStatus(r.study, "closed")}>Close</button>
                  )}
                </div>
              </div>
            </div>

            <div className="kpis">
              <div className="kpi"><b>{r.study.response_rate}%</b><span className="lbl">Response rate · {r.responses} of {r.study.invited}</span></div>
              <div className="kpi"><b>{r.responses ? `${r.working_percent}%` : "—"}</b><span className="lbl">Working or self-employed</span></div>
              <div className="kpi"><b>{r.responses && r.working_percent ? `${r.related_percent}%` : "—"}</b><span className="lbl">Job related to course</span></div>
              <div className="kpi"><b>{r.median_months_to_job ?? "—"}</b><span className="lbl">Median months to first job</span></div>
            </div>

            <div className="dgrid2" style={{ marginBottom: "18px" }}>
              <div className="panel">
                <div className="ph"><span className="lbl">Current situation</span></div>
                <div className="pb"><Bars items={r.employment} /></div>
              </div>
              <div className="panel">
                <div className="ph"><span className="lbl">Sector (working graduates)</span></div>
                <div className="pb"><Bars items={r.sectors} /></div>
              </div>
              <div className="panel">
                <div className="ph"><span className="lbl">Monthly pay (working graduates)</span></div>
                <div className="pb"><Bars items={r.salary} /></div>
              </div>
              <div className="panel">
                <div className="ph">
                  <span className="lbl">Did the internship help?</span>
                  <span className="lbl">{r.average_internship_rating ? `avg ${r.average_internship_rating} / 5` : ""}</span>
                </div>
                <div className="pb"><Bars items={r.internship_rating.map((i) => ({ ...i, label: `${i.label} of 5` }))} /></div>
              </div>
            </div>

            <div className="panel" style={{ marginBottom: "18px" }}>
              <div className="ph">
                <span className="lbl">By course</span>
                <span className="lbl">groups under {r.min_group} answers are hidden</span>
              </div>
              {r.by_course.length ? (
                <table className="dtable">
                  <thead>
                    <tr><th>Course</th><th>Answers</th><th>Working</th><th>Job related to course</th></tr>
                  </thead>
                  <tbody>
                    {r.by_course.map((c) => (
                      <tr key={c.course}>
                        <td><b>{c.course}</b></td>
                        <td>{c.responses}</td>
                        <td>{c.working_percent}%</td>
                        <td>{c.related_percent}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <div className="pb tsub" style={{ fontSize: "var(--fs-sm)" }}>
                  Not enough answers per course yet{r.hidden_small_groups ? ` (${r.hidden_small_groups} answer${r.hidden_small_groups === 1 ? "" : "s"} in small groups)` : ""}.
                </div>
              )}
            </div>

            <div className="dgrid2">
              <div className="panel">
                <div className="ph"><span className="lbl">Skills graduates wish they had learned</span><span className="lbl">{r.skills_gaps.length}</span></div>
                <div className="pb">
                  {r.skills_gaps.length ? (
                    <ul style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "6px", fontSize: "var(--fs-sm)" }}>
                      {r.skills_gaps.map((g) => (
                        <li key={g.text}>{g.text}{g.count > 1 && <span className="tsub"> · {g.count} graduates</span>}</li>
                      ))}
                    </ul>
                  ) : <div className="tsub" style={{ fontSize: "var(--fs-sm)" }}>No answers yet.</div>}
                </div>
              </div>
              <div className="panel">
                <div className="ph"><span className="lbl">Not answered yet</span><span className="lbl">{r.not_responded.length}</span></div>
                {r.not_responded.length ? (
                  <table className="dtable">
                    <tbody>
                      {r.not_responded.map((p) => (
                        <tr key={p.email}>
                          <td className="who"><b>{p.name}</b><span>{p.email}</span></td>
                          <td>{p.course || "—"}</td>
                          <td>{p.graduation_year}</td>
                          <td style={{ textAlign: "right" }}>
                            <button type="button" className="btn btn-sm btn-ghost"
                              onClick={() => openModal(`Notes · ${p.name}`, <NotesPanel bare subjectType="user" subjectId={p.user_id} audience="seen by the placement office only" />, null)}>
                              Notes
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <div className="pb tsub" style={{ fontSize: "var(--fs-sm)" }}>Everyone in this group has answered.</div>}
              </div>
            </div>
          </>
        )}
      </div>
    );
  }

  // ---------- list ----------
  const open = studies.filter((s) => s.status === "open");
  const totalAnswers = studies.reduce((n, s) => n + s.responded, 0);
  const started = studies.filter((s) => s.status !== "draft" && s.invited);
  const avgRate = started.length ? Math.round(started.reduce((n, s) => n + s.response_rate, 0) / started.length) : 0;

  return (
    <div>
      {header}

      {state === "ready" && (
        <div className="kpis">
          <div className="kpi"><b>{meta?.graduates ?? 0}</b><span className="lbl">Graduates on the platform</span></div>
          <div className="kpi"><b>{open.length}</b><span className="lbl">Open studies</span></div>
          <div className="kpi"><b>{totalAnswers}</b><span className="lbl">Answers collected</span></div>
          <div className="kpi"><b>{started.length ? `${avgRate}%` : "—"}</b><span className="lbl">Average response rate</span></div>
        </div>
      )}

      {showForm && meta && (
        <div className="panel" style={{ marginBottom: "18px" }}>
          <div className="ph"><span className="lbl">New tracer study</span></div>
          <form className="pb form" onSubmit={(e) => { e.preventDefault(); void create(true); }}>
            <div className="row2" style={{ gridTemplateColumns: "2fr 1fr", gap: "12px" }}>
              <div className="field">
                <label htmlFor="tsTitle">Title</label>
                <input id="tsTitle" value={form.title} maxLength={120} placeholder="Class of 2025 — six months on"
                  onChange={(e) => setForm({ ...form, title: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="tsCloses">Closing date (optional)</label>
                <input id="tsCloses" type="date" value={form.closes_at} onChange={(e) => setForm({ ...form, closes_at: e.target.value })} />
              </div>
            </div>
            <div className="field" style={{ marginTop: "12px" }}>
              <label htmlFor="tsDesc">Message to graduates (optional)</label>
              <textarea id="tsDesc" rows={2} maxLength={1000} value={form.description}
                placeholder="Help us improve placements for the next class — tell us where you are now."
                onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
            <div className="field" style={{ marginTop: "12px" }}>
              <label>Graduation year</label>
              {meta.years && meta.years.length ? (
                <Checks idPrefix="tsYear" options={meta.years} value={form.years} onChange={(years) => setForm({ ...form, years })} />
              ) : <div className="tsub" style={{ fontSize: "var(--fs-sm)" }}>No graduates on the platform yet.</div>}
            </div>
            <div className="field" style={{ marginTop: "12px" }}>
              <label>Courses</label>
              {meta.courses && meta.courses.length ? (
                <Checks idPrefix="tsCourse" options={meta.courses} value={form.courses} onChange={(courses) => setForm({ ...form, courses })} />
              ) : <div className="tsub" style={{ fontSize: "var(--fs-sm)" }}>No courses recorded yet.</div>}
              <p className="tsub" style={{ fontSize: "var(--fs-xs)", margin: "6px 0 0" }}>Leave years or courses unticked to include all of them.</p>
            </div>
            {formError && <div className="tnote err" style={{ marginTop: "10px" }}>{formError}</div>}
            <div className="trow" style={{ gap: "8px", marginTop: "14px", justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-sm" disabled={busy} onClick={() => create(false)}>Save as draft</button>
              <button type="submit" className="btn btn-sm btn-blue" disabled={busy}>
                <Icon name="send" size={13} /> {busy ? "Saving…" : "Open and notify graduates"}
              </button>
            </div>
          </form>
        </div>
      )}

      {state === "loading" && <div className="catalog-state">Loading tracer studies…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">{error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}

      {state === "ready" && (
        <div className="panel">
          <div className="ph"><span className="lbl">Studies</span><span className="lbl">{studies.length}</span></div>
          {studies.length === 0 ? (
            <div className="catalog-state" style={{ border: 0 }}>
              No tracer studies yet. Create one to find out where your graduates are working.
            </div>
          ) : (
            <table className="dtable">
              <thead>
                <tr><th>Study</th><th>Status</th><th>Answers</th><th>Closes</th><th /></tr>
              </thead>
              <tbody>
                {studies.map((s) => (
                  <tr key={s.id}>
                    <td className="who"><b>{s.title}</b><span>{cohort(s)}</span></td>
                    <td><span className={`tg ${STATUS_TONE[s.status]}`}>{s.status}</span></td>
                    <td style={{ minWidth: 160 }}>
                      <div className="bar-row" style={{ gridTemplateColumns: "1fr 70px" }}>
                        <div className="bar-track"><div className="bar-fill" style={{ width: `${s.response_rate}%` }} /></div>
                        <span style={{ textAlign: "right" }}>{s.responded} / {s.invited}</span>
                      </div>
                    </td>
                    <td>{s.closes_at || "—"}</td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      <button type="button" className="btn btn-sm btn-ghost" onClick={() => setSelected(s.id)}>Results</button>
                      {s.status === "open" ? (
                        <button type="button" className="btn btn-sm btn-ghost" onClick={() => setStatus(s, "closed")}>Close</button>
                      ) : (
                        <button type="button" className="btn btn-sm btn-ghost" onClick={() => setStatus(s, "open")}>{s.status === "draft" ? "Open" : "Reopen"}</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}

export default AdminTracer;
