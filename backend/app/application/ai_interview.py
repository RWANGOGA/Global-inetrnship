"""The AI interviewer: drafts questions, decides follow-ups, scores answers.

Uses the Groq LLM through the ``LLMClient`` port. Every step has a plain
fallback so an interview never breaks when Groq is not configured or fails:
- drafting falls back to questions built from the listing's requirements,
- follow-ups fall back to a simple "answer too short" rule,
- scoring is left "pending" and can be re-run later (answers are kept).

The AI only recommends. Employers make the decision.
"""
from __future__ import annotations

import json
import re
from typing import Optional

from app.application.ports import LLMClient

WEIGHTS = {"must": 3, "important": 2, "nice": 1}
WEIGHT_LABELS = {"must": "Must have", "important": "Important", "nice": "Good to have"}
SHORT_ANSWER_WORDS = 20


def _json(text: str) -> Optional[dict]:
    """Pull the first JSON object out of a model reply (handles ``` fences)."""
    if not text:
        return None
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _clip(text: str, n: int) -> str:
    text = " ".join(str(text or "").split())
    return text[:n]


_CLARIFY = re.compile(
    r"^(sorry[,.!]?\s*)?(can|could|would) you (please )?(repeat|rephrase|say that again|explain)|"
    r"^(what|pardon)\??$|^i (don'?t|do not) (understand|get) (the|that|this) question|"
    r"^what do you mean|^(please )?(repeat|rephrase)( the question)?",
    re.I,
)

_PLAIN = [
    "Thank you, that's helpful.",
    "Okay, I follow.",
    "Got it, thanks for walking me through that.",
    "Right, that gives me a clear picture.",
    "Thanks, that makes sense.",
]


def _looks_like_clarification(answer: str) -> bool:
    text = " ".join(answer.split())
    return len(text.split()) <= 15 and bool(_CLARIFY.search(text))


def _plain_reaction(answer: str, asking_more: bool) -> str:
    if asking_more:
        return "Thanks — I'd like to hear a little more about that."
    return _PLAIN[len(answer) % len(_PLAIN)]


