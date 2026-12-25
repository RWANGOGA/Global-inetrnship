"""Assessment use cases: catalog, attempts, and verified-skill badges.

Sitting an assessment writes an immutable attempt row and, on a pass, folds the
result into the student's ``verified_skills`` list. The badge keeps the best
score seen, so a retake can improve it but a later poor attempt cannot take
evidence away.
"""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.domain.assessments import ASSESSMENTS, get_assessment, grade
from app.infrastructure.orm import AssessmentAttemptORM, StudentProfileORM


def _now() -> str:
    return datetime.utcnow().isoformat()


class AssessmentService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _attempts(self, user_id: str) -> list[AssessmentAttemptORM]:
        return (
            self._session.query(AssessmentAttemptORM)
            .filter_by(user_id=user_id)
            .order_by(AssessmentAttemptORM.created_at.desc())
            .all()
        )

    def catalog(self, user_id: str) -> list[dict]:
        best: dict[str, AssessmentAttemptORM] = {}
        for attempt in self._attempts(user_id):
            current = best.get(attempt.skill)
            if current is None or attempt.score > current.score:
                best[attempt.skill] = attempt
        items: list[dict] = []
        for assessment in ASSESSMENTS:
            attempt = best.get(assessment.skill)
            items.append(
                {
                    "skill": assessment.skill,
                    "title": assessment.title,
                    "category": assessment.category,
                    "level": assessment.level,
                    "pass_score": assessment.pass_score,
                    "question_count": len(assessment.questions),
                    "attempted": attempt is not None,
                    "passed": bool(attempt and attempt.passed),
                    "best_score": attempt.score if attempt else None,
                }
            )
        return items

    def detail(self, skill: str) -> dict | None:
        assessment = get_assessment(skill)
        if assessment is None:
            return None
        return {
            "skill": assessment.skill,
            "title": assessment.title,
            "category": assessment.category,
            "level": assessment.level,
            "pass_score": assessment.pass_score,
            "questions": [
                {"prompt": q.prompt, "options": list(q.options)}
                for q in assessment.questions
            ],
        }

    def attempt(self, user_id: str, skill: str, answers: list[int]) -> dict | None:
        assessment = get_assessment(skill)
        if assessment is None:
            return None

        score, correct, passed = grade(assessment, answers)
        row = AssessmentAttemptORM(
            id=f"att_{uuid4().hex}",
            user_id=user_id,
            skill=assessment.skill,
            score=score,
            correct=correct,
            total=len(assessment.questions),
            passed=passed,
            answers=list(answers),
            created_at=_now(),
        )
        self._session.add(row)
        if passed:
            self._award(user_id, assessment.skill, score)
        self._session.commit()
        self._session.refresh(row)

        return {
            "id": row.id,
            "skill": row.skill,
            "score": row.score,
            "correct": row.correct,
            "total": row.total,
            "passed": row.passed,
            "created_at": row.created_at,
            "explanations": [q.explanation for q in assessment.questions],
        }

    def _award(self, user_id: str, skill: str, score: int) -> None:
        profile = self._session.get(StudentProfileORM, user_id)
        if profile is None:
            profile = StudentProfileORM(
                user_id=user_id,
                course="",
                year="",
                cgpa=0.0,
                university="",
                skills=[],
                talent_search_opt_in=False,
                skills_confidence={},
                skills_source={},
                verified_skills=[],
            )
            self._session.add(profile)

        badges = list(profile.verified_skills or [])
        existing = next((b for b in badges if b.get("skill") == skill), None)
        if existing is None:
            badges.append({"skill": skill, "score": score, "awarded_at": _now()})
        elif score > int(existing.get("score", 0)):
            existing["score"] = score
            existing["awarded_at"] = _now()
        profile.verified_skills = badges

    def badges(self, user_id: str) -> list[dict]:
        profile = self._session.get(StudentProfileORM, user_id)
        if profile is None:
            return []
        items: list[dict] = []
        for badge in profile.verified_skills or []:
            assessment = get_assessment(badge.get("skill", ""))
            if assessment is None:
                continue
            items.append(
                {
                    "skill": assessment.skill,
                    "title": assessment.title,
                    "category": assessment.category,
                    "score": int(badge.get("score", 0)),
                    "awarded_at": badge.get("awarded_at", ""),
                }
            )
        return items
