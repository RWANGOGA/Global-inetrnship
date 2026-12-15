"""Sub-application that owns the domain-feature routers.

`main.py` mounts this under ``/api``. Keeping it a separate FastAPI instance
means the user's instinct holds: `main.py` stays a tiny composition root (system
endpoints + mounting), while feature routes live in their own mounted app
instead of piling onto one growing file. It also boots standalone for local dev
with its own tables + seed.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import (
    ApplicationDeadlinePassed,
    ApplicationLimitExceeded,
    AuthenticationError,
    NoSlotsAvailable,
)
from app.infrastructure.db import Base, SessionLocal, engine
from app.infrastructure.orm import (  # noqa: F401 (register tables)
    JobORM,
    LearningResourceORM,
    OrganisationORM,
    PlacementORM,
    StudentProfileORM,
    ApplicationPackORM,
    StudentDocumentORM,
    ResumeORM,
    StudentDocumentORM,
    UserORM,
    ChatGroupORM,
    GroupParticipantORM,
    ChatMessageORM,
    DirectChatORM,
    UserChatSettingsORM,
)
from app.infrastructure.seed import seed_if_empty
from app.presentation.routers import (
    advisor,
    auth,
    admin,
    matching,
    jobs,
    learning,
    placements,
    organization,
    user_state,
    billing,
    webhooks,
    ai_enrichment,
    chat,
    marketplace,
    resume_parsing,
    assessments,
    employer_suite,
    admin_monitoring,
    admin_documents,
    partners,
    tracer,
    notes,
    polls,
    insights,
    career_paths,
    ai_interviews,
    applicant_board,
    employer_documents,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Standalone dev convenience. When mounted, the parent app owns lifespan,
    # so this only runs if you serve this sub-app directly.
    Base.metadata.create_all(bind=engine)
    if get_settings().seed_demo_data:
        with SessionLocal() as session:
            seed_if_empty(session)
    yield


def create_sub_app() -> FastAPI:
    sub = FastAPI(
        title="BrighterWorks API — features", version="0.1.0", lifespan=lifespan
    )

    # A dependency (get_current_user) raises AuthenticationError for missing /
    # invalid tokens; the routers below are thin, so map it once at the app
    # boundary to a proper 401 rather than leaking a 500.
    @sub.exception_handler(AuthenticationError)
    async def _authentication_error(_: Request, exc: AuthenticationError) -> JSONResponse:
        return JSONResponse(status_code=401, content={"detail": str(exc)})

    @sub.exception_handler(ApplicationDeadlinePassed)
    async def _deadline(_: Request, exc: ApplicationDeadlinePassed) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @sub.exception_handler(NoSlotsAvailable)
    async def _no_slots(_: Request, exc: NoSlotsAvailable) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc) or "All slots for this placement are filled."})

    @sub.exception_handler(ApplicationLimitExceeded)
    async def _limit(_: Request, exc: ApplicationLimitExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=403,
            content=jsonable_encoder({
                "detail": {
                    "error": "application_limit_exceeded",
                    "message": exc.reason or str(exc),
                    "current": exc.current,
                    "limit": exc.limit,
                    "unpaid_invoice": exc.unpaid_invoice,
                }
            }),
        )

    sub.include_router(auth.router)
    sub.include_router(admin.router)
    sub.include_router(placements.router)
    sub.include_router(organization.router)
    sub.include_router(matching.router)
    sub.include_router(jobs.router)
    sub.include_router(learning.router)
    sub.include_router(advisor.router)
    sub.include_router(user_state.router)
    sub.include_router(billing.router)
    sub.include_router(webhooks.router)
    sub.include_router(ai_enrichment.router)
    sub.include_router(chat.router)
    sub.include_router(marketplace.router)
    sub.include_router(resume_parsing.router)
    sub.include_router(assessments.router)
    sub.include_router(employer_suite.router)
    sub.include_router(admin_monitoring.router)
    sub.include_router(admin_documents.router)
    sub.include_router(partners.router)
    sub.include_router(tracer.router)
    sub.include_router(notes.router)
    sub.include_router(polls.router)
    sub.include_router(insights.router)
    sub.include_router(career_paths.router)
    sub.include_router(ai_interviews.router)
    sub.include_router(applicant_board.router)
    sub.include_router(employer_documents.router)
    return sub


subapp = create_sub_app()
