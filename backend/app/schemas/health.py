"""Pydantic v2 schema for the health-check endpoint."""

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    """Health status payload returned by GET /api/health."""

    model_config = ConfigDict(frozen=True)

    status: str
    application: str
    version: str
