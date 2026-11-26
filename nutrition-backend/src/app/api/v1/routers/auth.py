"""
Authentication endpoints (Phase 7).

Unlike `meal_plans.py`/`progress.py`, there was no pre-existing 501
stub for this feature to replace — `users` existed only as a bare
placeholder table (see `infrastructure/db/models/future.py`), with no
router at all. This file is new.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_auth_service, get_current_user
from app.services.auth.dto import TokenDTO, UserDTO
from app.services.auth.service import (
    AuthService,
    EmailAlreadyRegisteredError,
    InactiveUserError,
    InvalidCredentialsError,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Deliberately a plain Field(pattern=...) rather than Pydantic's
# EmailStr, which needs the separate `email-validator` package —
# consistent with this phase's decision to add zero new dependencies
# that can't be verified installable in this sandbox (see
# core/security.py's module docstring for the same reasoning applied
# to password hashing/JWT). Mirrors the existing
# `gender: str = Field(pattern=...)` pattern used elsewhere in this
# API (e.g. serving_sizes.py, blood_reports.py).
_EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterRequest(BaseModel):
    email: str = Field(pattern=_EMAIL_PATTERN, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=150)


class LoginRequest(BaseModel):
    email: str = Field(pattern=_EMAIL_PATTERN, max_length=255)
    password: str


@router.post("/register", response_model=UserDTO, status_code=201)
def register(body: RegisterRequest, service: AuthService = Depends(get_auth_service)):
    """
    Creates a new user. Returns the created user, not a token — the
    client is expected to call `POST /auth/login` separately, keeping
    "create an account" and "start a session" as two distinct calls
    rather than one endpoint silently doing both.
    """
    try:
        return service.register(
            email=body.email, password=body.password, display_name=body.display_name
        )
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/login", response_model=TokenDTO)
def login(body: LoginRequest, service: AuthService = Depends(get_auth_service)):
    """
    Deliberately returns the same generic 401 for "no such email" and
    "wrong password" (see `AuthService.login`) — this endpoint can't
    be used to enumerate registered emails.
    """
    try:
        return service.login(email=body.email, password=body.password)
    except (InvalidCredentialsError, InactiveUserError) as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.get("/me", response_model=UserDTO)
def get_me(current_user: UserDTO = Depends(get_current_user)):
    """
    Round-trip proof that a bearer token issued by `POST /auth/login`
    resolves back to the correct user — this is the same
    `get_current_user` dependency every future authenticated endpoint
    (starting with Phase 8's admin APIs) will depend on.
    """
    return current_user
