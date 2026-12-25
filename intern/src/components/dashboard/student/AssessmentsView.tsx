"use client";

import React, { useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import {
  fetchAssessment,
  fetchAssessments,
  fetchMyBadges,
  isApiEnabled,
  submitAssessmentAttempt,
} from "../../../lib/api";
import type {
  AssessmentAttemptDto,
  AssessmentDetailDto,
  AssessmentSummaryDto,
  SkillBadgeDto,
} from "../../../types";
import { Icon } from "../../icons/Icons";

export function AssessmentsView() {
  const { toast } = useApp();
  const [items, setItems] = useState<AssessmentSummaryDto[]>([]);
  const [badges, setBadges] = useState<SkillBadgeDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [active, setActive] = useState<AssessmentDetailDto | null>(null);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [result, setResult] = useState<AssessmentAttemptDto | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [catalog, mine] = await Promise.all([fetchAssessments(), fetchMyBadges()]);
      setItems(catalog.items || []);
      setBadges(mine.items || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load assessments");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!isApiEnabled) {
      setLoading(false);
      return;
    }
    load();
  }, []);

  async function start(skill: string) {
    setBusy(true);
    setResult(null);
    setAnswers({});
    try {
      setActive(await fetchAssessment(skill));
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not open assessment");
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!active) return;
    setBusy(true);
    try {
      const attempt = await submitAssessmentAttempt(
        active.skill,
        active.questions.map((_, index) => answers[index] ?? -1)
      );
      setResult(attempt);
      await load();
      toast(
        attempt.passed
          ? `${active.skill} verified at ${attempt.score}%`
          : `Scored ${attempt.score}% — 70% needed to verify`
      );
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not submit the attempt");
    } finally {
      setBusy(false);
    }
  }

  const answered = active
    ? active.questions.every((_, index) => answers[index] !== undefined)
    : false;

  return (
    <>
      <div className="dpane-h">
        <div>
          <h2>Skill assessments</h2>
          <p>Turn a claimed skill into evidence employers can see.</p>
        </div>
        <span className="tg green">
          {badges.length} verified
        </span>
      </div>

      {badges.length > 0 && (
        <div className="panel" style={{ marginBottom: 16 }}>
          <div className="ph">
            <span className="lbl">Verified badges</span>
            <span className="lbl">{badges.length} earned</span>
          </div>
          <div className="pb" style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {badges.map((badge) => (
              <span
                key={badge.skill}
                className="tg green"
                title={`Awarded ${badge.awarded_at ? new Date(badge.awarded_at).toLocaleDateString() : ""}`}
              >
                <Icon name="shield-check" size={11} /> {badge.skill} · {badge.score}%
              </span>
            ))}
          </div>
        </div>
      )}

      {error && (
        <div className="panel" style={{ marginBottom: 16 }}>
          <div className="pb" style={{ color: "var(--red)" }}>{error}</div>
        </div>
      )}

      {active ? (
        <div className="panel">
          <div className="ph">
            <span className="lbl">
              {active.title} · {active.level}
            </span>
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              onClick={() => {
                setActive(null);
                setResult(null);
              }}
            >
              <Icon name="x" size={12} /> Close
            </button>
          </div>
          <div className="pb" style={{ display: "grid", gap: 18 }}>
            {result ? (
              <div style={{ display: "grid", gap: 14 }}>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 12,
                    background: result.passed ? "var(--green-tint)" : "var(--red-tint)",
                    borderRadius: "var(--r-md)",
                    padding: "14px 16px",
                  }}
                >
                  <span
                    style={{
                      fontWeight: 800,
                      fontSize: "var(--fs-2xl)",
                      color: result.passed ? "var(--green)" : "var(--red)",
                    }}
                  >
                    {result.score}%
                  </span>
                  <div>
                    <div style={{ fontWeight: 600, color: "var(--ink)" }}>
                      {result.passed ? "Passed — badge awarded" : "Not passed yet"}
                    </div>
                    <div style={{ fontSize: "var(--fs-sm)", color: "var(--ink-2)" }}>
                      {result.correct} of {result.total} correct · {active.pass_score}% needed
                    </div>
                  </div>
                </div>
                <div style={{ display: "grid", gap: 8 }}>
                  {active.questions.map((question, index) => (
                    <div
                      key={question.prompt}
                      style={{
                        borderLeft: "2px solid var(--rule)",
                        paddingLeft: 10,
                        fontSize: "var(--fs-sm)",
                        color: "var(--ink-2)",
                      }}
                    >
                      <div style={{ fontWeight: 600, color: "var(--ink)" }}>
                        {index + 1}. {question.prompt}
                      </div>
                      <div>{result.explanations[index]}</div>
                    </div>
                  ))}
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => {
                      setResult(null);
                      setAnswers({});
                    }}
                  >
                    Try again
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm btn-blue"
                    onClick={() => {
                      setActive(null);
                      setResult(null);
                    }}
                  >
                    Back to list
                  </button>
                </div>
              </div>
            ) : (
              <>
                <p style={{ margin: 0, color: "var(--muted)" }}>
                  {active.questions.length} questions · pass mark {active.pass_score}%.
                  Answers are graded on the server.
                </p>
                {active.questions.map((question, qIndex) => (
                  <div key={question.prompt} style={{ display: "grid", gap: 8 }}>
                    <div style={{ fontWeight: 600 }}>
                      {qIndex + 1}. {question.prompt}
                    </div>
                    {question.options.map((option, oIndex) => (
                      <label
                        key={option}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 8,
                          border: "1px solid var(--rule)",
                          borderRadius: "var(--r-sm)",
                          padding: "8px 10px",
                          cursor: "pointer",
                          background:
                            answers[qIndex] === oIndex ? "var(--blue-tint)" : "var(--white)",
                        }}
                      >
                        <input
                          type="radio"
                          name={`q-${qIndex}`}
                          checked={answers[qIndex] === oIndex}
                          onChange={() => setAnswers((prev) => ({ ...prev, [qIndex]: oIndex }))}
                        />
                        <span style={{ fontSize: "var(--fs-sm)" }}>{option}</span>
                      </label>
                    ))}
                  </div>
                ))}
                <div>
                  <button
                    type="button"
                    className="btn btn-sm btn-blue"
                    onClick={submit}
                    disabled={busy || !answered}
                  >
                    <Icon name="check" size={13} /> Submit answers
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      ) : (
        <div className="panel">
          <div className="ph">
            <span className="lbl">Available assessments</span>
            <span className="lbl">{items.length} skills</span>
          </div>
          {loading ? (
            <div className="pb" style={{ color: "var(--muted)" }}>Loading…</div>
          ) : items.length === 0 ? (
            <div className="pb" style={{ textAlign: "center", padding: "34px 20px" }}>
              <div style={{ fontSize: "var(--fs-lg)", fontWeight: 600 }}>
                No assessments available
              </div>
              <div style={{ marginTop: 4, color: "var(--muted)" }}>
                Check back after your profile is set up.
              </div>
            </div>
          ) : (
            <div>
              {items.map((item, index) => (
                <div
                  key={item.skill}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 12,
                    padding: "11px 14px",
                    borderTop: index === 0 ? "none" : "1px solid var(--rule)",
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <span style={{ fontWeight: 600 }}>{item.title}</span>
                      {item.passed && (
                        <span className="tg green">
                          <Icon name="check" size={10} /> verified
                        </span>
                      )}
                      {!item.passed && item.attempted && (
                        <span className="tg gold">best {item.best_score}%</span>
                      )}
                    </div>
                    <div style={{ marginTop: 2, fontSize: "var(--fs-xs)", color: "var(--muted)" }}>
                      {item.skill} · {item.category} · {item.question_count} questions ·{" "}
                      {item.level}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => start(item.skill)}
                    disabled={busy}
                  >
                    {item.attempted ? "Retake" : "Start"}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </>
  );
}
