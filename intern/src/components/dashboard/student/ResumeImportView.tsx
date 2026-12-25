"use client";

import React, { useEffect, useRef, useState } from "react";
import { useApp } from "../../../context/AppContext";
import {
  applyParsedResume,
  fetchParsedResume,
  isApiEnabled,
  parseResumeFile,
  parseResumeText,
} from "../../../lib/api";
import type { ResumeParseDto } from "../../../types";
import { Icon } from "../../icons/Icons";

export function ResumeImportView() {
  const { toast } = useApp();
  const [parse, setParse] = useState<ResumeParseDto | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pasted, setPasted] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!isApiEnabled) {
      setLoading(false);
      return;
    }
    fetchParsedResume()
      .then((data) => {
        if (data) {
          setParse(data);
          setSelected(new Set(data.parsed.skills || []));
        }
      })
      .catch(() => undefined)
      .finally(() => setLoading(false));
  }, []);

  function acceptParse(data: ResumeParseDto) {
    setParse(data);
    setSelected(new Set(data.parsed.skills || []));
    setError("");
    if (!data.parsed.readable) {
      setError(data.parsed.warning || "This file could not be read.");
    }
  }

  async function handleFile(file: File | null) {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      acceptParse(await parseResumeFile(file));
      toast("Resume parsed");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not parse the file");
    } finally {
      setBusy(false);
    }
  }

  async function handlePaste() {
    if (!pasted.trim()) {
      setError("Paste some resume text first.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      acceptParse(await parseResumeText(pasted));
      toast("Text parsed");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not parse the text");
    } finally {
      setBusy(false);
    }
  }

  function toggle(skill: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(skill)) next.delete(skill);
      else next.add(skill);
      return next;
    });
  }

  async function handleApply() {
    if (!parse) return;
    setBusy(true);
    setError("");
    try {
      const result = await applyParsedResume({
        skills: Array.from(selected),
        headline: parse.parsed.headline,
        bio: parse.parsed.suggested_bio,
        github_url: parse.parsed.github_url,
        linkedin_url: parse.parsed.linkedin_url,
        portfolio_url: parse.parsed.portfolio_url,
      });
      toast(
        result.applied_skills.length
          ? `Added ${result.applied_skills.length} skill${result.applied_skills.length === 1 ? "" : "s"} to your profile`
          : "Profile updated"
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not apply the parse");
    } finally {
      setBusy(false);
    }
  }

  const parsed = parse?.parsed;
  const links = [
    { label: "GitHub", value: parsed?.github_url },
    { label: "LinkedIn", value: parsed?.linkedin_url },
    { label: "Portfolio", value: parsed?.portfolio_url },
  ].filter((l) => l.value);

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Resume import</h2>
          <p>Turn a CV into profile skills without retyping it.</p>
        </div>
      </div>

      <div style={{ display: "grid", gap: 16 }}>
        <div className="panel">
          <div className="ph">
            <span className="lbl">1 · Upload or paste</span>
            <span className="lbl">PDF · DOCX · TXT</span>
          </div>
          <div className="pb" style={{ display: "grid", gap: 14 }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
              <input
                ref={fileRef}
                type="file"
                accept=".pdf,.docx,.doc,.txt,.md"
                style={{ display: "none" }}
                onChange={(e) => handleFile(e.target.files?.[0] || null)}
              />
              <button
                type="button"
                className="btn btn-sm btn-blue"
                onClick={() => fileRef.current?.click()}
                disabled={busy}
              >
                <Icon name="upload" size={13} /> Choose file
              </button>
              <span style={{ fontSize: "var(--fs-sm)", color: "var(--muted)" }}>
                Up to 5 MB. Scanned PDFs without selectable text should be pasted instead.
              </span>
            </div>

            <div className="field">
              <label>Or paste your CV</label>
              <textarea
                value={pasted}
                onChange={(e) => setPasted(e.target.value)}
                placeholder="Paste the text of your CV here…"
                style={{ minHeight: 110 }}
              />
            </div>
            <div>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={handlePaste}
                disabled={busy || !pasted.trim()}
              >
                <Icon name="doc" size={13} /> Parse pasted text
              </button>
            </div>
            {busy && (
              <div style={{ fontSize: "var(--fs-sm)", color: "var(--muted)" }}>Reading…</div>
            )}
            {error && (
              <div style={{ fontSize: "var(--fs-sm)", color: "var(--red)" }}>{error}</div>
            )}
          </div>
        </div>

        {loading ? (
          <div className="panel">
            <div className="pb" style={{ color: "var(--muted)", fontSize: "var(--fs-sm)" }}>
              Loading…
            </div>
          </div>
        ) : parsed ? (
          <>
            <div className="panel">
              <div className="ph">
                <span className="lbl">2 · Review</span>
                <span className="lbl">
                  {parsed.word_count} words · {parsed.source}
                </span>
              </div>
              <div className="pb" style={{ display: "grid", gap: 18 }}>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
                    gap: 12,
                  }}
                >
                  <div>
                    <span className="lbl">Name</span>
                    <div style={{ fontWeight: 600 }}>{parsed.name || "Not detected"}</div>
                  </div>
                  <div>
                    <span className="lbl">Headline</span>
                    <div style={{ fontWeight: 600 }}>{parsed.headline || "Not detected"}</div>
                  </div>
                  <div>
                    <span className="lbl">Email</span>
                    <div>{parsed.email || "Not detected"}</div>
                  </div>
                  <div>
                    <span className="lbl">Phone</span>
                    <div>{parsed.phone || "Not detected"}</div>
                  </div>
                </div>

                <div>
                  <div className="lbl" style={{ marginBottom: 8 }}>
                    Skills found — untick anything you do not want
                  </div>
                  {parsed.skills.length === 0 ? (
                    <div style={{ fontSize: "var(--fs-sm)", color: "var(--muted)" }}>
                      No taxonomy skills were recognised. You can add them on the Skills
                      profile page.
                    </div>
                  ) : (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
                      {parsed.skills.map((skill) => {
                        const on = selected.has(skill);
                        return (
                          <button
                            key={skill}
                            type="button"
                            onClick={() => toggle(skill)}
                            className={`tg ${on ? "green" : ""}`}
                            style={{
                              border: "1px solid var(--rule-2)",
                              background: on ? undefined : "var(--white)",
                              color: on ? undefined : "var(--muted)",
                              cursor: "pointer",
                            }}
                          >
                            {on ? <Icon name="check" size={10} /> : <Icon name="x" size={10} />}
                            {skill}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>

                {links.length > 0 && (
                  <div>
                    <div className="lbl" style={{ marginBottom: 6 }}>
                      Links
                    </div>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                      {links.map((link) => (
                        <span
                          key={link.label}
                          style={{
                            border: "1px solid var(--rule)",
                            borderRadius: "var(--r-pill)",
                            padding: "4px 10px",
                            fontSize: "var(--fs-sm)",
                            color: "var(--ink-2)",
                          }}
                        >
                          {link.label}: {link.value}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {parsed.education.length > 0 && (
                  <div>
                    <div className="lbl" style={{ marginBottom: 6 }}>
                      Education clues
                    </div>
                    <ul style={{ margin: 0, paddingLeft: 18, color: "var(--ink-2)" }}>
                      {parsed.education.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {parsed.experience.length > 0 && (
                  <div>
                    <div className="lbl" style={{ marginBottom: 6 }}>
                      Experience clues
                    </div>
                    <ul style={{ margin: 0, paddingLeft: 18, color: "var(--ink-2)" }}>
                      {parsed.experience.slice(0, 6).map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {parsed.suggested_bio && (
                  <div>
                    <div className="lbl" style={{ marginBottom: 6 }}>
                      Suggested bio
                    </div>
                    <div
                      style={{
                        background: "var(--paper-2)",
                        borderRadius: "var(--r-md)",
                        padding: "12px 14px",
                        color: "var(--ink-2)",
                      }}
                    >
                      {parsed.suggested_bio}
                    </div>
                  </div>
                )}
              </div>
            </div>

            <div className="panel">
              <div className="ph">
                <span className="lbl">3 · Apply</span>
                <span className="lbl">{selected.size} selected</span>
              </div>
              <div className="pb" style={{ display: "grid", gap: 10 }}>
                <p style={{ margin: 0, color: "var(--muted)" }}>
                  Skills are merged into your profile. Headline, links and the suggested bio
                  are saved alongside them.
                </p>
                <div>
                  <button
                    type="button"
                    className="btn btn-sm btn-blue"
                    onClick={handleApply}
                    disabled={busy}
                  >
                    <Icon name="check" size={13} /> Apply to profile
                  </button>
                </div>
              </div>
            </div>
          </>
        ) : (
          !loading && (
            <div className="panel">
              <div className="pb" style={{ textAlign: "center", padding: "34px 20px" }}>
                <div style={{ fontSize: "var(--fs-lg)", fontWeight: 600 }}>
                  Nothing imported yet
                </div>
                <div style={{ marginTop: 4, color: "var(--muted)" }}>
                  Upload a CV or paste its text to see what we can read.
                </div>
              </div>
            </div>
          )
        )}
      </div>
    </>
  );
}
