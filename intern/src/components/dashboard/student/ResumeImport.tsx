"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import {
  ApplyResumeResult,
  LEVEL_LABEL,
  ParsedSkill,
  ProfileField,
  ResumeParse,
  applyResume,
  errorText,
  fetchResumeParse,
  formatDate,
  parseResume,
} from "../../../lib/talent";

const FIELD_LABEL: Record<ProfileField, string> = {
  course: "Course",
  university: "University",
  year: "Year of study",
  cgpa: "CGPA",
};
const FIELDS: ProfileField[] = ["course", "university", "year", "cgpa"];
const CONFIDENCE_TONE: Record<string, string> = { high: "green", medium: "gold", low: "" };
const SECTION_LABEL: Record<string, string> = {
  experience: "Experience",
  projects: "Projects",
  skills: "Skills list",
  certifications: "Certifications",
  summary: "Profile",
  education: "Education",
  awards: "Awards",
  other: "Elsewhere",
  header: "Contact line",
};
const ACCEPT = ".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain";

function isEmpty(value: unknown) {
  return value === null || value === undefined || value === "" || value === 0;
}

function Steps({ step }: { step: 1 | 2 | 3 | 4 }) {
  const items = ["Upload", "Review", "Apply"];
  return (
    <div className="trow" style={{ gap: "6px", marginBottom: "18px" }} aria-label="Progress">
      {items.map((label, i) => {
        const n = (i + 1) as 1 | 2 | 3;
        const tone = n < step ? "green" : n === step ? "blue" : "";
        return (
          <React.Fragment key={label}>
            <span className={`tg ${tone}`}>
              {n < step ? <Icon name="check" size={10} /> : <span className="mono">{n}</span>} {label}
            </span>
            {i < items.length - 1 && <span style={{ width: "18px", height: "1px", background: "var(--rule-2)" }} />}
          </React.Fragment>
        );
      })}
    </div>
  );
}

