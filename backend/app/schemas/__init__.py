"""Pydantic request/response schemas."""
import email_validator

from app.config import settings

# The development demo accounts use @learntrack.local. ".local" is on email-validator's special-use list,
# so EmailStr rejects it by default; removing it from that list is the library's documented opt-in.
# Production keeps the default list (reserved domains are rejected there).
if settings.ENVIRONMENT.lower() != "production" and "local" in email_validator.SPECIAL_USE_DOMAIN_NAMES:
    email_validator.SPECIAL_USE_DOMAIN_NAMES.remove("local")
