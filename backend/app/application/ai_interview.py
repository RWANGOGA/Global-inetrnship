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


class InterviewBrain:
    def __init__(self, llm: Optional[LLMClient]) -> None:
        self._llm = llm

    def _ask(self, prompt: str) -> Optional[dict]:
        if self._llm is None:
            return None
        try:
            return _json(self._llm.complete(prompt))
        except Exception:
            return None

    # ---------- drafting ----------

    def draft(self, *, title: str, about: str, requirements: list[str], course: str, skills: list[str]) -> dict:
        prompt = (
            "You are preparing a first-round screening interview for a graduate or intern role in Uganda.\n"
            f"Role: {_clip(title, 120)}\n"
            f"About the role: {_clip(about, 1200)}\n"
            f"Requirements / skills: {', '.join(requirements[:15]) or 'not listed'}\n"
            f"Candidate's course: {_clip(course, 80) or 'unknown'}; candidate's skills: {', '.join(skills[:15]) or 'unknown'}\n\n"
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

    # ---------- follow-ups ----------

    def follow_up(self, *, role: str, question: str, answer: str) -> str:
        words = len(answer.split())
        prompt = (
            f"You are interviewing a candidate for: {_clip(role, 120)}.\n"
            f"Question: {_clip(question, 300)}\nAnswer: {_clip(answer, 2500)}\n\n"
            "If the answer is thin, vague, has no concrete example, or drifts off topic, write ONE short follow-up question "
            "(max 25 words) that asks for the missing detail. If the answer is already specific and on topic, reply with an empty string.\n"
            'Reply with JSON only: {"follow_up": "..."}'
        )
        data = self._ask(prompt)
        if data is not None and isinstance(data.get("follow_up"), str):
            return _clip(data["follow_up"], 220)
        if words < SHORT_ANSWER_WORDS:
            return "Could you give a specific example — what exactly did you do, and what happened as a result?"
        return ""

    # ---------- scoring ----------

    def score(self, *, role: str, criteria: list[dict], transcript: list[dict]) -> dict:
        """Returns a report dict with status "ready", or "pending" if no model."""
        if self._llm is None:
            return {"status": "pending", "reason": "AI scoring is not configured yet. Answers are saved and can be scored later."}
        lines = []
        for t in transcript:
            lines.append(f"Q{'' if not t.get('follow_up') else ' (follow-up)'}: {t['question']}\nA ({t['mode']}): {_clip(t['answer'], 2500) or '[no answer]'}")
        crit = "\n".join(f"- {c['name']} ({WEIGHT_LABELS.get(c['weight'], c['weight'])}): {c.get('description', '')}" for c in criteria)
        prompt = (
            f"You assess a first-round screening interview for: {_clip(role, 120)}.\n"
            f"Criteria:\n{crit}\n\nTranscript:\n" + "\n\n".join(lines) + "\n\n"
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