export function ResumeImport() {
  const { toast, dashGo, applyServerProfile, isApiEnabled, resume, session } = useApp();
  const [parse, setParse] = useState<ResumeParse | null>(null);
  const [state, setState] = useState<"loading" | "empty" | "ready" | "error">("loading");
  const [busy, setBusy] = useState<"" | "parsing" | "applying">("");
  const [error, setError] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [fields, setFields] = useState<Set<ProfileField>>(new Set());
  const [result, setResult] = useState<ApplyResumeResult | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  function adopt(next: ResumeParse) {
    setParse(next);
    setPicked(new Set(next.result.skills.filter((s) => s.selected).map((s) => s.name)));
    const s = next.result.profile_suggestion;
    setFields(
      new Set(
        FIELDS.filter((f) => !isEmpty(s[f]) && isEmpty(next.profile[f]))
      )
    );
    setState("ready");
  }

  useEffect(() => {
    if (!isApiEnabled || session?.role !== "student") {
      setState("empty");
      return;
    }
    let alive = true;
    fetchResumeParse()
      .then((data) => {
        if (!alive) return;
        if (data) adopt(data);
        else setState("empty");
      })
      .catch((e) => {
        if (!alive) return;
        setError(errorText(e, "Could not load your last import."));
        setState("error");
      });
    return () => {
      alive = false;
    };
  }, [isApiEnabled, session]);

  async function runParse(file?: File) {
    setBusy("parsing");
    setError("");
    setResult(null);
    try {
      const data = await parseResume(file);
      adopt(data);
      const found = data.result.skills.length;
      toast(found ? `Found ${found} skill${found === 1 ? "" : "s"} in ${data.filename}` : `Read ${data.filename}`);
    } catch (e) {
      setError(errorText(e, "We could not read that file."));
      if (!parse) setState("empty");
    } finally {
      setBusy("");
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function onFiles(list: FileList | null) {
    const file = list && list[0];
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      setError("Resume must be 5 MB or smaller.");
      return;
    }
    void runParse(file);
  }

  async function apply() {
    if (!parse) return;
    setBusy("applying");
    setError("");
    try {
      const res = await applyResume({ skills: Array.from(picked), fields: Array.from(fields) });
      applyServerProfile(res.profile);
      setResult(res);
      setParse({
        ...parse,
        applied_at: new Date().toISOString(),
        profile: res.profile,
        result: {
          ...parse.result,
          skills: parse.result.skills.map((s) => ({
            ...s,
            owned: s.owned || res.added_skills.includes(s.name),
          })),
        },
      });
      setPicked(new Set());
      setFields(new Set());
      const parts = [];
      if (res.added_skills.length) parts.push(`${res.added_skills.length} skill${res.added_skills.length === 1 ? "" : "s"}`);
      if (res.updated_fields.length) parts.push(`${res.updated_fields.length} field${res.updated_fields.length === 1 ? "" : "s"}`);
      toast(parts.length ? `Added ${parts.join(" and ")} to your profile` : "Your profile already had everything selected");
    } catch (e) {
      setError(errorText(e, "Could not update your profile."));
    } finally {
      setBusy("");
    }
  }

  const skills = parse?.result.skills || [];
  const pickable = skills.filter((s) => !s.owned);
  const recommended = pickable.filter((s) => s.confidence !== "low").map((s) => s.name);
  const step: 1 | 2 | 3 | 4 = !parse ? 1 : result || parse.applied_at ? 4 : picked.size || fields.size ? 3 : 2;
  const grouped = useMemo(() => {
    const out: Record<string, ParsedSkill[]> = { high: [], medium: [], low: [] };
    skills.forEach((s) => out[s.confidence].push(s));
    return out;
  }, [skills]);

  if (!isApiEnabled) {
    return (
      <div>
        <div className="dpane-h">
          <div>
            <h2>Resume import</h2>
            <p>Turn your resume into a matched skills profile in one step.</p>
          </div>
        </div>
        <div className="catalog-state">Resume import needs the BrighterWorks API. Connect the backend to use it.</div>
      </div>
    );
  }

  const uploadZone = (compact: boolean) => (
    <div
      className="upload"
      role="button"
      tabIndex={0}
      onClick={() => inputRef.current?.click()}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        onFiles(e.dataTransfer.files);
      }}
      style={{
        padding: compact ? "16px" : "36px 20px",
        borderColor: dragOver ? "var(--blue)" : undefined,
        background: dragOver ? "var(--blue-tint)" : undefined,
      }}
      aria-label="Upload resume"
    >
      <Icon name={busy === "parsing" ? "spinner" : "upload"} size={compact ? 20 : 26} className="ic" />
      <b>{busy === "parsing" ? "Reading your resume…" : compact ? "Upload a different file" : "Drop your resume here, or click to choose"}</b>
      <span>PDF, DOCX or TXT · up to 5 MB · scanned images can't be read</span>
    </div>
  );

  return (
    <div>
      <input ref={inputRef} type="file" accept={ACCEPT} hidden onChange={(e) => onFiles(e.target.files)} />
      <div className="dpane-h">
        <div>
          <h2>Resume import</h2>
          <p>Read your resume, check what we found, then add it to your skills profile in one click.</p>
        </div>
        {parse && (
          <div className="trow">
            <button type="button" className="btn btn-sm" disabled={!!busy} onClick={() => runParse()}>
              <Icon name="search" size={13} /> Read again
            </button>
            <button type="button" className="btn btn-sm" disabled={!!busy} onClick={() => inputRef.current?.click()}>
              <Icon name="upload" size={13} /> New file
            </button>
          </div>
        )}
      </div>

      <Steps step={step} />

      {error && (
        <div className="tnote err" role="alert" style={{ marginBottom: "14px" }}>
          {error}
        </div>
      )}

      {state === "loading" && <div className="catalog-state">Loading your last import…</div>}

      {state === "error" && !parse && (
        <div className="catalog-state catalog-state-error">
          {error || "Could not load."}{" "}
          <button type="button" className="btn btn-sm" onClick={() => setState("empty")}>Start a new import</button>
        </div>
      )}

      {state === "empty" && !parse && (
        <div className="dsplit">
          <div className="panel">
            <div className="ph"><span className="lbl ink">Upload</span></div>
            <div className="pb tstack">
              {uploadZone(false)}
              {resume && (
                <div className="trow" style={{ justifyContent: "space-between" }}>
                  <span className="tsub">
                    On file: <b style={{ color: "var(--ink)" }}>{resume.filename}</b>
                  </span>
                  <button type="button" className="btn btn-sm btn-blue" disabled={!!busy} onClick={() => runParse()}>
                    Read this resume
                  </button>
                </div>
              )}
            </div>
          </div>
          <div className="panel">
            <div className="ph"><span className="lbl ink">How it works</span></div>
            <div className="pb">
              <ol className="steps">
                <li><span><b>We read the text</b> on our own server — no third-party service sees your resume.</span></li>
                <li><span><b>Skills are matched</b> to the names employers filter on, with the line that proves each one.</span></li>
                <li><span><b>You choose</b> what goes on your profile. Nothing you typed is overwritten unless you tick it.</span></li>
              </ol>
            </div>
          </div>
        </div>
      )}

      {parse && (
        <>
          {(result || parse.applied_at) && (
            <div className="tnote ok trow" style={{ justifyContent: "space-between", marginBottom: "16px" }}>
              <span>
                <b>Profile updated.</b>{" "}
                {result
                  ? `${result.added_skills.length ? `Added ${result.added_skills.join(", ")}.` : "No new skills."}${result.updated_fields.length ? ` Updated ${result.updated_fields.map((f) => FIELD_LABEL[f].toLowerCase()).join(", ")}.` : ""}`
                  : `Applied ${formatDate(parse.applied_at)}.`}{" "}
                Verified skills stand out to employers.
              </span>
              <span className="trow">
                <button type="button" className="btn btn-sm" onClick={() => dashGo("skills")}>Skills profile</button>
                <button type="button" className="btn btn-sm btn-green" onClick={() => dashGo("assessments")}>
                  <Icon name="shield-check" size={13} /> Verify skills
                </button>
              </span>
            </div>
          )}

          <div className="kpis">
            <div className="kpi"><b>{skills.length}</b><span className="lbl">Skills matched</span></div>
            <div className="kpi"><b>{parse.result.experience.length}</b><span className="lbl">Roles found</span></div>
            <div className="kpi">
              <b>{parse.result.total_experience_months ? `${Math.round(parse.result.total_experience_months / 12 * 10) / 10}y` : "—"}</b>
              <span className="lbl">Experience</span>
            </div>
            <div className={`kpi ${parse.result.quality.score < 60 ? "alert" : ""}`}>
              <b>{parse.result.quality.score}</b>
              <span className="lbl">Resume health / 100</span>
            </div>
          </div>

          <div className="dsplit">
            <div className="tstack">
              <div className="panel">
                <div className="ph">
                  <span className="lbl ink">Skills found · {picked.size} selected</span>
                  <span className="trow">
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => setPicked(new Set(recommended))} disabled={!pickable.length}>
                      Recommended
                    </button>
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => setPicked(new Set(pickable.map((s) => s.name)))} disabled={!pickable.length}>
                      All
                    </button>
                    <button type="button" className="btn btn-sm btn-ghost" onClick={() => setPicked(new Set())} disabled={!picked.size}>
                      None
                    </button>
                  </span>
                </div>
                <div className="pb">
                  {!skills.length ? (
                    <p className="muted">
                      No skills from our list were found. Name the tools you used in each role — “built dashboards in Excel”, “queried data with SQL” — and read the file again.
                    </p>
                  ) : (
                    (["high", "medium", "low"] as const).map((band) =>
                      grouped[band].length ? (
                        <div key={band} style={{ marginBottom: "12px" }}>
                          <div className="lbl" style={{ margin: "4px 0 8px" }}>
                            {band === "high" ? "Strong evidence" : band === "medium" ? "Some evidence" : "Mentioned once — check before adding"}
                          </div>
                          <div style={{ display: "grid", gap: "6px" }}>
                            {grouped[band].map((s) => {
                              const on = picked.has(s.name);
                              return (
                                <label
                                  key={s.name}
                                  style={{
                                    display: "grid",
                                    gridTemplateColumns: "20px minmax(0,1fr) auto",
                                    gap: "10px",
                                    alignItems: "start",
                                    padding: "10px 12px",
                                    border: `1px solid ${on ? "var(--blue)" : "var(--rule)"}`,
                                    background: "var(--white)",
                                    borderRadius: "var(--r-sm)",
                                    cursor: s.owned ? "default" : "pointer",
                                    opacity: s.owned ? 0.7 : 1,
                                  }}
                                >
                                  <input
                                    type="checkbox"
                                    checked={s.owned || on}
                                    disabled={s.owned}
                                    onChange={() =>
                                      setPicked((prev) => {
                                        const next = new Set(prev);
                                        if (next.has(s.name)) next.delete(s.name);
                                        else next.add(s.name);
                                        return next;
                                      })
                                    }
                                    style={{ accentColor: "var(--blue)", marginTop: "2px" }}
                                    aria-label={`Add ${s.name}`}
                                  />
                                  <span style={{ minWidth: 0 }}>
                                    <span className="trow" style={{ gap: "6px" }}>
                                      <b style={{ fontSize: "var(--fs-md)" }}>{s.name}</b>
                                      <span className="tsub">{s.category} · {LEVEL_LABEL[s.level] || "—"}</span>
                                    </span>
                                    {s.evidence && (
                                      <span className="tsub" style={{ display: "block", marginTop: "3px", color: "var(--ink-2)" }}>
                                        “{s.evidence}”
                                      </span>
                                    )}
                                    <span className="tsub" style={{ display: "block", marginTop: "2px" }}>
                                      Seen in {s.sections.map((x) => SECTION_LABEL[x] || x).join(", ")}
                                    </span>
                                  </span>
                                  {s.owned ? (
                                    <span className="tg green"><Icon name="check" size={10} /> On profile</span>
                                  ) : (
                                    <span className={`tg ${CONFIDENCE_TONE[s.confidence]}`}>{s.confidence}</span>
                                  )}
                                </label>
                              );
                            })}
                          </div>
                        </div>
                      ) : null
                    )
                  )}
                  {parse.result.other_skills.length > 0 && (
                    <div style={{ borderTop: "1px solid var(--rule)", paddingTop: "12px", marginTop: "4px" }}>
                      <div className="lbl" style={{ marginBottom: "8px" }}>Also listed — not in our skills list yet</div>
                      <div className="skill-chips">
                        {parse.result.other_skills.map((s) => (
                          <span key={s} className="skill-chip">{s}</span>
                        ))}
                      </div>
                      <p className="tsub" style={{ marginTop: "8px" }}>
                        These stay on your resume; they can't be added to the profile because the matcher can't score them yet.
                      </p>
                    </div>
                  )}
                </div>
              </div>

              <div className="panel">
                <div className="ph"><span className="lbl ink">Experience</span><span className="tsub">{parse.result.experience.length} roles</span></div>
                <div className="pb">
                  {parse.result.experience.length === 0 ? (
                    <p className="muted">No roles found. Use a heading such as “Experience” or “Internships” and put dates like “Jun 2024 – Sep 2024”.</p>
                  ) : (
                    <div style={{ display: "grid", gap: "14px" }}>
                      {parse.result.experience.map((x, i) => (
                        <div key={i} style={{ borderLeft: "2px solid var(--rule-2)", paddingLeft: "12px" }}>
                          <div className="trow" style={{ justifyContent: "space-between" }}>
                            <b style={{ fontSize: "var(--fs-md)" }}>{x.title || "Untitled role"}</b>
                            <span className="tsub mono">{x.period || "No dates"}{x.months ? ` · ${x.months} mo` : ""}</span>
                          </div>
                          {x.organisation && <div className="tsub" style={{ color: "var(--ink-2)" }}>{x.organisation}</div>}
                          {x.highlights.length > 0 && (
                            <ul className="tlist" style={{ marginTop: "6px" }}>
                              {x.highlights.map((h, j) => <li key={j}>{h}</li>)}
                            </ul>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {(parse.result.education.length > 0 || parse.result.projects.length > 0) && (
                <div className="panel">
                  <div className="ph"><span className="lbl ink">Education and projects</span></div>
                  <div className="pb tstack">
                    {parse.result.education.map((e, i) => (
                      <div key={`e${i}`}>
                        <b style={{ fontSize: "var(--fs-md)" }}>{e.institution || e.qualification}</b>
                        <div className="tsub" style={{ color: "var(--ink-2)" }}>
                          {[e.institution ? e.qualification : "", e.period, e.grade].filter(Boolean).join(" · ")}
                        </div>
                      </div>
                    ))}
                    {parse.result.projects.map((p, i) => (
                      <div key={`p${i}`}>
                        <b style={{ fontSize: "var(--fs-md)" }}>{p.name}</b>
                        {p.description && <div className="tsub" style={{ color: "var(--ink-2)" }}>{p.description}</div>}
                        {p.skills.length > 0 && (
                          <div className="skill-chips" style={{ marginTop: "6px" }}>
                            {p.skills.map((s) => <span key={s} className="skill-chip">{s}</span>)}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="tstack">
              <div className="panel">
                <div className="ph"><span className="lbl ink">Apply to profile</span></div>
                <div className="pb tstack">
                  <div className="diff">
                    <span className="lbl" />
                    <span className="lbl">Now</span>
                    <span className="lbl">From resume</span>
                    {FIELDS.map((f) => {
                      const suggested = parse.result.profile_suggestion[f];
                      const current = parse.profile[f];
                      const none = isEmpty(suggested);
                      const same = !none && String(current) === String(suggested);
                      return (
                        <React.Fragment key={f}>
                          <label className="trow" style={{ gap: "6px", cursor: none || same ? "default" : "pointer" }}>
                            <input
                              type="checkbox"
                              disabled={none || same}
                              checked={fields.has(f)}
                              onChange={() =>
                                setFields((prev) => {
                                  const next = new Set(prev);
                                  if (next.has(f)) next.delete(f);
                                  else next.add(f);
                                  return next;
                                })
                              }
                              style={{ accentColor: "var(--blue)" }}
                            />
                            <span className="lbl ink">{FIELD_LABEL[f]}</span>
                          </label>
                          <span className="old">{isEmpty(current) ? "—" : String(current)}</span>
                          <span className="new">
                            {none ? <span className="tsub">Not found</span> : same ? <span className="tsub">Same</span> : String(suggested)}
                            {f === "cgpa" && !none && parse.result.profile_suggestion.cgpa_scale && (
                              <span className="tsub"> / {parse.result.profile_suggestion.cgpa_scale}</span>
                            )}
                          </span>
                        </React.Fragment>
                      );
                    })}
                  </div>
                  {FIELDS.some((f) => fields.has(f) && !isEmpty(parse.profile[f])) && (
                    <div className="tnote warn">Ticked fields that already have a value will be replaced.</div>
                  )}
                  <button
                    type="button"
                    className="btn btn-blue btn-block"
                    disabled={!!busy || (!picked.size && !fields.size)}
                    onClick={apply}
                  >
                    {busy === "applying" ? (
                      "Updating profile…"
                    ) : !picked.size && !fields.size ? (
                      pickable.length ? "Select skills to add" : "Everything is on your profile"
                    ) : (
                      <>
                        <Icon name="check" size={14} />
                        Add {picked.size} skill{picked.size === 1 ? "" : "s"}
                        {fields.size ? ` and ${fields.size} field${fields.size === 1 ? "" : "s"}` : ""}
                      </>
                    )}
                  </button>
                  <p className="tsub">Only adds — nothing is removed from your profile. You can edit levels later in Skills profile.</p>
                </div>
              </div>

              <div className="panel">
                <div className="ph"><span className="lbl ink">Resume health</span></div>
                <div className="pb">
                  <div className="trow" style={{ gap: "14px", alignItems: "center", marginBottom: parse.result.quality.tips.length ? "12px" : 0 }}>
                    <div
                      className={`ring ${parse.result.quality.score >= 75 ? "green" : parse.result.quality.score < 50 ? "red" : ""}`}
                      style={{ ["--p" as any]: parse.result.quality.score }}
                    >
                      <span>{parse.result.quality.score}</span>
                    </div>
                    <span className="tsub" style={{ flex: 1 }}>
                      {parse.result.quality.tips.length
                        ? `${parse.result.quality.tips.length} quick improvement${parse.result.quality.tips.length === 1 ? "" : "s"} would help employers and the matcher.`
                        : "Clear, complete and easy to match. Nice work."}
                    </span>
                  </div>
                  {parse.result.quality.tips.length > 0 && (
                    <div className="check">
                      {parse.result.quality.tips.map((tip) => (
                        <div key={tip} className="ci todo">
                          <span className="box" />
                          <span className="t"><b style={{ fontWeight: 500 }}>{tip}</b></span>
                          <span className="st">Tip</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              <div className="panel">
                <div className="ph"><span className="lbl ink">Read from</span><span className="tg">{parse.kind}</span></div>
                <div className="pb">
                  <div className="kv">
                    <div><span className="lbl">File</span><b style={{ wordBreak: "break-all" }}>{parse.filename}</b></div>
                    <div><span className="lbl">Read</span><b>{formatDate(parse.parsed_at)}</b></div>
                    {parse.result.contact.name && <div><span className="lbl">Name</span><b>{parse.result.contact.name}</b></div>}
                    {parse.result.contact.email && <div><span className="lbl">Email</span><b style={{ wordBreak: "break-all" }}>{parse.result.contact.email}</b></div>}
                    {parse.result.contact.phone && <div><span className="lbl">Phone</span><b>{parse.result.contact.phone}</b></div>}
                    {parse.result.contact.location && <div><span className="lbl">Location</span><b>{parse.result.contact.location}</b></div>}
                  </div>
                </div>
              </div>

              {uploadZone(true)}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
