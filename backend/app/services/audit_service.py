"""Audit trail. Adds a row to the caller's transaction; sensitive keys are dropped defensively."""
from sqlalchemy.orm import Session

from app.models import AuditLog, User

_SENSITIVE = ("password", "token", "secret", "hash")

# Plain-language wording for audit_logs.description (the migration backfilled old rows with the same text).
AUDIT_TEXT = {
    "user.create": "Created user", "user.register": "Registered a student account", "user.update": "Updated user",
    "user.activate": "Activated user", "user.deactivate": "Deactivated user", "user.delete": "Deleted user",
    "user.password_change": "Changed own password", "user.password_reset": "Reset password with an emailed link",
    "user.password_reset_requested": "Requested a password reset link",
    "instructor.access_code_issue": "Issued an instructor access code for user",
    "instructor.access_code_revoke": "Revoked the instructor access code of user",
    "user.access_code_issue": "Issued an access code for user",
    "setup.first_admin": "Created the first admin account (one-time setup) for user",
    "setup.first_admin_refused": "Refused a first-admin setup attempt (wrong token)",
    "user.access_code_revoke": "Revoked the access code of user",
    "user.access_code_verified": "Verified the access code of user",
    "user.password_set_by_admin": "Set a temporary password for user", "user.setup_link_sent": "Sent an account setup link to user",
    "course.create": "Created course", "course.update": "Updated course", "course.archive": "Archived course",
    "course.delete": "Deleted course", "course.assign_instructor": "Assigned an instructor to course",
    "enrollment.add": "Enrolled students in course", "enrollment.remove": "Removed a student from course",
    "enrollment.approve": "Approved enrolment request", "enrollment.reject": "Rejected enrolment request",
    "assessment.create": "Created assessment", "assessment.publish": "Published assessment",
    "assignment.create": "Created assignment", "assignment.update": "Updated assignment",
    "assignment.delete": "Deleted assignment", "assignment.grade": "Graded assignment submission",
    "question.generate": "Generated question", "question.create": "Wrote question", "question.update": "Edited question",
    "question.delete": "Deleted question", "question.approve": "Approved question", "question.reject": "Rejected question",
    "question.regenerate": "Regenerated question",
    "answer.review": "Marked written answer",
    "report.export": "Exported report",
}


def describe(action: str, entity_id: int | None) -> str:
    text = AUDIT_TEXT.get(action) or action.replace(".", " ").replace("_", " ").capitalize()
    return f"{text} #{entity_id}" if entity_id is not None else text


def audit(db: Session, actor: User | None, action: str, entity_type: str, entity_id: int | None = None,
          **details) -> None:
    clean = {k: v for k, v in details.items() if not any(s in k.lower() for s in _SENSITIVE)}
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action, entity_type=entity_type,
                    entity_id=entity_id, details=clean, description=describe(action, entity_id)))