class InterviewBrain:
    def __init__(self, llm: Optional[LLMClient]) -> None:
        self._llm = llm

    def _ask(self, prompt: str, creative: bool = False) -> Optional[dict]:
        if self._llm is None:
            return None
        try:
            run = getattr(self._llm, "complete_creative", None) if creative else None
            return _json(run(prompt) if callable(run) else self._llm.complete(prompt))
        except Exception:
            return None

    # ---------- drafting ----------

    def draft(self, *, title: str, about: str, requirements: list[str], course: str, skills: list[str],
              past_questions: Optional[list[str]] = None) -> dict:
        prompt = (
            "You are preparing a first-round screening interview for a graduate or intern role in Uganda.\n"
            f"Role: {_clip(title, 120)}\n"
            f"About the role: {_clip(about, 1200)}\n"
            f"Requirements / skills: {', '.join(requirements[:15]) or 'not listed'}\n"
            f"Candidate's course: {_clip(course, 80) or 'unknown'}; candidate's skills: {', '.join(skills[:15]) or 'unknown'}\n\n"
            + (
                "Questions this employer kept in earlier interviews (match their tone and focus, do not copy):\n"
                + "\n".join(f"- {_clip(q, 200)}" for q in (past_questions or [])[:8]) + "\n\n"
                if past_questions else ""
            ) +
            "Write 6 interview questions: 1 warm-up about motivation, 3 about the role's skills (ask for real examples), "
            "1 problem-solving scenario, 1 about teamwork or communication. Each must be answerable aloud in about 2 minutes, "
            "in plain English, one sentence each, no multi-part questions.\n"
            "Then write 3 to 5 scoring criteria. Each has a short name, a weight (must, important or nice) and a one-line description.\n"
            'Reply with JSON only: {"questions": ["..."], "criteria": [{"name": "...", "weight": "must", "description": "..."}]}'
        )
        data = self._ask(prompt) or {}
        questions = [_clip(q, 300) for q in data.get("questions", []) if isinstance(q, str) and q.strip()][:10]
        criteria = []
        for c in data.get("criteria", []) if isinstance(data.get("criteria"), list) else []:
            if isinstance(c, dict) and str(c.get("name", "")).strip():
                w = str(c.get("weight", "important")).lower()
                criteria.append({
                    "name": _clip(c["name"], 60),
                    "weight": w if w in WEIGHTS else "important",
                    "description": _clip(c.get("description", ""), 200),
                })
        source = "ai"
        if len(questions) < 3 or not criteria:
            questions, criteria, source = self._fallback_draft(title, requirements)
        return {"questions": questions, "criteria": criteria[:8], "source": source}

    @staticmethod
    def _fallback_draft(title: str, requirements: list[str]) -> tuple[list[str], list[dict], str]:
        skills = [r for r in requirements if r][:3]
        questions = [f"Why do you want this {title or 'role'}, and what do you hope to learn?"]
        for s in skills:
            questions.append(f"Tell us about a time you used {s}. What did you do and what was the result?")
        if not skills:
            questions += [
                "Which skills from your course or past work fit this role best? Give one example of using them.",
                "What would you want to have achieved after your first month in this role?",
            ]
        questions += [
            "Describe a problem you solved on your own. How did you approach it?",
            "Tell us about a time you worked in a team and something went wrong. What did you do?",
        ]
        criteria = [{"name": s, "weight": "must" if i == 0 else "important", "description": f"Shows real experience with {s}."}
                    for i, s in enumerate(skills)]
        criteria += [
            {"name": "Communication", "weight": "important", "description": "Clear, structured, specific answers."},
            {"name": "Motivation", "weight": "nice", "description": "Understands the role and why they want it."},
        ]
        return questions, criteria, "template"

    # ---------- the conversation ----------

    def respond(
        self,
        *,
        role: str,
        question: str,
        answer: str,
        history: Optional[list[dict]] = None,
        next_question: str = "",
        allow_follow_up: bool = True,
        name: str = "",
    ) -> dict:
        """React to an answer like a person would.

        Returns ``{"kind": "answer"|"clarify", "reaction", "follow_up", "clarification"}``:
        - ``clarify`` when the candidate asked about the question instead of answering it
          (nothing is saved; the interviewer explains and waits);
        - otherwise a short, varied acknowledgement that can refer back to what they said
          earlier, plus at most one follow-up when the answer is thin.
        """
        words = len(answer.split())
        if _looks_like_clarification(answer):
            # Cheap, reliable path — no model needed to explain a question again.
            return {"kind": "clarify", "reaction": "", "follow_up": "",
                    "clarification": self.rephrase(role=role, question=question)}
        past = "\n".join(
            f"Q: {_clip(h.get('question', ''), 160)}\nA: {_clip(h.get('answer', ''), 300)}" for h in (history or [])[-4:]
        )
        prompt = (
            f"You are a warm, sharp human interviewer for: {_clip(role, 120)}. Candidate: {_clip(name, 40) or 'the candidate'}.\n"
            + (f"Earlier in this interview:\n{past}\n\n" if past else "")
            + f"Question: {_clip(question, 300)}\nAnswer: {_clip(answer, 2500)}\n"
            + (f"Your next planned question: {_clip(next_question, 300)}\n" if next_question else "")
            + "\n1) If the answer is really a request to repeat or explain the question, set kind to \"clarify\" and put a "
            "simpler rewording of the question in clarification.\n"
            "2) Otherwise write a reaction: ONE natural spoken sentence (max 22 words) that shows you listened — pick up a "
            "specific detail they said, link it to something from earlier when it fits, vary your wording, never praise "
            "everything, never judge or score out loud, no questions in the reaction.\n"
            + ("3) If the answer is thin, vague, has no concrete example, or drifts off topic, write ONE short follow-up question "
               "(max 25 words) that asks for the missing detail; else empty.\n" if allow_follow_up else "3) follow_up must be empty.\n")
            + 'Reply with JSON only: {"kind": "answer", "reaction": "...", "follow_up": "", "clarification": ""}'
        )
        data = self._ask(prompt, creative=True)
        if data is not None and str(data.get("kind", "")).lower() == "clarify" and words < 40:
            text = _clip(data.get("clarification", ""), 300) or self.rephrase(role=role, question=question)
            return {"kind": "clarify", "reaction": "", "follow_up": "", "clarification": text}
        reaction = _clip(data.get("reaction", ""), 200) if data and isinstance(data.get("reaction"), str) else ""
        if data is not None and isinstance(data.get("follow_up"), str):
            follow = _clip(data["follow_up"], 220) if allow_follow_up else ""
        elif allow_follow_up and words < SHORT_ANSWER_WORDS:
            follow = "Could you give a specific example — what exactly did you do, and what happened as a result?"
        else:
            follow = ""
        return {"kind": "answer", "reaction": reaction or _plain_reaction(answer, bool(follow)),
                "follow_up": follow, "clarification": ""}

    def follow_up(self, *, role: str, question: str, answer: str) -> str:
        """Kept for older callers: just the follow-up part of ``respond``."""
        return self.respond(role=role, question=question, answer=answer)["follow_up"]

    def rephrase(self, *, role: str, question: str) -> str:
        prompt = (
            f"A candidate interviewing for {_clip(role, 120)} did not understand this question: {_clip(question, 300)}\n"
            "Say it again in simpler, friendlier words (max 35 words), maybe with a tiny example of what a good answer covers. "
            'Reply with JSON only: {"text": "..."}'
        )
        data = self._ask(prompt, creative=True)
        if data and isinstance(data.get("text"), str) and data["text"].strip():
            return _clip(data["text"], 300)
        return f"Sure — let me put it another way. {question} Take your time; a real example from your studies or work is perfect."

    # ---------- scoring ----------

    def score(self, *, role: str, criteria: list[dict], transcript: list[dict],
              calibration: Optional[list[dict]] = None) -> dict:
        """Returns a report dict with status "ready", or "pending" if no model."""
        if self._llm is None:
            return {"status": "pending", "reason": "AI scoring is not configured yet. Answers are saved and can be scored later."}
        lines = []
        for t in transcript:
            lines.append(f"Q{'' if not t.get('follow_up') else ' (follow-up)'}: {t['question']}\nA ({t['mode']}): {_clip(t['answer'], 2500) or '[no answer]'}")
        crit = "\n".join(f"- {c['name']} ({WEIGHT_LABELS.get(c['weight'], c['weight'])}): {c.get('description', '')}" for c in criteria)
        prompt = (
            f"You assess a first-round screening interview for: {_clip(role, 120)}.\n"
            f"Criteria:\n{crit}\n\n"
            + (
                "How this employer decided on earlier AI interviews (learn their bar; the human decision wins):\n"
                + "\n".join(
                    f"- AI said {c.get('recommendation', '?')} ({c.get('overall', '?')}/10); employer decided {c.get('decision')}"
                    + (f" — {_clip(c.get('note', ''), 160)}" if c.get("note") else "")
                    for c in (calibration or [])[:6]
                ) + "\n\n"
                if calibration else ""
            )
            + "Transcript:\n" + "\n\n".join(lines) + "\n\n"
            "Score each criterion from 1 to 10 using ONLY what the candidate said. For each give a short quote from the "
            "candidate as evidence (or empty if none) and one sentence of reasoning. Be fair to spoken answers transcribed "
            "from speech (ignore transcription slips). Then list up to 3 strengths, up to 3 gaps, a 2-sentence summary, and a "
            'recommendation: "advance", "maybe" or "not_now".\n'
            'Reply with JSON only: {"criteria": [{"name": "...", "score": 7, "evidence": "...", "comment": "..."}], '
            '"strengths": [], "gaps": [], "summary": "...", "recommendation": "maybe"}'
        )
        data = self._ask(prompt)
        if not data or not isinstance(data.get("criteria"), list):
            return {"status": "pending", "reason": "The AI could not score this interview right now. Try again later."}
        by_name = {str(c.get("name", "")).strip().lower(): c for c in data["criteria"] if isinstance(c, dict)}
        scored, total, weight_sum = [], 0.0, 0
        for c in criteria:
            got = by_name.get(c["name"].lower(), {})
            try:
                s = max(1, min(10, int(round(float(got.get("score", 0))))))
            except (TypeError, ValueError):
                s = None
            if s is None or not got:
                continue
            w = WEIGHTS.get(c["weight"], 2)
            total += s * w
            weight_sum += w
            scored.append({
                "name": c["name"], "weight": c["weight"], "score": s,
                "evidence": _clip(got.get("evidence", ""), 300), "comment": _clip(got.get("comment", ""), 300),
            })
        if not scored:
            return {"status": "pending", "reason": "The AI could not score this interview right now. Try again later."}
        rec = str(data.get("recommendation", "maybe")).lower()
        return {
            "status": "ready",
            "overall": round(total / weight_sum, 1),
            "criteria": scored,
            "strengths": [_clip(s, 200) for s in data.get("strengths", []) if isinstance(s, str)][:3],
            "gaps": [_clip(s, 200) for s in data.get("gaps", []) if isinstance(s, str)][:3],
            "summary": _clip(data.get("summary", ""), 600),
            "recommendation": rec if rec in ("advance", "maybe", "not_now") else "maybe",
        }
