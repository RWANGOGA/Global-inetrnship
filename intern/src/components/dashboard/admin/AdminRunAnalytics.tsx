"use client";

// Run analytics: pick a measure, how to group it and any filters, then run.
// Every measure has one fixed definition on the server, so numbers mean the
// same thing every time. Results can be downloaded as CSV.
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { isApiEnabled } from "../../../lib/api";
import {
  errorText,
  fetchInsightMeta,
  runInsight,
  type InsightMeta,
  type InsightQuery,
  type InsightResult,
} from "../../../lib/talent";

const START: InsightQuery = { measure: "applications", group_by: "month" };

function fmt(value: number | null, unit: InsightResult["unit"]): string {
  if (value === null || value === undefined) return "—";
  if (unit === "percent") return `${value}%`;
  if (unit === "days") return `${value} day${value === 1 ? "" : "s"}`;
  return value.toLocaleString();
}

function csvCell(v: string | number | null): string {
  const s = v === null || v === undefined ? "" : String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function AdminRunAnalytics() {
  const { toast } = useApp();
  const [meta, setMeta] = useState<InsightMeta | null>(null);
  const [q, setQ] = useState<InsightQuery>(START);
  const [result, setResult] = useState<InsightResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const measure = useMemo(() => meta?.measures.find((m) => m.key === q.measure), [meta, q.measure]);

  const run = useCallback(async (query: InsightQuery) => {
    setBusy(true);
    setError("");
    try {
      setResult(await runInsight(query));
    } catch (e) {
      setError(errorText(e, "Could not run the report."));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (!isApiEnabled) return;
    fetchInsightMeta()
      .then((m) => {
        setMeta(m);
        void run(START);
      })
      .catch((e) => setError(errorText(e, "Could not load analytics.")));
  }, [run]);

  function pickMeasure(key: string) {
    const m = meta?.measures.find((x) => x.key === key);
    if (!m) return;
    const group = m.groups.some((g) => g.key === q.group_by) ? q.group_by : m.groups[0].key;
    // Keep only filters the new measure understands.
    const next: InsightQuery = { measure: key, group_by: group };
    for (const f of m.filters) (next as unknown as Record<string, unknown>)[f] = (q as unknown as Record<string, unknown>)[f] ?? null;
    if (key === "poll_votes" && !next.poll_id && meta?.polls[0]) next.poll_id = meta.polls[0].id;
    setQ(next);
    setResult(null);
  }

  function download() {
    if (!result) return;
    const lines = [
      [result.group_label, result.label, "Based on"].map(csvCell).join(","),
      ...result.rows.map((r) => [r.group, r.value, r.n].map(csvCell).join(",")),
      ["Total", result.total.value, result.total.n].map(csvCell).join(","),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${result.label.toLowerCase().replace(/\s+/g, "-")}-by-${result.group_by}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    toast("CSV downloaded");
  }

  const has = (f: string) => measure?.filters.includes(f);
  const set = (patch: Partial<InsightQuery>) => setQ((prev) => ({ ...prev, ...patch }));
  const max = result ? Math.max(...result.rows.map((r) => r.value ?? 0), result.unit === "percent" ? 100 : 1) : 1;

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Run analytics</h2>
        <p>Pick what to measure, how to break it down and any filters, then run the report.</p>
      </div>
      {result && (
        <button type="button" className="btn btn-sm" onClick={download} disabled={!result.rows.length}>
          <Icon name="download" size={13} /> Download CSV
        </button>
      )}
    </div>
  );

  if (!isApiEnabled) return <div>{header}<div className="catalog-state">Analytics need the BrighterWorks API.</div></div>;

  return (
    <div>
      {header}
      {!meta ? (
        <div className={`catalog-state${error ? " catalog-state-error" : ""}`}>{error || "Loading…"}</div>
      ) : (
        <>
          <div className="panel" style={{ marginBottom: "18px" }}>
            <div className="ph"><span className="lbl">Report</span></div>
            <form className="pb form" onSubmit={(e) => { e.preventDefault(); void run(q); }}>
              <div className="row2" style={{ gridTemplateColumns: "1fr 1fr", gap: "12px" }}>
                <div className="field">
                  <label htmlFor="raMeasure">Measure</label>
                  <select id="raMeasure" value={q.measure} onChange={(e) => pickMeasure(e.target.value)}>
                    {meta.measures.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="raGroup">Break down by</label>
                  <select id="raGroup" value={q.group_by} onChange={(e) => set({ group_by: e.target.value })}>
                    {measure?.groups.map((g) => <option key={g.key} value={g.key}>{g.label}</option>)}
                  </select>
                </div>
              </div>
              {measure && <p className="tsub" style={{ fontSize: "var(--fs-xs)", margin: "8px 0 0" }}>{measure.description}{measure.note ? ` ${measure.note}` : ""}</p>}

              <div className="row2" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "12px", marginTop: "12px" }}>
                {has("date_from") && (
                  <div className="field">
                    <label htmlFor="raFrom">From</label>
                    <input id="raFrom" type="date" value={q.date_from || ""} onChange={(e) => set({ date_from: e.target.value || null })} />
                  </div>
                )}
                {has("date_to") && (
                  <div className="field">
                    <label htmlFor="raTo">To</label>
                    <input id="raTo" type="date" value={q.date_to || ""} onChange={(e) => set({ date_to: e.target.value || null })} />
                  </div>
                )}
                {has("course") && (
                  <div className="field">
                    <label htmlFor="raCourse">Course</label>
                    <select id="raCourse" value={q.course || ""} onChange={(e) => set({ course: e.target.value || null })}>
                      <option value="">All courses</option>
                      {meta.courses.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </div>
                )}
                {has("org_type") && (
                  <div className="field">
                    <label htmlFor="raOrgType">Organisation type</label>
                    <select id="raOrgType" value={q.org_type || ""} onChange={(e) => set({ org_type: e.target.value || null })}>
                      <option value="">All types</option>
                      {meta.org_types.map((t) => <option key={t} value={t}>{t}</option>)}
                    </select>
                  </div>
                )}
                {has("application_type") && (
                  <div className="field">
                    <label htmlFor="raAppType">Internship or job</label>
                    <select id="raAppType" value={q.application_type || "all"} onChange={(e) => set({ application_type: e.target.value === "all" ? null : e.target.value })}>
                      <option value="all">Both</option>
                      <option value="internship">Internships</option>
                      <option value="job">Jobs</option>
                    </select>
                  </div>
                )}
                {has("study_id") && (
                  <div className="field">
                    <label htmlFor="raStudy">Tracer study</label>
                    <select id="raStudy" value={q.study_id || ""} onChange={(e) => set({ study_id: e.target.value || null })}>
                      <option value="">All studies</option>
                      {meta.studies.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                    </select>
                  </div>
                )}
                {has("poll_id") && (
                  <div className="field">
                    <label htmlFor="raPoll">Poll</label>
                    <select id="raPoll" value={q.poll_id || ""} onChange={(e) => set({ poll_id: e.target.value || null })}>
                      {!meta.polls.length && <option value="">No polls yet</option>}
                      {meta.polls.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
                    </select>
                  </div>
                )}
              </div>
              <div className="trow" style={{ justifyContent: "flex-end", marginTop: "14px" }}>
                <button type="submit" className="btn btn-sm btn-blue" disabled={busy || (q.measure === "poll_votes" && !q.poll_id)}>
                  <Icon name="arrow" size={13} /> {busy ? "Running…" : "Run report"}
                </button>
              </div>
            </form>
          </div>

          {error && <div className="tnote err" style={{ marginBottom: "18px" }}>{error}</div>}

          {result && (
            <>
              <div className="kpis" style={{ gridTemplateColumns: "repeat(3, 1fr)" }}>
                <div className="kpi"><b>{fmt(result.total.value, result.unit)}</b><span className="lbl">{result.label} · overall</span></div>
                <div className="kpi"><b>{result.rows.length}</b><span className="lbl">Groups · by {result.group_label.toLowerCase()}</span></div>
                <div className="kpi"><b>{result.total.n.toLocaleString()}</b><span className="lbl">Records counted</span></div>
              </div>

              <div className="panel">
                <div className="ph">
                  <span className="lbl">{result.label} by {result.group_label.toLowerCase()}</span>
                  <span className="lbl">{result.unit === "percent" ? "%" : result.unit}</span>
                </div>
                {result.rows.length === 0 ? (
                  <div className="catalog-state" style={{ border: 0 }}>No data for these filters.</div>
                ) : (
                  <table className="dtable">
                    <thead>
                      <tr><th>{result.group_label}</th><th style={{ width: "45%" }} /><th className="num">{result.label}</th><th className="num">Based on</th></tr>
                    </thead>
                    <tbody>
                      {result.rows.map((r) => (
                        <tr key={r.group}>
                          <td><b>{r.group}</b></td>
                          <td>
                            <div className="bar-track" style={{ height: "8px" }}>
                              <div className="bar-fill" style={{ width: `${Math.max(0, Math.min(100, ((r.value ?? 0) / max) * 100))}%` }} />
                            </div>
                          </td>
                          <td className="num">{fmt(r.value, result.unit)}</td>
                          <td className="num">{r.n.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {result.notes.length > 0 && (
                  <div className="pb tsub" style={{ fontSize: "var(--fs-xs)", borderTop: "1px solid var(--rule)" }}>
                    {result.notes.join(" ")}
                  </div>
                )}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}

export default AdminRunAnalytics;
