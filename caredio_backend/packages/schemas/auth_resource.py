from pydantic import BaseModel, Field


class AuthUserResponse(BaseModel):
    sub: str = Field(..., examples=["2d356182-08d2-4dbc-84ef-e142d5be93e6"])
    username: str | None = Field(None, examples=["doctor_test"])
    email: str | None = Field(None, examples=["doctor_test@example.com"])
    roles: list[str] = Field(
        ...,
        examples=[["doctor", "offline_access", "default-roles-oceansbio", "uma_authorization"]],
    )
    client_id: str | None = Field(None, examples=["oceansbio-windows"])


class RoleGuardResponse(BaseModel):
    message: str = Field(..., examples=["doctor role access granted"])
    sub: str = Field(..., examples=["2d356182-08d2-4dbc-84ef-e142d5be93e6"])
    username: str | None = Field(None, examples=["doctor_test"])
    roles: list[str] = Field(
        ...,
        examples=[["doctor", "offline_access", "default-roles-oceansbio", "uma_authorization"]],
    )
    client_id: str | None = Field(None, examples=["oceansbio-windows"])
