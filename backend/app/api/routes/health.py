"""API route handlers."""

from fastapi import APIRouter, status

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.db.session import check_db_connection
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check application and database health",
)
def health_check() -> HealthResponse:
    """Return service health metadata after verifying database connectivity."""
    try:
        db_ok = check_db_connection()
    except Exception as exc:
        raise AppException(
            message="Database connectivity check failed.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DATABASE_UNAVAILABLE",
        ) from exc

    if not db_ok:
        raise AppException(
            message="Database connectivity check returned an unexpected state.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="DATABASE_UNAVAILABLE",
        )

    settings = get_settings()
    return HealthResponse(
        status="healthy",
        application=settings.APP_NAME,
        version=settings.APP_VERSION,
    )
