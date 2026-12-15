"""B4 user-state endpoints — saved, applications and subscription.

R1d: identity is derived from the caller's Bearer token, not from a
``user_id``/``org_id`` the client sends. This is the security fix the roadmap
called for — a token is the single source of "who is acting", so a client can
no longer read or mutate another account's shortlist, applications or billing.

Grouped in one module because they share the same shape: a thin HTTP handler
that resolves the actor, calls an application service, and maps a domain error
to an HTTP status.
"""
from urllib.parse import quote
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, Body
from fastapi.responses import Response
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime

from app.application import pipeline
from app.application.notifications import NotificationService
from app.application.services import (
    ApplicationService,
    BillingService,
    MatchingService,
    SavedService,
    StudentProfileService,
    ResumeService,
    StudentDocumentService,
    LearningService,
    ContactInfoService,
)
from app.core.errors import NotEligible, PlacementNotFound, PlacementNotOpen
from app.domain.entities import User
from app.infrastructure.db import get_session, SessionLocal
from app.infrastructure.orm import (
    ApplicationORM, 
    ApplicationPackORM, 
    PlacementORM, 
    OrganisationORM, 
    UserORM
)
from app.presentation.deps import (
    get_application_service,
    get_billing_service,
    get_current_user,
    get_matching_service,
    get_saved_service,
    get_student_profile_service,
    get_resume_service,
    get_student_document_service,
    get_learning_service,
    require_roles,
)
from app.presentation.schemas import (
    ActivatePlanRequest,
    ApplicationRead,
    ApplicationPackRead,
    ApplicationPackUpdate,
    ApplicationsResponse,
    ApplyRequest,
    CancelPlanRequest,
    SavedListResponse,
    SkillSuggestionListResponse,
    SkillSuggestionRead,
    SubscriptionRead,
    StudentProfileRead,
    StudentProfileUpdate,
    ResumeRead,
    StudentDocumentRead,
    StudentDocumentsResponse,
    ToggleSavedRequest,
    ToggleSavedResponse,
    ContactInfoRead,
    FeaturedPlacementRead,
    HomeStatsRead,
    LearningProgressRead,
    StudentLearningProfileRead,
    MarkModuleCompleteRequest,
    MarkModuleCompleteResponse,
)

from app.core.uploads import matches_declared_type, safe_filename

router = APIRouter(tags=["user-state"])

# ---- Helpers ----------------------------------------------------------------

def _org_for(user: User, org_id: Optional[str]) -> str:
    """The organisation the caller may act on.

    The ``org_id`` parameter used to be trusted as given, so any signed-in
    user could read or cancel another organisation's plan. Only admins may
    name an organisation; everyone else acts on their own.
    """
    if org_id and user.role == "admin":
        return org_id
    if org_id and org_id != user.org_id:
        raise HTTPException(status_code=403, detail="You can only manage your own organisation")
    if user.org_id:
        return user.org_id
    raise HTTPException(status_code=400, detail="No organisation bound to this account")

def _subscription_read(sub) -> SubscriptionRead:
    # The old mapper read fields (id, started_at, renews_at) that the
    # Subscription model no longer has, so every call failed with a 500.
    return SubscriptionRead.model_validate(sub, from_attributes=True)

# ---- Placement interactions -------------------------------------------------

@router.post("/placements/{placement_id}/save", response_model=ToggleSavedResponse)
@router.post("/saved/toggle", response_model=ToggleSavedResponse, include_in_schema=False)
def toggle_saved(
    placement_id: Optional[str] = None,
    payload: Optional[ToggleSavedRequest] = None,
    current_user: User = Depends(require_roles("student")),
    service: SavedService = Depends(get_saved_service),
) -> ToggleSavedResponse:
    
    # Support both path parameter and request body
    pid = placement_id or (payload.placement_id if payload else None)
    if not pid:
        raise HTTPException(status_code=422, detail="placement_id is required")
    
    res = service.toggle(current_user.id, pid)
    return ToggleSavedResponse(saved=res[0], saved_ids=res[1])

@router.get("/saved", response_model=SavedListResponse)
def list_saved(
    current_user: User = Depends(require_roles("student", "jobseeker")),
    service: SavedService = Depends(get_saved_service),
) -> SavedListResponse:
    return SavedListResponse(saved_ids=service.list(current_user.id))

