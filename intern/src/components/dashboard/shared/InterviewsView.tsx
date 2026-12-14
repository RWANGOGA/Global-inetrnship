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
import { VoiceOrb, analyserLevel, type OrbState } from "./VoiceOrb";
import {
  clarifyInterviewQuestion,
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

function clock(s: number): string {
  const m = Math.floor(Math.max(0, s) / 60);
  return `${m}:${String(Math.max(0, s) % 60).padStart(2, "0")}`;
}

// ---------- the interview room ----------
//
// Feels like a conversation: the interviewer speaks (the bubble moves with its
// voice), then listens on its own. The candidate can cut in at any moment —
// by talking (voice barge-in), by typing, or with a tap — and a pause of a few
// seconds ends their answer. The interviewer reacts to each answer before the
// next question, can explain a question again, and may ask one follow-up.

type Phase = "ai" | "listening" | "thinking" | "waiting";

const SILENCE_MS = 3000;
const BARGE_LEVEL = 0.18;

function InterviewRoom({ first, onExit }: { first: InterviewSession; onExit: () => void }) {
  const { toast } = useApp();
  const [s, setS] = useState<InterviewSession>(first);
  const [stage, setStage] = useState<"intro" | "live" | "done">(first.status === "completed" ? "done" : "intro");
  const [mode, setMode] = useState<"voice" | "type">(pickMime() ? "voice" : "type");
  const [phase, setPhase] = useState<Phase>("waiting");
  const [check, setCheck] = useState<{ state: "idle" | "recording" | "checking" | "ok" | "fail"; text: string }>({ state: "idle", text: "" });
  const [bargeIn, setBargeIn] = useState(true);
  const [typed, setTyped] = useState("");
  const [left, setLeft] = useState(first.answer_seconds);
  const [note, setNote] = useState("");
  const [heard, setHeard] = useState(false);

  const phaseRef = useRef<Phase>("waiting");
  const modeRef = useRef(mode);
  const bargeRef = useRef(bargeIn);
  modeRef.current = mode;
  bargeRef.current = bargeIn;
  const setP = (p: Phase) => { phaseRef.current = p; setPhase(p); };

  const ctx = useRef<AudioContext | null>(null);
  const mic = useRef<MediaStream | null>(null);
  const micAn = useRef<AnalyserNode | null>(null);
  const micBuf = useRef<Float32Array | null>(null);
  const aiAn = useRef<AnalyserNode | null>(null);
  const aiBuf = useRef<Float32Array | null>(null);
  const audioEl = useRef<HTMLAudioElement | null>(null);
  const voiceUrl = useRef<string | null>(null);
  const synthTalking = useRef(false);
  const speakStarted = useRef(0);
  const loudTicks = useRef(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const recStart = useRef(0);
  const firstVoice = useRef(0);
  const lastVoice = useRef(0);
  const shownAt = useRef(Date.now());
  const signals = useRef({ tab_hidden: 0, window_blur: 0, pasted: 0 });
  const sRef = useRef(s);
  sRef.current = s;
  const typedBox = useRef<HTMLTextAreaElement | null>(null);
  const chatEnd = useRef<HTMLDivElement | null>(null);

  const prompt = s.current;

  // ---- audio plumbing ----
  const ensureCtx = useCallback(async () => {
    if (!ctx.current) {
      const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AC) return null;
      ctx.current = new AC();
    }
    if (ctx.current.state === "suspended") await ctx.current.resume().catch(() => undefined);
    return ctx.current;
  }, []);

  const openMic = useCallback(async () => {
    if (mic.current) return true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      mic.current = stream;
      const c = await ensureCtx();
      if (c) {
        const an = c.createAnalyser();
        an.fftSize = 1024;
        c.createMediaStreamSource(stream).connect(an);
        micAn.current = an;
        micBuf.current = new Float32Array(an.fftSize);
      }
      return true;
    } catch {
      setMode("type");
      setNote("We couldn't use your microphone, so you can type your answers instead.");
      return false;
    }
  }, [ensureCtx]);

  const level = useCallback(() => {
    const p = phaseRef.current;
    if (p === "ai") {
      if (synthTalking.current) return 0.35 + 0.3 * Math.abs(Math.sin(performance.now() / 140));
      return analyserLevel(aiAn.current, aiBuf.current);
    }
    if (p === "listening") return analyserLevel(micAn.current, micBuf.current);
    return 0;
  }, []);

  const stopSpeaking = useCallback(() => {
    audioEl.current?.pause();
    if (typeof window !== "undefined") window.speechSynthesis?.cancel();
    synthTalking.current = false;
  }, []);

  // ---- listening ----
  const startListening = useCallback(async () => {
    stopSpeaking();
    if (!(await openMic()) || !mic.current) return;
    const mime = pickMime();
    const r = new MediaRecorder(mic.current, mime ? { mimeType: mime } : undefined);
    chunks.current = [];
    r.ondataavailable = (e) => { if (e.data.size) chunks.current.push(e.data); };
    r.onstop = () => {
      const blob = new Blob(chunks.current, { type: (r.mimeType || mime || "audio/webm").split(";")[0] });
      const secs = Math.round((Date.now() - recStart.current) / 1000);
      const spoke = firstVoice.current > 0;
      recorder.current = null;
      if (!spoke && blob.size < 2000) {
        setP("waiting");
        setNote("We didn't hear anything. Tap the microphone and try again, or type your answer.");
        return;
      }
      void send({ audio: blob, seconds: secs });
    };
    recorder.current = r;
    recStart.current = Date.now();
    firstVoice.current = 0;
    lastVoice.current = 0;
    setHeard(false);
    setLeft(sRef.current.answer_seconds);
    setNote("");
    r.start(250);
    setP("listening");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openMic, stopSpeaking]);

  const finishListening = useCallback(() => {
    if (recorder.current && recorder.current.state === "recording") recorder.current.stop();
  }, []);

  // ---- speaking ----
  const afterSpeak = useCallback(() => {
    synthTalking.current = false;
    if (phaseRef.current !== "ai") return;
    shownAt.current = Date.now();
    if (modeRef.current === "voice") void startListening();
    else {
      setP("waiting");
      setLeft(sRef.current.answer_seconds);
      window.setTimeout(() => typedBox.current?.focus(), 50);
    }
  }, [startListening]);

  const speak = useCallback(async (view: InterviewSession) => {
    stopSpeaking();
    if (!view.current) return;
    setP("ai");
    speakStarted.current = Date.now();
    loudTicks.current = 0;
    const text = view.clarifying ? view.lead_in || view.current.text : `${view.lead_in || ""} ${view.current.text}`.trim();
    try {
      if (voiceUrl.current) URL.revokeObjectURL(voiceUrl.current);
      voiceUrl.current = await fetchAudioUrl(`/ai-interviews/${view.id}/current/audio`);
      if (phaseRef.current !== "ai") return; // interrupted while loading
      if (!audioEl.current) {
        audioEl.current = new Audio();
        const c = await ensureCtx();
        if (c) {
          const an = c.createAnalyser();
          an.fftSize = 1024;
          const src = c.createMediaElementSource(audioEl.current);
          src.connect(an);
          an.connect(c.destination);
          aiAn.current = an;
          aiBuf.current = new Float32Array(an.fftSize);
        }
      }
      audioEl.current.onended = afterSpeak;
      audioEl.current.src = voiceUrl.current;
      await audioEl.current.play();
    } catch {
      if (typeof window === "undefined" || !window.speechSynthesis) { afterSpeak(); return; }
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = "en-GB";
      u.rate = 0.97;
      u.onstart = () => { synthTalking.current = true; };
      u.onend = afterSpeak;
      u.onerror = afterSpeak;
      synthTalking.current = true;
      window.speechSynthesis.speak(u);
    }
  }, [afterSpeak, ensureCtx, stopSpeaking]);

  const interrupt = useCallback(() => {
    if (phaseRef.current !== "ai") return;
    stopSpeaking();
    if (modeRef.current === "voice") void startListening();
    else { setP("waiting"); typedBox.current?.focus(); }
  }, [startListening, stopSpeaking]);

  // ---- sending ----
  async function send(answer: { audio?: Blob; seconds?: number; text?: string }) {
    const cur = sRef.current.current;
    if (!cur) return;
    setP("thinking");
    setNote("");
    try {
      const next = await submitInterviewAnswer(sRef.current.id, cur, {
        text: answer.text,
        audio: answer.audio,
        seconds: answer.seconds ?? Math.round((Date.now() - shownAt.current) / 1000),
        signals: signals.current,
      });
      signals.current = { tab_hidden: 0, window_blur: 0, pasted: 0 };
      setTyped("");
      setS(next);
      if (!next.current) {
        setStage("done");
        setP("waiting");
        return;
      }
      void speak(next);
    } catch (e) {
      const msg = errorText(e, "Could not save your answer. Please try again.");
      setP("waiting");
      if (answer.audio) {
        setNote(`${msg} You can try again or type this answer.`);
      } else {
        setNote(msg);
      }
    }
  }

  async function explain() {
    try {
      stopSpeaking();
      if (recorder.current) { recorder.current.onstop = null; recorder.current.stop(); recorder.current = null; }
      setP("thinking");
      const next = await clarifyInterviewQuestion(s.id);
      setS(next);
      void speak(next);
    } catch (e) {
      setP("waiting");
      setNote(errorText(e, "Could not explain the question right now."));
    }
  }

  async function begin() {
    await ensureCtx();
    if (mode === "voice") await openMic();
    try {
      const next = await startAiInterview(s.id);
      setS(next);
      if (!next.current) { setStage("done"); return; }
      setStage("live");
      void speak(next);
    } catch (e) {
      toast(errorText(e, "Could not start the interview."));
    }
  }

  // ---- the monitor: barge-in, silence detection, countdown ----
  useEffect(() => {
    if (stage !== "live") return;
    const tick = window.setInterval(() => {
      const p = phaseRef.current;
      if (p === "ai" && modeRef.current === "voice" && bargeRef.current && micAn.current && Date.now() - speakStarted.current > 700) {
        loudTicks.current = analyserLevel(micAn.current, micBuf.current) > BARGE_LEVEL ? loudTicks.current + 1 : 0;
        if (loudTicks.current >= 4) interrupt();
      }
      if (p === "listening") {
        const now = Date.now();
        if (analyserLevel(micAn.current, micBuf.current) > 0.06) {
          if (!firstVoice.current) { firstVoice.current = now; setHeard(true); }
          lastVoice.current = now;
        }
        if (firstVoice.current && now - firstVoice.current > 1500 && now - lastVoice.current > SILENCE_MS) finishListening();
      }
    }, 80);
    return () => window.clearInterval(tick);
  }, [stage, interrupt, finishListening]);

  useEffect(() => {
    if (stage !== "live" || (phase !== "listening" && !(phase === "waiting" && mode === "type"))) return;
    const t = window.setInterval(() => setLeft((x) => x - 1), 1000);
    return () => window.clearInterval(t);
  }, [stage, phase, mode]);

  useEffect(() => {
    if (left > 0 || stage !== "live") return;
    if (phaseRef.current === "listening") finishListening();
    else if (mode === "type" && typed.trim()) { setNote("Time's up — sending what you wrote."); void send({ text: typed.trim() }); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [left]);

  // Integrity signals
  useEffect(() => {
    if (stage !== "live") return;
    const onVis = () => { if (document.hidden) signals.current.tab_hidden += 1; };
    const onBlur = () => { signals.current.window_blur += 1; };
    document.addEventListener("visibilitychange", onVis);
    window.addEventListener("blur", onBlur);
    return () => {
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("blur", onBlur);
    };
  }, [stage]);

  useEffect(() => { chatEnd.current?.scrollIntoView({ block: "nearest" }); }, [s.history?.length, s.lead_in, phase]);

  useEffect(() => () => {
    stopSpeaking();
    if (recorder.current) { recorder.current.onstop = null; try { recorder.current.stop(); } catch { /* already stopped */ } }
    mic.current?.getTracks().forEach((t) => t.stop());
    void ctx.current?.close().catch(() => undefined);
    if (voiceUrl.current) URL.revokeObjectURL(voiceUrl.current);
  }, [stopSpeaking]);

  async function runMicCheck() {
    if (!(await openMic()) || !mic.current) { setCheck({ state: "fail", text: "Microphone not allowed. You can still type your answers." }); return; }
    setCheck({ state: "recording", text: "" });
    const mime = pickMime();
    const r = new MediaRecorder(mic.current, mime ? { mimeType: mime } : undefined);
    const parts: Blob[] = [];
    r.ondataavailable = (e) => { if (e.data.size) parts.push(e.data); };
    r.onstop = async () => {
      setCheck({ state: "checking", text: "" });
      try {
        const res = await micCheck(new Blob(parts, { type: (r.mimeType || "audio/webm").split(";")[0] }));
        setCheck({ state: res.text ? "ok" : "fail", text: res.text || "We didn't hear anything — check your microphone." });
      } catch (e) {
        setCheck({ state: "fail", text: errorText(e, "Voice answers aren't available right now — you can type instead.") });
      }
    };
    phaseRef.current = "listening";
    setPhase("listening");
    r.start();
    window.setTimeout(() => { if (r.state === "recording") r.stop(); phaseRef.current = "waiting"; setPhase("waiting"); }, 4000);
  }

  const orbState: OrbState = phase === "ai" ? "ai" : phase === "listening" ? "you" : phase === "thinking" ? "thinking" : "idle";
  const qNo = (prompt?.q_index ?? 0) + 1;

  if (stage === "done") {
    return (
      <div className="panel ivr">
        <div className="ivr-done">
          <VoiceOrb state="idle" level={level} size={180} />
          <span className="tg green">Interview finished</span>
          <h3>Thank you — your answers were sent to {s.organisation || "the employer"}.</h3>
          <p>A person on their team reviews every interview and makes the decision. You'll get a notification when your application moves.</p>
          <button type="button" className="btn btn-blue" onClick={onExit}>Back to my interviews</button>
        </div>
      </div>
    );
  }

  if (stage === "intro") {
    return (
      <div className="panel ivr">
        <div className="ivr-intro">
          <div className="ivr-intro-orb">
            <VoiceOrb state={phase === "listening" ? "you" : "idle"} level={level} size={220} />
            <span className="lbl">{s.organisation} · AI interview</span>
          </div>
          <div>
            <h3 className="ivr-title">{s.title}</h3>
            {s.message && <p className="ivr-msg">“{s.message}”</p>}
            <ul className="ivr-list">
              <li><b>{s.total_questions} questions</b>{s.answered ? ` · ${s.answered} already answered` : ""} · about {Math.max(1, Math.round((s.total_questions * s.answer_seconds) / 120))}–{Math.round((s.total_questions * s.answer_seconds) / 60)} minutes</li>
              <li><b>It's a conversation.</b> The interviewer speaks, then listens. Pause for a few seconds when you've finished.</li>
              <li><b>You can interrupt.</b> Start talking, start typing, or ask “can you repeat that?” at any time.</li>
              <li>It may ask a short follow-up. Each answer is saved as you go — you can come back if you lose connection.</li>
              <li>Answer by {s.deadline}. Find a quiet place; leaving the tab is noted.</li>
            </ul>
            <div className="ivr-check">
              <button type="button" className="btn btn-sm" onClick={runMicCheck} disabled={check.state === "recording" || check.state === "checking"}>
                <Icon name="mic" size={12} /> {check.state === "recording" ? "Speak now…" : check.state === "checking" ? "Checking…" : "Test my microphone"}
              </button>
              <span>
                {check.state === "ok" && <>We heard: “{check.text}”</>}
                {check.state === "fail" && check.text}
                {check.state === "idle" && "Say a short sentence. Not scored."}
              </span>
            </div>
            <div className="ivr-opts">
              <div className="ap-toggle" role="group" aria-label="Answer by">
                <button type="button" className={mode === "voice" ? "on" : ""} disabled={!pickMime()} onClick={() => setMode("voice")}><Icon name="mic" size={12} /> Speak</button>
                <button type="button" className={mode === "type" ? "on" : ""} onClick={() => setMode("type")}><Icon name="file-text" size={12} /> Type</button>
              </div>
              {mode === "voice" && (
                <label className="ivr-toggle">
                  <input type="checkbox" checked={bargeIn} onChange={(e) => setBargeIn(e.target.checked)} />
                  Interrupt by talking <span>(best with headphones)</span>
                </label>
              )}
            </div>
            <div className="ivr-actions">
              <button type="button" className="btn btn-sm btn-ghost" onClick={onExit}>Not now</button>
              <button type="button" className="btn btn-blue" onClick={begin}>{s.answered ? "Continue interview" : "Start interview"} <Icon name="arrow" size={13} /></button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const status =
    phase === "ai" ? (mode === "voice" && bargeIn ? "Speaking — start talking to interrupt" : "Speaking — tap the bubble to interrupt")
    : phase === "listening" ? (heard ? "Listening… pause when you're done" : "Listening — go ahead")
    : phase === "thinking" ? "Thinking…"
    : mode === "type" ? "Your turn — type your answer" : "Your turn — tap the microphone";

  const history = s.history || [];

  return (
    <div className="panel ivr">
      <div className="ivr-top">
        <div>
          <b>{s.title}</b>
          <span>{s.organisation}</span>
        </div>
        <div className="ivr-dots" aria-label={`Question ${qNo} of ${s.total_questions}`}>
          {Array.from({ length: s.total_questions }).map((_, i) => (
            <i key={i} className={i < s.answered ? "done" : i === (prompt?.q_index ?? -1) ? "now" : ""} />
          ))}
          <span>{prompt?.is_follow_up ? `Follow-up · Q${qNo}` : `Q${qNo} of ${s.total_questions}`}</span>
        </div>
        <span className={`tg ${left <= 15 && (phase === "listening" || (phase === "waiting" && mode === "type")) ? "red" : ""}`}>
          <Icon name="clock" size={10} /> {clock(left)}
        </span>
      </div>

      <div className="ivr-body">
        <div className="ivr-stage">
          <button type="button" className="ivr-orb" onClick={phase === "ai" ? interrupt : phase === "listening" ? finishListening : undefined}
            aria-label={phase === "ai" ? "Interrupt" : phase === "listening" ? "Finish answer" : "Interviewer"}>
            <VoiceOrb state={orbState} level={level} size={240} />
          </button>
          <div className={`ivr-status ${phase}`}>{status}</div>
          <div className="ivr-caption">
            {s.clarifying ? (
              <>
                <small>{prompt?.text}</small>
                <p>{s.lead_in}</p>
              </>
            ) : (
              <>
                {s.lead_in && <small>{s.lead_in}</small>}
                <p>{prompt?.text}</p>
              </>
            )}
          </div>

          {mode === "type" ? (
            <div className="ivr-type">
              <textarea ref={typedBox} rows={4} maxLength={4000} value={typed} disabled={phase === "thinking"}
                placeholder="Type your answer… (Ctrl + Enter to send)"
                onPaste={() => { signals.current.pasted += 1; }}
                onChange={(e) => { if (phaseRef.current === "ai") interrupt(); setTyped(e.target.value); }}
                onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && typed.trim()) void send({ text: typed.trim() }); }} />
              <button type="button" className="btn btn-blue" disabled={phase === "thinking" || !typed.trim()} onClick={() => send({ text: typed.trim() })}>
                <Icon name="send" size={13} /> Send
              </button>
            </div>
          ) : (
            <div className="ivr-controls">
              {phase === "listening" ? (
                <button type="button" className="ivr-mic on" onClick={finishListening} aria-label="Finish answer"><Icon name="check" size={22} /></button>
              ) : (
                <button type="button" className="ivr-mic" disabled={phase === "thinking"} onClick={() => void startListening()} aria-label="Start answering"><Icon name="mic" size={22} /></button>
              )}
              <span>{phase === "listening" ? "Done" : "Answer"}</span>
            </div>
          )}

          <div className="ivr-tools">
            <button type="button" className="btn btn-sm btn-ghost" disabled={phase === "thinking"} onClick={() => speak(s)}><Icon name="arrow" size={12} /> Repeat</button>
            <button type="button" className="btn btn-sm btn-ghost" disabled={phase === "thinking"} onClick={explain}><Icon name="chat" size={12} /> Explain the question</button>
            <button type="button" className="btn btn-sm btn-ghost" disabled={phase === "thinking" || phase === "listening"}
              onClick={() => { const m = mode === "voice" ? "type" : "voice"; setMode(m); if (phaseRef.current === "ai") interrupt(); else setP("waiting"); if (m === "type") window.setTimeout(() => typedBox.current?.focus(), 50); }}>
              <Icon name={mode === "voice" ? "file-text" : "mic"} size={12} /> {mode === "voice" ? "Type instead" : "Speak instead"}
            </button>
          </div>
          {note && <div className="tnote warn" style={{ marginTop: 12 }}>{note}</div>}
        </div>

        <aside className="ivr-chat" aria-label="Conversation">
          <div className="lbl" style={{ marginBottom: 10 }}>Conversation</div>
          {history.length === 0 && <div className="ivr-b ai">Hi, thanks for making time today. Let's start.</div>}
          {history.map((h, i) => (
            <React.Fragment key={i}>
              <div className="ivr-b ai">{h.is_follow_up && <em>Follow-up · </em>}{h.question}</div>
              <div className="ivr-b me">{h.answer}{h.mode === "voice" && <em> · spoken</em>}</div>
              {h.reaction && <div className="ivr-b ai soft">{h.reaction}</div>}
            </React.Fragment>
          ))}
          {prompt && <div className="ivr-b ai now">{prompt.text}</div>}
          {s.clarifying && s.lead_in && <div className="ivr-b ai soft">{s.lead_in}</div>}
          {phase === "listening" && <div className="ivr-b me typing"><i /><i /><i /></div>}
          {phase === "thinking" && <div className="ivr-b ai typing"><i /><i /><i /></div>}
          <div ref={chatEnd} />
        </aside>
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
  const todo = ai.filter((i) => i.status === "invited" || i.status === "in_progress");
  const past = ai.filter((i) => !(i.status === "invited" || i.status === "in_progress"));
  const upcoming = people.filter((p) => p.status !== "cancelled" && new Date(p.scheduled_at).getTime() >= Date.now() - 3600_000);
  const daysLeft = (d: string | null) => (d ? Math.ceil((new Date(`${d}T23:59:59`).getTime() - Date.now()) / 86400000) : null);

  return (
    <div>
      {header}
      {state === "ready" && items.length > 0 && (
        <div className="kpis">
          <div className={`kpi ${todo.length ? "alert" : ""}`}><b>{todo.length}</b><span className="lbl">AI interviews to do</span></div>
          <div className="kpi"><b>{upcoming.length}</b><span className="lbl">Upcoming with a person</span></div>
          <div className="kpi"><b>{past.filter((p) => p.status === "completed").length}</b><span className="lbl">Finished</span></div>
          <div className="kpi"><b>{items.length}</b><span className="lbl">All interviews</span></div>
        </div>
      )}
      {state === "loading" && <div className="catalog-state">Loading…</div>}
      {state === "error" && <div className="catalog-state catalog-state-error">Could not load interviews. <button type="button" className="btn btn-sm" onClick={load}>Retry</button></div>}
      {state === "ready" && items.length === 0 && (
        <div className="panel ivl-empty">
          <VoiceOrb state="idle" level={() => 0} size={150} />
          <h3>No interviews yet</h3>
          <p>When an employer invites you, it appears here and you get a notification. AI interviews run right in this page — by voice or typing.</p>
        </div>
      )}

      {todo.length > 0 && (
        <>
          <div className="lbl ivl-h">Waiting for you</div>
          <div className="ivl-grid">
            {todo.map((iv) => {
              const d = daysLeft(iv.deadline);
              const pct = iv.total_questions ? Math.round((100 * iv.answered) / iv.total_questions) : 0;
              return (
                <div key={iv.id} className="ivl-card todo">
                  <div className="ivl-card-top">
                    <span className="ivl-ico"><Icon name="mic" size={16} /></span>
                    <span className={`tg ${d !== null && d <= 1 ? "red" : "gold"}`}>
                      {d === null ? "No deadline" : d < 0 ? "Deadline passed" : d === 0 ? "Due today" : `${d} day${d === 1 ? "" : "s"} left`}
                    </span>
                  </div>
                  <b className="ivl-title">{iv.title}</b>
                  <span className="ivl-sub">{iv.organisation} · AI interview · {iv.total_questions} questions</span>
                  <div className="ivl-prog"><i style={{ width: `${pct}%` }} /></div>
                  <div className="ivl-foot">
                    <span>{iv.answered ? `${iv.answered} of ${iv.total_questions} answered` : `About ${Math.round((iv.total_questions * iv.answer_seconds) / 60)} min`}</span>
                    <button type="button" className="btn btn-sm btn-blue" onClick={() => setRoom(iv)}>
                      {iv.answered ? "Continue" : "Start"} <Icon name="arrow" size={12} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}

      {people.length > 0 && (
        <>
          <div className="lbl ivl-h">With a person</div>
          <div className="ivl-grid">
            {people.map((p) => {
              const when = new Date(p.scheduled_at);
              return (
                <div key={p.id} className="ivl-card">
                  <div className="ivl-date">
                    <b>{when.toLocaleDateString(undefined, { day: "numeric" })}</b>
                    <span>{when.toLocaleDateString(undefined, { month: "short" })}</span>
                  </div>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <b className="ivl-title">{p.title}</b>
                    <span className="ivl-sub">{p.organisation}</span>
                    <span className="ivl-sub">
                      {when.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })} · {p.duration_minutes} min · {p.mode}{p.location ? ` · ${p.location}` : ""}
                    </span>
                    {p.message && <span className="ivl-sub" style={{ fontStyle: "italic" }}>“{p.message}”</span>}
                    <div className="ivl-foot">
                      <span className={`tg ${p.status === "scheduled" ? "green" : ""}`}>{p.status}</span>
                      {p.status !== "cancelled" && (
                        <button type="button" className="btn btn-sm btn-ghost" onClick={() => downloadInterviewIcs(p.id).catch((e) => toast(errorText(e, "Could not download.")))}>
                          <Icon name="download" size={12} /> Add to calendar
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}

      {past.length > 0 && (
        <>
          <div className="lbl ivl-h">Past AI interviews</div>
          <div className="panel">
            <table className="dtable">
              <tbody>
                {past.map((iv) => {
                  const [label, tone] = AI_STATUS[iv.status] || [iv.status, ""];
                  return (
                    <tr key={iv.id}>
                      <td className="who"><b>{iv.title}</b><span>{iv.organisation}</span></td>
                      <td>{iv.answered}/{iv.total_questions} answered</td>
                      <td style={{ textAlign: "right" }}><span className={`tg ${tone}`}>{label}</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

export default InterviewsView;
