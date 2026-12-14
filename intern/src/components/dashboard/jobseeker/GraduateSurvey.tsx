"use client";

// Tracer study form for graduates: where they are now, a few minutes, and
// only ever reported to the university in totals.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { isApiEnabled } from "../../../lib/api";
import {
  answerTracerStudy,
  errorText,
  fetchMyTracerStudies,
  fetchTracerMeta,
  type MyTracerStudy,
  type TracerAnswer,
  type TracerMeta,
} from "../../../lib/talent";

const WORKING = new Set(["employed_full_time", "employed_part_time", "self_employed"]);
const BLANK: TracerAnswer = {
  employment_status: "",
  employer_name: "",
  sector: "",
  job_title: "",
  salary_band: "",
  months_to_first_job: null,
  related_to_course: "",
  internship_rating: null,
  skills_gaps: "",
  comments: "",
};

function SurveyForm({ study, meta, onSaved }: { study: MyTracerStudy; meta: TracerMeta; onSaved: () => void }) {
  const { toast } = useApp();
  const [a, setA] = useState<TracerAnswer>(study.response ?? BLANK);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const working = WORKING.has(a.employment_status);
  const set = (patch: Partial<TracerAnswer>) => setA((prev) => ({ ...prev, ...patch }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!a.employment_status) {
      setError("Choose what you are doing now.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await answerTracerStudy(study.id, a);
      toast(study.response ? "Your answers were updated — thank you" : "Thank you — your answers were saved");
      onSaved();
    } catch (err) {
      setError(errorText(err, "Could not save your answers."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="pb form" onSubmit={submit}>
      <div className="field">
        <label>What are you doing now?</label>
        <div className="checks">
          {Object.entries(meta.employment).map(([key, label]) => (
            <label key={key} htmlFor={`ts-${study.id}-${key}`}>
              <input id={`ts-${study.id}-${key}`} type="radio" name={`status-${study.id}`} checked={a.employment_status === key}
                onChange={() => set({ employment_status: key })} />
              {label}
            </label>
          ))}
        </div>
      </div>

      {working && (
        <>
          <div className="row2" style={{ gap: "12px", marginTop: "12px" }}>
            <div className="field">
              <label htmlFor={`tsJob-${study.id}`}>Job title</label>
              <input id={`tsJob-${study.id}`} value={a.job_title} maxLength={120} placeholder="e.g. Junior data analyst"
                onChange={(e) => set({ job_title: e.target.value })} />
            </div>
            <div className="field">
              <label htmlFor={`tsEmp-${study.id}`}>Employer or business name</label>
              <input id={`tsEmp-${study.id}`} value={a.employer_name} maxLength={120}
                onChange={(e) => set({ employer_name: e.target.value })} />
            </div>
          </div>
          <div className="row2" style={{ gap: "12px", marginTop: "12px" }}>
            <div className="field">
              <label htmlFor={`tsSector-${study.id}`}>Sector</label>
              <select id={`tsSector-${study.id}`} value={a.sector} onChange={(e) => set({ sector: e.target.value })}>
                <option value="">Choose…</option>
                {meta.sectors.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor={`tsPay-${study.id}`}>Monthly pay</label>
              <select id={`tsPay-${study.id}`} value={a.salary_band} onChange={(e) => set({ salary_band: e.target.value })}>
                <option value="">Choose…</option>
                {meta.salary_bands.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
          </div>
          <div className="field" style={{ marginTop: "12px" }}>
            <label>Is the job related to your course?</label>
            <div className="checks">
              {Object.entries(meta.related).map(([key, label]) => (
                <label key={key} htmlFor={`ts-${study.id}-rel-${key}`}>
                  <input id={`ts-${study.id}-rel-${key}`} type="radio" name={`related-${study.id}`} checked={a.related_to_course === key}
                    onChange={() => set({ related_to_course: key })} />
                  {label}
                </label>
              ))}
            </div>
          </div>
        </>
      )}

      <div className="row2" style={{ gap: "12px", marginTop: "12px" }}>
        <div className="field">
          <label htmlFor={`tsMonths-${study.id}`}>Months from graduating to your first job</label>
          <input id={`tsMonths-${study.id}`} type="number" min={0} max={120} placeholder="Leave empty if not yet"
            value={a.months_to_first_job ?? ""}
            onChange={(e) => set({ months_to_first_job: e.target.value === "" ? null : Math.max(0, Math.min(120, Number(e.target.value))) })} />
        </div>
        <div className="field">
          <label>How much did your internship help? (1 = not at all, 5 = a lot)</label>
          <div className="trow" style={{ gap: "6px" }}>
            {[1, 2, 3, 4, 5].map((n) => (
              <button key={n} type="button" aria-pressed={a.internship_rating === n}
                className={`btn btn-sm ${a.internship_rating === n ? "btn-blue" : ""}`}
                onClick={() => set({ internship_rating: a.internship_rating === n ? null : n })}>
                {n}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="field" style={{ marginTop: "12px" }}>
        <label htmlFor={`tsGaps-${study.id}`}>Skills you wish your course had taught you (optional)</label>
        <textarea id={`tsGaps-${study.id}`} rows={2} maxLength={500} value={a.skills_gaps}
          onChange={(e) => set({ skills_gaps: e.target.value })} />
      </div>
      <div className="field" style={{ marginTop: "12px" }}>
        <label htmlFor={`tsNote-${study.id}`}>Anything else for the placement office? (optional)</label>
        <textarea id={`tsNote-${study.id}`} rows={2} maxLength={1000} value={a.comments}
          onChange={(e) => set({ comments: e.target.value })} />
      </div>

      {error && <div className="tnote err" style={{ marginTop: "10px" }}>{error}</div>}
      <div className="trow" style={{ justifyContent: "space-between", marginTop: "14px", gap: "12px", flexWrap: "wrap" }}>
        <span className="tsub" style={{ fontSize: "var(--fs-xs)", display: "inline-flex", alignItems: "center", gap: "6px" }}>
          <Icon name="lock" size={11} /> Reported to the university in totals only — never with your name.
        </span>
        <button type="submit" className="btn btn-blue btn-sm" disabled={busy}>
          {busy ? "Saving…" : study.response ? "Update my answers" : "Submit"}
        </button>
      </div>
    </form>
  );
}

export function GraduateSurvey() {
  const [studies, setStudies] = useState<MyTracerStudy[]>([]);
  const [meta, setMeta] = useState<TracerMeta | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [editing, setEditing] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, m] = await Promise.all([fetchMyTracerStudies(), fetchTracerMeta()]);
      setStudies(list);
      setMeta(m);
      setState("ready");
    } catch {
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled) void load();
  }, [load]);

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Graduate survey</h2>
        <p>Your university asks graduates where they are now, to improve placements for the next class.</p>
      </div>
    </div>
  );

  return (
    <div>
      {header}
      {state === "loading" && <div className="catalog-state">Loading…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">Could not load surveys. <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}
      {state === "ready" && studies.length === 0 && (
        <div className="catalog-state">
          No surveys for you right now. When your university runs a graduate survey for your class, it appears here and you get a notification.
        </div>
      )}
      {state === "ready" && meta && studies.map((s) => {
        const open = s.status === "open";
        const showForm = open && (!s.response || editing === s.id);
        return (
          <div className="panel" key={s.id} style={{ marginBottom: "18px" }}>
            <div className="ph">
              <span className="lbl">{open ? (s.closes_at ? `Open until ${s.closes_at}` : "Open") : "Closed"}</span>
              <span className={`tg ${s.response ? "green" : open ? "gold" : ""}`}>
                {s.response ? "Answered" : open ? "Waiting for you" : "Not answered"}
              </span>
            </div>
            <div className="pb" style={{ paddingBottom: showForm ? 0 : undefined }}>
              <h3 style={{ margin: 0 }}>{s.title}</h3>
              {s.description && <p className="tsub" style={{ margin: "6px 0 0" }}>{s.description}</p>}
              {s.response && !showForm && (
                <div className="trow" style={{ justifyContent: "space-between", marginTop: "12px", gap: "12px", flexWrap: "wrap" }}>
                  <span className="tsub" style={{ fontSize: "var(--fs-sm)" }}>
                    Thank you — you answered on {(s.response.updated_at || s.response.submitted_at || "").slice(0, 10)}.
                  </span>
                  {open && <button type="button" className="btn btn-sm" onClick={() => setEditing(s.id)}>Edit my answers</button>}
                </div>
              )}
            </div>
            {showForm && (
              <SurveyForm study={s} meta={meta} onSaved={async () => { setEditing(null); await load(); }} />
            )}
          </div>
        );
      })}
    </div>
  );
}

export default GraduateSurvey;
