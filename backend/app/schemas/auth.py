from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.utils.validators import normalize_id_number, validate_password_strength

from app.schemas.user import UserCreate, UserOut


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    # Which sign-in page was used. It can only narrow access (an account of another role is refused);
    # it never grants a role. Omitted = any role (API clients, older frontends).
    portal: Literal["ADMIN", "INSTRUCTOR", "STUDENT"] | None = None
    # Admins and instructors: the single-use pass returned by /auth/access-code/verify for the same account.
    gate_token: str | None = Field(default=None, max_length=2000)


class AccessCodeVerify(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")
    portal: Literal["ADMIN", "INSTRUCTOR"]


class RegisterRequest(UserCreate):
    """Public self-registration. Any submitted role is ignored: self-registered users are always students."""
    id_number: str = Field(max_length=60)
    confirm_password: str

    @field_validator("id_number")
    @classmethod
    def _sn(cls, v: str) -> str:
        return normalize_id_number(v)

    @model_validator(mode="after")
    def _match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class FirstAdminSetup(UserCreate):
    """One-time first-admin setup. The token is compared on the server with BOOTSTRAP_TOKEN."""
    token: str = Field(max_length=500)
    confirm_password: str

    @model_validator(mode="after")
    def _match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return validate_password_strength(v)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return validate_password_strength(v)
