"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import {
  AssessmentAttempt,
  AssessmentCatalogue,
  AssessmentItem,
  AssessmentResult,
  errorText,
  fetchAssessments,
  formatDate,
  startAssessment,
  submitAssessment,
} from "../../../lib/talent";

type Filter = "all" | "profile" | "verified" | "todo";
const LETTERS = ["A", "B", "C", "D"];

function draftKey(id: string) {
  return `intern:assessment:${id}`;
}
function loadDraft(id: string): Record<string, number> {
  try {
    return JSON.parse(window.sessionStorage.getItem(draftKey(id)) || "{}");
  } catch {
    return {};
  }
}
function saveDraft(id: string, answers: Record<string, number>) {
  try {
    window.sessionStorage.setItem(draftKey(id), JSON.stringify(answers));
  } catch {
    /* storage unavailable — answers still live in memory */
  }
}
function clearDraft(id: string) {
  try {
    window.sessionStorage.removeItem(draftKey(id));
  } catch {
    /* ignore */
  }
}

function clock(seconds: number) {
  const s = Math.max(0, seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function StatusTag({ item }: { item: AssessmentItem }) {
  if (item.badge) return <span className="tg green" title={`${item.badge.level} · ${item.badge.score}%`}><Icon name="shield-check" size={10} /> {item.badge.score}%</span>;
  if (item.status === "in_progress") return <span className="tg blue">In progress</span>;
  if (item.status === "cooldown") return <span className="tg gold">Retry {formatDate(item.retry_at)}</span>;
  if (item.status === "failed") return <span className="tg red">Best {item.best_score}%</span>;
  return <span className="tg">Not taken</span>;
}

export function AssessmentsView() {
  const { session, toast, isApiEnabled, student, addSkill, role } = useApp();
  const [catalogue, setCatalogue] = useState<AssessmentCatalogue | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [attempt, setAttempt] = useState<AssessmentAttempt | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [current, setCurrent] = useState(0);
  const [remaining, setRemaining] = useState(0);
  const [result, setResult] = useState<AssessmentResult | null>(null);
  const [busy, setBusy] = useState("");
  const submitting = useRef(false);
  const autoFired = useRef<string>("");

  const load = useCallback(async () => {
    setState("loading");
    try {
      setCatalogue(await fetchAssessments());
      setState("ready");
    } catch (e) {
      setError(errorText(e, "Could not load assessments."));
      setState("error");
    }
  }, []);

  useEffect(() => {
    if (isApiEnabled && session) void load();
  }, [isApiEnabled, session, load]);

  const submit = useCallback(
    async (auto = false) => {
      if (!attempt || submitting.current) return;
      submitting.current = true;
      setBusy("submit");
      try {
        const res = await submitAssessment(attempt.id, answers);
        clearDraft(attempt.id);
        setResult(res);
        setAttempt(null);
        toast(res.passed ? `Verified: ${res.skill}` : auto ? "Time is up — your answers were submitted" : "Assessment submitted");
        void fetchAssessments().then(setCatalogue).catch(() => undefined);
      } catch (e) {
        toast(errorText(e, "Could not submit. Check your connection and try again."));
      } finally {
        submitting.current = false;
        setBusy("");
      }
    },
    [attempt, answers, toast]
  );

  // Countdown. The server enforces the deadline; this keeps the candidate informed
  // and submits on their behalf when it reaches zero.
  useEffect(() => {
    if (!attempt) return;
    const deadline = new Date(`${attempt.expires_at}Z`).getTime();
    const tick = () => {
      const left = Math.round((deadline - Date.now()) / 1000);
      setRemaining(left);
      if (left <= 0 && autoFired.current !== attempt.id) {
        autoFired.current = attempt.id;
        void submit(true);
      }
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [attempt, submit]);

  async function begin(item: AssessmentItem) {
    setBusy(item.skill);
    setResult(null);
    try {
      const next = await startAssessment(item.skill);
      setAttempt(next);
      setAnswers({ ...next.answers, ...loadDraft(next.id) });
      setCurrent(0);
    } catch (e) {
      toast(errorText(e, "Could not start the assessment."));
      void load();
    } finally {
      setBusy("");
    }
  }

  function choose(questionId: string, option: number) {
    if (!attempt) return;
    setAnswers((prev) => {
      const next = { ...prev, [questionId]: option };
      saveDraft(attempt.id, next);
      return next;
    });
  }

  const items = catalogue?.items || [];
  const visible = useMemo(() => {
    switch (filter) {
      case "profile":
        return items.filter((i) => i.on_profile);
      case "verified":
        return items.filter((i) => i.badge);
      case "todo":
        return items.filter((i) => !i.badge);
      default:
        return items;
    }
  }, [items, filter]);
  const badges = items.filter((i) => i.badge);
  const unverifiedOnProfile = items.filter((i) => i.on_profile && !i.badge).length;

  if (!isApiEnabled) {
    return (
      <div>
        <div className="dpane-h"><div><h2>Skill assessments</h2><p>Prove a skill once; employers see the badge on every application.</p></div></div>
        <div className="catalog-state">Assessments need the BrighterWorks API. Connect the backend to use them.</div>
      </div>
    );
  }

  // ---- Taking an attempt ----------------------------------------------------
  if (attempt) {
    const q = attempt.questions[current];
    const answered = attempt.questions.filter((x) => answers[x.id] !== undefined).length;
    const total = attempt.questions.length;
    const low = remaining <= 60;
    return (
      <div>
        <div className="dpane-h">
          <div>
            <h2>{attempt.skill} assessment</h2>
            <p>Question {current + 1} of {total} · {answered} answered · pass mark {catalogue?.pass_mark ?? 70}%</p>
          </div>
          <div className="trow">
            <span className={`tg ${low ? "red" : "dark"}`} aria-live="polite">
              <Icon name="clock" size={10} /> <span className="mono">{clock(remaining)}</span>
            </span>
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              onClick={() => {
                setAttempt(null);
                toast("Saved. Return before the timer ends to finish.");
              }}
            >
              Save and exit
            </button>
          </div>
        </div>

        <div className="bar-track" style={{ marginBottom: "18px" }}>
          <div className="bar-fill" style={{ width: `${(answered / total) * 100}%` }} />
        </div>

        <div className="dsplit">
          <div className="panel">
            <div className="ph">
              <span className="lbl ink">Question {current + 1}</span>
              <span className="tsub">Choose one answer</span>
            </div>
            <div className="pb tstack">
              <p style={{ fontSize: "var(--fs-lg)", fontWeight: 600, lineHeight: 1.45, color: "var(--ink)" }}>{q.prompt}</p>
              {q.code && <pre className="qcode">{q.code}</pre>}
              <div className="qopts" role="radiogroup" aria-label={q.prompt}>
                {q.options.map((opt, i) => {
                  const on = answers[q.id] === i;
                  return (
                    <button
                      key={i}
                      type="button"
                      role="radio"
                      aria-checked={on}
                      className={`qopt ${on ? "on" : ""}`}
                      onClick={() => choose(q.id, i)}
                    >
                      <span className="k">{LETTERS[i]}</span>
                      <span>{opt}</span>
                      <span />
                    </button>
                  );
                })}
              </div>
              <div className="trow" style={{ justifyContent: "space-between", borderTop: "1px solid var(--rule)", paddingTop: "12px" }}>
                <button type="button" className="btn btn-sm" disabled={current === 0} onClick={() => setCurrent((c) => c - 1)}>
                  <Icon name="chevron-left" size={13} /> Previous
                </button>
                {current < total - 1 ? (
                  <button type="button" className="btn btn-sm btn-blue" onClick={() => setCurrent((c) => c + 1)}>
                    Next <Icon name="chevron-right" size={13} />
                  </button>
                ) : (
                  <button type="button" className="btn btn-sm btn-green" disabled={busy === "submit"} onClick={() => submit()}>
                    {busy === "submit" ? "Submitting…" : "Submit answers"}
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="tstack">
            <div className="panel">
              <div className="ph"><span className="lbl ink">Questions</span><span className="tsub">{answered}/{total}</span></div>
              <div className="pb tstack">
                <div className="qdots">
                  {attempt.questions.map((x, i) => (
                    <button
                      key={x.id}
                      type="button"
                      className={`${answers[x.id] !== undefined ? "done" : ""} ${i === current ? "on" : ""}`}
                      onClick={() => setCurrent(i)}
                      aria-label={`Question ${i + 1}${answers[x.id] !== undefined ? ", answered" : ""}`}
                    >
                      {i + 1}
                    </button>
                  ))}
                </div>
                {answered < total && <div className="tnote warn">{total - answered} unanswered — unanswered questions count as wrong.</div>}
                <button type="button" className="btn btn-sm btn-green btn-block" disabled={busy === "submit"} onClick={() => submit()}>
                  Submit now
                </button>
              </div>
            </div>
            <div className="tnote">
              Questions and option order are fixed when you start, so leaving and coming back keeps your place. The timer keeps running.
            </div>
          </div>
        </div>
      </div>
    );
  }

  // ---- Result ------------------------------------------------------------------
  if (result) {
    const tone = result.passed ? "green" : "red";
    const canAdd = role === "student" && result.passed && !student.skills.includes(result.skill);
    return (
      <div>
        <div className="dpane-h">
          <div>
            <h2>{result.skill}: {result.passed ? "verified" : result.status === "expired" ? "time ran out" : "not this time"}</h2>
            <p>{result.correct} of {result.total} correct · pass mark {result.pass_mark}%</p>
          </div>
          <button type="button" className="btn btn-sm" onClick={() => setResult(null)}>
            <Icon name="chevron-left" size={13} /> All assessments
          </button>
        </div>

        <div className="panel" style={{ marginBottom: "18px" }}>
          <div className="pb trow" style={{ gap: "18px", padding: "18px" }}>
            <div className={`ring ${tone}`} style={{ ["--p" as any]: result.score }}><span>{result.score}</span></div>
            <div style={{ flex: 1, minWidth: "220px" }}>
              {result.passed ? (
                <>
                  <b style={{ fontSize: "var(--fs-lg)" }}>You earned the {result.badge?.level || "Verified"} badge</b>
                  <p className="tsub" style={{ marginTop: "4px" }}>
                    Employers now see “{result.skill} · verified” on your applications and in talent search
                    {result.badge?.expires_at ? `, valid until ${formatDate(result.badge.expires_at)}` : ""}.
                  </p>
                </>
              ) : (
                <>
                  <b style={{ fontSize: "var(--fs-lg)" }}>Review the explanations below, then try again</b>
                  <p className="tsub" style={{ marginTop: "4px" }}>
                    {result.retry_at ? `You can retake ${result.skill} from ${formatDate(result.retry_at)}.` : "You can retake it now."}
                  </p>
                </>
              )}
            </div>
            {canAdd && (
              <button
                type="button"
                className="btn btn-sm btn-blue"
                onClick={() => {
                  addSkill(result.skill, "assessment");
                  toast(`${result.skill} added to your profile`);
                }}
              >
                <Icon name="plus" size={13} /> Add {result.skill} to profile
              </button>
            )}
          </div>
        </div>

        <div className="tstack">
          {result.review.map((r, idx) => (
            <div className="panel" key={r.id}>
              <div className="ph">
                <span className="lbl ink">Question {idx + 1}</span>
                <span className={`tg ${r.is_correct ? "green" : "red"}`}>{r.is_correct ? "Correct" : r.chosen === null ? "Unanswered" : "Incorrect"}</span>
              </div>
              <div className="pb tstack">
                <b style={{ fontSize: "var(--fs-md)" }}>{r.prompt}</b>
                {r.code && <pre className="qcode">{r.code}</pre>}
                <div className="qopts">
                  {r.options.map((opt, i) => {
                    const cls = i === r.correct_option ? "right" : i === r.chosen ? "wrong" : "";
                    return (
                      <button key={i} type="button" className={`qopt ${cls}`} disabled>
                        <span className="k">{LETTERS[i]}</span>
                        <span>{opt}</span>
                        <span className="tsub">{i === r.correct_option ? "Answer" : i === r.chosen ? "Your choice" : ""}</span>
                      </button>
                    );
                  })}
                </div>
                <div className="tnote">{r.explanation}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  // ---- Catalogue -------------------------------------------------------------------
  return (
    <div>
      <div className="dpane-h">
        <div>
          <h2>Skill assessments</h2>
          <p>
            {catalogue
              ? `${catalogue.questions_per_attempt} questions · ${Math.round(catalogue.time_limit_seconds / 60)} minutes · ${catalogue.pass_mark}% to pass. A pass puts a verified badge on every application.`
              : "Prove a skill once; employers see the badge on every application."}
          </p>
        </div>
      </div>

      {state === "loading" && <div className="catalog-state">Loading assessments…</div>}
      {state === "error" && (
        <div className="catalog-state catalog-state-error">
          {error} <button type="button" className="btn btn-sm" onClick={load}>Retry</button>
        </div>
      )}

      {state === "ready" && catalogue && (
        <>
          <div className="kpis">
            <div className="kpi"><b>{badges.length}</b><span className="lbl">Verified skills</span></div>
            <div className="kpi"><b>{items.length}</b><span className="lbl">Assessments available</span></div>
            <div className={`kpi ${unverifiedOnProfile ? "alert" : ""}`}>
              <b>{unverifiedOnProfile}</b>
              <span className="lbl">Profile skills to verify</span>
            </div>
            <div className="kpi"><b>{catalogue.retry_cooldown_hours}h</b><span className="lbl">Wait between retakes</span></div>
          </div>

          {badges.length > 0 && (
            <div className="panel" style={{ marginBottom: "18px" }}>
              <div className="ph"><span className="lbl ink">Your badges</span><span className="tsub">Visible to employers you apply to</span></div>
              <div className="pb skill-chips">
                {badges.map((b) => (
                  <span key={b.skill} className="tg green"><Icon name="shield-check" size={10} /> {b.skill} · {b.badge!.score}%</span>
                ))}
              </div>
            </div>
          )}

          <div className="otabs" role="tablist">
            {([
              ["all", `All (${items.length})`],
              ["profile", `On my profile (${items.filter((i) => i.on_profile).length})`],
              ["todo", `To verify (${items.filter((i) => !i.badge).length})`],
              ["verified", `Verified (${badges.length})`],
            ] as [Filter, string][]).map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={filter === key} className={`otab ${filter === key ? "on" : ""}`} onClick={() => setFilter(key)}>
                {label}
              </button>
            ))}
          </div>

          {visible.length === 0 ? (
            <div className="catalog-state">
              {filter === "profile" ? "None of your profile skills has an assessment yet." : "Nothing here yet."}
            </div>
          ) : (
            <div className="tgrid">
              {visible.map((item) => {
                const locked = item.status === "cooldown";
                const label =
                  item.status === "in_progress" ? "Resume" : item.attempts ? "Retake" : "Start";
                return (
                  <div className="tcard" key={item.skill}>
                    <div className="trow" style={{ justifyContent: "space-between" }}>
                      <span className="lbl">{item.category}</span>
                      {item.on_profile && <span className="tg blue">On profile</span>}
                    </div>
                    <h4>{item.skill}{item.badge && <span className="tg green" style={{ marginLeft: "8px", verticalAlign: "middle" }}>{item.badge.level}</span>}</h4>
                    <p>{item.about}</p>
                    <span className="tsub mono">
                      {item.questions} Q · {Math.round(item.time_limit_seconds / 60)} MIN · PASS {item.pass_mark}%
                      {item.attempts ? ` · ${item.attempts} ATTEMPT${item.attempts === 1 ? "" : "S"}` : ""}
                    </span>
                    <div className="tfoot">
                      <StatusTag item={item} />
                      <button
                        type="button"
                        className={`btn btn-sm ${item.badge ? "" : "btn-blue"}`}
                        disabled={locked || !!busy}
                        onClick={() => begin(item)}
                        title={locked ? `Available ${formatDate(item.retry_at)}` : undefined}
                      >
                        {busy === item.skill ? "Starting…" : locked ? "Cooling down" : label}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
