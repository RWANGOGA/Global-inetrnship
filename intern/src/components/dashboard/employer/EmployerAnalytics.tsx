"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { fetchEmployerHiringFunnelAnalytics, EmployerHiringFunnelAnalytics } from "../../../lib/api";
import { Icon } from "../../icons/Icons";

// Shared dashboard classes (.dpane-h, .kpis, .panel, .bars, .dtable) — this
// screen used to carry its own cards, gradients and table styles.

const isoDay = (d: Date) => d.toISOString().slice(0, 10);
const pct = (v: number) => `${v.toFixed(1)}%`;
const typeLabel = (v?: string) => (v ? v.charAt(0).toUpperCase() + v.slice(1).replace(/_/g, " ") : "—");
const STAGE_TONE: Record<string, string> = {
  Applications: "var(--ink-2)",
  Reviewed: "var(--gold)",
  Shortlisted: "var(--blue)",
  Offer: "var(--purple)",
  Hired: "var(--green)",
};

export function EmployerAnalytics() {
  const { session, organizationPlacements } = useApp();
  const [data, setData] = useState<EmployerHiringFunnelAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [periodStart, setPeriodStart] = useState(() => {
    const d = new Date();
    d.setMonth(d.getMonth() - 3);
    return isoDay(d);
  });
  const [periodEnd, setPeriodEnd] = useState(() => isoDay(new Date()));
  const [placementId, setPlacementId] = useState("");
  const reqRef = useRef(0);

  const load = useCallback(async () => {
    const id = ++reqRef.current;
    if (periodStart > periodEnd) {
      setError("The start date must be on or before the end date.");
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await fetchEmployerHiringFunnelAnalytics({
        period_start: periodStart,
        period_end: periodEnd,
        placement_id: placementId || undefined,
      });
      if (id === reqRef.current) setData(res);
    } catch (e) {
      if (id === reqRef.current) setError(e instanceof Error ? e.message : "Could not load analytics");
    } finally {
      if (id === reqRef.current) setLoading(false);
    }
  }, [periodStart, periodEnd, placementId]);

  useEffect(() => {
    if (session?.role !== "employer") return;
    const t = window.setTimeout(load, 250);
    return () => window.clearTimeout(t);
  }, [load, session]);

  const total = data?.total_applications ?? 0;
  const first = data?.stages[0]?.count ?? 0;
  const hired = data?.stages.find((s) => s.stage === "Hired")?.count ?? 0;
  const statusRows = Object.entries(data?.applications_by_status ?? {}).sort((a, b) => b[1] - a[1]);
  const typeRows = Object.entries(data?.applications_by_type ?? {}).filter(([, n]) => n > 0).sort((a, b) => b[1] - a[1]);
  const maxStatus = Math.max(1, ...statusRows.map(([, n]) => n));
  const maxType = Math.max(1, ...typeRows.map(([, n]) => n));
  const skills = (data?.top_skills_in_demand ?? []).slice(0, 8);
  const maxSkill = Math.max(1, ...skills.map((s) => s.count));

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Hiring analytics</h2>
          <p>How candidates move through your postings — from application to hire.</p>
        </div>
      </div>

      <div className="panel" style={{ marginBottom: "18px" }}>
        <div className="pb trow" style={{ gap: "12px", alignItems: "flex-end" }}>
          <div className="field" style={{ flex: "1 1 150px" }}>
            <label htmlFor="eaFrom">From</label>
            <input id="eaFrom" type="date" value={periodStart} max={periodEnd} onChange={(e) => setPeriodStart(e.target.value)} />
          </div>
          <div className="field" style={{ flex: "1 1 150px" }}>
            <label htmlFor="eaTo">To</label>
            <input id="eaTo" type="date" value={periodEnd} min={periodStart} onChange={(e) => setPeriodEnd(e.target.value)} />
          </div>
          <div className="field" style={{ flex: "2 1 240px" }}>
            <label htmlFor="eaPost">Posting</label>
            {/* Only this organisation's postings — the list used to include every placement on the platform. */}
            <select id="eaPost" value={placementId} onChange={(e) => setPlacementId(e.target.value)}>
              <option value="">All my postings</option>
              {organizationPlacements.map((p) => (
                <option key={p.id} value={p.id}>{p.title} · {typeLabel(p.opportunityType || "internship")}</option>
              ))}
            </select>
          </div>
          <button type="button" className="btn btn-sm" onClick={load} disabled={loading} style={{ height: "40px" }}>
            <Icon name={loading ? "spinner" : "arrow"} size={13} /> {loading ? "Loading…" : "Refresh"}
          </button>
        </div>
        {error && data && <div className="tnote err" style={{ margin: "0 14px 14px" }}>{error}</div>}
      </div>

      {!data && loading && <div className="catalog-state">Loading hiring analytics…</div>}
      {!data && !loading && error && (
        <div className="catalog-state catalog-state-error">{error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>
      )}

      {data && (
        <>
          <div className="kpis">
            <div className="kpi"><b>{total}</b><span className="lbl">Applications · {data.total_postings} postings</span></div>
            <div className="kpi"><b>{total ? pct((hired / total) * 100) : "—"}</b><span className="lbl">Application → hire</span></div>
            <div className="kpi"><b>{hired}</b><span className="lbl">Hired</span></div>
            <div className="kpi"><b>{data.avg_time_to_hire_days !== null ? `${data.avg_time_to_hire_days}d` : "—"}</b><span className="lbl">Avg time to hire</span></div>
          </div>

          <div className="panel" style={{ marginBottom: "18px" }}>
            <div className="ph"><span className="lbl ink">Your hiring funnel</span><span className="tsub">Cumulative — a hire also counts as reviewed</span></div>
            <div className="pb">
              {first === 0 ? (
                <p className="muted">No applications in this period. Widen the dates or choose another posting.</p>
              ) : (
                <div className="tstack">
                  {data.stages.map((s, i) => (
                    <div key={s.stage} style={{ display: "grid", gap: "6px" }}>
                      <div className="trow" style={{ justifyContent: "space-between" }}>
                        <b style={{ fontSize: "var(--fs-md)" }}>{s.stage}</b>
                        <span className="tsub"><b className="mono" style={{ color: "var(--ink)" }}>{s.count}</b> applications {i > 0 && <span className="tg" style={{ marginLeft: "6px" }}>{pct(s.conversion_rate)} of previous</span>}</span>
                      </div>
                      <div className="bar-track" style={{ height: "10px" }}>
                        <div className="bar-fill" style={{ width: `${(s.count / first) * 100}%`, background: STAGE_TONE[s.stage] }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="dgrid2" style={{ marginBottom: "18px" }}>
            <div className="panel">
              <div className="ph"><span className="lbl ink">Applications by status</span></div>
              <div className="pb">
                {statusRows.length === 0 ? <p className="muted">No applications yet.</p> : (
                  <div className="bars">
                    {statusRows.map(([k, n]) => (
                      <div className="bar-row wide" key={k}>
                        <span>{k}</span>
                        <div className="bar-track"><div className="bar-fill" style={{ width: `${(n / maxStatus) * 100}%` }} /></div>
                        <b>{n}{total ? ` · ${pct((n / total) * 100)}` : ""}</b>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
            <div className="panel">
              <div className="ph"><span className="lbl ink">Applications by type</span></div>
              <div className="pb">
                {typeRows.length === 0 ? <p className="muted">No applications yet.</p> : (
                  <div className="bars">
                    {typeRows.map(([k, n]) => (
                      <div className="bar-row wide" key={k}>
                        <span>{typeLabel(k)}</span>
                        <div className="bar-track"><div className="bar-fill" style={{ width: `${(n / maxType) * 100}%`, background: "var(--green)" }} /></div>
                        <b>{n}</b>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="dsplit">
            <div className="panel">
              <div className="ph"><span className="lbl ink">Conversion by posting</span></div>
              {data.conversion_by_posting.length === 0 ? (
                <div className="pb"><p className="muted">No postings in this period.</p></div>
              ) : (
                <div style={{ overflowX: "auto" }}>
                  <table className="dtable" style={{ width: "100%", borderCollapse: "collapse" }}>
                    <thead>
                      <tr><th>Posting</th><th>Type</th><th>Applications</th><th>Hired</th><th>Conversion</th></tr>
                    </thead>
                    <tbody>
                      {data.conversion_by_posting.map((p) => (
                        <tr key={p.placement_id}>
                          <td className="who"><b>{p.placement_title}</b></td>
                          <td>{typeLabel(p.opportunity_type)}</td>
                          <td className="num">{p.total_applications}</td>
                          <td className="num">{p.accepted}</td>
                          <td className="num">{p.total_applications ? pct(p.conversion_rate) : "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
            <div className="panel">
              <div className="ph"><span className="lbl ink">Skills you ask for most</span></div>
              <div className="pb">
                {skills.length === 0 ? <p className="muted">Add required skills to your postings to see demand here.</p> : (
                  <div className="bars">
                    {skills.map((s) => (
                      <div className="bar-row wide" key={s.skill}>
                        <span>{s.skill}</span>
                        <div className="bar-track"><div className="bar-fill" style={{ width: `${(s.count / maxSkill) * 100}%` }} /></div>
                        <b>{s.count}</b>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