@router.post("/applications", status_code=201, response_model=ApplicationRead)
@router.post("/apply/{placement_id}", response_model=ApplicationRead)
def apply_to_placement(
    placement_id: Optional[str] = None,
    payload: ApplyRequest = Body(...),
    current_user: User = Depends(require_roles("student")),
    service: ApplicationService = Depends(get_application_service),
    session: Session = Depends(get_session),
) -> ApplicationRead:
    """Apply to a placement. Take the id from the path when present, otherwise
    from the request body. Every ApplyRequest field is passed to the service."""
    pid = placement_id or (payload.placement_id if payload else None)
    if not pid:
        raise HTTPException(status_code=422, detail="placement_id is required")
    # R1d: the applicant is the authenticated user from the token; a user_id
    # sent in the body is ignored (never honored, never a spoof vector).
    try:
        app = service.apply(
            user_id=current_user.id,
            placement_id=pid,
            statement=payload.statement,
            cover_letter=payload.cover_letter,
            cv_url=payload.cv_url,
            github_url=payload.github_url,
            linkedin_url=payload.linkedin_url,
            portfolio_url=payload.portfolio_url,
            academic_papers=payload.academic_papers,
            reference_1_name=payload.reference_1_name,
            reference_1_email=payload.reference_1_email,
            reference_1_phone=payload.reference_1_phone,
            reference_1_relationship=payload.reference_1_relationship,
            reference_2_name=payload.reference_2_name,
            reference_2_email=payload.reference_2_email,
            reference_2_phone=payload.reference_2_phone,
            reference_2_relationship=payload.reference_2_relationship,
            document_ids=payload.document_ids,
        )
    except PlacementNotFound:
        raise HTTPException(status_code=404, detail="Placement not found")
    except PlacementNotOpen:
        raise HTTPException(status_code=409, detail="Placement is not open for applications")
    except NotEligible as exc:
        raise HTTPException(status_code=403, detail=exc.reasons)

    # Confirmation for the candidate and a heads-up for the owning employer.
    # Notification failures never fail an application that already exists.
    try:
        placement = session.get(PlacementORM, pid)
        org_name = ""
        if placement is not None:
            org = session.get(OrganisationORM, placement.org_id)
            org_name = org.name if org else ""
        title = placement.title if placement else "placement"
        notifications = NotificationService(session)
        notifications.notify(
            user_id=current_user.id,
            kind="application",
            title=f"Application sent: {title}",
            body="Your application is in. We will tell you when the employer moves it forward.",
            link="/#dashboard-student-applications",
            dedupe_key=f"applied:{app.id}",
        )
        if placement is not None and org_name:
            employers = (
                session.query(UserORM)
                .filter_by(org_id=placement.org_id, role="employer")
                .all()
            )
            notifications.notify_many(
                [u.id for u in employers],
                kind="application",
                title=f"New applicant for {title}",
                body=f"{current_user.name or 'A candidate'} applied.",
                link="/#dashboard-employer-applicants",
            )
    except Exception:
        pass
    return ApplicationRead.model_validate(app, from_attributes=True)

@router.get("/applications", response_model=ApplicationsResponse)
def list_my_applications(
    current_user: User = Depends(require_roles("student")),
    service: ApplicationService = Depends(get_application_service),
    session: Session = Depends(get_session),
) -> ApplicationsResponse:
    from dataclasses import replace
    from app.infrastructure.repositories.placements import SqlAlchemyPlacementRepository

    apps = service.list_for_user(current_user.id)
    # A "requirements changed" warning is re-checked live, so it disappears
    # as soon as the student uploads the document or updates the profile.
    placements = SqlAlchemyPlacementRepository(session)
    refreshed = []
    for a in apps:
        if a.requirements_flag:
            placement = placements.get(a.placement_id)
            flag = service.eligibility_problems(current_user.id, placement) if placement else ""
            if flag != a.requirements_flag:
                row = session.get(ApplicationORM, a.id)
                if row is not None:
                    row.requirements_flag = flag
                a = replace(a, requirements_flag=flag)
        refreshed.append(a)
    session.commit()
    items = []
    for a in refreshed:
        item = ApplicationRead.model_validate(a, from_attributes=True)
        prow = session.get(PlacementORM, a.placement_id)
        if prow is not None:
            org = session.get(OrganisationORM, prow.org_id)
            item.placement_title = prow.title or ""
            item.org_name = org.name if org else ""
        items.append(item)
    return ApplicationsResponse(total=len(items), items=items)

