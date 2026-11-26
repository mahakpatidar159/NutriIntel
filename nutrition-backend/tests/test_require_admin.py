"""
Tests for `require_admin` (api/deps.py). Built in Phase 7 alongside
`get_current_user`, but not directly tested there — Phase 7's tests
covered `AuthService` and `core/security.py` only. Phase 8 is what
actually applies `require_admin` to real routers (`ingestion.py`,
`knowledge_ingestion.py`), so its own behavior is pinned down here,
where it's finally load-bearing.

`require_admin`'s FastAPI `Depends(...)` markers are only resolved by
FastAPI's DI container; called directly (as below), `current_user` is
just a plain keyword argument, so this test needs no FastAPI request
machinery — a `UserDTO` in, a `UserDTO` or `HTTPException` out.

STATIC VERIFICATION ONLY (same caveat as every other test importing
`app.api.deps`, which pulls in sqlalchemy/pydantic/fastapi across its
many provider functions — not installed in this sandbox).
"""
import uuid

import pytest
from fastapi import HTTPException

from app.api.deps import require_admin
from app.services.auth.dto import UserDTO


def _user(is_admin: bool) -> UserDTO:
    return UserDTO(
        id=uuid.uuid4(),
        email="person@example.com",
        display_name="Person",
        is_active=True,
        is_admin=is_admin,
    )


def test_require_admin_returns_the_user_unchanged_when_they_are_an_admin():
    admin = _user(is_admin=True)
    assert require_admin(current_user=admin) is admin


def test_require_admin_raises_403_for_a_non_admin_user():
    non_admin = _user(is_admin=False)
    with pytest.raises(HTTPException) as exc_info:
        require_admin(current_user=non_admin)
    assert exc_info.value.status_code == 403
