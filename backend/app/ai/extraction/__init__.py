"""Preference extraction, validation, and deterministic fallback modules (M2 & M3)."""

from app.ai.extraction.fallback_parser import parse_preferences_fallback
from app.ai.extraction.gemini_extractor import (
    GeminiExtractionError,
    GeminiExtractionResult,
    GeminiPreferenceExtractor,
)
from app.ai.extraction.preference_service import extract_and_validate_preferences
from app.ai.extraction.validator import (
    ValidationResult,
    validate_and_normalize_preferences,
)

__all__ = [
    "GeminiExtractionError",
    "GeminiExtractionResult",
    "GeminiPreferenceExtractor",
    "ValidationResult",
    "extract_and_validate_preferences",
    "parse_preferences_fallback",
    "validate_and_normalize_preferences",
]
