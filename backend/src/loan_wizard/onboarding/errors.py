from __future__ import annotations

from loan_wizard.schemas.onboarding import FieldError


class OnboardingError(Exception):
    """Base class. ``code`` is a stable machine-readable identifier."""

    code = "onboarding_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ApplicationNotFoundError(OnboardingError):
    code = "application_not_found"

    def __init__(self) -> None:
        super().__init__("We could not find that application. Start a new one.")


class ApplicationLockedError(OnboardingError):
    code = "application_locked"

    def __init__(self) -> None:
        super().__init__("This application has been submitted and can no longer be changed.")


class SubmissionInvalidError(OnboardingError):
    code = "submission_invalid"

    def __init__(self, field_errors: list[FieldError]) -> None:
        super().__init__("The application is not ready to submit.")
        self.field_errors = field_errors


class StepConflictError(OnboardingError):
    """A verification step cannot happen in the application's current state."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class VideoNotConfiguredError(OnboardingError):
    code = "video_not_configured"

    def __init__(self) -> None:
        super().__init__(
            "Video checks are not set up on this server. You can still answer by typing."
        )


class ReviewInvalidError(OnboardingError):
    """A reviewer decision is missing something it needs."""

    code = "review_invalid"

    def __init__(self, field_errors: list[FieldError]) -> None:
        super().__init__("The decision is not complete.")
        self.field_errors = field_errors


class CaseNotFoundError(OnboardingError):
    code = "case_not_found"

    def __init__(self) -> None:
        super().__init__("We could not find that case.")


class AdminDisabledError(OnboardingError):
    """Admin routes look like they do not exist unless an admin token is configured."""

    code = "not_found"

    def __init__(self) -> None:
        super().__init__("Not found.")


class AdminUnauthorizedError(OnboardingError):
    code = "admin_unauthorized"

    def __init__(self) -> None:
        super().__init__("A valid admin token is required.")
