"use client";

// The candidate's interviews: AI interviews they take right here, and
// interviews with a person (date, place, calendar file).
//
// The AI interview room reads each question aloud (Groq voice, or the
// browser's own voice if that isn't available), and the candidate answers by
// voice or by typing. Each answer is saved as soon as it's sent.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { useApp } from "../../../context/AppContext";
import { Icon } from "../../icons/Icons";
import { isApiEnabled } from "../../../lib/api";
import {
  downloadInterviewIcs,
  errorText,
  fetchAudioUrl,
  fetchMyInterviews,
  micCheck,
  startAiInterview,
  submitInterviewAnswer,
  type InterviewSession,
  type MyInterview,
  type PersonInterview,
} from "../../../lib/talent";

const AI_STATUS: Record<string, [string, string]> = {
  invited: ["Waiting for you", "gold"],
  in_progress: ["Started — continue", "gold"],
  completed: ["Finished", "green"],
  cancelled: ["Cancelled", ""],
  expired: ["Deadline passed", ""],
};

function pickMime(): string {
  if (typeof MediaRecorder === "undefined") return "";
  for (const t of ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"]) {
    if (MediaRecorder.isTypeSupported(t)) return t;
  }
  return "";
}

function speakWithBrowser(text: string) {
  if (typeof window === "undefined" || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-GB";
  u.rate = 0.95;
  window.speechSynthesis.speak(u);
}

function clock(s: number): string {
  const m = Math.floor(Math.max(0, s) / 60);
  return `${m}:${String(Math.max(0, s) % 60).padStart(2, "0")}`;
}

// ---------- the interview room ----------

function InterviewRoom({ first, onExit }: { first: InterviewSession; onExit: () => void }) {
  const { toast } = useApp();
  const [s, setS] = useState<InterviewSession>(first);
  const [stage, setStage] = useState<"intro" | "question" | "done">(first.status === "completed" ? "done" : "intro");
  const [mode, setMode] = useState<"voice" | "type">(pickMime() ? "voice" : "type");
  const [check, setCheck] = useState<{ state: "idle" | "recording" | "checking" | "ok" | "fail"; text: string }>({ state: "idle", text: "" });
  const [recording, setRecording] = useState(false);
  const [clip, setClip] = useState<{ blob: Blob; url: string; seconds: number } | null>(null);
  const [typed, setTyped] = useState("");
  const [left, setLeft] = useState(first.answer_seconds);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const startedAt = useRef<number>(0);
  const shownAt = useRef<number>(Date.now());
  const signals = useRef({ tab_hidden: 0, window_blur: 0, pasted: 0 });
  const voiceUrl = useRef<string | null>(null);
  const audioEl = useRef<HTMLAudioElement | null>(null);

  const prompt = s.current;

  // Integrity signals: counted per question, sent with the answer.
  useEffect(() => {
    if (stage !== "question") return;
    const onVis = () => { if (document.hidden) signals.current.tab_hidden += 1; };
    const onBlur = () => { signals.current.window_blur += 1; };
    document.addEventListener("visibilitychange", onVis);
    window.addEventListener("blur", onBlur);
    return () => {
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("blur", onBlur);
    };
  }, [stage]);

  const readAloud = useCallback(async () => {
    if (!prompt) return;
    try {
      if (!voiceUrl.current) voiceUrl.current = await fetchAudioUrl(`/ai-interviews/${s.id}/current/audio`);
      if (!audioEl.current) audioEl.current = new Audio();
      audioEl.current.src = voiceUrl.current;
      await audioEl.current.play();
    } catch {
      speakWithBrowser(prompt.text);
    }
  }, [prompt, s.id]);

  // New question: reset the answer area, timer and signals, then read it out.
  useEffect(() => {
    if (stage !== "question" || !prompt) return;
    if (voiceUrl.current) URL.revokeObjectURL(voiceUrl.current);
    voiceUrl.current = null;
    setClip(null);
    setTyped("");
    setNote("");
    setLeft(s.answer_seconds);
    signals.current = { tab_hidden: 0, window_blur: 0, pasted: 0 };
    shownAt.current = Date.now();
    void readAloud();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage, prompt?.q_index, prompt?.is_follow_up]);

  // Countdown while recording, or while typing.
  useEffect(() => {
    if (stage !== "question" || busy) return;
    if (mode === "voice" && !recording) return;
    const t = window.setInterval(() => setLeft((x) => x - 1), 1000);
    return () => window.clearInterval(t);
  }, [stage, mode, recording, busy]);

  useEffect(() => {
    if (left > 0 || stage !== "question") return;
    if (mode === "voice" && recording) stopRecording();
    if (mode === "type" && typed.trim() && !busy) {
      setNote("Time's up — sending what you wrote.");
      void send();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [left]);

  useEffect(() => () => {
    recorder.current?.stream.getTracks().forEach((t) => t.stop());
    if (typeof window !== "undefined") window.speechSynthesis?.cancel();
  }, []);

  async function record(seconds: number | null, done: (blob: Blob, secs: number) => void) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = pickMime();
      const r = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      chunks.current = [];
      r.ondataavailable = (e) => { if (e.data.size) chunks.current.push(e.data); };
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks.current, { type: (r.mimeType || mime || "audio/webm").split(";")[0] });
        done(blob, Math.round((Date.now() - startedAt.current) / 1000));
      };
      recorder.current = r;
      startedAt.current = Date.now();
      r.start();
      if (seconds) window.setTimeout(() => { if (r.state === "recording") r.stop(); }, seconds * 1000);
      return true;
    } catch {
      setMode("type");
      setNote("We couldn't use your microphone, so you can type your answers instead.");
      return false;
    }
  }

  async function runMicCheck() {
    setCheck({ state: "recording", text: "" });
    const ok = await record(4, async (blob) => {
      setCheck({ state: "checking", text: "" });
      try {
        const r = await micCheck(blob);
        setCheck({ state: r.text ? "ok" : "fail", text: r.text || "We didn't hear anything — check your microphone." });
      } catch (e) {
        setCheck({ state: "fail", text: errorText(e, "Voice answers aren't available right now — you can type instead.") });
      }
    });
    if (!ok) setCheck({ state: "fail", text: "Microphone not allowed. You can still type your answers." });
  }

  async function startRecording() {
    audioEl.current?.pause();
    window.speechSynthesis?.cancel();
    setClip(null);
    const ok = await record(null, (blob, secs) => {
      setRecording(false);
      setClip({ blob, url: URL.createObjectURL(blob), seconds: secs });
    });
    if (ok) {
      setLeft(s.answer_seconds);
      setRecording(true);
    }
  }

  function stopRecording() {
    if (recorder.current && recorder.current.state === "recording") recorder.current.stop();
  }

  async function begin() {
    try {
      const next = await startAiInterview(s.id);
      setS(next);
      setStage(next.current ? "question" : "done");
    } catch (e) {
      toast(errorText(e, "Could not start the interview."));
    }
  }

  async function send() {
    if (!prompt || busy) return;
    const voice = mode === "voice";
    if (voice && !clip) return;
    if (!voice && !typed.trim()) return;
    setBusy(true);
    setNote(voice ? "Listening to your answer…" : "Saving…");
    try {
      const next = await submitInterviewAnswer(s.id, prompt, {
        text: voice ? undefined : typed.trim(),
        audio: voice ? clip!.blob : undefined,
        seconds: voice ? clip!.seconds : Math.round((Date.now() - shownAt.current) / 1000),
        signals: signals.current,
      });
      setS(next);
      if (!next.current) setStage("done");
    } catch (e) {
      const msg = errorText(e, "Could not save your answer. Please try again.");
      if (voice) {
        setMode("type");
        setNote(`${msg} You can type this answer below instead.`);
      } else {
        setNote(msg);
      }
    } finally {
      setBusy(false);
    }
  }

  const progress = s.total_questions ? Math.round((100 * s.answered) / s.total_questions) : 0;

  if (stage === "done") {
    return (
      <div className="panel">
        <div className="pb" style={{ textAlign: "center", padding: "40px 20px" }}>
          <div className="tg green" style={{ marginBottom: "12px" }}>Interview finished</div>
          <h3 style={{ margin: "0 0 8px" }}>Thank you — your answers were sent to {s.organisation || "the employer"}.</h3>
          <p className="tsub">They'll review your interview and update your application. You'll get a notification.</p>
          <button type="button" className="btn btn-blue" style={{ marginTop: "16px" }} onClick={onExit}>Back to my interviews</button>
        </div>
      </div>
    );
  }

  if (stage === "intro") {
    return (
      <div className="panel">
        <div className="ph"><span className="lbl">{s.organisation} · AI interview</span><span className="lbl">Answer by {s.deadline}</span></div>
        <div className="pb">
          <h3 style={{ margin: 0 }}>{s.title}</h3>
          {s.message && <p style={{ margin: "8px 0 0" }}>{s.message}</p>}
          <ul style={{ margin: "14px 0", paddingLeft: "18px", listStyle: "disc", display: "grid", gap: "6px", fontSize: "var(--fs-sm)" }}>
            <li>{s.total_questions} questions{s.answered ? ` (${s.answered} already answered)` : ""}. Each is read out loud and shown on screen.</li>
            <li>Answer by speaking or by typing. You have up to {Math.round(s.answer_seconds / 60)} minute{s.answer_seconds >= 120 ? "s" : ""} per answer.</li>
            <li>The AI may ask one short follow-up if it needs more detail.</li>
            <li>Each answer is saved when you send it — if you lose connection, come back and continue.</li>
            <li>Find a quiet place. Leaving this tab is noted for the employer.</li>
          </ul>
          <div className="tnote" style={{ display: "flex", gap: "12px", alignItems: "center", flexWrap: "wrap" }}>
            <button type="button" className="btn btn-sm" onClick={runMicCheck} disabled={check.state === "recording" || check.state === "checking"}>
              <Icon name="mic" size={12} /> {check.state === "recording" ? "Speak now… (4 s)" : check.state === "checking" ? "Checking…" : "Test my microphone"}
            </button>
            <span style={{ fontSize: "var(--fs-sm)" }}>
              {check.state === "ok" && <>We heard: “{check.text}”</>}
              {check.state === "fail" && check.text}
              {check.state === "idle" && "Say a short sentence to check that voice answers work. Not scored."}
            </span>
          </div>
          <div className="trow" style={{ justifyContent: "space-between", marginTop: "16px", gap: "10px", flexWrap: "wrap" }}>
            <button type="button" className="btn btn-sm btn-ghost" onClick={onExit}>Not now</button>
            <button type="button" className="btn btn-blue" onClick={begin}>{s.answered ? "Continue interview" : "Start interview"}</button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="panel">
      <div className="ph">
        <span className="lbl">{s.title} · {s.organisation}</span>
        <span className="lbl">{prompt?.is_follow_up ? `Follow-up to question ${prompt.q_index + 1}` : `Question ${(prompt?.q_index ?? 0) + 1} of ${s.total_questions}`}</span>
      </div>
      <div className="pb">
        <div className="bar-track" style={{ height: "6px", marginBottom: "18px" }}><div className="bar-fill" style={{ width: `${progress}%` }} /></div>
        <p style={{ fontSize: "20px", lineHeight: 1.4, margin: "0 0 10px", fontWeight: 600 }}>{prompt?.text}</p>
        <button type="button" className="btn btn-sm btn-ghost" onClick={readAloud}><Icon name="arrow" size={12} /> Read it again</button>

        <div style={{ display: "flex", gap: "4px", background: "var(--paper-2)", borderRadius: "var(--r-lg)", padding: "4px", border: "1px solid var(--rule)", margin: "18px 0 14px", width: "fit-content" }}>
          <button type="button" className={`btn btn-sm ${mode === "voice" ? "btn-blue" : "btn-ghost"}`} disabled={recording || busy || !pickMime()} onClick={() => setMode("voice")}>
            <Icon name="mic" size={12} /> Speak
          </button>
          <button type="button" className={`btn btn-sm ${mode === "type" ? "btn-blue" : "btn-ghost"}`} disabled={recording || busy} onClick={() => { setMode("type"); shownAt.current = Date.now(); setLeft(s.answer_seconds); }}>
            <Icon name="file-text" size={12} /> Type
          </button>
        </div>

        {mode === "voice" ? (
          <div style={{ display: "grid", gap: "10px" }}>
            {!recording && !clip && (
              <button type="button" className="btn btn-blue" onClick={startRecording} disabled={busy} style={{ width: "fit-content" }}>
                <Icon name="mic" size={14} /> Start answering
              </button>
            )}
            {recording && (
              <div className="trow" style={{ gap: "12px" }}>
                <span className="tg red">● Recording · {clock(left)} left</span>
                <button type="button" className="btn btn-blue" onClick={stopRecording}>Stop</button>
              </div>
            )}
            {clip && !recording && (
              <div style={{ display: "grid", gap: "8px" }}>
                <audio controls src={clip.url} style={{ width: "100%", maxWidth: "420px" }} />
                <div className="trow" style={{ gap: "8px" }}>
                  <button type="button" className="btn btn-sm" onClick={startRecording} disabled={busy}>Record again</button>
                  <button type="button" className="btn btn-blue" onClick={send} disabled={busy}>{busy ? "Sending…" : "Send answer"}</button>
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="form">
            <div className="field">
              <label htmlFor="ivTyped">Your answer · {clock(left)} left</label>
              <textarea id="ivTyped" rows={6} maxLength={4000} value={typed} disabled={busy}
                onPaste={() => { signals.current.pasted += 1; }}
                onChange={(e) => setTyped(e.target.value)} placeholder="Type your answer here" />
            </div>
            <div className="trow" style={{ justifyContent: "flex-end", marginTop: "8px" }}>
              <button type="button" className="btn btn-blue" onClick={send} disabled={busy || !typed.trim()}>{busy ? "Sending…" : "Send answer"}</button>
            </div>
          </div>
        )}
        {note && <div className="tnote warn" style={{ marginTop: "12px" }}>{note}</div>}
      </div>
    </div>
  );
}

// ---------- the list ----------

export function InterviewsView() {
  const { toast } = useApp();
  const [items, setItems] = useState<MyInterview[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [room, setRoom] = useState<InterviewSession | null>(null);

  const load = useCallback(async () => {
    try {
      setItems(await fetchMyInterviews());
      setState("ready");
    } catch {
      setState("error");
    }
  }, []);

  useEffect(() => { if (isApiEnabled) void load(); }, [load]);

  const header = (
    <div className="dpane-h">
      <div>
        <h2>Interviews</h2>
        <p>AI interviews you take here, and interviews with a person.</p>
      </div>
    </div>
  );

  if (room) {
    return (
      <div>
        {header}
        <InterviewRoom first={room} onExit={() => { setRoom(null); void load(); }} />
      </div>
    );
  }

  const ai = items.filter((i) => i.kind === "ai") as (InterviewSession & { kind: "ai" })[];
  const people = items.filter((i) => i.kind === "human") as PersonInterview[];

  return (
    <div>
      {header}
      {state === "loading" && <div className="catalog-state">Loading…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">Could not load interviews. <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}
      {state === "ready" && items.length === 0 && (
        <div className="catalog-state">No interviews yet. When an employer invites you, it appears here and you get a notification.</div>
      )}

      {ai.length > 0 && (
        <div className="panel" style={{ marginBottom: "18px" }}>
          <div className="ph"><span className="lbl">AI interviews</span><span className="lbl">{ai.length}</span></div>
          <table className="dtable">
            <tbody>
              {ai.map((iv) => {
                const [label, tone] = AI_STATUS[iv.status] || [iv.status, ""];
                const canGo = iv.status === "invited" || iv.status === "in_progress";
                return (
                  <tr key={iv.id}>
                    <td className="who"><b>{iv.title}</b><span>{iv.organisation} · {iv.total_questions} questions{iv.deadline ? ` · answer by ${iv.deadline}` : ""}</span></td>
                    <td><span className={`tg ${tone}`}>{label}</span></td>
                    <td>{iv.answered}/{iv.total_questions} answered</td>
                    <td style={{ textAlign: "right" }}>
                      {canGo && <button type="button" className="btn btn-sm btn-blue" onClick={() => setRoom(iv)}>{iv.answered ? "Continue" : "Start"}</button>}
                    </td>
                  </tr>
                );
              })}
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
                  <td className="who"><b>{p.title}</b><span>{p.organisation}{p.message ? ` · ${p.message}` : ""}</span></td>
                  <td>
                    <b>{new Date(p.scheduled_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</b>
                    <div className="tsub" style={{ fontSize: "var(--fs-xs)" }}>{p.mode} · {p.duration_minutes} min{p.location ? ` · ${p.location}` : ""}</div>
                  </td>
                  <td><span className={`tg ${p.status === "scheduled" ? "green" : ""}`}>{p.status}</span></td>
                  <td style={{ textAlign: "right" }}>
                    {p.status !== "cancelled" && (
                      <button type="button" className="btn btn-sm btn-ghost" onClick={() => downloadInterviewIcs(p.id).catch((e) => toast(errorText(e, "Could not download.")))}>
                        Add to calendar
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default InterviewsView;
