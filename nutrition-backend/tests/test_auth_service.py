"""
Tests for Phase 7: Authentication and User Management (AuthService).

In-memory fake repository throughout — no live database, consistent
with every other test module in this project (see HANDOFF.md §8).

STATIC VERIFICATION ONLY for this file specifically (it imports
`app.domain.repositories.user_repository`, which imports
`app.infrastructure.db.models.future`, which imports sqlalchemy — not
installed in this sandbox, same as every prior phase's service
tests). The lower-level `app.core.security` primitives this service
calls *were* genuinely executed this session — see
tests/test_security.py's docstring and HANDOFF.md's Phase 7 entry.
"""
import uuid

import pytest

from app.domain.repositories.user_repository import UserRepository
from app.services.auth.service import (
    AuthService,
    EmailAlreadyRegisteredError,
    InactiveUserError,
    InvalidCredentialsError,
    UserNotFoundError,
)


class FakeUserRepo(UserRepository):
    def __init__(self):
        self._by_id: dict = {}
        self._by_email: dict = {}

    def get_by_id(self, user_id):
        return self._by_id.get(user_id)

    def get_by_email(self, email):
        return self._by_email.get(email)

    def add(self, user):
        # Mirrors the real model's default id assignment: this fake
        # simulates SQLAlchemy's UUIDPrimaryKeyMixin default rather
        # than requiring every test to pre-assign one.
        if getattr(user, "id", None) is None:
            user.id = uuid.uuid4()
        # Python-side column defaults (is_active=True, is_admin=False) are
        # applied by SQLAlchemy at flush, not at construction — the real
        # repo flushes in add(), so mirror that here.
        if getattr(user, "is_active", None) is None:
            user.is_active = True
        if getattr(user, "is_admin", None) is None:
            user.is_admin = False
        self._by_id[user.id] = user
        self._by_email[user.email] = user
        return user


def _make_service(iterations=1_000):
    repo = FakeUserRepo()
    service = AuthService(
        user_repo=repo,
        jwt_secret_key="test-secret",
        jwt_algorithm="HS256",
        access_token_expire_minutes=60,
        password_hash_iterations=iterations,
    )
    return service, repo


# --- register ---

def test_register_persists_a_new_user_with_a_hashed_password():
    service, repo = _make_service()

    result = service.register(email="Person@Example.com", password="a-real-password", display_name="Person")

    assert result.email == "person@example.com"  # normalized to lowercase
    assert result.display_name == "Person"
    assert result.is_active is True
    assert result.is_admin is False
    stored = repo.get_by_email("person@example.com")
    assert stored is not None
    assert stored.password_hash != "a-real-password"  # never stored in plaintext


def test_register_rejects_a_duplicate_email_case_insensitively():
    service, repo = _make_service()
    service.register(email="person@example.com", password="password-one", display_name=None)

    with pytest.raises(EmailAlreadyRegisteredError):
        service.register(email="PERSON@EXAMPLE.COM", password="password-two", display_name=None)


# --- login ---

def test_login_issues_a_token_for_correct_credentials():
    service, repo = _make_service()
    service.register(email="person@example.com", password="a-real-password", display_name=None)

    token = service.login(email="person@example.com", password="a-real-password")

    assert token.token_type == "bearer"
    assert token.expires_in == 60 * 60
    assert len(token.access_token.split(".")) == 3  # header.payload.signature


def test_login_rejects_wrong_password_with_generic_error():
    service, repo = _make_service()
    service.register(email="person@example.com", password="a-real-password", display_name=None)

    with pytest.raises(InvalidCredentialsError):
        service.login(email="person@example.com", password="wrong-password")


def test_login_rejects_unknown_email_with_the_same_generic_error_as_wrong_password():
    service, repo = _make_service()

    with pytest.raises(InvalidCredentialsError) as exc_info:
        service.login(email="nobody@example.com", password="anything")
    # Same message either way -- proves the endpoint can't be used to
    # enumerate which emails are registered.
    assert str(exc_info.value) == "invalid email or password"


def test_login_is_case_insensitive_on_email():
    service, repo = _make_service()
    service.register(email="person@example.com", password="a-real-password", display_name=None)

    token = service.login(email="Person@Example.com", password="a-real-password")
    assert token.access_token


def test_login_rejects_a_deactivated_user():
    service, repo = _make_service()
    created = service.register(email="person@example.com", password="a-real-password", display_name=None)
    repo.get_by_id(created.id).is_active = False

    with pytest.raises(InactiveUserError):
        service.login(email="person@example.com", password="a-real-password")


# --- get_current_user ---

def test_get_current_user_resolves_a_token_from_login_back_to_the_same_user():
    service, repo = _make_service()
    created = service.register(email="person@example.com", password="a-real-password", display_name="Person")
    token = service.login(email="person@example.com", password="a-real-password")

    resolved = service.get_current_user(token.access_token)

    assert resolved.id == created.id
    assert resolved.email == "person@example.com"


def test_get_current_user_rejects_a_token_signed_with_a_different_secret():
    service, repo = _make_service()
    service.register(email="person@example.com", password="a-real-password", display_name=None)
    token = service.login(email="person@example.com", password="a-real-password")

    other_service = AuthService(
        user_repo=repo,
        jwt_secret_key="a-completely-different-secret",
        jwt_algorithm="HS256",
        access_token_expire_minutes=60,
        password_hash_iterations=1_000,
    )
    with pytest.raises(InvalidCredentialsError):
        other_service.get_current_user(token.access_token)


def test_get_current_user_rejects_a_malformed_token():
    service, repo = _make_service()
    with pytest.raises(InvalidCredentialsError):
        service.get_current_user("not-a-real-token")


def test_get_current_user_raises_user_not_found_if_the_user_was_deleted_after_the_token_was_issued():
    service, repo = _make_service()
    created = service.register(email="person@example.com", password="a-real-password", display_name=None)
    token = service.login(email="person@example.com", password="a-real-password")
    del repo._by_id[created.id]
    del repo._by_email["person@example.com"]

    with pytest.raises(UserNotFoundError):
        service.get_current_user(token.access_token)


def test_get_current_user_raises_inactive_for_a_user_deactivated_after_the_token_was_issued():
    service, repo = _make_service()
    created = service.register(email="person@example.com", password="a-real-password", display_name=None)
    token = service.login(email="person@example.com", password="a-real-password")
    repo.get_by_id(created.id).is_active = False

    with pytest.raises(InactiveUserError):
        service.get_current_user(token.access_token)
