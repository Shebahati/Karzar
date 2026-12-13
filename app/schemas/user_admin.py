"""Admin user management schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.schemas.common import PaginatedResponse


class AdminUserResponse(BaseModel):
    id: int
    phone_number: str
    full_name: str | None = None
    role: str
    is_active: bool
    email: str | None = None
    order_count: int = 0
    created_at: datetime
    note: str | None = None
    category: str | None = None
    tags: list[str] = Field(default_factory=list)


class AdminUserListResponse(PaginatedResponse[AdminUserResponse]):
    pass


class AdminUserUpdateRequest(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=100)
    role: str | None = None
    is_active: bool | None = None
    email: str | None = Field(None, max_length=255)
    note: str | None = Field(None, max_length=500)
    category: str | None = Field(None, max_length=50)
    tags: list[str] | None = None


class CatalogManagerCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=False)

    phone_number: str = Field(pattern=r"^09[0-9]{9}$")
    full_name: str = Field(min_length=2, max_length=100)
    password: SecretStr = Field(min_length=8, max_length=72)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Full name must contain at least two characters")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode("utf-8")) > 72:
            raise ValueError("Password exceeds bcrypt byte limit")
        return value


class CatalogManagerStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    is_active: bool


class CatalogManagerResponse(BaseModel):
    id: int
    phone_number: str
    full_name: str | None
    role: Literal["catalog_manager"]
    is_active: bool
