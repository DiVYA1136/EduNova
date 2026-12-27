"""Enumerations shared by models and schemas. Stored as VARCHAR with CHECK constraints."""
import enum


class Role(str, enum.Enum):
    ADMIN = "ADMIN"
    INSTRUCTOR = "INSTRUCTOR"
    STUDENT = "STUDENT"


class Difficulty(str, enum.Enum):
    """Stored EASY / MEDIUM / HARD; shown and also accepted as Basic / Intermediate / Hard."""
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            v = value.strip().upper()
            alias = {"BASIC": "EASY", "INTERMEDIATE": "MEDIUM"}.get(v, v)
            if alias in cls.__members__:
                return cls[alias]
        return None


DIFFICULTY_LABEL = {"EASY": "Basic", "MEDIUM": "Intermediate", "HARD": "Hard"}


class QuestionType(str, enum.Enum):
    MULTIPLE_CHOICE = "MULTIPLE_CHOICE"
    TRUE_FALSE = "TRUE_FALSE"
    FILL_BLANK = "FILL_BLANK"
    SHORT_ANSWER = "SHORT_ANSWER"
    DESCRIPTIVE = "DESCRIPTIVE"
    CODING = "CODING"


AUTO_GRADED_TYPES = {"MULTIPLE_CHOICE", "TRUE_FALSE", "FILL_BLANK", "SHORT_ANSWER"}
CHOICE_TYPES = {"MULTIPLE_CHOICE", "TRUE_FALSE"}
CODING_LANGUAGES = ("python", "java", "javascript", "c", "cpp", "csharp", "sql", "go", "typescript", "other")


class QuestionStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class QuestionSource(str, enum.Enum):
    AI = "AI"
    FALLBACK = "FALLBACK"
    MANUAL = "MANUAL"


class AttemptStatus(str, enum.Enum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    EXPIRED = "EXPIRED"


class AnswerRelease(str, enum.Enum):
    """When students may see correct answers and explanations for a graded attempt."""
    IMMEDIATELY = "IMMEDIATELY"
    AFTER_CLOSE = "AFTER_CLOSE"
    NEVER = "NEVER"


class EnrollmentStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class SubmissionStatus(str, enum.Enum):
    SUBMITTED = "SUBMITTED"
    GRADED = "GRADED"


class TokenPurpose(str, enum.Enum):
    RESET = "RESET"   # forgot-password link
    SETUP = "SETUP"   # first password for an account created by an admin


def str_enum(enum_cls, name: str):
    from sqlalchemy import Enum

    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )
