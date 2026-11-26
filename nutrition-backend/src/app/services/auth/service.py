"""
Phase 7 — Authentication and User Management service.

Three responsibilities, none of which duplicate each other:

  1. `register` — create a user with a hashed password. Rejects a
     duplicate (case-insensitive) email; never hashes-then-discards
     for an email that turns out to be taken, to avoid the timing
     signal of "hashing happened" vs. "it didn't" — the uniqueness
     check runs first.
  2. `login` — verify credentials and issue a signed access token.
     Returns the *same* generic `InvalidCredentialsError` whether the
     email is unknown or the password is wrong, so this method (and
     the endpoint built on it) can't be used to enumerate registered
     emails.
  3. `get_current_user` — the inverse of `login`: given a bearer
     token, verify it and resolve it back to the current `UserDTO`.
     This is what `api/deps.py`'s `get_current_user` FastAPI
     dependency calls — the one every future authenticated endpoint
     (starting with Phase 8's admin APIs) will depend on.

All password hashing and token encode/decode is delegated to
`app.core.security` — no cryptographic logic is duplicated here.
"""
import time
from uuid import UUID

from app.core.security import (
    InvalidTokenError,
    decode_token,
    encode_token,
    hash_password,
    verify_password,
)
from app.domain.repositories.user_repository import UserRepository
from app.infrastructure.db.models.future import User
from app.services.auth.dto import TokenDTO, UserDTO


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InactiveUserError(Exception):
    pass


class UserNotFoundError(Exception):
    pass


class AuthService:
    def __init__(
        self,
        user_repo: UserRepository,
        jwt_secret_key: str,
        jwt_algorithm: str,
        access_token_expire_minutes: int,
        password_hash_iterations: int,
    ) -> None:
        self._user_repo = user_repo
        self._jwt_secret_key = jwt_secret_key
        self._jwt_algorithm = jwt_algorithm
        self._access_token_expire_minutes = access_token_expire_minutes
        self._password_hash_iterations = password_hash_iterations

    def register(self, email: str, password: str, display_name: str | None) -> UserDTO:
        normalized_email = self._normalize_email(email)
        if self._user_repo.get_by_email(normalized_email) is not None:
            raise EmailAlreadyRegisteredError(f"'{normalized_email}' is already registered")

        user = User(
            email=normalized_email,
            display_name=display_name,
            password_hash=hash_password(password, iterations=self._password_hash_iterations),
        )
        saved = self._user_repo.add(user)
        return UserDTO.model_validate(saved)

    def login(self, email: str, password: str) -> TokenDTO:
        normalized_email = self._normalize_email(email)
        user = self._user_repo.get_by_email(normalized_email)

        # Same generic error for "no such user" and "wrong password" —
        # never reveal which, so a caller can't enumerate registered
        # emails via this endpoint.
        if user is None or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError("invalid email or password")
        if not user.is_active:
            raise InactiveUserError("this account has been deactivated")

        return self._issue_token(user)

    def get_current_user(self, token: str) -> UserDTO:
        try:
            payload = decode_token(token, self._jwt_secret_key, algorithm=self._jwt_algorithm)
        except InvalidTokenError as exc:
            raise InvalidCredentialsError(str(exc)) from exc

        subject = payload.get("sub")
        if subject is None:
            raise InvalidCredentialsError("token has no subject")
        try:
            user_id = UUID(subject)
        except ValueError as exc:
            raise InvalidCredentialsError("token subject is not a valid user id") from exc

        user = self._user_repo.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError(f"user {user_id} no longer exists")
        if not user.is_active:
            raise InactiveUserError("this account has been deactivated")

        return UserDTO.model_validate(user)

    def _issue_token(self, user: User) -> TokenDTO:
        expires_in_seconds = self._access_token_expire_minutes * 60
        now = int(time.time())
        payload = {
            "sub": str(user.id),
            "email": user.email,
            "is_admin": user.is_admin,
            "iat": now,
            "exp": now + expires_in_seconds,
        }
        token = encode_token(payload, self._jwt_secret_key, algorithm=self._jwt_algorithm)
        return TokenDTO(access_token=token, expires_in=expires_in_seconds)

    @staticmethod
    def _normalize_email(email: str) -> str:
        return email.strip().lower()
