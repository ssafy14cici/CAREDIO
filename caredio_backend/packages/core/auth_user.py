from typing import Any

from pydantic import BaseModel, Field


class AuthUser(BaseModel):
    sub: str
    username: str | None = None
    email: str | None = None
    roles: list[str] = Field(default_factory=list)
    client_id: str | None = None
    raw_claims: dict[str, Any] = Field(default_factory=dict)
