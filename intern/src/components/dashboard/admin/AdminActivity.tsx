"use client";

import { userIsActive } from "../../../lib/activity";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { DashboardView } from "../../../types";
import {
  ActivityCategory,
  ActivityFeed,
  MonitorOverview,
  errorText,
  fetchActivityFeed,
  fetchMonitorOverview,
} from "../../../lib/talent";

const CATEGORY_LABEL: Record<ActivityCategory, string> = {
  account: "Accounts",
  application: "Applications",
  pipeline: "Pipeline",
  posting: "Postings",
  document: "Documents",
  interview: "Interviews",
  offer: "Offers",
  evaluation: "Scorecards",
  referral: "Referrals",
  talent: "Talent pools",
  assessment: "Assessments",
  resume: "Resume imports",
  team: "Team",
  brand: "Branding",
  billing: "Billing",
  admin: "Admin actions",
};
const ROLE_LABEL: Record<string, string> = {
  student: "Student",
  jobseeker: "Job seeker",
  employer: "Employer",
  employee: "Employee",
  admin: "Admin",
  organisation: "Organisation",
  alumni: "Alumni",
  lecturer: "Lecturer",
  university: "University",
};
const STAGE_ORDER = ["applied", "screening", "shortlist", "interview", "offer", "hired", "rejected", "withdrawn"];
const STAGE_TONE: Record<string, string> = { hired: "var(--green)", rejected: "var(--red)", withdrawn: "var(--faint)", offer: "var(--blue)" };

function ago(iso: string) {
  const t = new Date(iso.length <= 10 ? `${iso}T00:00:00` : iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`).getTime();
  if (Number.isNaN(t)) return iso;
  const mins = Math.round((Date.now() - t) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 30 ? `${days} d ago` : new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function csvCell(value: string) {
  const v = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
  return `"${v.replace(/"/g, '""')}"`;
}

function Bars({ rows, total, tones }: { rows: [string, number][]; total: number; tones?: Record<string, string> }) {
  const max = Math.max(1, ...rows.map(([, n]) => n));
  if (!rows.length || !total) return <p className="muted">Nothing yet.</p>;
  return (
    <div className="bars">
      {rows.map(([label, n]) => (
        <div className="bar-row wide" key={label}>
          <span style={{ textTransform: "capitalize" }}>{ROLE_LABEL[label] || label.replace(/_/g, " ")}</span>
          <div className="bar-track"><div className="bar-fill" style={{ width: `${(n / max) * 100}%`, background: tones?.[label] }} /></div>
          <b>{n.toLocaleString()}</b>
        </div>
      ))}
    </div>
  );
}

