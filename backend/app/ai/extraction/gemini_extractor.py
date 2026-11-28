"""M2: Gemini structured preference extraction using the official google-genai SDK."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.schemas.preferences import GeminiPreferenceSchema, TokenUsage

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a real estate preference extraction engine for Dubai properties (PropMatch AI).
Your ONLY task is to extract structured buyer/investor preferences from a natural-language query into JSON matching the schema.

STRICT RULES:
1. NEVER generate SQL queries, database commands, or property rankings.
2. Unknown or unmentioned fields MUST remain null (for scalars) or [] (for lists). Never guess values.
3. Convert budget shorthand into integer AED: e.g., 1.5M -> 1500000, 1500K -> 1500000, 1,500,000 AED -> 1500000.
4. Map BHK and unit terms: 2BHK -> bedrooms=2, property_type="Apartment" (unless villa/townhouse specified); studio -> bedrooms=0, property_type="Studio".
5. Normalize community aliases when obvious (Marina -> Dubai Marina, JVC -> Jumeirah Village Circle (JVC), Downtown -> Downtown Dubai, JLT -> Jumeirah Lake Towers (JLT)), or preserve the mentioned name in communities for downstream validation.
6. Handle negations carefully: "not too busy" or "away from noise" -> preferred_noise_level="Quiet".
7. Separate hard requirements into must_have (e.g., "budget_max", "bedrooms", "community", "near_metro" when explicitly demanded) vs secondary wishes into nice_to_have, and primary focus areas into high_priority.
8. Write soft_preference_text as a concise qualitative summary (atmosphere, lifestyle, transit convenience, facilities, family/investor profile) WITHOUT numerical price, bedroom counts, or rental yield percentages.

FEW-SHOT EXAMPLES:

Example 1:
Query: "Find a peaceful 2BHK apartment in Dubai Marina under 1.5 million AED, near metro, suitable for a family, with good rental returns."
Output:
{
  "budget_min": null,
  "budget_max": 1500000,
  "bedrooms": 2,
  "property_type": "Apartment",
  "communities": ["Dubai Marina"],
  "max_metro_distance_m": 1000,
  "preferred_noise_level": "Quiet",
  "lifestyle_tags": ["family-friendly", "strong rental returns", "near metro"],
  "preferred_yield": null,
  "must_have": ["budget_max", "bedrooms", "community", "near_metro"],
  "nice_to_have": ["quiet environment", "family-friendly", "strong rental returns"],
  "high_priority": ["rental_yield", "metro_proximity"],
  "soft_preference_text": "peaceful family-friendly waterfront residential setting near metro with strong rental appeal in Dubai Marina",
  "residual_intent": null
}

Example 2:
Query: "Looking for a studio in JVC around 650K with 7% yield, not too busy"
Output:
{
  "budget_min": null,
  "budget_max": 650000,
  "bedrooms": 0,
  "property_type": "Studio",
  "communities": ["Jumeirah Village Circle (JVC)"],
  "max_metro_distance_m": null,
  "preferred_noise_level": "Quiet",
  "lifestyle_tags": ["investment-oriented", "high rental yield"],
  "preferred_yield": 7.0,
  "must_have": ["property_type", "community", "budget_max"],
  "nice_to_have": ["quiet environment"],
  "high_priority": ["rental_yield"],
  "soft_preference_text": "quiet residential studio suitable for high-yield investment in Jumeirah Village Circle",
  "residual_intent": null
}

Example 3:
Query: "Spacious 4BR villa in Arabian Ranches between 4.5M and 6.2M AED near schools and golf course"
Output:
{
  "budget_min": 4500000,
  "budget_max": 6200000,
  "bedrooms": 4,
  "property_type": "Villa",
  "communities": ["Arabian Ranches"],
  "max_metro_distance_m": null,
  "preferred_noise_level": "Quiet",
  "lifestyle_tags": ["family-friendly", "near schools", "golf course"],
  "preferred_yield": null,
  "must_have": ["budget_min", "budget_max", "bedrooms", "property_type", "community"],
  "nice_to_have": ["near schools", "golf course"],
  "high_priority": ["family_lifestyle", "space"],
  "soft_preference_text": "quiet suburban family villa near schools and championship golf course in Arabian Ranches",
  "residual_intent": null
}

Example 4:
Query: "Waterfront 1 bedroom flat in Downtown or Business Bay within 600m of metro, budget 1,800,000"
Output:
{
  "budget_min": null,
  "budget_max": 1800000,
  "bedrooms": 1,
  "property_type": "Apartment",
  "communities": ["Downtown Dubai", "Business Bay"],
  "max_metro_distance_m": 600,
  "preferred_noise_level": null,
  "lifestyle_tags": ["waterfront living", "walkable metro access"],
  "preferred_yield": null,
  "must_have": ["budget_max", "bedrooms", "community", "near_metro"],
  "nice_to_have": ["waterfront living"],
  "high_priority": ["metro_proximity"],
  "soft_preference_text": "waterfront urban apartment with close walking access to metro in Downtown Dubai or Business Bay",
  "residual_intent": null
}

Example 5:
Query: "Looking for a lively beachfront home in Palm or Al Sufouh, preferably a townhouse"
Output:
{
  "budget_min": null,
  "budget_max": null,
  "bedrooms": null,
  "property_type": "Townhouse",
  "communities": ["Palm Jumeirah", "Al Sufouh"],
  "max_metro_distance_m": null,
  "preferred_noise_level": "Lively",
  "lifestyle_tags": ["beach access", "lively atmosphere"],
  "preferred_yield": null,
  "must_have": ["community"],
  "nice_to_have": ["property_type", "beach access", "lively atmosphere"],
  "high_priority": ["beach_lifestyle"],
  "soft_preference_text": "lively beachfront townhouse lifestyle near coastal promenades",
  "residual_intent": "Al Sufouh area preference"
}

Example 6:
Query: "Modern home with park access and co-working lounge"
Output:
{
  "budget_min": null,
  "budget_max": null,
  "bedrooms": null,
  "property_type": null,
  "communities": [],
  "max_metro_distance_m": null,
  "preferred_noise_level": null,
  "lifestyle_tags": ["green parks", "co-working spaces"],
  "preferred_yield": null,
  "must_have": [],
  "nice_to_have": ["green parks", "co-working spaces"],
  "high_priority": ["lifestyle_amenities"],
  "soft_preference_text": "modern residential property with green park access and co-working lounge",
  "residual_intent": null
}
"""


