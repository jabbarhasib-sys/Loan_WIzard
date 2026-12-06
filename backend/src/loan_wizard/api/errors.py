"""Turn every failure into the ``ApiError`` envelope the frontend renders.

Messages never echo the submitted value, so personal details do not leak into
logs, proxies or error trackers.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from loan_wizard.onboarding import (
    AdminDisabledError,
    AdminUnauthorizedError,
    ApplicationLockedError,
    ApplicationNotFoundError,
    CaseNotFoundError,
    OnboardingError,
    ReviewInvalidError,
    StepConflictError,
    SubmissionInvalidError,
    VideoNotConfiguredError,
)
from loan_wizard.schemas.onboarding import ApiError, FieldError

# Literal: the named constant changed between Starlette releases.
UNPROCESSABLE = 422

_STATUS_BY_ERROR: dict[type[OnboardingError], int] = {
    ApplicationNotFoundError: status.HTTP_404_NOT_FOUND,
    ApplicationLockedError: status.HTTP_409_CONFLICT,
    StepConflictError: status.HTTP_409_CONFLICT,
    VideoNotConfiguredError: status.HTTP_503_SERVICE_UNAVAILABLE,
    CaseNotFoundError: status.HTTP_404_NOT_FOUND,
    ReviewInvalidError: UNPROCESSABLE,
    AdminDisabledError: status.HTTP_404_NOT_FOUND,
    AdminUnauthorizedError: status.HTTP_401_UNAUTHORIZED,
    SubmissionInvalidError: UNPROCESSABLE,
}

_NOT_A_NUMBER = {
    "decimal_parsing",
    "decimal_type",
    "int_parsing",
    "int_from_float",
    "int_type",
    "float_parsing",
    "float_type",
}


def describe_validation_error(error: dict[str, Any]) -> tuple[str, str]:
    """Map a pydantic error to ``(code, human message)``."""
    kind: str = error["type"]
    ctx: dict[str, Any] = error.get("ctx") or {}
    if kind == "missing":
        return "required", "This field is required."
    if kind in _NOT_A_NUMBER:
        return "not_a_number", "Enter a valid number."
    if kind == "greater_than":
        return "too_small", f"Must be greater than {ctx['gt']}."
    if kind == "greater_than_equal":
        return "too_small", f"Must be at least {ctx['ge']}."
    if kind == "less_than_equal":
        return "too_large", f"Must be at most {ctx['le']:,}."
    if kind == "less_than":
        return "too_large", f"Must be less than {ctx['lt']:,}."
    if kind == "decimal_max_places":
        return "too_precise", f"Use at most {ctx['decimal_places']} decimal places."
    if kind in {"decimal_max_digits", "decimal_whole_digits"}:
        return "too_large", "That number is too large."
    if kind == "string_too_short":
        return "too_short", f"Enter at least {ctx['min_length']} characters."
    if kind == "string_too_long":
        return "too_long", f"Enter at most {ctx['max_length']} characters."
    if kind == "enum":
        return "invalid_choice", "Choose one of the listed options."
    if kind in {"bool_parsing", "bool_type"}:
        return "invalid", "Must be true or false."
    if kind == "extra_forbidden":
        return "unknown_field", "This field is not accepted."
    if kind == "json_invalid":
        return "invalid_json", "The request body is not valid JSON."
    message = str(error["msg"]).removeprefix("Value error, ")
    return "invalid", message


def _field_name(location: tuple[Any, ...]) -> str | None:
    if not location:
        return None
    if location[0] == "body":
        return str(location[1]) if len(location) > 1 else None
    return str(location[-1])


def _envelope(status_code: int, body: ApiError) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        field_errors = []
        for error in exc.errors():
            code, message = describe_validation_error(error)  # type: ignore[arg-type]
            field_errors.append(
                FieldError(field=_field_name(tuple(error["loc"])), code=code, message=message)
            )
        return _envelope(
            UNPROCESSABLE,
            ApiError(
                code="validation_error",
                message="Some details need attention.",
                field_errors=field_errors,
            ),
        )

    @app.exception_handler(OnboardingError)
    async def _domain(_: Request, exc: OnboardingError) -> JSONResponse:
        field_errors = getattr(exc, "field_errors", [])
        return _envelope(
            _STATUS_BY_ERROR.get(type(exc), status.HTTP_400_BAD_REQUEST),
            ApiError(code=exc.code, message=exc.message, field_errors=field_errors),
        )