export function AdminActivity() {
  const { dashGo, isApiEnabled, session } = useApp();
  const [feed, setFeed] = useState<ActivityFeed | null>(null);
  const [overview, setOverview] = useState<MonitorOverview | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [category, setCategory] = useState<"" | ActivityCategory>("");
  const [role, setRole] = useState("");
  const [orgId, setOrgId] = useState("");
  const [query, setQuery] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [limit, setLimit] = useState(200);
  const [live, setLive] = useState(true);
  const [busy, setBusy] = useState(false);
  const requestRef = useRef(0);

  const load = useCallback(async () => {
    const id = ++requestRef.current;
    setBusy(true);
    try {
      const [f, o] = await Promise.all([
        fetchActivityFeed({ category, role, org_id: orgId, q: query.trim(), since, until, limit }),
        fetchMonitorOverview(),
      ]);
      if (id !== requestRef.current) return;
      setFeed(f);
      setOverview(o);
      setState("ready");
      setError("");
    } catch (e) {
      if (id !== requestRef.current) return;
      setError(errorText(e, "Could not load activity."));
      setState((s) => (s === "ready" ? s : "error"));
    } finally {
      if (id === requestRef.current) setBusy(false);
    }
  }, [category, role, orgId, query, since, until, limit]);

  useEffect(() => {
    if (!isApiEnabled || session?.role !== "admin") return;
    const t = window.setTimeout(load, 250);
    return () => window.clearTimeout(t);
  }, [load, isApiEnabled, session]);

  useEffect(() => {
    if (!live || !isApiEnabled) return;
    const timer = window.setInterval(() => { if (userIsActive()) void load(); }, 60000);
    return () => window.clearInterval(timer);
  }, [live, load, isApiEnabled]);

  const orgs = useMemo(() => {
    const seen = new Map<string, string>();
    feed?.items.forEach((i) => i.org_id && i.org_name && seen.set(i.org_id, i.org_name));
    return Array.from(seen.entries()).sort((a, b) => a[1].localeCompare(b[1]));
  }, [feed]);

  function exportCsv() {
    if (!feed) return;
    const head = ["Time", "Category", "Who", "Role", "Action", "Subject", "Organisation"];
    const lines = feed.items.map((i) =>
      [i.at, CATEGORY_LABEL[i.category] || i.category, i.actor_name, ROLE_LABEL[i.actor_role] || i.actor_role, i.action, i.subject, i.org_name].map(csvCell).join(",")
    );
    const blob = new Blob([[head.join(","), ...lines].join("\n")], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `system-activity-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  if (!isApiEnabled) {
    return (
      <div>
        <div className="dpane-h"><div><h2>System activity</h2><p>Everything happening across student, employer, employee and admin dashboards.</p></div></div>
        <div className="catalog-state">Monitoring needs the BrighterWorks API. Connect the backend to use it.</div>
      </div>
    );
  }

  const o = overview;
  const totalCats = feed ? Object.values(feed.counts).reduce((a, b) => a + b, 0) : 0;
  const stageRows: [string, number][] = o ? STAGE_ORDER.filter((s) => o.applications[s]).map((s) => [s, o.applications[s]]) : [];
  const roleRows: [string, number][] = o ? Object.entries(o.users).sort((a, b) => b[1] - a[1]) : [];
  const filtered = !!(category || role || orgId || query || since || until);

  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>System activity</h2>
          <p>Everything happening across the student, job seeker, employer, employee and admin dashboards, newest first.</p>
        </div>
        <div className="trow">
          <button type="button" className={`btn btn-sm ${live ? "btn-green" : ""}`} onClick={() => setLive((v) => !v)} aria-pressed={live}>
            <Icon name="clock" size={13} /> {live ? "Live · every 60s" : "Live off"}
          </button>
          <button type="button" className="btn btn-sm" onClick={exportCsv} disabled={!feed?.items.length}>
            <Icon name="download" size={13} /> Export CSV
          </button>
          <button type="button" className="btn btn-sm btn-blue" onClick={load} disabled={busy}>
            <Icon name={busy ? "spinner" : "arrow"} size={13} /> {busy ? "Loading…" : "Refresh"}
          </button>
        </div>
      </div>

      {state === "loading" && <div className="catalog-state">Loading system activity…</div>}
      {state === "error" && (
        <div className="catalog-state catalog-state-error">{error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>
      )}

      {state === "ready" && o && feed && (
        <>
          {o.attention.length > 0 && (
            <div className="tstack" style={{ marginBottom: "18px", gap: "8px" }}>
              {o.attention.map((a) => (
                <div key={a.key} className={`tnote ${a.tone === "red" ? "err" : "warn"} trow`} style={{ justifyContent: "space-between" }}>
                  <span><Icon name="alert-triangle" size={13} /> <b>{a.label}</b></span>
                  <button type="button" className="btn btn-sm" onClick={() => (a.view === "activity" ? setCategory("offer") : dashGo(a.view as DashboardView))}>
                    Review
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="kpis">
            <div className="kpi"><b>{o.activity.last_24h ?? 0}</b><span className="lbl">Events · last 24 hours</span></div>
            <div className="kpi"><b>{o.activity.last_7d ?? 0}</b><span className="lbl">Events · last 7 days</span></div>
            <div className={`kpi ${o.accounts.suspended ? "alert" : ""}`}>
              <b>{o.accounts.total ?? 0}</b>
              <span className="lbl">Accounts · {o.accounts.suspended ?? 0} suspended</span>
            </div>
            <div className={`kpi ${o.postings.pending_review ? "alert" : ""}`}>
              <b>{(o.postings.internships_open ?? 0) + (o.postings.jobs_open ?? 0)}</b>
              <span className="lbl">Open postings · {o.postings.pending_review ?? 0} to review</span>
            </div>
          </div>

          <div className="dgrid2" style={{ marginBottom: "18px" }}>
            <div className="panel">
              <div className="ph"><span className="lbl ink">People by role</span><span className="tsub">{o.organisations.total} organisations · {o.organisations.suspended} suspended</span></div>
              <div className="pb"><Bars rows={roleRows} total={o.accounts.total} /></div>
            </div>
            <div className="panel">
              <div className="ph"><span className="lbl ink">Applications by stage</span><span className="tsub">Internships and jobs</span></div>
              <div className="pb"><Bars rows={stageRows} total={stageRows.reduce((s, [, n]) => s + n, 0)} tones={STAGE_TONE} /></div>
            </div>
            <div className="panel">
              <div className="ph"><span className="lbl ink">Hiring tools</span><span className="tsub">Employer dashboards</span></div>
              <div className="pb kv">
                <div><span className="lbl">Offers open</span><b>{o.offers.sent ?? 0}</b></div>
                <div><span className="lbl">Offers accepted</span><b>{o.offers.accepted ?? 0}</b></div>
                <div><span className="lbl">Offers declined / expired</span><b>{(o.offers.declined ?? 0) + (o.offers.expired ?? 0)}</b></div>
                <div><span className="lbl">Referrals</span><b>{Object.values(o.referrals).reduce((a, b) => a + b, 0)}</b></div>
                <div><span className="lbl">Interviews upcoming</span><b>{o.interviews.upcoming ?? 0}</b></div>
                <div><span className="lbl">Team invites pending</span><b>{o.team.pending ?? 0}</b></div>
              </div>
            </div>
            <div className="panel">
              <div className="ph"><span className="lbl ink">Verification and skills</span><span className="tsub">Student dashboards</span></div>
              <div className="pb kv">
                <div><span className="lbl">Documents to verify</span><b>{o.documents.pending ?? 0}</b></div>
                <div><span className="lbl">Documents verified</span><b>{o.documents.verified ?? 0}</b></div>
                <div><span className="lbl">Assessments passed</span><b>{o.assessments.passed ?? 0}</b></div>
                <div><span className="lbl">Assessments failed</span><b>{o.assessments.failed ?? 0}</b></div>
                <div><span className="lbl">Resume imports</span><b>{o.assessments.resume_imports ?? 0}</b></div>
                <div><span className="lbl">Employer brands</span><b>{o.organisations.with_brand ?? 0}</b></div>
              </div>
            </div>
          </div>

          <div className="panel" style={{ marginBottom: "14px" }}>
            <div className="pb trow" style={{ gap: "12px", alignItems: "flex-end" }}>
              <div className="field" style={{ flex: "2 1 220px" }}>
                <label htmlFor="acQ">Search</label>
                <input id="acQ" value={query} placeholder="Name, organisation, posting, email…" onChange={(e) => setQuery(e.target.value)} />
              </div>
              <div className="field" style={{ flex: "1 1 150px" }}>
                <label htmlFor="acRole">Who</label>
                <select id="acRole" value={role} onChange={(e) => setRole(e.target.value)}>
                  <option value="">Everyone</option>
                  {Object.entries(feed.roles).sort((a, b) => b[1] - a[1]).map(([r, n]) => (
                    <option key={r} value={r}>{ROLE_LABEL[r] || r} ({n})</option>
                  ))}
                </select>
              </div>
              <div className="field" style={{ flex: "1 1 170px" }}>
                <label htmlFor="acOrg">Organisation</label>
                <select id="acOrg" value={orgId} onChange={(e) => setOrgId(e.target.value)}>
                  <option value="">All organisations</option>
                  {orgs.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                </select>
              </div>
              <div className="field" style={{ flex: "1 1 140px" }}>
                <label htmlFor="acFrom">From</label>
                <input id="acFrom" type="date" value={since} max={until || undefined} onChange={(e) => setSince(e.target.value)} />
              </div>
              <div className="field" style={{ flex: "1 1 140px" }}>
                <label htmlFor="acTo">To</label>
                <input id="acTo" type="date" value={until} min={since || undefined} onChange={(e) => setUntil(e.target.value)} />
              </div>
              <div className="field" style={{ flex: "0 1 110px" }}>
                <label htmlFor="acLimit">Show</label>
                <select id="acLimit" value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
                  {[100, 200, 500, 1000].map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </div>
              {filtered && (
                <button type="button" className="btn btn-sm btn-ghost" style={{ height: "40px" }}
                  onClick={() => { setCategory(""); setRole(""); setOrgId(""); setQuery(""); setSince(""); setUntil(""); }}>
                  Clear filters
                </button>
              )}
            </div>
            {error && <div className="tnote err" style={{ margin: "0 14px 14px" }}>{error}</div>}
          </div>

          <div className="otabs" role="tablist">
            <button type="button" role="tab" aria-selected={!category} className={`otab ${!category ? "on" : ""}`} onClick={() => setCategory("")}>
              All ({totalCats})
            </button>
            {(Object.keys(CATEGORY_LABEL) as ActivityCategory[]).filter((c) => feed.counts[c] || category === c).map((c) => (
              <button key={c} type="button" role="tab" aria-selected={category === c} className={`otab ${category === c ? "on" : ""}`} onClick={() => setCategory(c)}>
                {CATEGORY_LABEL[c]} ({feed.counts[c] || 0})
              </button>
            ))}
          </div>

          <div className="panel">
            {feed.items.length === 0 ? (
              <div className="pb" style={{ padding: "40px", textAlign: "center" }}>
                <p className="muted">{filtered ? "No activity matches these filters." : "No activity recorded yet."}</p>
              </div>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table className="dtable" style={{ width: "100%", borderCollapse: "collapse" }}>
                  <thead>
                    <tr>
                      <th style={{ width: "120px" }}>When</th>
                      <th style={{ width: "130px" }}>Area</th>
                      <th>Who</th>
                      <th>What happened</th>
                      <th>Organisation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {feed.items.map((i) => (
                      <tr key={i.id}>
                        <td className="num" title={i.at}>{ago(i.at)}</td>
                        <td><span className={`tg ${i.tone}`}>{CATEGORY_LABEL[i.category] || i.category}</span></td>
                        <td className="who">
                          <b>{i.actor_name || "—"}</b>
                          <span>{ROLE_LABEL[i.actor_role] || i.actor_role || "Organisation"}</span>
                        </td>
                        <td className="who">
                          <b style={{ fontWeight: 500 }}>{i.action}</b>
                          {i.subject && <span>{i.subject}</span>}
                        </td>
                        <td>
                          {i.org_name ? (
                            <button type="button" className="btn btn-sm btn-ghost" style={{ height: "28px", padding: "0 8px" }} onClick={() => setOrgId(i.org_id)} title="Show only this organisation">
                              {i.org_name}
                            </button>
                          ) : (
                            <span className="tsub">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
          <p className="tsub" style={{ marginTop: "8px" }}>
            Showing {feed.items.length} of {feed.total} matching events · generated {ago(feed.generated_at)}
          </p>
        </>
      )}
    </div>
  );
}
