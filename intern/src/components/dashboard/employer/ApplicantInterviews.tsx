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
  decideAiInterview,
  type AiInterview,
  type CriterionWeight,
  type InterviewDecision,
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

const DECISIONS: { key: InterviewDecision; label: string; tone: string; hint: string }[] = [
  { key: "advance", label: "Move forward", tone: "green", hint: "Next stage" },
  { key: "hold", label: "On hold", tone: "gold", hint: "Decide later" },
  { key: "reject", label: "Not selected", tone: "red", hint: "Close application" },
];

function ScoreRing({ value, max = 10, size = 92 }: { value: number | null; max?: number; size?: number }) {
  const r = size / 2 - 7;
  const c = 2 * Math.PI * r;
  const pct = value === null ? 0 : Math.max(0, Math.min(1, value / max));
  const color = pct >= 0.7 ? "var(--green)" : pct >= 0.5 ? "var(--gold)" : "var(--red)";
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-label={value === null ? "Not scored" : `${value} out of ${max}`}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--rule)" strokeWidth="7" />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth="7" strokeLinecap="round"
        strokeDasharray={`${c * pct} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      <text x="50%" y="50%" textAnchor="middle" dominantBaseline="central" style={{ fontWeight: 800, fontSize: size * 0.26, fill: "var(--ink)" }}>
        {value === null ? "—" : value}
      </text>
    </svg>
  );
}

function DecisionPanel({ iv, onSaved }: { iv: AiInterview; onSaved: (next: AiInterview) => void }) {
  const { toast } = useApp();
  const [choice, setChoice] = useState<InterviewDecision | "">(iv.decision || "");
  const [note, setNote] = useState(iv.decision_note || "");
  const [move, setMove] = useState(true);
  const [busy, setBusy] = useState(false);
  const finished = iv.status === "completed";
  const changed = choice !== (iv.decision || "") || note.trim() !== (iv.decision_note || "");

  async function save() {
    if (!choice) return;
    setBusy(true);
    try {
      const next = await decideAiInterview(iv.id, { decision: choice, note: note.trim(), update_stage: move && choice !== "hold" });
      onSaved(next);
      toast(next.moved_to ? `Decision saved · application moved to ${next.moved_to}` : "Decision saved");
    } catch (e) {
      toast(errorText(e, "Could not save the decision."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel ivd">
      <div className="ph"><span className="lbl ink">Your decision</span>{iv.decision && <span className={`tg ${DECISIONS.find((d) => d.key === iv.decision)?.tone}`}>{iv.decision_label}</span>}</div>
      <div className="pb">
        {!finished ? (
          <p className="tsub" style={{ margin: 0 }}>You can decide once the candidate has finished the interview.</p>
        ) : (
          <>
            <div className="ivd-opts">
              {DECISIONS.map((d) => (
                <button key={d.key} type="button" className={`ivd-opt ${d.tone} ${choice === d.key ? "on" : ""}`} onClick={() => setChoice(d.key)}>
                  <b>{d.label}</b><span>{d.hint}</span>
                </button>
              ))}
            </div>
            <textarea rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)}
              placeholder="Why? (optional — this also teaches the AI your bar)" className="ivd-note" />
            <div className="ivd-foot">
              {choice && choice !== "hold" ? (
                <label className="ivr-toggle"><input type="checkbox" checked={move} onChange={(e) => setMove(e.target.checked)} />
                  {choice === "reject" ? "Also mark the application as not selected" : "Also move the application to the next stage"}
                </label>
              ) : <span />}
              <button type="button" className="btn btn-sm btn-blue" disabled={!choice || busy || !changed} onClick={save}>
                {busy ? "Saving…" : iv.decision ? "Update decision" : "Save decision"}
              </button>
            </div>
            {iv.decided_at && <p className="tsub" style={{ margin: "8px 0 0", fontSize: "var(--fs-xs)" }}>Decided {iv.decided_at.slice(0, 10)}</p>}
          </>
        )}
      </div>
    </div>
  );
}

function Report({ iv, onRescore, onSaved }: { iv: AiInterview; onRescore: () => void; onSaved: (next: AiInterview) => void }) {
  const r = iv.report || {};
  const rec = r.recommendation ? RECOMMEND[r.recommendation] : null;
  const flagged = iv.signals.tab_hidden + iv.signals.window_blur + iv.signals.pasted;
  const agrees = iv.decision && r.recommendation
    ? (iv.decision === "advance" && r.recommendation === "advance") || (iv.decision === "reject" && r.recommendation === "not_now") || (iv.decision === "hold" && r.recommendation === "maybe")
    : null;
  return (
    <div style={{ display: "grid", gap: "16px" }}>
      <div className="ivd-top">
        <div className="panel">
          <div className="ph"><span className="lbl ink">AI suggestion</span><span className="lbl">A starting point — not the decision</span></div>
          <div className="pb">
            {r.status === "ready" ? (
              <div className="ivd-ai">
                <ScoreRing value={r.overall ?? null} />
                <div>
                  {rec && <span className={`tg ${rec[1]}`}>{rec[0]}</span>}
                  {r.summary && <p style={{ margin: "8px 0 0" }}>{r.summary}</p>}
                  <p className="tsub" style={{ margin: "6px 0 0", fontSize: "var(--fs-xs)" }}>
                    {iv.answered}/{iv.questions.length} questions answered{agrees !== null ? (agrees ? " · your decision matches the AI" : " · you decided differently from the AI") : ""}
                  </p>
                </div>
              </div>
            ) : (
              <div className="tnote warn">
                {r.reason || "The AI score isn't ready yet."}{" "}
                {iv.status === "completed" && <button type="button" className="linklike" onClick={onRescore}>Score now</button>}
              </div>
            )}
          </div>
        </div>
        <DecisionPanel iv={iv} onSaved={onSaved} />
      </div>

      {r.status === "ready" && (
        <div className="panel">
          <div className="ph"><span className="lbl ink">Scores by criterion</span><span className="lbl">with what they said</span></div>
          <div className="pb" style={{ display: "grid", gap: 12 }}>
            {(r.criteria || []).map((c) => (
              <div key={c.name} className="ivd-crit">
                <div className="ivd-crit-h">
                  <b>{c.name}</b>
                  <span className="tsub">{WEIGHTS.find((w) => w.key === c.weight)?.label}</span>
                  <span className="ivd-bar"><i style={{ width: `${c.score * 10}%` }} /></span>
                  <b>{c.score}<span className="tsub">/10</span></b>
                </div>
                {c.evidence && <p className="ivd-quote">“{c.evidence}”</p>}
                {c.comment && <p className="tsub" style={{ margin: "2px 0 0", fontSize: "var(--fs-xs)" }}>{c.comment}</p>}
              </div>
            ))}
            <div className="dgrid2" style={{ marginTop: 4 }}>
              <div><span className="lbl">Strengths</span><ul className="ivd-ul">{(r.strengths || []).map((x) => <li key={x}>{x}</li>)}</ul></div>
              <div><span className="lbl">Gaps</span><ul className="ivd-ul">{(r.gaps || []).map((x) => <li key={x}>{x}</li>)}</ul></div>
            </div>
          </div>
        </div>
      )}

      <div className={`tnote ${flagged ? "warn" : ""}`}>
        <b>Integrity signals:</b> left the tab {iv.signals.tab_hidden}×, window lost focus {iv.signals.window_blur}×, pasted text {iv.signals.pasted}×.
        {" "}These are signals to look into, not proof of cheating.
      </div>

      <div className="panel">
        <div className="ph"><span className="lbl ink">The conversation</span><span className="lbl">{(iv.answers || []).length} answers</span></div>
        <div className="pb ivd-chat">
          {(iv.answers || []).map((a) => (
            <React.Fragment key={a.id}>
              <div className="ivr-b ai"><em>{a.is_follow_up ? "Follow-up" : `Question ${a.q_index + 1}`} · </em>{a.question}</div>
              <div className="ivr-b me">
                {a.answer}
                <em> · {a.mode === "voice" ? "spoken" : "typed"} · {a.seconds}s</em>
                {a.has_audio && <div style={{ marginTop: 6 }}><AnswerAudio interviewId={iv.id} answerId={a.id} /></div>}
              </div>
              {a.reaction && <div className="ivr-b ai soft">{a.reaction}</div>}
            </React.Fragment>
          ))}
          {!(iv.answers || []).length && <span className="tsub">No answers yet.</span>}
        </div>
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
        <Report iv={open} onSaved={(next) => { setOpen(next); void load(); onChanged(); }} onRescore={async () => {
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
            <div className="ivl-grid">
              {items.map((iv) => {
                const ready = iv.report?.status === "ready";
                const rec = ready && iv.report.recommendation ? RECOMMEND[iv.report.recommendation] : null;
                return (
                  <div key={iv.id} className="ivl-card col">
                    <div className="ivl-card-top">
                      <span className="ivl-ico"><Icon name="mic" size={16} /></span>
                      <span className={`tg ${STATUS[iv.status][1]}`}>{STATUS[iv.status][0]}</span>
                    </div>
                    <div className="ivd-row">
                      {iv.status === "completed" && <ScoreRing value={ready ? iv.report.overall ?? null : null} size={64} />}
                      <div style={{ minWidth: 0 }}>
                        <b className="ivl-title">AI interview · {iv.questions.length} questions</b>
                        <span className="ivl-sub">Sent {iv.created_at.slice(0, 10)}{iv.deadline ? ` · answer by ${iv.deadline}` : ""}</span>
                        <span className="ivl-sub">
                          {iv.status === "completed" ? (ready ? (rec ? rec[0] : "Scored") : "Score pending") : `${iv.answered}/${iv.questions.length} answered`}
                        </span>
                      </div>
                    </div>
                    <div className="ivl-foot">
                      {iv.decision ? (
                        <span className={`tg ${DECISIONS.find((d) => d.key === iv.decision)?.tone}`}>You: {iv.decision_label}</span>
                      ) : iv.status === "completed" ? (
                        <span className="tg gold">Needs your decision</span>
                      ) : <span />}
                      <span style={{ display: "flex", gap: 6 }}>
                        {(iv.status === "invited" || iv.status === "in_progress") && <button type="button" className="btn btn-sm btn-ghost" onClick={() => cancel(iv)}>Cancel</button>}
                        {(iv.status === "completed" || iv.answered > 0) && (
                          <button type="button" className="btn btn-sm btn-blue" onClick={() => view(iv.id)}>
                            {iv.status === "completed" && !iv.decision ? "Review & decide" : "Open report"} <Icon name="arrow" size={12} />
                          </button>
                        )}
                      </span>
                    </div>
                  </div>
                );
              })}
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