@router.post("/applications/{application_id}/withdraw", response_model=ApplicationRead)
def withdraw_application(
    application_id: str,
    current_user: User = Depends(require_roles("student")),
    service: ApplicationService = Depends(get_application_service),
    session: Session = Depends(get_session),
) -> ApplicationRead:
    app = service.withdraw(user_id=current_user.id, application_id=application_id)
    if app is None:
        raise HTTPException(status_code=404, detail="Application not found or already processed")

    row = session.get(ApplicationORM, application_id)
    if row is not None and row.status == "Withdrawn" and pipeline.current_stage(row) != "withdrawn":
        event = pipeline.apply_transition(
            session=session,
            row=row,
            application_type="internship",
            to_stage="withdrawn",
            note="Withdrawn by candidate",
            actor_id=current_user.id,
        )
        try:
            placement = session.get(PlacementORM, row.placement_id)
            if placement is not None:
                employers = (
                    session.query(UserORM)
                    .filter_by(org_id=placement.org_id, role="employer")
                    .all()
                )
                NotificationService(session).notify_many(
                    [u.id for u in employers],
                    kind="application",
                    title=f"Application withdrawn: {placement.title}",
                    body=f"{current_user.name or 'A candidate'} withdrew.",
                    link="/#dashboard-employer-applicants",
                )
        except Exception:
            pass
        session.commit()

    return ApplicationRead.model_validate(app, from_attributes=True)


@router.patch("/applications/{application_id}/shortlist", response_model=ApplicationRead)
def toggle_application_shortlist(
    application_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_roles("employer")),
) -> ApplicationRead:
    """Toggle the employer shortlist flag on an internship application.

    Employers of the placement's organisation only; students are denied 403,
    unknown applications 404.
    """
    application = session.query(ApplicationORM).filter_by(id=application_id).first()
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    placement = session.get(PlacementORM, application.placement_id)
    if placement is None or placement.org_id != current_user.org_id:
        raise HTTPException(
            status_code=403, detail="Not authorized to shortlist this application"
        )
    application.shortlisted = not application.shortlisted
    application.updated_at = datetime.utcnow().isoformat()
    session.commit()
    session.refresh(application)
    return ApplicationRead.model_validate(application, from_attributes=True)


# ---- Application Pack -------------------------------------------------------

@router.get("/application-pack", response_model=ApplicationPackRead)
def get_application_pack(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_roles("student")),
) -> ApplicationPackRead:
    pack = session.get(ApplicationPackORM, current_user.id)
    if pack is None:
        pack = ApplicationPackORM(user_id=current_user.id, statement="", targets=[])
        session.add(pack)
        session.commit()
        session.refresh(pack)
    return ApplicationPackRead.model_validate(pack, from_attributes=True)


@router.put("/application-pack", response_model=ApplicationPackRead)
def update_application_pack(
    payload: ApplicationPackUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_roles("student")),
) -> ApplicationPackRead:
    pack = session.get(ApplicationPackORM, current_user.id)
    if pack is None:
        pack = ApplicationPackORM(user_id=current_user.id)
        session.add(pack)
    pack.statement = payload.statement.strip()[:600]
    pack.targets = list(dict.fromkeys(target.strip() for target in payload.targets if target.strip()))
    session.commit()
    session.refresh(pack)
    return ApplicationPackRead.model_validate(pack, from_attributes=True)

# ---- Skill Suggestions ------------------------------------------------------

@router.get("/skills/suggestions", response_model=SkillSuggestionListResponse)
def get_skill_suggestions(
    course: str = Query(""),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
    profile_service: StudentProfileService = Depends(get_student_profile_service),
) -> SkillSuggestionListResponse:
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can request skill suggestions")
    
    from app.infrastructure.repositories import SqlAlchemyPlacementRepository
    # Importing the function, not the dataclass: this call used to NameError
    # because only SkillSuggestion was imported, so every request 500'd and the
    # "suggested from your course" panel never had anything to show.
    from app.domain.matching import suggest_skills_for_course
    
    placement_repo = SqlAlchemyPlacementRepository(session)
    placements = placement_repo.list()

    # Skills live on the student profile, not on the User row. Reading them off
    # current_user always produced an empty set, so the endpoint suggested skills
    # the student already had and spent its 10 slots on them.
    profile = profile_service.get(current_user.id)
    user_skills = set(profile.skills if profile else [])

    suggestions = suggest_skills_for_course(placements, course, user_skills)
    
    items = [
        SkillSuggestionRead(
            name=s.name,
            category=s.category,
            demand=s.demand,
            placement_ids=s.placement_ids,
        )
        for s in suggestions[:10]
    ]
    return SkillSuggestionListResponse(total=len(items), items=items)

