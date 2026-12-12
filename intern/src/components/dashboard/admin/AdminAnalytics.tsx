"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchAdminHiringFunnelAnalytics,
  type AdminHiringFunnelAnalytics,
} from "../../../lib/api";
import { Icon } from "../../icons/Icons";

// Built on the shared dashboard classes (.dpane-h, .kpis, .panel, .bars) so it
// reads like every other admin screen — it used to carry its own stylesheet.

const isoDay = (date: Date) => date.toISOString().slice(0, 10);

const startOfWindow = () => {
  const date = new Date();
  date.setMonth(date.getMonth() - 3);
  return isoDay(date);
};

const number = (value: number) => value.toLocaleString();
const percent = (value: number) => `${value.toFixed(1)}%`;

const typeLabel = (value: string) => {
  if (!value) return "Unknown";
  const words = value.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};

// Status and type colours keep the same meaning in every panel.
const STATUS_TONE: Record<string, string> = {
  Submitted: "var(--muted)",
  "In Review": "var(--gold)",
  Shortlisted: "var(--blue)",
  Interview: "var(--purple)",
  Offer: "var(--blue)",
  Accepted: "var(--green)",
  Rejected: "var(--red)",
  Withdrawn: "var(--faint)",
};
const TYPE_TONE: Record<string, string> = {
  internship: "var(--blue)",
  job: "var(--green)",
  gig: "var(--gold)",
  entry_level: "var(--purple)",
};
const STAGE_TONE: Record<string, string> = {
  Applications: "var(--ink-2)",
  Reviewed: "var(--gold)",
  Accepted: "var(--green)",
};

function Bar({ label, value, width, tone, rank }: { label: string; value: string; width: number; tone?: string; rank?: number }) {
  return (
    <div className="bar-row wide">
      <span className="trow" style={{ gap: "6px", minWidth: 0, flexWrap: "nowrap" }} title={label}>
        {rank !== undefined && <span className="mono tsub" style={{ width: "14px" }}>{rank}</span>}
        <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{label}</span>
      </span>
      <div className="bar-track">
        <div className="bar-fill" style={{ width: `${Math.min(Math.max(width, 0), 100)}%`, background: tone }} />
      </div>
      <b>{value}</b>
    </div>
  );
}

function Panel({ title, hint, empty, children }: { title: string; hint: string; empty: string | null; children: React.ReactNode }) {
  return (
    <div className="panel">
      <div className="ph">
        <span className="lbl ink">{title}</span>
        <span className="tsub">{hint}</span>
      </div>
      <div className="pb">{empty ? <p className="muted">{empty}</p> : <div className="bars">{children}</div>}</div>
    </div>
  );
}

