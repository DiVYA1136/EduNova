import re
from datetime import date

from pydantic import Field, field_validator, model_validator

from app.schemas.user import NamesMixin

_PHONE = re.compile(r"^[0-9+()\-. ]{5,30}$")


class ProfileIn(NamesMixin):
    """Every field is optional; only fields the caller may edit are applied (see user_service.*_EDITABLE)."""
    phone_number: str | None = Field(default=None, max_length=30)
    designation: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    qualification: str | None = Field(default=None, max_length=200)
    specialization: str | None = Field(default=None, max_length=200)
    experience_years: int | None = Field(default=None, ge=0, le=60)
    bio: str | None = Field(default=None, max_length=2000)
    joining_date: date | None = None
    registration_number: str | None = Field(default=None, max_length=30)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=500)
    academic_year: str | None = Field(default=None, max_length=20)
    registration_date: date | None = None

    @field_validator("phone_number")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        if not _PHONE.match(v.strip()):
            raise ValueError("Phone number may contain digits, spaces and + ( ) - . only")
        return v.strip()

    @field_validator("registration_number")
    @classmethod
    def _reg(cls, v: str | None) -> str | None:
        return None if v is None or not v.strip() else v.strip().upper()

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, v: date | None) -> date | None:
        if v is not None and v > date.today():
            raise ValueError("Date of birth cannot be in the future")
        return v

    @model_validator(mode="after")
    def _names(self):
        self._resolve_names(required=False)
        return self
