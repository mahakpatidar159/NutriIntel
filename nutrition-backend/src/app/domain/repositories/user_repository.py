from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.future import User


class UserRepository(ABC):
    @abstractmethod
    def get_by_id(self, user_id: UUID) -> User | None: ...

    @abstractmethod
    def get_by_email(self, email: str) -> User | None:
        """Callers are expected to normalize (strip + lowercase) the
        email before calling this — the repository does not
        normalize on the caller's behalf, since `AuthService` already
        owns that policy (see services/auth/service.py)."""
        ...

    @abstractmethod
    def add(self, user: User) -> User: ...
