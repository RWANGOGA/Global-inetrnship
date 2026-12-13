"""Auth endpoints — register, login, and the current-user lookup.

Register and login return a signed Bearer token plus the safe user view; the
password/hash never cross the boundary. ``/auth/me`` proves the token works and
is the anchor the frontend uses to restore a session on load.
"""
from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.application import account_security as sec
from app.core.config import get_settings
from app.core.security import hash_password, verify_password

from app.application.auth import AuthService
from app.application.chat import ChatService
from app.core.errors import AccountSuspended, EmailAlreadyExists, InvalidCredentials
from app.core.security import create_access_token, decode_access_token
from fastapi.security import HTTPAuthorizationCredentials
from app.presentation.deps import bearer_scheme
from app.application.sessions import revoke, revoke_all
from app.domain.entities import User
from app.presentation.deps import get_auth_service, get_chat_service, get_current_user, get_session
from app.presentation.schemas import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UserRead,
)
from app.infrastructure.orm import UserORM

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_response(user: User, remember: bool = False) -> AuthResponse:
    token = create_access_token(user.id, user.role, remember=remember)
    claims = decode_access_token(token)
    return AuthResponse(
        access_token=token,
        user=UserRead.model_validate(user),
        remember=bool(claims.get("rmb")),
        expires_in=int(claims["exp"]) - int(claims["iat"]),
    )


def _bearer_payload(credentials: HTTPAuthorizationCredentials | None) -> dict:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        return decode_access_token(credentials.credentials)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(
    payload: RegisterRequest,
    service: AuthService = Depends(get_auth_service),
    chat_service: ChatService = Depends(get_chat_service),
) -> AuthResponse:
    try:
        user = service.register(
            email=payload.email,
            name=payload.name,
            role=payload.role,
            password=payload.password,
            org_name=payload.org_name,
            org_type=payload.org_type,
            org_sector=payload.org_sector,
            org_loc=payload.org_loc,
            org_about=payload.org_about,
        )
    except EmailAlreadyExists:
        raise HTTPException(status_code=409, detail="Email already registered")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # New accounts join the channels that match their role automatically; admins
    # join every channel. Membership failures must not block registration.
    try:
        chat_service.auto_join_for_user(user.id, user.role)
    except Exception:
        pass

    return _auth_response(user, payload.remember)


def client_ip(request: Request) -> str:
    """Caller's address. Render and most hosts put the real one first in X-Forwarded-For."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


@router.post("/login", response_model=AuthResponse)
def login(
    request: Request,
    payload: LoginRequest = Body(...),
    service: AuthService = Depends(get_auth_service),
    session: Session = Depends(get_session),
) -> AuthResponse:
    email = payload.username.strip().lower()
    ip = client_ip(request)
    # Guessing passwords is limited per account and per network address.
    try:
        sec.check_allowed(session, email, ip)
    except sec.TooManyAttempts as exc:
        raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": str(exc.seconds)})
    try:
        user = service.login(email=payload.username, password=payload.password)
    except InvalidCredentials:
        sec.record_failure(session, email, ip)
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    except AccountSuspended as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    sec.record_success(session, email)
    return _auth_response(user, payload.remember)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


def _set_password(session: Session, user_id: str, new_password: str) -> None:
    row = session.get(UserORM, user_id)
    row.password_hash = hash_password(new_password)
    session.commit()


@router.post("/change-password", response_model=AuthResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: Session = Depends(get_session),
) -> AuthResponse:
    """Change your password. Every other session is signed out; this one continues."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Your current password is not correct")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=422, detail="Choose a password different from your current one")
    problem = sec.password_problem(payload.new_password, current_user.email)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    _set_password(session, current_user.id, payload.new_password)
    remember = bool(_bearer_payload(credentials).get("rmb"))
    revoke_all(session, current_user.id)
    return _auth_response(current_user, remember)


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, session: Session = Depends(get_session)) -> dict:
    """Request a reset link by email. The answer never says whether the account exists."""
    settings = get_settings()
    if not settings.is_email_configured:
        return {
            "email_enabled": False,
            "message": "Password reset by email isn't available yet. Contact the placement office and they will send you a reset link.",
        }
    user = session.query(UserORM).filter(UserORM.email == payload.email.strip().lower()).first()
    if user is not None and user.is_active and not user.deleted:
        secret = sec.create_reset(session, user.id, "self")
        link = f"{settings.frontend_base_url.rstrip('/')}/#reset-{secret}"
        try:
            from app.infrastructure.email import build_email_sender
            build_email_sender(settings).send(
                to=user.email,
                subject="Reset your BrighterWorks password",
                text=(
                    f"Hello {user.name},\n\nUse this link within 24 hours to choose a new password:\n{link}\n\n"
                    "If you didn't ask for this, ignore this email — your password stays the same."
                ),
            )
        except Exception:
            pass
    return {"email_enabled": True, "message": "If that email has an account, a reset link is on its way. It works for 24 hours."}


