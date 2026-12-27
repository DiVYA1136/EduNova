"""What each role may do. Route guards (app.dependencies) enforce it; the role_permissions table stores the same
list (seeded by migration c3f1a7e2b9d4) and tests/test_role_structure.py keeps the two identical."""

ROLE_PERMISSIONS = {
    "ADMIN": ["user.manage", "profile.manage_any", "profile.edit_own", "course.manage", "course.assign_instructor",
              "enrollment.decide", "enrollment.manage", "audit.view", "login_history.view", "message.send",
              "notification.receive", "dashboard.admin"],
    "INSTRUCTOR": ["profile.edit_own", "course.view_assigned", "enrollment.view_course", "content.manage",
                   "material.upload", "assessment.create", "assessment.publish", "question.create",
                   "question.generate_ai", "assignment.manage", "submission.grade", "performance.view_course",
                   "message.send", "notification.receive", "dashboard.instructor"],
    "STUDENT": ["profile.edit_own", "course.browse_catalog", "enrollment.request", "content.view_enrolled",
                "assessment.attempt", "result.view_own", "practice.take", "assignment.submit",
                "recommendation.view", "message.send", "notification.receive", "dashboard.student"],
}
