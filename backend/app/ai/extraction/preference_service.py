"""Orchestrated M2 + M3 preference extraction service with Gemini and fallback."""

from __future__ import annotations

import time
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.extraction.fallback_parser import parse_preferences_fallback
from app.ai.extraction.gemini_extractor import (
    GeminiExtractionError,
    GeminiExtractionResult,
    GeminiPreferenceExtractor,
)
from app.ai.extraction.validator import (
    CANONICAL_PROPERTY_TYPES,
    DEFAULT_CANONICAL_COMMUNITIES,
    validate_and_normalize_preferences,
)
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.models.property import Property
from app.schemas.preferences import PreferenceExtractResponse, TokenUsage

logger = get_logger(__name__)


class PreferenceExtractorProtocol(Protocol):
    """Protocol enabling clean dependency injection and mocking in tests."""

    def extract(
        self,
        query: str,
        correction_instruction: str | None = None,
    ) -> GeminiExtractionResult: ...


def _load_db_domains(db: Session | None) -> tuple[list[str], list[str]]:
    if db is None:
        return list(DEFAULT_CANONICAL_COMMUNITIES), list(CANONICAL_PROPERTY_TYPES)

    db_communities = list(
        db.scalars(select(Property.community).distinct().order_by(Property.community.asc())).all()
    )
    db_types = list(
        db.scalars(
            select(Property.property_type).distinct().order_by(Property.property_type.asc())
        ).all()
    )

    communities = db_communities if db_communities else list(DEFAULT_CANONICAL_COMMUNITIES)
    prop_types = db_types if db_types else list(CANONICAL_PROPERTY_TYPES)
    return communities, prop_types


def extract_and_validate_preferences(
    query: str,
    db: Session | None = None,
    settings: Settings | None = None,
    extractor: PreferenceExtractorProtocol | None = None,
) -> PreferenceExtractResponse:
    """Extract, validate, and normalize preferences using Gemini with deterministic fallback."""
    active_settings = settings or get_settings()
    known_communities, known_types = _load_db_domains(db)

    warnings: list[str] = []
    repairs: list[str] = []
    token_usage: TokenUsage | None = None

    use_gemini = extractor is not None or active_settings.has_gemini_api_key
    active_extractor = extractor or GeminiPreferenceExtractor(active_settings)

    if use_gemini:
        started = time.perf_counter()
        try:
            gemini_result = active_extractor.extract(query)
            token_usage = gemini_result.token_usage
            validation = validate_and_normalize_preferences(
                gemini_result.raw_data,
                known_communities=known_communities,
                known_property_types=known_types,
            )

            if not validation.is_structurally_valid:
                # Retry once with an explicit correction instruction per M3 contract.
                correction_msg = (
                    "Previous JSON failed schema validation: "
                    + "; ".join(validation.warnings)
                )
                warnings.append(
                    "Initial Gemini output failed schema validation; retried with correction."
                )
                retry_result = active_extractor.extract(
                    query,
                    correction_instruction=correction_msg,
                )
                token_usage = retry_result.token_usage or token_usage
                validation = validate_and_normalize_preferences(
                    retry_result.raw_data,
                    known_communities=known_communities,
                    known_property_types=known_types,
                )

            if validation.is_structurally_valid:
                total_latency = round((time.perf_counter() - started) * 1000.0, 2)
                return PreferenceExtractResponse(
                    preferences=validation.preferences,
                    extraction_source="gemini",
                    warnings=warnings + validation.warnings,
                    repairs=repairs + validation.repairs,
                    latency_ms=gemini_result.latency_ms or total_latency,
                    token_usage=token_usage,
                )

            warnings.append(
                "Gemini output remained invalid after correction retry; using fallback parser."
            )
        except GeminiExtractionError as exc:
            if exc.is_invalid_output:
                # Retry once with correction instruction on malformed JSON.
                try:
                    warnings.append(
                        "Initial Gemini output was malformed; retried with correction."
                    )
                    retry_result = active_extractor.extract(
                        query,
                        correction_instruction=str(exc),
                    )
                    token_usage = retry_result.token_usage
                    validation = validate_and_normalize_preferences(
                        retry_result.raw_data,
                        known_communities=known_communities,
                        known_property_types=known_types,
                    )
                    if validation.is_structurally_valid:
                        total_latency = round((time.perf_counter() - started) * 1000.0, 2)
                        return PreferenceExtractResponse(
                            preferences=validation.preferences,
                            extraction_source="gemini",
                            warnings=warnings + validation.warnings,
                            repairs=repairs + validation.repairs,
                            latency_ms=retry_result.latency_ms or total_latency,
                            token_usage=token_usage,
                        )
                except GeminiExtractionError as retry_exc:
                    logger.warning("Gemini correction retry failed: %s", retry_exc)
            else:
                logger.warning("Gemini extraction failed; falling back: %s", exc)
            warnings.append(f"Gemini unavailable ({exc}); used fallback parser.")
    else:
        warnings.append("GEMINI_API_KEY is not configured; used fallback parser.")

    fallback_started = time.perf_counter()
    fallback_result = parse_preferences_fallback(
        query,
        known_communities=known_communities,
        known_property_types=known_types,
    )
    fallback_latency = round((time.perf_counter() - fallback_started) * 1000.0, 2)

    return PreferenceExtractResponse(
        preferences=fallback_result.preferences,
        extraction_source="fallback",
        warnings=warnings + fallback_result.warnings,
        repairs=repairs + fallback_result.repairs,
        latency_ms=fallback_latency,
        token_usage=None,
    )
