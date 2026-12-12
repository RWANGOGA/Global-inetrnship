"""Who may see which candidate — one rule shared by every employer tool.

An employer can see a candidate's badges, add them to a talent pool or read
their summary only if there is a legitimate relationship:

* the candidate applied to one of the organisation's placements or jobs, or
* the candidate opted into talent search, or
* the candidate is already in one of the organisation's pools, or
* someone at the organisation referred them.

Keeping this in one place means the pools, badges and referral screens can't
drift into three slightly different privacy policies.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.infrastructure.orm import (
    ApplicationORM,
    JobApplicationORM,
    JobORM,
    PlacementORM,
    ReferralORM,
    StudentProfileORM,
    TalentPoolMemberORM,
    TalentPoolORM,
    UserORM,
    VerifiedSkillORM,
)


def applied_to_org(session: Session, org_id: str, candidate_id: str) -> bool:
    internship = (
        session.query(ApplicationORM.id)
        .join(PlacementORM, PlacementORM.id == ApplicationORM.placement_id)
        .filter(ApplicationORM.user_id == candidate_id, PlacementORM.org_id == org_id)
        .first()
    )
    if internship:
        return True
    job = (
        session.query(JobApplicationORM.id)
        .join(JobORM, JobORM.id == JobApplicationORM.job_id)
        .filter(JobApplicationORM.user_id == candidate_id, JobORM.org_id == org_id)
        .first()
    )
    return job is not None


def employer_can_view(session: Session, org_id: str, candidate_id: str) -> bool:
    if not candidate_id:
        return False
    if applied_to_org(session, org_id, candidate_id):
        return True
    profile = session.get(StudentProfileORM, candidate_id)
    if profile is not None and profile.talent_search_opt_in:
        return True
    in_pool = (
        session.query(TalentPoolMemberORM.id)
        .join(TalentPoolORM, TalentPoolORM.id == TalentPoolMemberORM.pool_id)
        .filter(TalentPoolORM.org_id == org_id, TalentPoolMemberORM.candidate_id == candidate_id)
        .first()
    )
    if in_pool:
        return True
    referred = session.query(ReferralORM.id).filter_by(org_id=org_id, candidate_id=candidate_id).first()
    return referred is not None


def verified_skills_for(session: Session, user_ids: list[str]) -> dict[str, list[VerifiedSkillORM]]:
    if not user_ids:
        return {}
    rows = (
        session.query(VerifiedSkillORM)
        .filter(VerifiedSkillORM.user_id.in_(list(set(user_ids))))
        .order_by(VerifiedSkillORM.skill.asc())
        .all()
    )
    out: dict[str, list[VerifiedSkillORM]] = {}
    for row in rows:
        out.setdefault(row.user_id, []).append(row)
    return out


def candidate_summary(session: Session, candidate_id: str) -> dict:
    user = session.get(UserORM, candidate_id)
    profile = session.get(StudentProfileORM, candidate_id)
    return {
        "candidate_id": candidate_id,
        "name": user.name if user else "",
        "email": user.email if user else "",
        "role": user.role if user else "",
        "course": profile.course if profile else "",
        "university": profile.university if profile else "",
        "year": profile.year if profile else "",
        "cgpa": profile.cgpa if profile else 0.0,
        "skills": list(profile.skills or []) if profile else [],
    }
