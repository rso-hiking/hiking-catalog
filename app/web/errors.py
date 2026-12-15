"""Turn errors into HTTP responses that all have one JSON shape: ErrorResponse {code, message}.

So a client (the UI) handles every error the same way: show `message`, decide by `code`.

| code             | status | when                                                        |
|------------------|--------|-------------------------------------------------------------|
| VALIDATION_ERROR | 422    | wrong/missing parameters or body (checked before our code)  |
| TRAIL_NOT_FOUND  | 404    | unknown trail id                                            |
| INVALID_TRAIL    | 422    | an imported trail breaks a business rule                    |
| FEATURE_DISABLED | 403    | the feature flag for this endpoint is off                   |
"""

from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.errors import DomainError, InvalidTrail, TrailNotFound
from app.web.schemas import ErrorResponse


class FeatureDisabled(Exception):
    """The request needs a feature that is switched off in this deployment's config."""

    code = "FEATURE_DISABLED"


class InvalidRequest(Exception):
    """A badly formed request that FastAPI's own checks can't catch (e.g. a rule that
    involves several parameters together). Same code as FastAPI's validation errors."""

    code = "VALIDATION_ERROR"


# Business error class -> HTTP status. Anything not listed is a 400.
STATUS_BY_ERROR: dict[type[DomainError], int] = {
    TrailNotFound: 404,
    InvalidTrail: 422,
}


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(code=code, message=message).model_dump(),
    )


def describe(errors: Sequence[Any]) -> str:
    """FastAPI's list of validation errors as one readable line, e.g.
    "query.maxLengthKm: Input should be greater than 0"."""
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in errors
    )


def register_error_handlers(app: FastAPI) -> None:
    """When a route or use case raises one of these errors, FastAPI calls the matching
    handler instead of answering 500. So use cases just raise TrailNotFound, and they never
    need to know about HTTP status codes."""

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return error_response(STATUS_BY_ERROR.get(type(exc), 400), exc.code, str(exc))

    @app.exception_handler(FeatureDisabled)
    async def feature_disabled(_: Request, exc: FeatureDisabled) -> JSONResponse:
        return error_response(403, exc.code, str(exc))

    @app.exception_handler(InvalidRequest)
    async def invalid_request(_: Request, exc: InvalidRequest) -> JSONResponse:
        return error_response(422, exc.code, str(exc))

    # FastAPI's own checks (types, ranges, required fields). By default it answers
    # {"detail": [...]}; we answer in our ErrorResponse shape instead.
    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "VALIDATION_ERROR", describe(exc.errors()))