export function AdminAnalytics() {
  const [analytics, setAnalytics] = useState<AdminHiringFunnelAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);

  const [periodStart, setPeriodStart] = useState(startOfWindow);
  const [periodEnd, setPeriodEnd] = useState(() => isoDay(new Date()));
  const [orgType, setOrgType] = useState("");
  const [opportunityType, setOpportunityType] = useState("");

  // Requests can resolve out of order when filters change quickly; only the
  // newest response may touch state.
  const requestRef = useRef(0);

  const loadAnalytics = useCallback(async () => {
    const requestId = ++requestRef.current;
    if (!periodStart || !periodEnd) {
      setLoading(false);
      setError("Choose both a start date and an end date.");
      return;
    }
    if (periodStart > periodEnd) {
      setLoading(false);
      setError("The start date must be on or before the end date.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const data = await fetchAdminHiringFunnelAnalytics({
        period_start: periodStart,
        period_end: periodEnd,
        org_type: orgType || undefined,
        opportunity_type: opportunityType || undefined,
      });
      if (requestRef.current !== requestId) return;
      setAnalytics(data);
      setUpdatedAt(new Date());
    } catch (err) {
      if (requestRef.current !== requestId) return;
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      if (requestRef.current === requestId) setLoading(false);
    }
  }, [periodStart, periodEnd, orgType, opportunityType]);

  useEffect(() => {
    const timer = window.setTimeout(loadAnalytics, 250);
    return () => window.clearTimeout(timer);
  }, [loadAnalytics]);

  const data = analytics;
  const stages = data?.overall_stages ?? [];
  const firstStageCount = stages[0]?.count ?? 0;
  const acceptedCount = stages.find((s) => s.stage === "Accepted")?.count ?? 0;

  const sortDesc = (rows: [string, number][]) => rows.sort((a, b) => b[1] - a[1]);
  const statusRows = sortDesc(Object.entries(data?.applications_by_status ?? {}));
  const typeRows = sortDesc(Object.entries(data?.applications_by_type ?? {}));
  const orgTypeRows = sortDesc(Object.entries(data?.conversion_by_org_type ?? {}));
  const opportunityRows = sortDesc(Object.entries(data?.conversion_by_opportunity_type ?? {}));
  const maxOf = (rows: [string, number][]) => rows.reduce((m, [, c]) => Math.max(m, c), 0);
  const maxStatus = maxOf(statusRows);
  const maxType = maxOf(typeRows);

  const topOrganisations = (data?.top_organizations_by_hires ?? []).slice(0, 5);
  const maxHires = topOrganisations.reduce((m, r) => Math.max(m, r.hires), 0);
  const topSkills = (data?.top_skills_platform ?? []).slice(0, 8);
  const maxSkill = topSkills.reduce((m, r) => Math.max(m, r.count), 0);

  const total = data?.total_applications ?? 0;
  const conversionRate = total > 0 ? (acceptedCount / total) * 100 : 0;
  const share = (count: number) => (total > 0 ? ` · ${percent((count / total) * 100)}` : "");

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Hiring analytics</h2>
          <p>Platform-wide hiring funnel built from placements, jobs and applications. Figures refresh when the filters change.</p>
        </div>
        <div className="trow">
          <span className="tg green"><span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "currentColor" }} /> Live database</span>
          {updatedAt && <span className="tsub">Updated {updatedAt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>}
        </div>
      </div>

      <div className="panel" style={{ marginBottom: "18px" }}>
        <div className="pb trow" style={{ gap: "12px", alignItems: "flex-end" }}>
          <div className="field" style={{ flex: "1 1 150px" }}>
            <label htmlFor="anFrom">From</label>
            <input id="anFrom" type="date" value={periodStart} max={periodEnd || undefined} onChange={(e) => setPeriodStart(e.target.value)} />
          </div>
          <div className="field" style={{ flex: "1 1 150px" }}>
            <label htmlFor="anTo">To</label>
            <input id="anTo" type="date" value={periodEnd} min={periodStart || undefined} onChange={(e) => setPeriodEnd(e.target.value)} />
          </div>
          <div className="field" style={{ flex: "1 1 170px" }}>
            <label htmlFor="anOrg">Organisation type</label>
            <select id="anOrg" value={orgType} onChange={(e) => setOrgType(e.target.value)}>
              <option value="">All types</option>
              <option value="Company">Company</option>
              <option value="Government">Government</option>
              <option value="NGO">NGO</option>
              <option value="University">University</option>
            </select>
          </div>
          <div className="field" style={{ flex: "1 1 170px" }}>
            <label htmlFor="anOpp">Opportunity type</label>
            <select id="anOpp" value={opportunityType} onChange={(e) => setOpportunityType(e.target.value)}>
              <option value="">All opportunities</option>
              <option value="internship">Internship</option>
              <option value="job">Job</option>
              <option value="gig">Gig</option>
              <option value="entry_level">Entry level</option>
            </select>
          </div>
          <button type="button" className="btn btn-sm" onClick={loadAnalytics} disabled={loading} style={{ height: "40px" }}>
            <Icon name={loading ? "spinner" : "arrow"} size={13} /> {loading ? "Loading…" : "Refresh"}
          </button>
        </div>
        {error && data && <div className="tnote err" role="alert" style={{ margin: "0 14px 14px" }}>{error}</div>}
      </div>

      {!data && loading && <div className="catalog-state">Loading analytics…</div>}
      {!data && !loading && error && (
        <div className="catalog-state catalog-state-error">
          {error} <button type="button" className="btn btn-sm" onClick={loadAnalytics}>Try again</button>
        </div>
      )}

      {data && (
        <>
          <div className="kpis">
            <div className="kpi">
              <b>{number(total)}</b>
              <span className="lbl">Applications</span>
              <span className="tsub" style={{ display: "block", marginTop: "4px" }}>{number(data.total_postings)} postings in period</span>
            </div>
            <div className="kpi">
              <b>{total > 0 ? percent(conversionRate) : "—"}</b>
              <span className="lbl">Application → hire</span>
              <span className="tsub" style={{ display: "block", marginTop: "4px" }}>{number(acceptedCount)} accepted</span>
            </div>
            <div className="kpi">
              <b>{number(data.total_organizations)}</b>
              <span className="lbl">Active organisations</span>
              <span className="tsub" style={{ display: "block", marginTop: "4px" }}>Hiring or receiving applications</span>
            </div>
            <div className="kpi">
              <b>{data.avg_time_to_hire_days !== null ? `${data.avg_time_to_hire_days}d` : "—"}</b>
              <span className="lbl">Avg time to hire</span>
              <span className="tsub" style={{ display: "block", marginTop: "4px" }}>Submitted → accepted</span>
            </div>
          </div>

          <div className="panel" style={{ marginBottom: "18px" }}>
            <div className="ph">
              <span className="lbl ink">Hiring funnel</span>
              <span className="tsub">Cumulative — a hire also counts as reviewed</span>
            </div>
            <div className="pb">
              {firstStageCount === 0 ? (
                <p className="muted">No applications in this period. Widen the date range or clear a filter.</p>
              ) : (
                <div className="tstack">
                  {stages.map((stage, index) => {
                    const width = firstStageCount > 0 ? (stage.count / firstStageCount) * 100 : 0;
                    const previous = index > 0 ? stages[index - 1].count : null;
                    return (
                      <div key={stage.stage} style={{ display: "grid", gap: "6px" }}>
                        <div className="trow" style={{ justifyContent: "space-between" }}>
                          <b style={{ fontSize: "var(--fs-md)" }}>{stage.stage}</b>
                          <span className="tsub"><b className="mono" style={{ color: "var(--ink)" }}>{number(stage.count)}</b> applications</span>
                        </div>
                        <div className="bar-track" style={{ height: "10px" }}>
                          <div className="bar-fill" style={{ width: `${Math.min(Math.max(width, 0), 100)}%`, background: STAGE_TONE[stage.stage] }} />
                        </div>
                        <div className="trow" style={{ justifyContent: "space-between" }}>
                          <span className="tsub">
                            {previous === null
                              ? "Entry point of the funnel"
                              : previous - stage.count > 0
                                ? `${number(previous - stage.count)} did not progress past this stage`
                                : "Every application from the stage before reached this stage"}
                          </span>
                          <span className="tg">{previous === null ? "100% baseline" : `${percent(stage.conversion_rate)} pass rate`}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          <div className="dgrid2">
            <Panel title="Applications by status" hint="Share of all applications" empty={statusRows.length ? null : "No applications in this period."}>
              {statusRows.map(([status, count]) => (
                <Bar key={status} label={status} value={`${number(count)}${share(count)}`} width={maxStatus ? (count / maxStatus) * 100 : 0} tone={STATUS_TONE[status]} />
              ))}
            </Panel>
            <Panel title="Applications by type" hint="Internships, jobs and gigs" empty={typeRows.length ? null : "No applications by type."}>
              {typeRows.map(([type, count]) => (
                <Bar key={type} label={typeLabel(type)} value={`${number(count)}${share(count)}`} width={maxType ? (count / maxType) * 100 : 0} tone={TYPE_TONE[type]} />
              ))}
            </Panel>
            <Panel title="Conversion by organisation type" hint="Accepted ÷ applications" empty={orgTypeRows.length ? null : "No organisation type data."}>
              {orgTypeRows.map(([type, rate]) => (
                <Bar key={type} label={type} value={percent(rate)} width={rate} />
              ))}
            </Panel>
            <Panel title="Conversion by opportunity type" hint="Accepted ÷ applications" empty={opportunityRows.length ? null : "No opportunity type data."}>
              {opportunityRows.map(([type, rate]) => (
                <Bar key={type} label={typeLabel(type)} value={percent(rate)} width={rate} tone={TYPE_TONE[type]} />
              ))}
            </Panel>
            <Panel title="Top organisations by hires" hint="Top 5" empty={topOrganisations.length ? null : "No hires in this period."}>
              {topOrganisations.map((row, i) => (
                <Bar key={row.organization_id} rank={i + 1} label={row.organization_name} value={`${number(row.hires)} ${row.hires === 1 ? "hire" : "hires"}`} width={maxHires ? (row.hires / maxHires) * 100 : 0} tone="var(--green)" />
              ))}
            </Panel>
            <Panel title="Top skills in demand" hint="Top 8 by postings" empty={topSkills.length ? null : "No skills listed on postings in this period."}>
              {topSkills.map((row, i) => (
                <Bar key={row.skill} rank={i + 1} label={row.skill} value={number(row.count)} width={maxSkill ? (row.count / maxSkill) * 100 : 0} />
              ))}
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}
