"use client";

import React, { useEffect, useState } from "react";
import { NotesPanel } from "../NotesPanel";
import { ApplicantInterviews } from "./ApplicantInterviews";
import { downloadInterviewIcs } from "../../../lib/talent";
import { useApp } from "../../../context/AppContext";
import { downloadApplicantCv, fetchApplicantDetail, ApplicantDetail, createOrgInterview, fetchApplicationTimeline, transitionApplication } from "../../../lib/api";
import type { ApplicationTimelineDto } from "../../../types";
import { Icon, IconName } from "../../icons/Icons";
import { sendDirectMessage } from "../../../lib/chat";
import { ApplicantEvaluation } from "./ApplicantEvaluation";

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, { label: string; className: string }> = {
    Submitted: { label: "Submitted", className: "tg blue" },
    "In Review": { label: "In Review", className: "tg gold" },
    Accepted: { label: "Accepted", className: "tg green" },
    Rejected: { label: "Rejected", className: "tg red" },
    Withdrawn: { label: "Withdrawn", className: "tg dark" },
  };
  const config = colors[status] || { label: status, className: "tg" };
  return <span className={config.className}>{config.label}</span>;
}

function SkillChip({ skill, verified }: { skill: string; verified: boolean }) {
  return (
    <span className={`skill-pill ${verified ? "verified" : "missing"}`}>
      {verified && <Icon name="check" size={10} />}
      {!verified && <Icon name="x" size={10} />}
      {skill}
    </span>
  );
}

function DocumentRow({ doc }: { doc: any }) {
  const statusColors: Record<string, string> = {
    verified: "green",
    pending: "gold",
    rejected: "red",
    missing: "ink",
  };
  const color = statusColors[doc.status] || "ink";
  return (
    <>
      <td style={{ padding: "12px 16px", borderBottom: "1px solid var(--rule-2)" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: "8px", color: "var(--muted)" }}>
          <Icon name="doc" size={14} className="ic" />
          {doc.document_type}
        </span>
      </td>
      <td style={{ padding: "12px 16px", borderBottom: "1px solid var(--rule-2)" }}>{doc.filename}</td>
      <td style={{ padding: "12px 16px", borderBottom: "1px solid var(--rule-2)" }}>
        <span className={`tg ${color}`}>{doc.status}</span>
      </td>
      <td style={{ padding: "12px 16px", borderBottom: "1px solid var(--rule-2)", color: "var(--muted)", fontSize: "12px" }}>
        {doc.uploaded_at ? new Date(doc.uploaded_at).toLocaleDateString() : "—"}
      </td>
    </>
  );
}

function SectionHeader({ title, icon, subtitle }: { title: string; icon?: IconName; subtitle?: string }) {
  return (
    <div style={{ display: "flex", alignItems: "flex-start", gap: "12px", marginBottom: "20px", paddingBottom: "16px", borderBottom: "1px solid var(--rule)" }}>
      {icon && <span style={{ color: "var(--blue)", marginTop: "2px" }}><Icon name={icon} size={20} /></span>}
      <div>
        <h3 style={{ fontWeight: 700, fontSize: "17px", margin: "0 0 4px", color: "var(--ink)" }}>{title}</h3>
        {subtitle && <p style={{ fontSize: "13px", color: "var(--muted)", margin: 0 }}>{subtitle}</p>}
      </div>
    </div>
  );
}