# ---- Resume -----------------------------------------------------------------

@router.get("/resume", response_model=ResumeRead)
def get_resume(
    current_user: User = Depends(get_current_user),
    service: ResumeService = Depends(get_resume_service),
) -> ResumeRead:
    # Job seekers and alumni attach a CV to job applications too; this used to
    # be students only, so their CV upload was silently dropped.
    if current_user.role not in ("student", "jobseeker", "alumni"):
        raise HTTPException(status_code=403, detail="Only candidate accounts have a CV")
    resume = service.get(current_user.id)
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume not found")
    return ResumeRead.model_validate(resume, from_attributes=True)

@router.post("/resume", response_model=ResumeRead)
@router.put("/resume", response_model=ResumeRead, include_in_schema=False)
async def upload_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    service: ResumeService = Depends(get_resume_service),
) -> ResumeRead:
    # Job seekers and alumni attach a CV to job applications too; this used to
    # be students only, so their CV upload was silently dropped.
    if current_user.role not in ("student", "jobseeker", "alumni"):
        raise HTTPException(status_code=403, detail="Only candidate accounts have a CV")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Resume file is empty")
    if file.content_type not in ("application/pdf", "application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"):
        raise HTTPException(status_code=415, detail="Resume must be PDF or Word document")
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Resume must be 5 MB or smaller")
    if not matches_declared_type(content, file.content_type):
        raise HTTPException(status_code=415, detail="The file's content does not match its type. Upload a real PDF or Word file.")
    resume = service.save(user_id=current_user.id, filename=safe_filename(file.filename, "resume"), content_type=file.content_type, content=content)
    return ResumeRead.model_validate(resume, from_attributes=True)

@router.get("/resume/download")
def download_resume(
    current_user: User = Depends(get_current_user),
    service: ResumeService = Depends(get_resume_service),
) -> Response:
    resume = service.get(current_user.id)
    if resume is None:
        raise HTTPException(status_code=404, detail="Resume not found")
    return Response(
        content=resume.content,
        media_type=resume.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(safe_filename(resume.filename, 'resume'), safe='')}",
            "X-Content-Type-Options": "nosniff",
        },
    )

# ---- Student documents ------------------------------------------------------

@router.get("/documents", response_model=StudentDocumentsResponse)
def list_documents(
    service: StudentDocumentService = Depends(get_student_document_service),
    current_user: User = Depends(get_current_user),
) -> StudentDocumentsResponse:
    if current_user.role not in ("student", "employer", "employee"):
        raise HTTPException(status_code=403, detail="Only students have documents")
    docs = service.list(current_user.id)
    if current_user.role != "student":
        # Staff and employers only submit testimonials; they can follow its
        # review status here (they could not see it at all before).
        docs = [d for d in docs if d.document_type == "testimonial"]
    return StudentDocumentsResponse(
        items=[StudentDocumentRead.model_validate(d, from_attributes=True) for d in docs]
    )