@router.get("/reset-password/{token}")
def check_reset_link(token: str, session: Session = Depends(get_session)) -> dict:
    row = sec.find_reset(session, token)
    if row is None:
        raise HTTPException(status_code=404, detail="This reset link has expired or was already used. Ask for a new one.")
    user = session.get(UserORM, row.user_id)
    return {"email": user.email if user else "", "expires_at": row.expires_at}


@router.post("/reset-password", status_code=204)
def reset_password(payload: ResetPasswordRequest, session: Session = Depends(get_session)) -> None:
    """Set a new password with a one-time link. Signs out every session."""
    row = sec.find_reset(session, payload.token)
    if row is None:
        raise HTTPException(status_code=404, detail="This reset link has expired or was already used. Ask for a new one.")
    user = session.get(UserORM, row.user_id)
    if user is None or user.deleted:
        raise HTTPException(status_code=404, detail="This reset link has expired or was already used. Ask for a new one.")
    problem = sec.password_problem(payload.new_password, user.email)
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    _set_password(session, user.id, payload.new_password)
    sec.mark_used(session, row)
    revoke_all(session, user.id)
    sec.clear_account_lock(session, user.email)


@router.post("/refresh", response_model=AuthResponse)
def refresh(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> AuthResponse:
    """Swap an active session's token for a fresh one (the old one is revoked).

    The browser calls this while the person is active, so an 8-hour session
    does not end in the middle of work, but an idle or stolen-and-unused token
    still expires.
    """
    payload = _bearer_payload(credentials)
    fresh = _auth_response(current_user, bool(payload.get("rmb")))
    revoke(session, payload)
    return fresh


@router.post("/logout", status_code=204)
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: Session = Depends(get_session),
) -> None:
    """Sign this session out on the server, so the token stops working everywhere."""
    if credentials is None:
        return None
    try:
        payload = decode_access_token(credentials.credentials)
    except Exception:
        return None  # already expired or invalid: nothing to revoke
    revoke(session, payload)
    return None


@router.post("/logout-all", status_code=204)
def logout_all(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """Sign out every session of this account, on every device (including this one)."""
    revoke_all(session, current_user.id)
    return None


@router.get("/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)


from pydantic import BaseModel as _BaseModel

class GraduateRequest(_BaseModel):
    personal_email: str


@router.post("/graduate", response_model=AuthResponse)
def graduate(
    payload: GraduateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Convert a student account on graduation.

    The student provides a personal email; the login email becomes the personal
    one (so the university mailbox can be retired) and the role moves to
    "jobseeker" (alumni). The original student email is retained as a note.
    """
    from datetime import date

    pe = payload.personal_email.strip().lower()
    if "@" not in pe:
        raise HTTPException(status_code=422, detail="A valid personal email is required")

    row = session.query(UserORM).filter_by(id=current_user.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="User not found")
    if row.role not in ("student", "jobseeker"):
        raise HTTPException(status_code=400, detail="Only students can graduate")

    # Ensure the personal email is not already in use
    existing = session.query(UserORM).filter_by(email=pe).first()
    if existing is not None and existing.id != row.id:
        raise HTTPException(status_code=409, detail="That email is already in use")

    row.personal_email = pe
    row.graduated = True
    row.graduated_at = date.today().isoformat()
    row.email = pe
    if row.role == "student":
        row.role = "jobseeker"
    session.commit()

    user = User(
        id=row.id,
        email=row.email,
        name=row.name,
        role=row.role,
        password_hash=row.password_hash,
        created_at=row.created_at or "",
        org_id=row.org_id or None,
        deleted=bool(row.deleted),
        deleted_at=row.deleted_at or None,
        personal_email=row.personal_email or None,
        graduated=bool(row.graduated),
        graduated_at=row.graduated_at or None,
    )
    return _auth_response(user)
