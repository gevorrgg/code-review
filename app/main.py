from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import settings
from app.core.database import mongodb_lifespan
from app.services.errors import (
    CommitAlreadyEvaluatedError,
    CommitEvaluationUnavailableError,
    ProjectNotFoundError,
)

## HTTP status returned for each domain error raised by the services.
DOMAIN_ERROR_STATUS_CODES: dict[type[Exception], tuple[int, str]] = {
    ProjectNotFoundError: (status.HTTP_404_NOT_FOUND, "Project not found"),
    CommitAlreadyEvaluatedError: (status.HTTP_409_CONFLICT, "Commit has already been evaluated"),
    CommitEvaluationUnavailableError: (status.HTTP_502_BAD_GATEWAY, "Commit evaluation is unavailable"),
}


def create_app() -> FastAPI:
    """
    @brief Builds the FastAPI application: middleware, routes, database lifecycle and error handling.
    """
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        debug=settings.DEBUG,
        lifespan=mongodb_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.API_PREFIX)
    register_domain_error_handlers(app)
    return app


def register_domain_error_handlers(app: FastAPI) -> None:
    """
    @brief Translates domain errors from the service layer into HTTP responses,
           so route handlers stay free of try/except blocks.
    """
    for error_type, (status_code, message) in DOMAIN_ERROR_STATUS_CODES.items():
        app.add_exception_handler(error_type, make_domain_error_handler(status_code, message))


def make_domain_error_handler(status_code: int, message: str):
    """
    @brief Creates an exception handler that answers with the given status and message.

    @param status_code HTTP status of the response.
    @param message Human-readable description; the error's own text is appended when present.
    """

    async def handle_domain_error(request: Request, error: Exception) -> JSONResponse:
        detail = f"{message}: {error}" if str(error) else message
        return JSONResponse(status_code=status_code, content={"detail": detail})

    return handle_domain_error


app = create_app()