@router.put("/documents/{document_type}", response_model=StudentDocumentRead)
async def upload_document(
    document_type: str,
    file: UploadFile = File(None),
    testimonial_text: str = Form(None),
    service: StudentDocumentService = Depends(get_student_document_service),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> StudentDocumentRead:
    # Allow all roles to upload testimonials, but only students for other document types
    if document_type == "testimonial":
        if current_user.role not in ("student", "employer", "employee", "admin"):
            raise HTTPException(status_code=403, detail="Only students, employers, employees, and admins can submit testimonials")
        # For testimonials, accept either file or text content
        if testimonial_text:
            testimonial_text = testimonial_text.strip()
            if len(testimonial_text) < 20:
                raise HTTPException(status_code=422, detail="Write at least a sentence (20+ characters)")
            if len(testimonial_text) > 4000:
                raise HTTPException(status_code=422, detail="Keep the testimonial under 4,000 characters")
            content = testimonial_text.encode('utf-8')
            content_type = "text/plain"
            filename = "testimonial.txt"
        elif file:
            if file.content_type not in (
                "application/pdf",
                "image/jpeg",
                "image/png",
                "application/msword",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "text/plain",
            ):
                raise HTTPException(status_code=415, detail="Document must be PDF, JPG, PNG, Word, or plain text")
            content = await file.read()
            if not content:
                raise HTTPException(status_code=400, detail="Document file is empty")
            if not matches_declared_type(content, file.content_type):
                raise HTTPException(status_code=415, detail="The file's content does not match its type.")
            if file.content_type == "text/plain" and len(content) > 16000:
                raise HTTPException(status_code=422, detail="Keep the testimonial under 4,000 characters")
            content_type = file.content_type
            filename = safe_filename(file.filename, document_type)
        else:
            raise HTTPException(status_code=400, detail="Testimonial requires either file or text")
    else:
        if current_user.role != "student":
            raise HTTPException(status_code=403, detail="Only students can upload documents")
        if not file:
            raise HTTPException(status_code=400, detail="Document file is required")
        if file.content_type not in (
            "application/pdf",
            "image/jpeg",
            "image/png",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ):
            raise HTTPException(status_code=415, detail="Document must be PDF, JPG, PNG, or Word")
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="Document file is empty")
        if not matches_declared_type(content, file.content_type):
            raise HTTPException(status_code=415, detail="The file's content does not match its type. Upload a real PDF, JPG, PNG or Word file.")
        content_type = file.content_type
        filename = safe_filename(file.filename, document_type)

    if document_type not in StudentDocumentService.ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported document type")
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Document must be 10 MB or smaller")
    try:
        document = service.save(
            user_id=current_user.id,
            document_type=document_type,
            filename=filename,
            content_type=content_type,
            content=content,
            author_role=current_user.role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # First-pass automatic check, so the review queue is ready when the
    # placement office opens it. Best effort: never fails the upload.
    try:
        from app.application.document_verification import DocumentVerificationService
        from app.infrastructure.orm import StudentDocumentORM

        row = session.get(StudentDocumentORM, document.id)
        if row is not None:
            DocumentVerificationService(session).run(row)
    except Exception:
        session.rollback()
    return StudentDocumentRead.model_validate(document, from_attributes=True)


# ---- Subscription ----------------------------------------------------------

@router.get("/subscription", response_model=SubscriptionRead)
def get_subscription(
    org_id: Optional[str] = Query(default=None),
    service: BillingService = Depends(get_billing_service),
    current_user: User = Depends(get_current_user),
) -> SubscriptionRead:
    return _subscription_read(service.get_subscription(_org_for(current_user, org_id)))


@router.post("/subscription/activate", response_model=SubscriptionRead)
def activate_plan(
    payload: ActivatePlanRequest,
    service: BillingService = Depends(get_billing_service),
    current_user: User = Depends(get_current_user),
) -> SubscriptionRead:
    # This legacy endpoint switched plans on with no payment. Paid plans are
    # started through checkout (/billing/subscriptions) so an invoice exists.
    _org_for(current_user, payload.org_id)
    raise HTTPException(status_code=410, detail="Use /billing/subscriptions to start or change a plan")


@router.post("/subscription/cancel", response_model=SubscriptionRead)
def cancel_plan(
    payload: CancelPlanRequest,
    service: BillingService = Depends(get_billing_service),
    current_user: User = Depends(get_current_user),
) -> SubscriptionRead:
    org = _org_for(current_user, payload.org_id)
    if current_user.role not in ("employer", "admin"):
        raise HTTPException(status_code=403, detail="Only employers can cancel their plan")
    return _subscription_read(service.cancel_subscription(org))


# ---- Contact Info ----------------------------------------------------------

@router.get("/contact/info", response_model=ContactInfoRead)
def get_contact_info(
    service: ContactInfoService = Depends(lambda: ContactInfoService()),
) -> ContactInfoRead:
    """Get public contact information (email, WhatsApp)."""
    return ContactInfoRead(**service.get_contact_info())


# ---- Home Stats ------------------------------------------------------------

@router.get("/home/stats", response_model=HomeStatsRead)
def get_home_stats(
    session: Session = Depends(get_session),
) -> HomeStatsRead:
    """Get home page statistics and featured placements."""
    from app.infrastructure.orm import PlacementORM, OrganisationORM, UserORM
    
    # Total counts
    total_placements = session.query(PlacementORM).filter(PlacementORM.review_status == "approved", PlacementORM.status == "Open").count()
    total_organizations = session.query(OrganisationORM).count()
    total_students = session.query(UserORM).filter(UserORM.role == "student").count()
    total_applications = session.query(ApplicationORM).count()
    
    # Recent placements
    recent_placements_q = session.query(PlacementORM, OrganisationORM).join(
        OrganisationORM, PlacementORM.org_id == OrganisationORM.id
    ).filter(
        PlacementORM.review_status == "approved",
        PlacementORM.status == "Open"
    ).order_by(PlacementORM.published_at.desc()).limit(6).all()
    
    recent_placements = []
    for p, org in recent_placements_q:
        recent_placements.append({
            "id": p.id,
            "title": p.title,
            "organization": org.name,
            "organization_type": org.type,
            "opportunity_type": p.opportunity_type or "internship",
            "deadline": p.deadline,
        })
    
    # Organization counts by type
    org_counts_q = session.query(OrganisationORM.type, func.count(OrganisationORM.id)).group_by(OrganisationORM.type).all()
    org_counts = {org_type: count for org_type, count in org_counts_q}
    
    return HomeStatsRead(
        total_placements=total_placements,
        total_organizations=total_organizations,
        total_students=total_students,
        total_applications=total_applications,
        recent_placements=recent_placements,
        org_counts=org_counts,
    )


# ---- Student Learning Tracking ---------------------------------------------

@router.get("/student/learning/profile", response_model=StudentLearningProfileRead)
def get_student_learning_profile(
    service: LearningService = Depends(lambda: LearningService(SessionLocal())),
    current_user: User = Depends(get_current_user),
) -> StudentLearningProfileRead:
    """Get the student's learning profile with courses, progress, achievements, and badges."""
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can access learning profile")
    
    profile_data = service.get_student_learning_profile(current_user.id)
    return StudentLearningProfileRead.model_validate(profile_data)


# ---- Profile alias (backward compatibility) ---------------------------------

@router.get("/profile", response_model=StudentProfileRead, include_in_schema=False)
def get_profile_alias(
    service: StudentProfileService = Depends(get_student_profile_service),
    current_user: User = Depends(get_current_user),
) -> StudentProfileRead:
    """Alias for student profile for backward compatibility."""
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can access profile")
    
    profile = service.get(current_user.id)
    if profile is None:
        # Return empty profile for new students
        return StudentProfileRead(
            user_id=current_user.id,
            course="",
            year="",
            cgpa=0.0,
            university="",
            skills=[],
            talent_search_opt_in=False,
            skills_confidence={},
            skills_source={},
        )
    return StudentProfileRead.model_validate(profile, from_attributes=True)


@router.put("/profile", response_model=StudentProfileRead, include_in_schema=False)
def update_profile_alias(
    payload: StudentProfileUpdate,
    service: StudentProfileService = Depends(get_student_profile_service),
    current_user: User = Depends(get_current_user),
) -> StudentProfileRead:
    """Alias for updating profile - delegates to student profile service."""
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can update profile")
    
    # Get current profile (for fields not provided in the partial update)
    profile = service.get(current_user.id)

    update_data = payload.model_dump(exclude_unset=True)
    if profile is None:
        # Create new profile with the update data
        profile = service.save(
            user_id=current_user.id,
            course=update_data.get("course", ""),
            year=update_data.get("year", ""),
            cgpa=update_data.get("cgpa", 0.0),
            university=update_data.get("university", ""),
            skills=update_data.get("skills", []),
            talent_search_opt_in=update_data.get("talent_search_opt_in", False),
            skills_confidence=update_data.get("skills_confidence", {}),
            skills_source=update_data.get("skills_source", {}),
        )
    else:
        # Update existing profile with provided values (including empty lists/False)
        profile = service.save(
            user_id=current_user.id,
            course=update_data.get("course", profile.course),
            year=update_data.get("year", profile.year),
            cgpa=update_data.get("cgpa", profile.cgpa),
            university=update_data.get("university", profile.university),
            skills=update_data.get("skills", profile.skills),
            talent_search_opt_in=update_data.get("talent_search_opt_in", profile.talent_search_opt_in),
            skills_confidence=update_data.get("skills_confidence", profile.skills_confidence),
            skills_source=update_data.get("skills_source", profile.skills_source),
        )
    return StudentProfileRead.model_validate(profile, from_attributes=True)


@router.post("/student/learning/complete-module", response_model=MarkModuleCompleteResponse)
def mark_module_complete(
    payload: MarkModuleCompleteRequest,
    service: LearningService = Depends(lambda: LearningService(SessionLocal())),
    current_user: User = Depends(get_current_user),
) -> MarkModuleCompleteResponse:
    """Mark a course module as complete and check for badge earning."""
    if current_user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can mark modules complete")
    
    result = service.mark_module_complete(current_user.id, payload.course_id, payload.module_id)
    return MarkModuleCompleteResponse(**result)