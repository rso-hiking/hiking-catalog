"""Map business errors to HTTP responses with one JSON shape (ErrorResponse)."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.errors import DomainError, InvalidTrail, TrailNotFound
from app.web.schemas import ErrorResponse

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


def register_error_handlers(app: FastAPI) -> None:
    """When a use case raises a DomainError, FastAPI calls this instead of answering 500.

    So use cases just raise TrailNotFound, and they never need to know about HTTP status codes.
    """

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return error_response(STATUS_BY_ERROR.get(type(exc), 400), exc.code, str(exc))
