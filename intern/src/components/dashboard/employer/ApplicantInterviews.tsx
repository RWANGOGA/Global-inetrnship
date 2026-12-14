"use client";

// Interviews for one applicant: set up an AI interview (Groq drafts the
// questions and criteria, the employer edits them), follow its progress, and
// read the report. Interviews with a person are listed here too.
import React, { useCallback, useEffect, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { fetchOrgInterviews, type InterviewDto } from "../../../lib/api";
import {
  cancelAiInterview,
  downloadInterviewIcs,
  draftAiInterview,
  errorText,
  fetchAiInterviewReport,
  fetchAiInterviews,
  fetchAudioUrl,
  rescoreAiInterview,
  sendAiInterview,
  type AiInterview,
  type CriterionWeight,
  type InterviewCriterion,
} from "../../../lib/talent";

const WEIGHTS: { key: CriterionWeight; label: string }[] = [
  { key: "must", label: "Must have" },
  { key: "important", label: "Important" },
  { key: "nice", label: "Good to have" },
];
const STATUS: Record<AiInterview["status"], [string, string]> = {
  invited: ["Waiting for the candidate", "gold"],
  in_progress: ["In progress", "gold"],
  completed: ["Finished", "green"],
  cancelled: ["Cancelled", ""],
  expired: ["Deadline passed", ""],
};
const RECOMMEND: Record<string, [string, string]> = {
  advance: ["AI suggests: move forward", "green"],
  maybe: ["AI suggests: maybe", "gold"],
  not_now: ["AI suggests: not now", "red"],
};

function inDays(n: number): string {
  const d = new Date();
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
}

function AnswerAudio({ interviewId, answerId }: { interviewId: string; answerId: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);
  if (url) return <audio controls src={url} style={{ height: "32px", width: "100%", maxWidth: "320px" }} autoPlay />;
  return (
    <button type="button" className="btn btn-sm btn-ghost" disabled={failed}
      onClick={() => fetchAudioUrl(`/ai-interviews/${interviewId}/answers/${answerId}/audio`).then(setUrl).catch(() => setFailed(true))}>
      <Icon name="mic" size={12} /> {failed ? "Recording unavailable" : "Play recording"}
    </button>
  );
}

function Report({ iv, onRescore }: { iv: AiInterview; onRescore: () => void }) {
  const r = iv.report || {};
  const rec = r.recommendation ? RECOMMEND[r.recommendation] : null;
  const flagged = iv.signals.tab_hidden + iv.signals.window_blur + iv.signals.pasted;
  return (
    <div style={{ display: "grid", gap: "16px" }}>
      {r.status === "ready" ? (
        <>
          <div className="kpis" style={{ gridTemplateColumns: "repeat(3, 1fr)", marginBottom: 0 }}>
            <div className="kpi"><b>{r.overall}</b><span className="lbl">Overall score / 10</span></div>
            <div className="kpi"><b>{iv.answered}/{iv.questions.length}</b><span className="lbl">Questions answered</span></div>
            <div className="kpi"><b style={{ fontSize: "20px" }}>{rec ? <span className={`tg ${rec[1]}`}>{rec[0]}</span> : "—"}</b><span className="lbl">You make the decision</span></div>
          </div>
          {r.summary && <p style={{ margin: 0, fontSize: "var(--fs-sm)" }}>{r.summary}</p>}
          <div style={{ display: "grid", gap: "10px" }}>
            {(r.criteria || []).map((c) => (
              <div key={c.name} style={{ border: "1px solid var(--rule)", borderRadius: "var(--r-md)", padding: "10px 12px" }}>
                <div className="bar-row" style={{ gridTemplateColumns: "minmax(140px, 220px) 1fr 50px" }}>
                  <span><b>{c.name}</b> <span className="tsub" style={{ fontSize: "var(--fs-xs)" }}>· {WEIGHTS.find((w) => w.key === c.weight)?.label}</span></span>
                  <div className="bar-track"><div className="bar-fill" style={{ width: `${c.score * 10}%` }} /></div>
                  <span style={{ textAlign: "right" }}><b>{c.score}</b>/10</span>
                </div>
                {c.evidence && <p style={{ margin: "8px 0 0", fontSize: "var(--fs-sm)", fontStyle: "italic" }}>“{c.evidence}”</p>}
                {c.comment && <p className="tsub" style={{ margin: "4px 0 0", fontSize: "var(--fs-xs)" }}>{c.comment}</p>}
              </div>
            ))}
          </div>
          <div className="dgrid2">
            <div><span className="lbl">Strengths</span><ul style={{ margin: "6px 0 0", paddingLeft: "18px", listStyle: "disc", fontSize: "var(--fs-sm)" }}>{(r.strengths || []).map((s) => <li key={s}>{s}</li>)}</ul></div>
            <div><span className="lbl">Gaps</span><ul style={{ margin: "6px 0 0", paddingLeft: "18px", listStyle: "disc", fontSize: "var(--fs-sm)" }}>{(r.gaps || []).map((s) => <li key={s}>{s}</li>)}</ul></div>
          </div>
        </>
      ) : (
        <div className="tnote warn">
          {r.reason || "The AI score isn't ready yet."}{" "}
          <button type="button" className="linklike" onClick={onRescore}>Score now</button>
        </div>
      )}

      <div className={`tnote ${flagged ? "warn" : ""}`}>
        <b>Integrity signals:</b> left the tab {iv.signals.tab_hidden}×, window lost focus {iv.signals.window_blur}×, pasted text {iv.signals.pasted}×.
        {" "}These are signals to look into, not proof of cheating.
      </div>

      <div>
        <span className="lbl">Questions and answers</span>
        <ol style={{ margin: "8px 0 0", padding: 0, listStyle: "none", display: "grid", gap: "10px" }}>
          {(iv.answers || []).map((a) => (
            <li key={a.id} style={{ border: "1px solid var(--rule)", borderRadius: "var(--r-md)", padding: "10px 12px", marginLeft: a.is_follow_up ? "24px" : 0 }}>
              <div style={{ fontSize: "var(--fs-xs)", color: "var(--muted)" }}>
                {a.is_follow_up ? "AI follow-up" : `Question ${a.q_index + 1}`} · {a.mode === "voice" ? "spoken" : "typed"} · {a.seconds}s
              </div>
              <p style={{ margin: "4px 0", fontWeight: 600, fontSize: "var(--fs-sm)" }}>{a.question}</p>
              <p style={{ margin: 0, whiteSpace: "pre-wrap", fontSize: "var(--fs-sm)" }}>{a.answer}</p>
              {a.has_audio && <div style={{ marginTop: "6px" }}><AnswerAudio interviewId={iv.id} answerId={a.id} /></div>}
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

export function ApplicantInterviews({ applicationId, candidateName, onSchedulePerson, onChanged }: {
  applicationId: string;
  candidateName: string;
  onSchedulePerson: () => void;
  onChanged: () => void;
}) {
  const { toast, openModal, closeModal } = useApp();
  const [items, setItems] = useState<AiInterview[]>([]);
  const [people, setPeople] = useState<InterviewDto[]>([]);
  const [loading, setLoading] = useState(true);
  const [setup, setSetup] = useState(false);
  const [drafting, setDrafting] = useState(false);
  const [questions, setQuestions] = useState<string[]>([]);
  const [criteria, setCriteria] = useState<InterviewCriterion[]>([]);
  const [deadline, setDeadline] = useState(inDays(5));
  const [seconds, setSeconds] = useState(120);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState<AiInterview | null>(null);

  const load = useCallback(async () => {
    try {
      const [ai, all] = await Promise.all([fetchAiInterviews(applicationId), fetchOrgInterviews().catch(() => [] as InterviewDto[])]);
      setItems(ai);
      setPeople(all.filter((i) => i.application_id === applicationId && (i.kind || "human") !== "ai"));
    } finally {
      setLoading(false);
    }
  }, [applicationId]);

  useEffect(() => { void load(); }, [load]);

  async function startSetup() {
    setSetup(true);
    setDrafting(true);
    setError("");
    try {
      const d = await draftAiInterview(applicationId);
      setQuestions(d.questions);
      setCriteria(d.criteria);
      if (d.source === "template") toast("Drafted from the listing's requirements — edit as you like");
    } catch (e) {
      setError(errorText(e, "Could not draft questions."));
      setQuestions(["", "", ""]);
      setCriteria([{ name: "Communication", weight: "important", description: "" }]);
    } finally {
      setDrafting(false);
    }
  }

  async function send() {
    const qs = questions.map((q) => q.trim()).filter(Boolean);
    const cs = criteria.filter((c) => c.name.trim().length >= 2);
    if (qs.length < 3) return setError("Add at least 3 questions.");
    if (!cs.length) return setError("Add at least one scoring criterion.");
    setBusy(true);
    setError("");
    try {
      await sendAiInterview({ application_id: applicationId, questions: qs, criteria: cs.map(({ name, weight, description }) => ({ name: name.trim(), weight, description })), deadline, answer_seconds: seconds, message: message.trim() });
      toast(`AI interview sent to ${candidateName || "the candidate"}`);
      setSetup(false);
      onChanged();
      await load();
    } catch (e) {
      setError(errorText(e, "Could not send the interview."));
    } finally {
      setBusy(false);
    }
  }

  async function view(id: string) {
    try {
      setOpen(await fetchAiInterviewReport(id));
    } catch (e) {
      toast(errorText(e, "Could not open the report."));
    }
  }

  function cancel(iv: AiInterview) {
    openModal("Cancel this AI interview?", <p className="tsub" style={{ fontSize: "var(--fs-sm)" }}>The candidate will be told and can no longer answer.</p>, "Cancel interview", async () => {
      try {
        await cancelAiInterview(iv.id);
        closeModal();
        toast("Interview cancelled");
        await load();
      } catch (e) {
        toast(errorText(e, "Could not cancel."));
      }
    });
  }

  if (open) {
    return (
      <div>
        <div className="trow" style={{ justifyContent: "space-between", marginBottom: "14px", gap: "10px", flexWrap: "wrap" }}>
          <div>
            <h3 style={{ margin: 0 }}>AI interview report</h3>
            <span className="tsub" style={{ fontSize: "var(--fs-xs)" }}>{open.completed_at ? `Finished ${open.completed_at.slice(0, 10)}` : STATUS[open.status][0]}</span>
          </div>
          <button type="button" className="btn btn-sm" onClick={() => setOpen(null)}><Icon name="chevron-left" size={12} /> All interviews</button>
        </div>
        <Report iv={open} onRescore={async () => {
          try {
            setOpen(await rescoreAiInterview(open.id));
          } catch (e) {
            toast(errorText(e, "Could not score yet."));
          }
        }} />
      </div>
    );
  }

  return (
    <div style={{ display: "grid", gap: "18px" }}>
      <div className="trow" style={{ justifyContent: "space-between", gap: "10px", flexWrap: "wrap" }}>
        <div>
          <h3 style={{ margin: 0 }}>Interviews</h3>
          <p className="tsub" style={{ margin: "4px 0 0", fontSize: "var(--fs-sm)" }}>
            An AI interview runs in the candidate's dashboard: questions are read aloud, answered by voice or typing, and scored for you.
          </p>
        </div>
        {!setup && (
          <span className="trow" style={{ gap: "8px" }}>
            <button type="button" className="btn btn-sm" onClick={onSchedulePerson}><Icon name="clock" size={12} /> With a person</button>
            <button type="button" className="btn btn-sm btn-blue" onClick={startSetup}><Icon name="mic" size={12} /> Set up AI interview</button>
          </span>
        )}
      </div>

      {setup && (
        <div className="panel">
          <div className="ph">
            <span className="lbl">New AI interview</span>
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setSetup(false)}>Cancel</button>
          </div>
          {drafting ? (
            <div className="pb tsub">Drafting questions from the listing and the applicant…</div>
          ) : (
            <div className="pb form">
              <div className="field">
                <label>Questions ({questions.length}/10)</label>
                <div style={{ display: "grid", gap: "8px" }}>
                  {questions.map((q, i) => (
                    <div key={i} className="trow" style={{ gap: "8px" }}>
                      <span className="tsub" style={{ width: "20px" }}>{i + 1}.</span>
                      <input aria-label={`Question ${i + 1}`} value={q} maxLength={300} style={{ flex: 1 }}
                        onChange={(e) => setQuestions(questions.map((x, j) => (j === i ? e.target.value : x)))} />
                      <button type="button" className="btn btn-sm btn-ghost" aria-label={`Remove question ${i + 1}`} disabled={questions.length <= 3}
                        onClick={() => setQuestions(questions.filter((_, j) => j !== i))}><Icon name="x" size={12} /></button>
                    </div>
                  ))}
                </div>
                {questions.length < 10 && (
                  <button type="button" className="btn btn-sm" style={{ marginTop: "8px" }} onClick={() => setQuestions([...questions, ""])}>
                    <Icon name="plus" size={12} /> Add question
                  </button>
                )}
              </div>
              <div className="field" style={{ marginTop: "14px" }}>
                <label>How answers are scored</label>
                <div style={{ display: "grid", gap: "8px" }}>
                  {criteria.map((c, i) => (
                    <div key={i} className="trow" style={{ gap: "8px" }}>
                      <input aria-label={`Criterion ${i + 1}`} value={c.name} maxLength={60} style={{ flex: 1 }} placeholder="e.g. Communication"
                        onChange={(e) => setCriteria(criteria.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
                      <select aria-label={`Weight of criterion ${i + 1}`} value={c.weight} style={{ width: "150px" }}
                        onChange={(e) => setCriteria(criteria.map((x, j) => (j === i ? { ...x, weight: e.target.value as CriterionWeight } : x)))}>
                        {WEIGHTS.map((w) => <option key={w.key} value={w.key}>{w.label}</option>)}
                      </select>
                      <button type="button" className="btn btn-sm btn-ghost" aria-label={`Remove criterion ${i + 1}`} disabled={criteria.length <= 1}
                        onClick={() => setCriteria(criteria.filter((_, j) => j !== i))}><Icon name="x" size={12} /></button>
                    </div>
                  ))}
                </div>
                {criteria.length < 8 && (
                  <button type="button" className="btn btn-sm" style={{ marginTop: "8px" }} onClick={() => setCriteria([...criteria, { name: "", weight: "important", description: "" }])}>
                    <Icon name="plus" size={12} /> Add criterion
                  </button>
                )}
              </div>
              <div className="row2" style={{ gridTemplateColumns: "1fr 1fr", gap: "12px", marginTop: "14px" }}>
                <div className="field">
                  <label htmlFor="aiDeadline">Answer by</label>
                  <input id="aiDeadline" type="date" value={deadline} min={inDays(0)} onChange={(e) => setDeadline(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor="aiSeconds">Time per answer</label>
                  <select id="aiSeconds" value={seconds} onChange={(e) => setSeconds(Number(e.target.value))}>
                    <option value={60}>1 minute</option>
                    <option value={120}>2 minutes</option>
                    <option value={180}>3 minutes</option>
                    <option value={300}>5 minutes</option>
                  </select>
                </div>
              </div>
              <div className="field" style={{ marginTop: "12px" }}>
                <label htmlFor="aiMsg">Message to the candidate (optional)</label>
                <textarea id="aiMsg" rows={2} maxLength={500} value={message} onChange={(e) => setMessage(e.target.value)}
                  placeholder="Thanks for applying — please complete this short interview." />
              </div>
              {error && <div className="tnote err" style={{ marginTop: "10px" }}>{error}</div>}
              <div className="trow" style={{ justifyContent: "flex-end", marginTop: "14px" }}>
                <button type="button" className="btn btn-blue btn-sm" disabled={busy} onClick={send}>
                  <Icon name="send" size={12} /> {busy ? "Sending…" : "Send AI interview"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {loading ? (
        <div className="tsub">Loading interviews…</div>
      ) : (
        <>
          {items.length > 0 && (
            <div className="panel">
              <div className="ph"><span className="lbl">AI interviews</span><span className="lbl">{items.length}</span></div>
              <table className="dtable">
                <tbody>
                  {items.map((iv) => (
                    <tr key={iv.id}>
                      <td className="who">
                        <b>{iv.questions.length} questions · {Math.round(iv.answer_seconds / 60)} min per answer</b>
                        <span>Sent {iv.created_at.slice(0, 10)}{iv.deadline ? ` · answer by ${iv.deadline}` : ""}</span>
                      </td>
                      <td><span className={`tg ${STATUS[iv.status][1]}`}>{STATUS[iv.status][0]}</span></td>
                      <td>{iv.status === "completed" ? (iv.report.status === "ready" ? <b>{iv.report.overall}/10</b> : "Score pending") : `${iv.answered}/${iv.questions.length} answered`}</td>
                      <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                        {(iv.status === "completed" || iv.answered > 0) && <button type="button" className="btn btn-sm btn-ghost" onClick={() => view(iv.id)}>View report</button>}
                        {(iv.status === "invited" || iv.status === "in_progress") && <button type="button" className="btn btn-sm btn-ghost" onClick={() => cancel(iv)}>Cancel</button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {people.length > 0 && (
            <div className="panel">
              <div className="ph"><span className="lbl">With a person</span><span className="lbl">{people.length}</span></div>
              <table className="dtable">
                <tbody>
                  {people.map((p) => (
                    <tr key={p.id}>
                      <td className="who"><b>{new Date(p.scheduled_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</b><span>{p.mode} · {p.duration_minutes} min{p.location ? ` · ${p.location}` : ""}</span></td>
                      <td><span className="tg">{p.status}</span></td>
                      <td style={{ textAlign: "right" }}><button type="button" className="btn btn-sm btn-ghost" onClick={() => downloadInterviewIcs(p.id).catch((e) => toast(errorText(e, "Could not download.")))}>Calendar file</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!items.length && !people.length && !setup && (
            <div className="catalog-state">No interviews yet for this applicant.</div>
          )}
        </>
      )}
    </div>
  );
}

export default ApplicantInterviews;
