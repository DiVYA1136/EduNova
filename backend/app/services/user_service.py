"""Names and role profiles. A user's profile row lives in the schema of their role and shares their users.id."""
import re

from sqlalchemy.orm import Session

from app.models import AdminProfile, InstructorProfile, Role, StudentProfile, User

PROFILE_MODELS = {Role.ADMIN: AdminProfile, Role.INSTRUCTOR: InstructorProfile, Role.STUDENT: StudentProfile}
PROFILE_KEYS = {Role.ADMIN: "admin_id", Role.INSTRUCTOR: "instructor_id", Role.STUDENT: "student_id"}

# Fields the person may edit themselves; everything else in the profile is set by an administrator.
SELF_EDITABLE = {
    Role.ADMIN: {"phone_number"},
    Role.INSTRUCTOR: {"phone_number", "qualification", "specialization", "experience_years", "bio"},
    Role.STUDENT: {"phone_number", "date_of_birth", "gender", "address", "qualification"},
}
ADMIN_EDITABLE = {
    Role.ADMIN: SELF_EDITABLE[Role.ADMIN] | {"designation", "department"},
    Role.INSTRUCTOR: SELF_EDITABLE[Role.INSTRUCTOR] | {"designation", "department", "joining_date"},
    Role.STUDENT: SELF_EDITABLE[Role.STUDENT] | {"registration_number", "department", "academic_year",
                                                 "registration_date"},
}


def split_name(full_name: str) -> tuple[str, str]:
    """Same rule as the database trigger: last word = last name, the rest = first name."""
    parts = re.split(r"\s+", (full_name or "").strip())
    if len(parts) <= 1:
        return (parts[0] if parts else ""), ""
    return " ".join(parts[:-1]), parts[-1]


def set_names(user: User, *, first_name: str | None = None, last_name: str | None = None,
              full_name: str | None = None) -> None:
    """Keep first_name, last_name and full_name consistent in Python as well as in the database."""
    if first_name is not None or last_name is not None:
        first = (first_name if first_name is not None else user.first_name or "").strip()
        last = (last_name if last_name is not None else user.last_name or "").strip()
        user.first_name, user.last_name = first, last
        user.full_name = f"{first} {last}".strip()
    elif full_name is not None:
        user.full_name = full_name.strip()
        user.first_name, user.last_name = split_name(user.full_name)


def get_or_create_profile(db: Session, user: User):
    model = PROFILE_MODELS[user.role]
    profile = db.get(model, user.id)
    if profile is None:
        profile = model(**{PROFILE_KEYS[user.role]: user.id})
        if user.role == Role.STUDENT and user.created_at is not None:
            profile.registration_date = user.created_at.date()
        db.add(profile)
        db.flush()
    return profile