export function ApplicantDetailView({ applicationId, onClose }: { applicationId: string; onClose: () => void }) {
  const { toast } = useApp();
  const [detail, setDetail] = useState<ApplicantDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState<"overview" | "evaluation" | "interviews" | "documents" | "match" | "references">("overview");
  const [interviewOpen, setInterviewOpen] = useState(false);
  const [interviewWhen, setInterviewWhen] = useState("");
  const [interviewDuration, setInterviewDuration] = useState(30);
  const [interviewMode, setInterviewMode] = useState("online");
  const [interviewLocation, setInterviewLocation] = useState("");
  const [interviewNotes, setInterviewNotes] = useState("");
  const [interviewBusy, setInterviewBusy] = useState(false);
  const [lastInterviewId, setLastInterviewId] = useState<string | null>(null);
  const [interviewsVersion, setInterviewsVersion] = useState(0);
  const [timeline, setTimeline] = useState<ApplicationTimelineDto | null>(null);
  const [timelineBusy, setTimelineBusy] = useState(false);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const data = await fetchApplicantDetail(applicationId);
        setDetail(data);
        try {
          const tl = await fetchApplicationTimeline(applicationId);
          setTimeline(tl);
        } catch {
          setTimeline(null);
        }
      } catch (err: any) {
        setError(err.message || "Failed to load applicant detail");
        toast("Failed to load applicant detail");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [applicationId, toast]);

  if (loading) {
    return (
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", padding: "60px", color: "var(--muted)" }}>
        <div className="spinner" style={{ width: 32, height: 32, border: "3px solid var(--rule-2)", borderTopColor: "var(--blue)", borderRadius: "50%", animation: "spin 1s linear infinite" }} />
        <span style={{ marginTop: "12px" }}>Loading applicant detail...</span>
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div style={{ textAlign: "center", padding: "60px 40px", color: "var(--muted)" }}>
        <div style={{ opacity: 0.3, marginBottom: "16px" }}>
          <Icon name="alert-triangle" size={48} />
        </div>
        <h3 style={{ fontWeight: 700, fontSize: "18px", marginBottom: "8px", color: "var(--ink)" }}>Unable to load</h3>
        <p style={{ fontSize: "var(--fs-base)", color: "var(--muted)", maxWidth: "320px", margin: "0 auto 20px" }}>{error || "Applicant not found"}</p>
        <button type="button" className="btn btn-blue" onClick={onClose}><Icon name="x" size={14} /> Close</button>
      </div>
    );
  }

  const d = detail;
  const isInternship = d.application_type === "internship";
  const oppTitle = isInternship ? d.placement_title : d.job_title;
  const oppType = isInternship ? (d.placement_opportunity_type || "internship") : "job";

  return (
    <div className="applicant-detail-modal">
      {/* Header */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "24px", paddingBottom: "16px", borderBottom: "2px solid var(--rule)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "16px" }}>
          <button type="button" className="btn btn-ghost" onClick={onClose} style={{ padding: "8px" }}>
            <Icon name="chevron-left" size={20} />
          </button>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "4px" }}>
              <h2 className="page-title" style={{ fontWeight: 800, fontSize: "22px", margin: 0 }}>
                {d.student_name || `Candidate ${d.student_id.slice(0, 8)}…`}
              </h2>
              <StatusBadge status={d.status} />
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "12px", color: "var(--ink-2)", fontSize: "var(--fs-md)" }}>
              <span>{d.student_email}</span>
              <span>·</span>
              <span>{d.student_course}</span>
              <span>·</span>
              <span>Year {d.student_year}</span>
              <span>·</span>
              <span>{d.student_university}</span>
              <span>·</span>
              <span>CGPA: {d.student_cgpa.toFixed(2)}</span>
            </div>
          </div>
        </div>
        <div style={{ display: "flex", gap: "8px" }}>
          <button
            type="button"
            className="btn btn-blue"
            onClick={async () => {
              const msg = window.prompt("Message to candidate:", `Hi ${d.student_name || "there"}, `);
              if (!msg) return;
              try {
                await sendDirectMessage(d.student_id, msg);
                toast("Message sent");
              } catch (e) {
                toast(e instanceof Error ? e.message : "Could not send message");
              }
            }}
          >
            <Icon name="send" size={14} /> Message
          </button>
          <button type="button" className="btn" onClick={() => setActiveTab("interviews")}>
            <Icon name="mic" size={14} /> Interview
          </button>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            <Icon name="x" size={14} /> Close
          </button>
        </div>
      </div>

      {/* Tab Navigation — .tab-btn was never defined, so the buttons fell back
          to browser defaults inside this rail. */}
      <div style={{ display: "flex", gap: "4px", background: "var(--paper-2)", borderRadius: "var(--r-lg)", padding: "4px", border: "1px solid var(--rule)", marginBottom: "24px" }}>
        <button type="button" className={`btn btn-sm ${activeTab === "overview" ? "btn-blue" : "btn-ghost"}`} onClick={() => setActiveTab("overview")}>
          <Icon name="user" size={14} /> Overview
        </button>
        <button type="button" className={`btn btn-sm ${activeTab === "evaluation" ? "btn-blue" : "btn-ghost"}`} onClick={() => setActiveTab("evaluation")}>
          <Icon name="shield-check" size={14} /> Evaluation &amp; offer
        </button>
        <button type="button" className={`btn btn-sm ${activeTab === "interviews" ? "btn-blue" : "btn-ghost"}`} onClick={() => setActiveTab("interviews")}>
          <Icon name="mic" size={14} /> Interviews
        </button>
        <button type="button" className={`btn btn-sm ${activeTab === "documents" ? "btn-blue" : "btn-ghost"}`} onClick={() => setActiveTab("documents")}>
          <Icon name="doc" size={14} /> Documents ({d.documents.length})
        </button>
        <button type="button" className={`btn btn-sm ${activeTab === "match" ? "btn-blue" : "btn-ghost"}`} onClick={() => setActiveTab("match")}>
          <Icon name="check" size={14} /> Skills Match
        </button>
        <button type="button" className={`btn btn-sm ${activeTab === "references" ? "btn-blue" : "btn-ghost"}`} onClick={() => setActiveTab("references")}>
          <Icon name="user" size={14} /> References
        </button>
      </div>

      {activeTab === "evaluation" && (
        <ApplicantEvaluation
          applicationId={d.application_id}
          candidateId={d.student_id}
          candidateName={d.student_name}
          postingTitle={oppTitle || ""}
          stage={timeline?.stage || d.stage || ""}
          verifiedSkills={d.verified_skills || []}
          onChanged={() => {
            fetchApplicationTimeline(d.application_id).then(setTimeline).catch(() => undefined);
          }}
        />
      )}

      {activeTab === "interviews" && (
        <div style={{ background: "var(--white)", border: "1px solid var(--rule)", borderRadius: "var(--r-xl)", padding: "28px" }}>
          <ApplicantInterviews
            key={interviewsVersion}
            applicationId={d.application_id}
            candidateName={d.student_name}
            onSchedulePerson={() => setInterviewOpen(true)}
            onChanged={() => {
              fetchApplicationTimeline(d.application_id).then(setTimeline).catch(() => undefined);
            }}
          />
        </div>
      )}

      {/* Tab Content */}
      {activeTab !== "evaluation" && activeTab !== "interviews" && (
      <div style={{ background: "var(--white)", border: "1px solid var(--rule)", borderRadius: "var(--r-xl)", padding: "28px" }}>
        {activeTab === "overview" && (
          <div style={{ display: "grid", gap: "24px" }}>
            {d.requirements_flag ? (
              <div className="tnote warn" role="status">
                <b>Requirements changed after this person applied.</b> They no longer meet: {d.requirements_flag}. The application is still open — you decide.
              </div>
            ) : null}
            <NotesPanel
              subjectType={d.application_type === "job" ? "job_application" : "application"}
              subjectId={d.application_id}
              audience="seen by your organisation only"
            />
            {/* Opportunity Info */}
            <div style={{ background: "var(--paper-2)", borderRadius: "var(--r-lg)", padding: "20px" }}>
              <SectionHeader title="Applied Opportunity" icon="brief" subtitle={`${(oppType || "opportunity").charAt(0).toUpperCase() + (oppType || "opportunity").slice(1)} • ${oppTitle}`} />
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "16px" }}>
                <div><span className="lbl">Application ID</span><br /><b>{d.application_id}</b></div>
                <div><span className="lbl">Applied</span><br /><b>{new Date(d.created_at).toLocaleDateString()}</b></div>
                <div><span className="lbl">Last Updated</span><br /><b>{d.updated_at ? new Date(d.updated_at).toLocaleDateString() : "—"}</b></div>
                <div><span className="lbl">Shortlisted</span><br /><b>{d.shortlisted ? "Yes" : "No"}</b></div>
              </div>
            </div>

            {/* Student Profile */}
            <div>
              <SectionHeader title="Student Profile" icon="user" subtitle={`${d.student_university} • ${d.student_course} • Year ${d.student_year}`} />
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "16px" }}>
                <div style={{ background: "var(--green-tint)", borderRadius: "var(--r-lg)", padding: "20px", textAlign: "center" }}>
                  <div className="lbl" style={{ color: "var(--green)" }}>CGPA</div>
                  <div style={{ fontWeight: 800, fontSize: "28px", color: "var(--green)" }}>{d.student_cgpa.toFixed(2)}</div>
                </div>
                <div style={{ background: "var(--blue-tint)", borderRadius: "var(--r-lg)", padding: "20px", textAlign: "center" }}>
                  <div className="lbl" style={{ color: "var(--blue)" }}>Course</div>
                  <div style={{ fontWeight: 700, fontSize: "15px", color: "var(--ink)" }}>{d.student_course}</div>
                </div>
                <div style={{ background: "var(--gold-tint)", borderRadius: "var(--r-lg)", padding: "20px", textAlign: "center" }}>
                  <div className="lbl" style={{ color: "var(--gold)" }}>University</div>
                  <div style={{ fontWeight: 700, fontSize: "15px", color: "var(--ink)" }}>{d.student_university}</div>
                </div>
                <div style={{ background: "var(--paper-2)", borderRadius: "var(--r-lg)", padding: "20px", textAlign: "center" }}>
                  <div className="lbl" style={{ color: "var(--muted)" }}>Talent Search</div>
                  <div style={{ fontWeight: 700, fontSize: "15px", color: "var(--ink)" }}>{d.talent_search_opt_in ? "Opted In" : "Not Opted In"}</div>
                </div>
              </div>
            </div>

            {(d.verified_skills || []).length > 0 && (
              <div className="trow" style={{ gap: "6px" }}>
                <span className="lbl" style={{ marginRight: "4px" }}>Verified skills</span>
                {(d.verified_skills || []).map((b) => (
                  <span key={b.skill} className="tg green"><Icon name="shield-check" size={10} /> {b.skill} · {b.score}%</span>
                ))}
              </div>
            )}

            {/* Statement & Cover Letter */}
            {d.statement && (
              <div>
                <SectionHeader title="Personal Statement" icon="doc" />
                <div style={{ background: "var(--paper-2)", borderRadius: "var(--r-lg)", padding: "20px", whiteSpace: "pre-wrap", lineHeight: 1.7, color: "var(--ink-2)" }}>
                  {d.statement}
                </div>
              </div>
            )}
            {d.cover_letter && (
              <div>
                <SectionHeader title="Cover Letter" icon="doc" />
                <div style={{ background: "var(--paper-2)", borderRadius: "var(--r-lg)", padding: "20px", whiteSpace: "pre-wrap", lineHeight: 1.7, color: "var(--ink-2)" }}>
                  {d.cover_letter}
                </div>
              </div>
            )}

            {/* Links */}
            {(d.has_resume || /^https?:\/\//.test(d.cv_url || "") || d.github_url || d.linkedin_url || d.portfolio_url) && (
              <div>
                <SectionHeader title="CV & links" icon="arrow" />
                <div style={{ display: "flex", flexWrap: "wrap", gap: "12px" }}>
                  {d.has_resume && (
                    <button type="button" className="btn btn-blue" onClick={async () => {
                      try {
                        const { blob, filename } = await downloadApplicantCv(d.application_id);
                        const url = URL.createObjectURL(blob);
                        const a = document.createElement("a");
                        a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
                        setTimeout(() => URL.revokeObjectURL(url), 1000);
                      } catch (e) {
                        toast(e instanceof Error ? e.message : "Could not download the CV");
                      }
                    }}><Icon name="download" size={14} /> Download CV</button>
                  )}
                  {/^https?:\/\//.test(d.cv_url || "") && <a href={d.cv_url!} target="_blank" rel="noopener" className="btn btn-ghost"><Icon name="doc" size={14} /> CV link</a>}
                  {d.github_url && <a href={d.github_url} target="_blank" rel="noopener" className="btn btn-ghost"><Icon name="arrow" size={14} /> GitHub</a>}
                  {d.linkedin_url && <a href={d.linkedin_url} target="_blank" rel="noopener" className="btn btn-ghost"><Icon name="user" size={14} /> LinkedIn</a>}
                  {d.portfolio_url && <a href={d.portfolio_url} target="_blank" rel="noopener" className="btn btn-ghost"><Icon name="brief" size={14} /> Portfolio</a>}
                </div>
              </div>
            )}

            {/* Pipeline / Timeline */}
            <div>
              <SectionHeader title="Pipeline" icon="check" subtitle="Move this application forward" />
              {timeline ? (
                <div style={{ display: "grid", gap: "12px" }}>
                  <div style={{ fontSize: "var(--fs-base)", color: "var(--ink-2)" }}>
                    Current stage: <b>{(timeline.stage || d.status || "").replace(/_/g, " ")}</b>
                  </div>
                  {(timeline.allowed_transitions || []).length > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                      {timeline.allowed_transitions.map((st) => (
                        <button
                          key={st}
                          type="button"
                          className="btn btn-sm btn-ghost"
                          disabled={timelineBusy}
                          onClick={async () => {
                            setTimelineBusy(true);
                            try {
                              const tl = await transitionApplication(d.application_id, st, "");
                              setTimeline(tl);
                              toast(`Moved to ${st.replace(/_/g, " ")}`);
                            } catch (e: any) {
                              toast(e?.message || "Could not update stage");
                            } finally {
                              setTimelineBusy(false);
                            }
                          }}
                        >
                          Move to {st.replace(/_/g, " ")}
                        </button>
                      ))}
                    </div>
                  )}
                  {timeline.events && timeline.events.length > 0 && (
                    <div style={{ marginTop: "8px", display: "grid", gap: "8px" }}>
                      {timeline.events.slice(-5).reverse().map((ev) => (
                        <div key={ev.id} style={{ fontSize: "var(--fs-base)", borderLeft: "2px solid var(--rule)", paddingLeft: "10px", color: "var(--ink-2)" }}>
                          <div style={{ fontWeight: 600 }}>{(ev.to_stage || ev.to_status || "").replace(/_/g, " ")}</div>
                          <div style={{ color: "var(--muted)", fontSize: "var(--fs-xs)" }}>{ev.created_at ? new Date(ev.created_at).toLocaleString() : ""}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <div style={{ fontSize: "var(--fs-base)", color: "var(--muted)" }}>Timeline not available.</div>
              )}
            </div>
          </div>
        )}

        {activeTab === "documents" && (
          <div>
            <SectionHeader title="Documents" icon="doc" subtitle={`${d.documents.length} document${d.documents.length !== 1 ? "s" : ""} uploaded`} />
            {d.documents.length === 0 ? (
              <div style={{ textAlign: "center", padding: "60px 40px", color: "var(--muted)" }}>
                <div style={{ opacity: 0.25, marginBottom: "16px" }}>
                  <Icon name="doc" size={48} />
                </div>
                <h3 style={{ fontWeight: 700, fontSize: "var(--fs-lg)", marginBottom: "6px", color: "var(--ink)" }}>No documents uploaded</h3>
                <p style={{ fontSize: "var(--fs-base)", color: "var(--muted)", maxWidth: "320px", margin: "0 auto" }}>This candidate has not uploaded any documents yet.</p>
              </div>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "var(--fs-base)" }}>
                  <thead>
                    <tr style={{ background: "var(--paper-2)", borderBottom: "1px solid var(--rule)" }}>
                      <th style={{ padding: "14px 16px", textAlign: "left", fontWeight: 600, fontSize: "var(--fs-xs)", textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--muted)" }}>Type</th>
                      <th style={{ padding: "14px 16px", textAlign: "left", fontWeight: 600, fontSize: "var(--fs-xs)", textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--muted)" }}>Filename</th>
                      <th style={{ padding: "14px 16px", textAlign: "left", fontWeight: 600, fontSize: "var(--fs-xs)", textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--muted)" }}>Status</th>
                      <th style={{ padding: "14px 16px", textAlign: "left", fontWeight: 600, fontSize: "var(--fs-xs)", textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--muted)" }}>Uploaded</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.documents.map((doc: any) => (
                      <tr key={doc.id}>
                        <DocumentRow doc={doc} />
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {activeTab === "match" && (
          <div>
            {d.match_score ? (
              <div style={{ display: "grid", gap: "24px" }}>
                {/* Match Score Header */}
                <div style={{ background: "var(--blue-tint)", borderRadius: "var(--r-xl)", padding: "28px", textAlign: "center" }}>
                  <div className="lbl" style={{ color: "var(--blue)", marginBottom: "8px" }}>Overall Match Score</div>
                  <div style={{ fontWeight: 800, fontSize: "56px", color: "var(--blue)", lineHeight: 1 }}>{d.match_score.score}%</div>
                  <div style={{ marginTop: "12px", color: "var(--ink-2)", fontSize: "var(--fs-base)" }}>
                    {d.match_score.matched_skills.length} of {d.match_score.matched_skills.length + d.match_score.missing_skills.length} required skills matched
                  </div>
                  <div style={{ display: "flex", justifyContent: "center", gap: "24px", marginTop: "20px", flexWrap: "wrap" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", padding: "8px 16px", background: "var(--white)", borderRadius: "var(--r-md)" }}>
                      <span style={{ color: d.match_score.course_fit ? "var(--green)" : "var(--red)" }}>
                        <Icon name={d.match_score.course_fit ? "check" : "x"} size={14} />
                      </span>
                      <span style={{ fontWeight: 600, fontSize: "var(--fs-sm)" }}>Course Fit: {d.match_score.course_fit ? "Yes" : "No"}</span>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", padding: "8px 16px", background: "var(--white)", borderRadius: "var(--r-md)" }}>
                      <span style={{ color: d.match_score.grade_fit ? "var(--green)" : "var(--red)" }}>
                        <Icon name={d.match_score.grade_fit ? "check" : "x"} size={14} />
                      </span>
                      <span style={{ fontWeight: 600, fontSize: "13px" }}>Grade Fit: {d.match_score.grade_fit ? "Yes" : "No"}</span>
                    </div>
                  </div>
                </div>

                {/* Matched Skills */}
                <div>
                  <SectionHeader title="Matched Skills" icon="check" subtitle={`${d.match_score.matched_skills.length} skills found`} />
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                    {d.match_score.matched_skills.length === 0 ? (
                      <span style={{ color: "var(--muted)", fontSize: "13px" }}>No matched skills</span>
                    ) : (
                      d.match_score.matched_skills.map((skill: string) => (
                        <SkillChip key={skill} skill={skill} verified={true} />
                      ))
                    )}
                  </div>
                </div>

                {/* Missing Skills */}
                <div>
                  <SectionHeader title="Missing Skills" icon="x" subtitle={`${d.match_score.missing_skills.length} skills needed`} />
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                    {d.match_score.missing_skills.length === 0 ? (
                      <span style={{ color: "var(--green)", fontWeight: 600 }}>All required skills matched! 🎉</span>
                    ) : (
                      d.match_score.missing_skills.map((skill: string) => (
                        <SkillChip key={skill} skill={skill} verified={false} />
                      ))
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div style={{ textAlign: "center", padding: "60px 40px", color: "var(--muted)" }}>
                <div style={{ opacity: 0.25, marginBottom: "16px" }}><Icon name="alert-triangle" size={48} /></div>
                <h3 style={{ fontWeight: 700, fontSize: "18px", marginBottom: "8px", color: "var(--ink)" }}>No match score available</h3>
                <p style={{ fontSize: "var(--fs-base)", color: "var(--muted)", maxWidth: "320px", margin: "0 auto" }}>
                  Match scoring is only available for internship applications with defined skill requirements.
                </p>
              </div>
            )}
          </div>
        )}

        {activeTab === "references" && (
          <div style={{ display: "grid", gap: "20px" }}>
            {d.reference_1_name && (
              <div style={{ background: "var(--paper-2)", borderRadius: "var(--r-lg)", padding: "24px" }}>
                <h4 style={{ fontWeight: 700, fontSize: "15px", marginBottom: "16px", color: "var(--ink)" }}>Reference 1</h4>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "12px" }}>
                  <div><span className="lbl">Name</span><br />{d.reference_1_name}</div>
                  <div><span className="lbl">Email</span><br />{d.reference_1_email}</div>
                  <div><span className="lbl">Phone</span><br />{d.reference_1_phone}</div>
                  <div><span className="lbl">Relationship</span><br />{d.reference_1_relationship}</div>
                </div>
              </div>
            )}
            {d.reference_2_name && (
              <div style={{ background: "var(--paper-2)", borderRadius: "var(--r-lg)", padding: "24px" }}>
                <h4 style={{ fontWeight: 700, fontSize: "15px", marginBottom: "16px", color: "var(--ink)" }}>Reference 2</h4>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "12px" }}>
                  <div><span className="lbl">Name</span><br />{d.reference_2_name}</div>
                  <div><span className="lbl">Email</span><br />{d.reference_2_email}</div>
                  <div><span className="lbl">Phone</span><br />{d.reference_2_phone}</div>
                  <div><span className="lbl">Relationship</span><br />{d.reference_2_relationship}</div>
                </div>
              </div>
            )}
            {!d.reference_1_name && !d.reference_2_name && (
              <div style={{ textAlign: "center", padding: "60px 40px", color: "var(--muted)" }}>
                <div style={{ opacity: 0.25, marginBottom: "16px" }}><Icon name="user" size={48} /></div>
                <h3 style={{ fontWeight: 700, fontSize: "18px", marginBottom: "8px", color: "var(--ink)" }}>No references provided</h3>
                <p style={{ fontSize: "14px", maxWidth: "320px", margin: "0 auto" }}>This candidate has not listed any references.</p>
              </div>
            )}
          </div>
        )}

      </div>
      )}

      <style jsx>{`
        @keyframes fadeIn {
          from { opacity: 0; transform: translateY(10px); }
          to { opacity: 1; transform: translateY(0); }
        }
        .applicant-detail-modal {
          animation: fadeIn 0.2s ease;
        }
        .skill-pill {
          display: inline-flex;
          align-items: center;
          gap: 5px;
          padding: 4px 10px;
          border-radius: var(--r-pill);
          font-size: var(--fs-sm);
          font-weight: 500;
          border: 1px solid var(--rule-2);
        }
        .skill-pill.verified {
          background: var(--green-tint);
          border-color: transparent;
          color: var(--green);
        }
        .skill-pill.missing {
          background: var(--red-tint);
          border-color: transparent;
          color: var(--red);
        }
      `}</style>
      {interviewOpen && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.45)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: "20px",
          }}
          onClick={() => setInterviewOpen(false)}
        >
          <div
            style={{ background: "var(--white)", borderRadius: "var(--r-xl)", padding: "24px", width: "100%", maxWidth: "480px", boxShadow: "var(--shadow)" }}
            onClick={(e) => e.stopPropagation()}
          >
            <h3 style={{ margin: "0 0 6px", fontSize: "18px", fontWeight: 700 }}>Interview with a person</h3>
            <p style={{ margin: "0 0 16px", fontSize: "12px", color: "var(--muted)" }}>
              Prefer the AI to run a first round?{" "}
              <button type="button" className="linklike" onClick={() => { setInterviewOpen(false); setActiveTab("interviews"); }}>
                Set up an AI interview
              </button>
            </p>
            <div className="field" style={{ marginBottom: "12px" }}>
              <label>Date & time</label>
              <input type="datetime-local" value={interviewWhen} onChange={(e) => setInterviewWhen(e.target.value)} />
            </div>
            <div className="field" style={{ marginBottom: "12px" }}>
              <label>Duration (minutes)</label>
              <input type="number" value={interviewDuration} onChange={(e) => setInterviewDuration(Number(e.target.value))} />
            </div>
            <div className="field" style={{ marginBottom: "12px" }}>
              <label>Mode</label>
              <select value={interviewMode} onChange={(e) => setInterviewMode(e.target.value)}>
                <option value="online">Online</option>
                <option value="onsite">On-site</option>
                <option value="phone">Phone</option>
              </select>
            </div>
            <div className="field" style={{ marginBottom: "12px" }}>
              <label>Location / link</label>
              <input value={interviewLocation} onChange={(e) => setInterviewLocation(e.target.value)} placeholder="Zoom link or room" />
            </div>
            <div className="field" style={{ marginBottom: "16px" }}>
              <label>Notes</label>
              <textarea value={interviewNotes} onChange={(e) => setInterviewNotes(e.target.value)} rows={3} />
            </div>
            <div style={{ display: "flex", gap: "8px", justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-ghost" onClick={() => setInterviewOpen(false)}>Cancel</button>
              <button
                type="button"
                className="btn btn-blue"
                disabled={interviewBusy || !interviewWhen}
                onClick={async () => {
                  setInterviewBusy(true);
                  try {
                    const iv = await createOrgInterview({
                      application_id: d.application_id,
                      scheduled_at: new Date(interviewWhen).toISOString(),
                      duration_minutes: interviewDuration,
                      mode: interviewMode,
                      location: interviewLocation,
                      notes: interviewNotes,
                    });
                    setLastInterviewId(iv.id);
                    setInterviewsVersion((v) => v + 1);
                    toast("Interview scheduled");
                    setInterviewOpen(false);
                  } catch (e) {
                    toast(e instanceof Error ? e.message : "Could not schedule interview");
                  } finally {
                    setInterviewBusy(false);
                  }
                }}
              >
                {interviewBusy ? "Scheduling..." : "Schedule"}
              </button>
            </div>
            {lastInterviewId && (
              <div style={{ marginTop: "12px", fontSize: "12px" }}>
                <button type="button" className="btn btn-sm btn-ghost"
                  onClick={() => downloadInterviewIcs(lastInterviewId).catch(() => toast("Could not download the calendar file"))}>
                  Download .ics (calendar)
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}