"""Tests for M2 preference extraction, M3 validation/normalization, and fallback parser."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.ai.extraction.fallback_parser import parse_preferences_fallback
from app.ai.extraction.gemini_extractor import (
    GeminiExtractionError,
    GeminiExtractionResult,
)
from app.ai.extraction.preference_service import extract_and_validate_preferences
from app.ai.extraction.validator import (
    parse_budget_to_aed,
    validate_and_normalize_preferences,
)
from app.core.config import Settings
from app.main import app
from app.schemas.preferences import TokenUsage


class _FakeGeminiSuccess:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.calls: list[tuple[str, str | None]] = []

    def extract(
        self,
        query: str,
        correction_instruction: str | None = None,
    ) -> GeminiExtractionResult:
        self.calls.append((query, correction_instruction))
        return GeminiExtractionResult(
            raw_data=self.payload,
            latency_ms=42.5,
            token_usage=TokenUsage(prompt_tokens=120, candidate_tokens=55, total_tokens=175),
            model="gemini-2.5-flash",
        )


class _FakeGeminiFailing:
    def extract(
        self,
        query: str,
        correction_instruction: str | None = None,
    ) -> GeminiExtractionResult:
        del query, correction_instruction
        raise GeminiExtractionError("Simulated API outage")


class _FakeGeminiRetryThenSuccess:
    def __init__(self) -> None:
        self.attempts = 0

    def extract(
        self,
        _query: str,
        correction_instruction: str | None = None,
    ) -> GeminiExtractionResult:
        self.attempts += 1
        if self.attempts == 1:
            raise GeminiExtractionError("Malformed JSON", is_invalid_output=True)
        assert correction_instruction is not None
        return GeminiExtractionResult(
            raw_data={
                "budget_max": 1500000,
                "bedrooms": 2,
                "property_type": "Apartment",
                "communities": ["Marina"],
                "soft_preference_text": "quiet apartment near metro",
            },
            latency_ms=65.0,
        )


class _FakeGeminiAlwaysInvalid:
    def __init__(self) -> None:
        self.attempts = 0

    def extract(
        self,
        query: str,
        correction_instruction: str | None = None,
    ) -> GeminiExtractionResult:
        del query, correction_instruction
        self.attempts += 1
        raise GeminiExtractionError("Invalid JSON output", is_invalid_output=True)


def test_budget_shorthand_normalization() -> None:
    assert parse_budget_to_aed("1.5M") == 1_500_000
    assert parse_budget_to_aed("1500K") == 1_500_000
    assert parse_budget_to_aed("1,500,000 AED") == 1_500_000
    assert parse_budget_to_aed("2.25 million AED") == 2_250_000


def test_fallback_parser_extracts_example_query_accurately() -> None:
    query = (
        "Find a peaceful 2BHK apartment in Dubai Marina under 1.5 million AED, "
        "near metro, suitable for a family, with good rental returns."
    )
    result = parse_preferences_fallback(query)
    prefs = result.preferences

    assert prefs.budget_max == 1_500_000
    assert prefs.bedrooms == 2
    assert prefs.property_type == "Apartment"
    assert prefs.communities == ["Dubai Marina"]
    assert prefs.max_metro_distance_m == 1000
    assert prefs.preferred_noise_level == "Quiet"
    assert "family-friendly" in prefs.lifestyle_tags
    assert "near_metro" in prefs.must_have
    assert prefs.soft_preference_text is not None


def test_fallback_parser_handles_1500k_and_negation() -> None:
    query = "Studio in JVC under 1500K, not too busy, high yield"
    result = parse_preferences_fallback(query)
    prefs = result.preferences

    assert prefs.budget_max == 1_500_000
    assert prefs.bedrooms == 0
    assert prefs.property_type == "Studio"
    assert prefs.communities == ["Jumeirah Village Circle (JVC)"]
    assert prefs.preferred_noise_level == "Quiet"
    assert "rental_yield" in prefs.high_priority


def test_missing_api_key_uses_fallback_gracefully() -> None:
    settings = Settings(GEMINI_API_KEY="")
    response = extract_and_validate_preferences(
        query="2BHK in Downtown under 2.5M",
        settings=settings,
    )
    assert response.extraction_source == "fallback"
    assert response.preferences.bedrooms == 2
    assert response.preferences.communities == ["Downtown Dubai"]
    assert response.preferences.budget_max == 2_500_000
    assert any("GEMINI_API_KEY" in w for w in response.warnings)


def test_gemini_failure_falls_back_to_deterministic_parser() -> None:
    settings = Settings(GEMINI_API_KEY="test-key-placeholder")
    response = extract_and_validate_preferences(
        query="3BR townhouse in JVC under 2M",
        settings=settings,
        extractor=_FakeGeminiFailing(),
    )
    assert response.extraction_source == "fallback"
    assert response.preferences.bedrooms == 3
    assert response.preferences.property_type == "Townhouse"
    assert response.preferences.communities == ["Jumeirah Village Circle (JVC)"]
    assert response.preferences.budget_max == 2_000_000


def test_invalid_json_retries_once_then_succeeds_or_falls_back() -> None:
    settings = Settings(GEMINI_API_KEY="test-key-placeholder")

    retry_ok = _FakeGeminiRetryThenSuccess()
    res_ok = extract_and_validate_preferences(
        query="2BHK in Marina under 1.5M",
        settings=settings,
        extractor=retry_ok,
    )
    assert retry_ok.attempts == 2
    assert res_ok.extraction_source == "gemini"
    assert res_ok.preferences.communities == ["Dubai Marina"]

    always_bad = _FakeGeminiAlwaysInvalid()
    res_fallback = extract_and_validate_preferences(
        query="2BHK in Marina under 1.5M",
        settings=settings,
        extractor=always_bad,
    )
    assert always_bad.attempts == 2
    assert res_fallback.extraction_source == "fallback"
    assert res_fallback.preferences.bedrooms == 2


def test_mocked_gemini_extraction_records_source_and_tokens() -> None:
    settings = Settings(GEMINI_API_KEY="test-key-placeholder")
    fake = _FakeGeminiSuccess(
        {
            "budget_min": None,
            "budget_max": 1500000,
            "bedrooms": 2,
            "property_type": "Apartment",
            "communities": ["Marina"],
            "max_metro_distance_m": 800,
            "preferred_noise_level": "Quiet",
            "lifestyle_tags": ["family-friendly"],
            "preferred_yield": None,
            "must_have": ["budget_max", "bedrooms", "near_metro"],
            "nice_to_have": ["quiet environment"],
            "high_priority": ["metro_proximity"],
            "soft_preference_text": "peaceful family apartment near metro",
            "residual_intent": None,
        }
    )
    res = extract_and_validate_preferences(
        query="Peaceful 2BHK in Marina under 1.5M near metro",
        settings=settings,
        extractor=fake,
    )
    assert res.extraction_source == "gemini"
    assert res.preferences.communities == ["Dubai Marina"]
    assert res.token_usage is not None
    assert res.token_usage.total_tokens == 175
    assert res.latency_ms > 0


def test_validation_handles_aliases_invalid_values_and_contradictory_budgets() -> None:
    result = validate_and_normalize_preferences(
        {
            "budget_min": "3M",
            "budget_max": "1.5M",
            "bedrooms": -2,
            "property_type": "flat",
            "communities": ["JVC", "Downtown", "Unknown Oasis District"],
            "preferred_noise_level": "not too busy",
            "soft_preference_text": "family home",
        }
    )
    prefs = result.preferences
    assert result.is_structurally_valid is True
    assert prefs.budget_min == 1_500_000
    assert prefs.budget_max == 3_000_000
    assert prefs.bedrooms is None
    assert prefs.property_type == "Apartment"
    assert prefs.communities == ["Jumeirah Village Circle (JVC)", "Downtown Dubai"]
    assert prefs.preferred_noise_level == "Quiet"
    assert "Unknown Oasis District" in (prefs.soft_preference_text or "")
    assert "Unknown Oasis District" in (prefs.residual_intent or "")
    assert any("Contradictory budget" in w for w in result.warnings)
    assert any("Out-of-range bedrooms" in w for w in result.warnings)
    assert any("Unknown community" in w for w in result.warnings)


def test_validation_preserves_null_unknown_fields() -> None:
    result = validate_and_normalize_preferences({"soft_preference_text": "waterfront living"})
    prefs = result.preferences
    assert prefs.budget_min is None
    assert prefs.budget_max is None
    assert prefs.bedrooms is None
    assert prefs.property_type is None
    assert prefs.communities == []
    assert prefs.max_metro_distance_m is None
    assert prefs.preferred_noise_level is None
    assert prefs.preferred_yield is None


def test_extract_endpoint_returns_valid_response(monkeypatch: Any) -> None:
    monkeypatch.setattr(
        "app.ai.extraction.preference_service.get_settings",
        lambda: Settings(GEMINI_API_KEY=""),
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/preferences/extract",
            json={"query": "2BHK apartment in Marina under 1.5M near metro"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["extraction_source"] == "fallback"
    assert body["preferences"]["budget_max"] == 1_500_000
    assert body["preferences"]["bedrooms"] == 2
    assert body["preferences"]["communities"] == ["Dubai Marina"]
    assert isinstance(body["latency_ms"], float)
