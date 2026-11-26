"""
DTOs for Phase 7: Authentication and User Management.

`UserDTO` deliberately has no `password_hash` field — routers and
callers outside `AuthService`/`UserRepository` should never see it,
hashed or not.
"""
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class UserDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str | None
    is_active: bool
    is_admin: bool


class TokenDTO(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until the access token expires
