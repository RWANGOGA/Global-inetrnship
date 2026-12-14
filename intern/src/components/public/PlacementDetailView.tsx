"use client";

import { DOC_LABELS, docState, requiredDocKeys } from "../../lib/requirements";
import React from "react";
import { useApp } from "../../context/AppContext";
import { Icon } from "../icons/Icons";
import { matchPlacement, requiredSkillsFor } from "../../lib/skills";

const OPPORTUNITY_TYPE_LABEL: Record<string, string> = {
  internship: "Internship",
  gig: "Gig",
  entry_level: "Entry-level",
};

const OPPORTUNITY_TYPE_TONE: Record<string, string> = {
  internship: "blue",
  gig: "purple",
  entry_level: "green",
};

export function PlacementDetailView() {
  const {
    pid,
    getPlacement,
    getOrg,
    isEligible,
    eligibilityIssues,
    student,
    docs,
    go,
    applyTo,
    toggleSave,
    isSaved,
    placements,
    meta,
    session,
    openDashboardFor,
  } = useApp();

  // The catalog arrives from the API; render nothing until it has landed
  // rather than crashing on an undefined placement. (meta is consumed so the
  // view re-renders once the server's matching tables load.)
  void meta;
  if (!placements.length) return null;

  const p = (pid ? getPlacement(pid) : null) || getPlacement(placements[0].id)!;
  const o = getOrg(p.orgId);
  const isStudent = session?.role === "student";
  const ok = isEligible(p);
  const issues = isStudent ? eligibilityIssues(p) : [];
  const neededDocs = requiredDocKeys(p);
  const docsOk = neededDocs.filter((k) => docState(k, docs) === "ok").length;
  const openDocuments = () => {
    if (isStudent) window.location.hash = "#dashboard-student-documents";
    else go("signin");
  };
  const saved = isSaved(p.id);
  const required = requiredSkillsFor(p);
  const match = matchPlacement(p, student.skills, student.course, student.cgpa);
  const oppTypeLabel = OPPORTUNITY_TYPE_LABEL[p.opportunityType] || p.opportunityType;
  const oppTypeTone = OPPORTUNITY_TYPE_TONE[p.opportunityType] || "";

  return (
    <>
      <div className="phead">
        <div className="wrap">
          <div className="crumb">
            <a
              href="#home"
              onClick={(e) => {
                e.preventDefault();
                go("home");
              }}
              className="lbl"
            >
              Home
            </a>
            <span className="lbl">/</span>
            <a
              href="#placements"
              onClick={(e) => {
                e.preventDefault();
                go("placements");
              }}
              className="lbl"
            >
              Placements
            </a>
            <span className="lbl">/</span>
            <span className="lbl ink">{o?.type}</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "10px", marginTop: "8px" }}>
            <h1 style={{ margin: 0 }}>{p.title}</h1>
            <span className={`tg ${oppTypeTone}`}>{oppTypeLabel}</span>
          </div>
          <p>
            {o?.name} · {p.loc} · {p.duration} · closes {p.deadline}
          </p>
        </div>
      </div>

      <div className="wrap">
        <div className="dgrid">
          <div className="dcard">
            <div className="dhead">
              <div style={{ display: "flex", gap: "16px", alignItems: "flex-start" }}>
                <div className="jlogo lg" aria-hidden="true">{o?.seal}</div>
                <div>
                  <h1>{p.title}</h1>
                  <div
                    style={{
                      fontSize: "12.5px",
                      color: "var(--muted)",
                      marginTop: "5px",
                    }}
                  >
                    {o?.name} · {o?.sector}
                  </div>
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                {isStudent && (
                  <span className={`tg ${ok ? "green" : "red"}`}>
                    {ok ? "You qualify" : "Not eligible yet"}
                  </span>
                )}
                <button
                  type="button"
                  className={`jsave ${saved ? "on" : ""}`}
                  aria-pressed={saved}
                  aria-label={saved ? "Remove from saved" : "Save placement"}
                  onClick={() => toggleSave(p.id)}
                >
                  <Icon name="save" size={18} />
                </button>
              </div>
            </div>

            <div className="dbody">
              <h3>About the placement</h3>
              <p>{p.about}</p>

              {o?.about && (
                <>
                  <h3>About {o.name}</h3>
                  <p style={{ color: "var(--ink-2)", lineHeight: 1.6 }}>{o.about}</p>
                  <div
                    style={{
                      marginTop: "16px",
                      padding: "12px 16px",
                      background: "var(--paper-2)",
                      borderRadius: "var(--r-md)",
                      border: "1px solid var(--rule)",
                      fontSize: "13px",
                    }}
                  >
                    <div style={{ display: "flex", gap: "24px", flexWrap: "wrap" }}>
                      {o.sector && (
                        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                          <span style={{ color: "var(--muted)" }}><Icon name="bldg" size={13} /></span>
                          <span>{o.sector}</span>
                        </div>
                      )}
                      {o.loc && (
                        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                          <span style={{ color: "var(--muted)" }}><Icon name="pin" size={13} /></span>
                          <span>{o.loc}</span>
                        </div>
                      )}
                      {o.type && o.type !== "Company" && (
                        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                          <span style={{ color: "var(--muted)" }}><Icon name="shield-check" size={13} /></span>
                          <span>{o.type}</span>
                        </div>
                      )}
                    </div>
                  </div>
                </>
              )}

              <h3>What you will do</h3>
              <ul>
                {p.duties.map((d, i) => (
                  <li key={i}>{d}</li>
                ))}
              </ul>

              <h3>Requirements</h3>
              <div
                style={{
                  border: "1px solid var(--rule)",
                  borderRadius: "var(--r-md)",
                  overflow: "hidden",
                  background: "var(--white)",
                }}
              >
                <div className="reqrow" style={{ padding: "11px 14px" }}>
                  <div className="k">Courses</div>
                  <div className="doclist">
                    {p.courses.map((c) => (
                      <span key={c} className="doc">
                        {c}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="reqrow" style={{ padding: "11px 14px" }}>
                  <div className="k">Minimum grade</div>
                  <div>
                    <b>{p.grade || "No minimum"}</b>
                  </div>
                </div>
                <div className="reqrow" style={{ padding: "11px 14px" }}>
                  <div className="k">Documents</div>
                  <div className="doclist">
                    {!p.docs.length && <span style={{ color: "var(--muted)" }}>None</span>}
                    {p.docs.map((d) => (
                      <span key={d} className="doc">
                        <Icon name="doc" size={10} /> {d}
                      </span>
                    ))}
                  </div>
                </div>
                <div
                  className="reqrow"
                  style={{ padding: "11px 14px", borderBottom: 0 }}
                >
                  <div className="k">Testimonial</div>
                  <div>
                    {p.testimonial
                      ? "Required from a previous supervisor"
                      : "Not required"}
                  </div>
                </div>
              </div>

              {/* Type-specific detail blocks */}
              {p.opportunityType === "gig" && (
                <>
                  <h3>Gig Details</h3>
                  <div
                    style={{
                      border: "1px solid var(--rule)",
                      borderRadius: "var(--r-md)",
                      overflow: "hidden",
                      background: "var(--white)",
                      marginBottom: "16px",
                    }}
                  >
                    {p.budgetRange && (
                      <div className="reqrow" style={{ padding: "11px 14px" }}>
                        <div className="k">Budget</div>
                        <div><b>{p.budgetRange}</b></div>
                      </div>
                    )}
                    {p.durationHours && (
                      <div className="reqrow" style={{ padding: "11px 14px" }}>
                        <div className="k">Estimated hours</div>
                        <div><b>{p.durationHours} hours</b></div>
                      </div>
                    )}
                    {p.remoteOk !== null && (
                      <div className="reqrow" style={{ padding: "11px 14px" }}>
                        <div className="k">Remote work</div>
                        <div><b>{p.remoteOk ? "Yes" : "No"}</b></div>
                      </div>
                    )}
                    {p.milestones && p.milestones.length > 0 && (
                      <div className="reqrow" style={{ padding: "11px 14px", borderBottom: 0 }}>
                        <div className="k">Milestones</div>
                        <div>
                          <ul style={{ margin: 0, paddingLeft: "20px" }}>
                            {p.milestones.map((m, i) => (
                              <li key={i}>{m}</li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    )}
                  </div>
                </>
              )}

              {p.opportunityType === "entry_level" && (
                <>
                  <h3>Entry-Level Details</h3>
                  <div
                    style={{
                      border: "1px solid var(--rule)",
                      borderRadius: "var(--r-md)",
                      overflow: "hidden",
                      background: "var(--white)",
                      marginBottom: "16px",
                    }}
                  >
                    {p.salaryRange && (
                      <div className="reqrow" style={{ padding: "11px 14px" }}>
                        <div className="k">Salary range</div>
                        <div><b>{p.salaryRange}</b></div>
                      </div>
                    )}
                    {p.probationPeriod && (
                      <div className="reqrow" style={{ padding: "11px 14px" }}>
                        <div className="k">Probation period</div>
                        <div><b>{p.probationPeriod}</b></div>
                      </div>
                    )}
                    {p.trainingIncluded !== null && (
                      <div className="reqrow" style={{ padding: "11px 14px" }}>
                        <div className="k">Training included</div>
                        <div><b>{p.trainingIncluded ? "Yes" : "No"}</b></div>
                      </div>
                    )}
                    {p.careerPath && (
                      <div className="reqrow" style={{ padding: "11px 14px", borderBottom: 0 }}>
                        <div className="k">Career path</div>
                        <div><b>{p.careerPath}</b></div>
                      </div>
                    )}
                  </div>
                </>
              )}

              {/* For internships, show the traditional fields but relax them for other types */}
              {p.opportunityType === "internship" && (
                <>
                  <h3>Internship Details</h3>
                  <div
                    style={{
                      border: "1px solid var(--rule)",
                      borderRadius: "var(--r-md)",
                      overflow: "hidden",
                      background: "var(--white)",
                      marginBottom: "16px",
                    }}
                  >
                    <div className="reqrow" style={{ padding: "11px 14px" }}>
                      <div className="k">Stipend</div>
                      <div><b>{p.stipend}</b></div>
                    </div>
                    <div className="reqrow" style={{ padding: "11px 14px", borderBottom: 0 }}>
                      <div className="k">Duration</div>
                      <div><b>{p.duration}</b></div>
                    </div>
                  </div>
                </>
              )}

              <h3>Skills match</h3>
              {required.length === 0 ? (
                <p style={{ fontSize: "13px", color: "var(--muted)" }}>
                  This placement has no published skill profile yet.
                </p>
              ) : (
                <div className="skillmatch">
                  <div className="sm-head">
                    <b>{match.score}% match</b>
                    <span>
                      {match.matched.length} of {required.length} required skills
                      you already bring
                    </span>
                  </div>
                  <div className="sm-chips">
                    {required.map((s) => {
                      const has = match.matched.includes(s);
                      return (
                        <span key={s} className={`smpill ${has ? "yes" : "no"}`}>
                          <Icon name={has ? "check" : "plus"} size={10} /> {s}
                        </span>
                      );
                    })}
                  </div>
                  {match.missing.length > 0 && (
                    <div className="sm-note">
                      Close the gap on{" "}
                      <b>{match.missing.slice(0, 2).join(" and ")}</b> to lift
                      this match — your Skills profile can claim them from a
                      project or CV.
                    </div>
                  )}
                </div>
              )}

            </div>
          </div>

          <aside className="dside">
            <div className="ticket" style={{ padding: "16px" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: "10px",
                }}
              >
                <span className="lbl">Placement</span>
                <span className={`tg ${p.status === "Open" ? "green" : "gold"}`}>
                  {p.status}
                </span>
              </div>
              <div className="serif" style={{ fontSize: "28px", lineHeight: 1.1 }}>
                {p.stipend}
              </div>
              <div
                style={{
                  fontSize: "11.5px",
                  color: "var(--muted)",
                  marginTop: "2px",
                }}
              >
                {p.duration} · {p.mode}
              </div>
              <div
                style={{
                  margin: "14px 0 12px",
                  borderTop: "1px dashed var(--rule-2)",
                }}
              ></div>
              <div style={{ display: "grid", gap: "7px", fontSize: "12px" }}>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span className="muted">Slots</span>
                  <b>{p.slots}</b>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span className="muted">Applicants</span>
                  <b>{p.applicants}</b>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span className="muted">Closes</span>
                  <b>{p.deadline}</b>
                </div>
                {(!session || session.role === "student") && (
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <span className="muted">Your grade</span>
                    <b>
                      {student.cgpa} · {student.course}
                    </b>
                  </div>
                )}
              </div>
              {session && session.role !== "student" ? (
                // Employers, admins and staff see the posting but cannot apply.
                <div className="tnote" style={{ marginTop: "14px" }}>
                  {session.role === "employer" && session.org_id === p.orgId ? (
                    <>
                      This is your organisation's posting.{" "}
                      <button type="button" className="btn btn-sm" style={{ marginTop: "8px" }} onClick={() => openDashboardFor("employer")}>
                        Review applicants
                      </button>
                    </>
                  ) : session.role === "admin" ? (
                    "You are viewing as the placement office. Only students can apply."
                  ) : (
                    "Only student accounts can apply to placements."
                  )}
                </div>
              ) : (
                <button
                  type="button"
                  className="btn btn-blue btn-block"
                  style={{ marginTop: "14px" }}
                  onClick={() => applyTo(p.id)}
                >
                  {ok ? "Apply with my pack" : "Request an exception"}
                </button>
              )}
              {(!session || session.role === "student") && (
                <button
                  type="button"
                  className="btn btn-block"
                  style={{ marginTop: "8px" }}
                  onClick={() => go("signin")}
                >
                  Open my documents
                </button>
              )}
            </div>

            {(!session || session.role === "student") && (
<div className="sbox">
              <div className="sh">
                <span className="lbl">Your documents</span>
                <span className="lbl">
                  {docsOk} of {neededDocs.length}
                </span>
              </div>
              <div className="sb">
                {!neededDocs.length && (
                  <div style={{ fontSize: "12px", color: "var(--muted)" }}>No documents required.</div>
                )}
                {neededDocs.map((key) => {
                  const state = isStudent ? docState(key, docs) : "missing";
                  return (
                    <div key={key} className="file" style={{ padding: "7px 0" }}>
                      <span className="fi" style={state === "rejected" ? { color: "var(--red)" } : undefined}>
                        {state === "ok" ? "✓" : "!"}
                      </span>
                      <div>
                        <b>{DOC_LABELS[key]}</b>
                        <span>
                          {state === "ok" ? "uploaded" : state === "rejected" ? "rejected — upload a new one" : "not uploaded"}
                        </span>
                      </div>
                    </div>
                  );
                })}
                {issues.length > 0 && (
                  <>
                    <ul style={{ margin: "10px 0 0", paddingLeft: "18px", fontSize: "12px", color: "var(--ink-2)" }}>
                      {issues.map((i) => (
                        <li key={i}>{i}</li>
                      ))}
                    </ul>
                    {issues.some((i) => /course|CGPA/i.test(i)) && (
                      <a className="btn btn-sm btn-block" style={{ marginTop: "10px" }} href="#dashboard-student-skills">
                        Update course and CGPA
                      </a>
                    )}
                  </>
                )}
                <button
                  type="button"
                  className="btn btn-sm btn-block"
                  style={{ marginTop: "10px" }}
                  onClick={openDocuments}
                  hidden={isStudent && docsOk === neededDocs.length}
                >
                  {isStudent ? "Upload missing" : "Sign in to upload"}
                </button>
              </div>
            </div>
            )}
          </aside>
        </div>
      </div>
    </>
  );
}
