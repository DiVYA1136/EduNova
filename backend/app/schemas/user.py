from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.enums import Role
from app.utils.validators import normalize_id_number, validate_password_strength


def _optional_id_number(v: str | None) -> str | None:
    return None if v is None or not str(v).strip() else normalize_id_number(v)


class NamesMixin(BaseModel):
    """Accepts first_name + last_name (preferred) or the older single full_name; full_name is always filled in."""
    full_name: str | None = Field(default=None, max_length=120)
    first_name: str | None = Field(default=None, max_length=60)
    last_name: str | None = Field(default=None, max_length=60)

    def _resolve_names(self, required: bool) -> None:
        for k in ("full_name", "first_name", "last_name"):
            v = getattr(self, k)
            if v is not None:
                object.__setattr__(self, k, " ".join(v.split()))
        if self.first_name is not None or self.last_name is not None:
            if not self.first_name:
                raise ValueError("First name is required")
            object.__setattr__(self, "full_name", f"{self.first_name} {self.last_name or ''}".strip())
        if self.full_name is not None and len(self.full_name) < 2:
            raise ValueError("Full name is required")
        if required and not self.full_name:
            raise ValueError("Full name is required")


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    id_number: str | None = None
    must_change_password: bool = False
    created_at: datetime
    first_name: str = ""
    last_name: str = ""


class UserCreatedOut(UserOut):
    """Account just created by an admin; admins and instructors also get their temporary access code (once)."""
    access_code: dict | None = None


class UserCreate(NamesMixin):
    email: EmailStr
    password: str

    @model_validator(mode="after")
    def _names(self):
        self._resolve_names(required=True)
        return self

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return validate_password_strength(v)


class UserUpdate(NamesMixin):
    email: EmailStr | None = None
    password: str | None = None
    is_active: bool | None = None
    id_number: str | None = None  # "" clears it

    @field_validator("id_number")
    @classmethod
    def _sn(cls, v: str | None) -> str | None:
        return v if v == "" else _optional_id_number(v)

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str | None) -> str | None:
        return None if v in (None, "") else validate_password_strength(v)

    @model_validator(mode="after")
    def _names(self):
        self._resolve_names(required=False)
        return self


class UserWithStats(UserOut):
    course_count: int = 0


class ProfileUpdate(NamesMixin):
    """Deliberately has no role/email/is_active: unknown fields such as "role" are ignored."""

    @model_validator(mode="after")
    def _names(self):
        self._resolve_names(required=True)
        return self


class MeOut(UserOut):
    permissions: list[str] = []


class AdminUserCreate(UserCreate):
    """Admin-created account. Leave password empty to email the user a secure setup link instead.
    A password given here is temporary: the user must change it at first sign-in."""
    password: str | None = None
    id_number: str | None = None  # required for instructors and students (checked in auth_service)

    @field_validator("id_number")
    @classmethod
    def _sn(cls, v: str | None) -> str | None:
        return _optional_id_number(v)

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str | None) -> str | None:
        return None if v in (None, "") else validate_password_strength(v)
