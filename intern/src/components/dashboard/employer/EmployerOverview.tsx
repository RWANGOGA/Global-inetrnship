"use client";

import { PollsWidget } from "../PollsWidget";
import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import {
  ApiError,
  fetchOrganizationInternships,
  fetchOrganizationJobs,
  fetchEmployerPostings,
  type EmployerPosting,
  fetchOrganizationApplicants,
  toggleInternshipApplicationShortlist,
  isApiEnabled,
} from "../../../lib/api";
import { Placement, ApplicationDto, Job } from "../../../types";

export function EmployerOverview() {
  const { session, dashGo, organizationPlacements, toast } = useApp();
  const [placements, setPlacements] = useState<Placement[]>([]);
  const [postings, setPostings] = useState<EmployerPosting[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [applicants, setApplicants] = useState<ApplicationDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isApiEnabled || session?.role !== "employer") {
      setLoading(false);
      return;
    }
    loadData();
  }, [session]);

  async function loadData() {
    setLoading(true);
    try {
      const [placementsRes, jobsRes] = await Promise.all([
        fetchOrganizationInternships(),
        fetchOrganizationJobs().catch(() => [] as Job[]),
      ]);
      setPlacements(placementsRes);
      setJobs(jobsRes);
      fetchEmployerPostings().then(setPostings).catch(() => undefined);
      const results = await Promise.all(
        placementsRes.map((pl) =>
          fetchOrganizationApplicants(pl.id).catch(() => [] as ApplicationDto[])
        )
      );
      const all = results.flat().sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
      setApplicants(all);
      setLoading(false);
    } catch (cause) {
      setError(
        cause instanceof ApiError ? cause.message : "Unable to load dashboard"
      );
      setLoading(false);
    }
  }

  const handleShortlist = async (app: ApplicationDto) => {
    try {
      await toggleInternshipApplicationShortlist(app.id);
      setApplicants((list) =>
        list.map((a) => (a.id === app.id ? { ...a, shortlisted: !a.shortlisted } : a))
      );
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not update shortlist");
    }
  };

  // A post is only live once the placement office approves it.
  const posts = [
    ...placements.map((p) => ({ title: p.title, review: p.reviewStatus || "approved", status: p.status, reason: p.reviewReason || "" })),
    ...jobs.map((j) => ({ title: j.title, review: j.reviewStatus || "approved", status: j.status, reason: j.reviewReason || "" })),
  ];
  const live = posts.filter((p) => p.review === "approved" && p.status !== "Closed").length;
  const waiting = posts.filter((p) => p.review === "pending_review");
  const rejected = posts.filter((p) => p.review === "rejected");
  const totalPlacements = placements.length;
  // Real pipeline counts across placements AND jobs (the old "shortlisted"
  // figure was counting hires, and job applicants were missing).
  const stageTotal = (st: string) => postings.reduce((n, p) => n + (p.by_stage[st] || 0), 0);
  const totalApplicants = postings.length ? postings.reduce((n, p) => n + p.total, 0) : applicants.length;
  const shortlisted = postings.reduce((n, p) => n + p.shortlisted, 0);
  const offersOut = stageTotal("offer");
  const hires = stageTotal("hired");

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>{session?.name || "Your organisation"}</h2>
          <p>
            {totalPlacements} placement{totalPlacements === 1 ? "" : "s"} · {jobs.length} job{jobs.length === 1 ? "" : "s"} ·{" "}
            {totalApplicants} applicant{totalApplicants === 1 ? "" : "s"} ·{" "}
            {shortlisted} shortlisted · {offersOut} offer{offersOut === 1 ? "" : "s"} waiting · {hires} hired
          </p>
        </div>
        <button
          type="button"
          className="btn btn-sm btn-blue"
          onClick={() => dashGo("placements")}
        >
          <Icon name="plus" size={12} /> New internship
        </button>
      </div>
      <PollsWidget />
      {waiting.length > 0 && (
        <div className="tnote warn" style={{ marginBottom: "14px" }}>
          <b>{waiting.length} post{waiting.length === 1 ? " is" : "s are"} waiting for the placement office to approve:</b>{" "}
          {waiting.map((w) => w.title).join(", ")}. Students and job seekers will see {waiting.length === 1 ? "it" : "them"} once approved — you'll get a notification.
        </div>
      )}
      {rejected.length > 0 && (
        <div className="tnote err" style={{ marginBottom: "14px" }}>
          <b>Not approved:</b> {rejected.map((r) => `${r.title}${r.reason ? ` (${r.reason})` : ""}`).join("; ")}.
        </div>
      )}
      <div className="kpis">
        <div className="kpi">
          <b>{live}</b>
          <span className="lbl">posts live</span>
        </div>
        <div className={`kpi ${waiting.length ? "alert" : ""}`}>
          <b>{waiting.length}</b>
          <span className="lbl">waiting for approval</span>
        </div>
        <div className="kpi">
          <b>{totalApplicants}</b>
          <span className="lbl">applicants</span>
        </div>
        <div className="kpi" style={{ cursor: "pointer" }} onClick={() => dashGo("offers")}>
          <b>{hires}</b>
          <span className="lbl">hired{offersOut ? ` · ${offersOut} offer${offersOut === 1 ? "" : "s"} out` : ""}</span>
        </div>

      </div>

      <div className="panel">
        <div className="ph">
          <span className="lbl">Recent applicants</span>
          <button
            type="button"
            className="lbl blue"
            onClick={() => dashGo("applicants")}
          >
            View all
          </button>
        </div>
        <div className="pb" style={{ padding: 0 }}>
          <table className="dtable">
            <thead>
              <tr>
                <th>Candidate</th>
                <th>Placement</th>
                <th className="hide-xs">Applied</th>
                <th>Documents</th>
                <th>Shortlisted</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6}>Loading applicants...</td>
                </tr>
              ) : !applicants || applicants.length === 0 ? (
                <tr>
                  <td colSpan={6}>No applicants yet.</td>
                </tr>
              ) : (
                (applicants || []).slice(0, 5).map((app) => (
                  <tr key={app.id}>
                    <td className="who">
                      <b>{app.user_name || app.user_email || `Candidate ${app.user_id.slice(0, 6)}`}</b>
                      <span>{app.user_email || ""}</span>
                    </td>
                    <td>{placements.find((p) => p.id === app.placement_id)?.title || app.placement_id}</td>
                    <td className="hide-xs">{app.created_at?.split("T")[0] || "—"}</td>
                    <td>
                      <span className={app.document_ids?.length ? "tg green" : "tg"}>
                        {app.document_ids?.length ? `${app.document_ids.length} docs` : "No docs"}
                      </span>
                    </td>
                    <td className="num">{app.shortlisted ? "★" : "—"}</td>
                    <td className="act">
                      <button
                        type="button"
                        className={`btn btn-sm ${app.shortlisted ? "btn-blue" : "btn-ghost"}`}
                        onClick={() => void handleShortlist(app)}
                      >
                        {app.shortlisted ? "Shortlisted" : "Shortlist"}
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="dsplit" style={{ marginTop: "14px" }}>
        <div className="panel">
          <div className="ph">
            <span className="lbl">Plan and usage</span>
            <span className="tg gold">Free tier</span>
          </div>
          <div className="pb">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: "11.5px",
              }}
            >
              <span>Live placements</span>
              <b>{totalPlacements} of 3 free</b>
            </div>
            <div
              className="bar"
              style={{
                height: "5px",
                background: "var(--paper-2)",
                position: "relative",
                margin: "7px 0 12px",
              }}
            >
              <i
                style={{
                  position: "absolute",
                  inset: "0 auto 0 0",
                  width: `${totalPlacements > 0 ? (totalPlacements / 3) * 100 : 0}%`,
                  background: "var(--blue)",
                }}
              ></i>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: "11.5px",
              }}
            >
              <span>Review time</span>
              <b className="gold">72 hours · standard</b>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: "11.5px",
                marginTop: "8px",
              }}
            >
              <span>Applications this month</span>
              <b>{totalApplicants}</b>
            </div>
            <div
              style={{
                display: "flex",
                gap: "8px",
                marginTop: "14px",
                flexWrap: "wrap",
              }}
            >
              <button
                type="button"
                className="btn btn-sm btn-blue"
                onClick={() => dashGo("billing")}
              >
                Compare plans
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => dashGo("billing")}
              >
                Request invoice
              </button>
            </div>
          </div>
        </div>
        <div className="panel">
          <div className="ph">
            <span className="lbl">Premium tools</span>
          </div>
          <div className="pb" style={{ display: "grid", gap: 0 }}>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "9px 0",
                borderBottom: "1px solid var(--rule)",
                fontSize: "11.5px",
              }}
            >
              <span>Featured placement</span>
              <span className="tg">Off</span>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "9px 0",
                borderBottom: "1px solid var(--rule)",
                fontSize: "11.5px",
              }}
            >
              <span>Talent search</span>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => dashGo("billing")}
              >
                Unlock
              </button>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "9px 0",
                borderBottom: "1px solid var(--rule)",
                fontSize: "11.5px",
              }}
            >
              <span>ATS and calendar sync</span>
              <span className="tg">Off</span>
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "9px 0",
                fontSize: "11.5px",
              }}
            >
              <span>Career page embed</span>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => { navigator.clipboard?.writeText(window.location.origin + "/embed"); toast("Embed code copied"); }}
              >
                Get code
              </button>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
