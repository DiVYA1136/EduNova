"""Import every model so Base.metadata is complete (used by Alembic autogenerate)."""
from app.models.account_token import AccountToken
from app.models.answer import Answer
from app.models.assignment import Assignment, AssignmentSubmission
from app.models.assignment_attachment import AssignmentAttachment
from app.models.audit import AuditLog
from app.models.content import CourseModule, Lesson, LessonProgress
from app.models.enrollment_request import EnrollmentRequest
from app.models.message import Message
from app.models.notification import Notification
from app.models.practice import PracticeAnswer, PracticeSession
from app.models.assessment import Assessment, AssessmentQuestion
from app.models.attempt import AssessmentAttempt
from app.models.course import Course
from app.models.enrollment import Enrollment
from app.models.enums import (
    AnswerRelease, AttemptStatus, Difficulty, EnrollmentStatus, QuestionSource, QuestionStatus, QuestionType, Role,
    SubmissionStatus,
    TokenPurpose,
)
from app.models.material import Material
from app.models.question import Question
from app.models.recommendation import Recommendation, recommendation_materials
from app.models.result import Result
from app.models.user import User
from app.models.access_code import AccountAccessCode
from app.models.role import Permission, RoleRecord, role_permissions
from app.models.profile import AdminProfile, InstructorProfile, StudentProfile
from app.models.conversation import Conversation
from app.models.login_history import LoginHistory

__all__ = [
    "AccountAccessCode",
    "AccountToken", "Assignment", "AssignmentAttachment", "AssignmentSubmission", "AuditLog", "CourseModule", "Lesson", "LessonProgress",
    "EnrollmentRequest", "Message", "Notification", "PracticeSession", "PracticeAnswer", "EnrollmentStatus", "SubmissionStatus",
    "TokenPurpose",
    "Answer", "Assessment", "AssessmentQuestion", "AssessmentAttempt", "Course", "Enrollment", "Material",
    "Question", "Recommendation", "recommendation_materials", "Result", "User",
    "Permission", "RoleRecord", "role_permissions", "AdminProfile", "InstructorProfile", "StudentProfile",
    "Conversation", "LoginHistory",
    "AnswerRelease", "AttemptStatus", "Difficulty", "QuestionSource", "QuestionStatus", "QuestionType", "Role",
]