class GeminiExtractionError(Exception):
    """Raised when Gemini extraction fails, times out, or returns invalid output."""

    def __init__(self, message: str, is_invalid_output: bool = False) -> None:
        super().__init__(message)
        self.is_invalid_output = is_invalid_output


@dataclass
class GeminiExtractionResult:
    """Raw structured dictionary extracted by Gemini plus telemetry."""

    raw_data: dict[str, Any]
    latency_ms: float
    token_usage: TokenUsage | None = None
    model: str | None = None


def _extract_token_usage(response: Any) -> TokenUsage | None:
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return None
    return TokenUsage(
        prompt_tokens=getattr(usage, "prompt_token_count", None),
        candidate_tokens=getattr(usage, "candidates_token_count", None),
        total_tokens=getattr(usage, "total_token_count", None),
    )


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


class GeminiPreferenceExtractor:
    """Dedicated wrapper around the official google-genai SDK for M2 extraction."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def extract(
        self,
        query: str,
        correction_instruction: str | None = None,
    ) -> GeminiExtractionResult:
        """Call Gemini structured JSON output to extract property preferences."""
        if not self._settings.has_gemini_api_key:
            raise GeminiExtractionError("GEMINI_API_KEY is not configured.")

        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise GeminiExtractionError(
                "google-genai SDK is not installed."
            ) from exc

        api_key = (self._settings.GEMINI_API_KEY or "").strip()
        timeout_ms = max(1000, int(self._settings.GEMINI_TIMEOUT_SECONDS * 1000))

        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )

        user_prompt = f"Query: {query.strip()}"
        if correction_instruction:
            user_prompt = (
                f"{user_prompt}\n\n"
                f"CORRECTION REQUIRED: {correction_instruction}\n"
                "Return ONLY valid JSON conforming strictly to the schema."
            )

        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=self._settings.GEMINI_TEMPERATURE,
            response_mime_type="application/json",
            response_schema=GeminiPreferenceSchema,
        )

        attempts = 1 + max(0, self._settings.GEMINI_MAX_RETRIES)
        last_error: Exception | None = None
        started = time.perf_counter()

        for attempt in range(1, attempts + 1):
            try:
                response = client.models.generate_content(
                    model=self._settings.GEMINI_MODEL,
                    contents=user_prompt,
                    config=config,
                )
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                raw_text = getattr(response, "text", None) or ""
                if not raw_text.strip():
                    raise GeminiExtractionError(
                        "Gemini returned an empty response body.",
                        is_invalid_output=True,
                    )

                cleaned_json = _strip_json_fences(raw_text)
                try:
                    parsed = json.loads(cleaned_json)
                except json.JSONDecodeError as exc:
                    raise GeminiExtractionError(
                        f"Gemini returned invalid JSON: {exc.msg}",
                        is_invalid_output=True,
                    ) from exc

                if not isinstance(parsed, dict):
                    raise GeminiExtractionError(
                        "Gemini returned JSON that is not an object.",
                        is_invalid_output=True,
                    )

                return GeminiExtractionResult(
                    raw_data=parsed,
                    latency_ms=latency_ms,
                    token_usage=_extract_token_usage(response),
                    model=self._settings.GEMINI_MODEL,
                )
            except GeminiExtractionError as exc:
                last_error = exc
                if exc.is_invalid_output:
                    raise
                logger.warning(
                    "Gemini API attempt %d/%d failed: %s",
                    attempt,
                    attempts,
                    type(exc).__name__,
                )
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Gemini API attempt %d/%d encountered %s",
                    attempt,
                    attempts,
                    type(exc).__name__,
                )

        raise GeminiExtractionError(
            f"Gemini extraction unavailable after {attempts} attempt(s): {type(last_error).__name__}"
        ) from last_error
