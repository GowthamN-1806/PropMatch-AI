"""Reproducible synthetic Dubai rental property dataset generator for PropMatch AI.

Generates 150 synthetic (demo) rental listings (`pm-rent-001`..`pm-rent-150`)
across all 10 Dubai communities using a fixed random seed, distinct monthly and
annual rental pricing, independent lease duration and payment frequency options,
and writes the output to ``data/raw/dubai_rentals_demo.json``.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from generate_properties import (
    ARCHITECTURAL_DESCRIPTORS,
    BEDROOM_SIZE_BANDS,
    COMMUNITY_PROFILES,
    CommunityProfile,
    _pick_bedrooms_and_bathrooms,
    compute_dataset_hash,
)

DEFAULT_RENTAL_SEED = 20260301
RENTAL_DATASET_NAME = "dubai_rentals_demo"
RENTAL_DATASET_VERSION = "1.0.0"
EXPECTED_RENTAL_COUNT = 150
DEFAULT_RENTAL_OUTPUT_PATH = REPO_ROOT / "data" / "raw" / "dubai_rentals_demo.json"

_COMMUNITY_TYPE_RENT_COUNTS: dict[str, dict[str, int]] = {
    "Dubai Marina": {"Studio": 3, "Apartment": 10, "Townhouse": 2, "Villa": 0},
    "Downtown Dubai": {"Studio": 3, "Apartment": 12, "Townhouse": 0, "Villa": 0},
    "Jumeirah Village Circle (JVC)": {"Studio": 4, "Apartment": 8, "Townhouse": 3, "Villa": 0},
    "Business Bay": {"Studio": 4, "Apartment": 11, "Townhouse": 0, "Villa": 0},
    "Dubai Hills Estate": {"Studio": 0, "Apartment": 6, "Townhouse": 5, "Villa": 4},
    "Dubai Creek Harbour": {"Studio": 2, "Apartment": 10, "Townhouse": 3, "Villa": 0},
    "Jumeirah Lake Towers (JLT)": {"Studio": 4, "Apartment": 11, "Townhouse": 0, "Villa": 0},
    "Palm Jumeirah": {"Studio": 2, "Apartment": 8, "Townhouse": 2, "Villa": 3},
    "Arabian Ranches": {"Studio": 0, "Apartment": 0, "Townhouse": 7, "Villa": 8},
    "Dubai Islands": {"Studio": 2, "Apartment": 7, "Townhouse": 3, "Villa": 3},
}


def _pick_lease_and_payment_terms(
    rng: random.Random,
    community_name: str,
    property_type: str,
) -> tuple[str, int, int, str, str]:
    """Select realistic, mutually consistent lease duration, furnishing, and payment terms."""
    short_term_friendly = community_name in {
        "Dubai Marina",
        "Downtown Dubai",
        "Business Bay",
        "Palm Jumeirah",
        "Dubai Islands",
        "Jumeirah Lake Towers (JLT)",
    } and property_type in {"Studio", "Apartment"}

    if short_term_friendly and rng.random() < 0.35:
        lease_type = "short_term"
        min_months = rng.choice([1, 2, 3])
        max_months = rng.choice([3, 6])
        if max_months < min_months:
            max_months = min_months + 2
        furnishing = "furnished"
        payment_frequency = "monthly"
        return lease_type, min_months, max_months, furnishing, payment_frequency

    if rng.random() < 0.28:
        lease_type = "flexible"
        min_months = rng.choice([1, 3, 6])
        max_months = rng.choice([12, 18, 24])
        furnishing = rng.choices(
            ["furnished", "semi_furnished", "unfurnished"],
            weights=[55, 25, 20],
            k=1,
        )[0]
        payment_frequency = rng.choice(["monthly", "quarterly", "semi_annual"])
        return lease_type, min_months, max_months, furnishing, payment_frequency

    lease_type = "long_term"
    min_months = 12
    max_months = rng.choice([12, 24, 36])
    furnishing = (
        rng.choices(["furnished", "semi_furnished", "unfurnished"], weights=[45, 25, 30], k=1)[0]
        if property_type in {"Studio", "Apartment"}
        else rng.choices(["furnished", "semi_furnished", "unfurnished"], weights=[25, 25, 50], k=1)[0]
    )
    payment_frequency = rng.choices(
        ["monthly", "quarterly", "semi_annual", "annual"],
        weights=[20, 35, 20, 25],
        k=1,
    )[0]
    return lease_type, min_months, max_months, furnishing, payment_frequency


def _build_rental_description(
    profile: CommunityProfile,
    property_type: str,
    bedrooms: int,
    size_sqft: int,
    metro_distance_m: int,
    noise_level: str,
    facilities: list[str],
    lease_duration_type: str,
    furnishing_status: str,
    payment_frequency: str,
) -> str:
    unit_label = "studio home" if bedrooms == 0 else f"{bedrooms}-bedroom {property_type.lower()} for rent"
    lease_label = lease_duration_type.replace("_", "-")
    furnish_label = furnishing_status.replace("_", " ")
    payment_label = payment_frequency.replace("_", "-")
    commute_phrase = (
        f"an easy {metro_distance_m}m walk to nearby metro connectivity"
        if metro_distance_m <= 1000
        else f"situated approximately {metro_distance_m / 1000:.1f} km from the nearest metro station with convenient road links"
    )
    facility_pair = " and ".join(facilities[:2])
    return (
        f"Synthetic demo rental listing representing a {furnish_label} {size_sqft:,} sq ft {unit_label} "
        f"in {profile.name}, offered on {lease_label} terms with {payment_label} payments. "
        f"Highlighting {profile.character_note}, it provides a {noise_level.lower()} ambient setting "
        f"with {commute_phrase}, near {facility_pair}."
    )


def _round_to_nearest(value: float, step: int) -> int:
    return max(step, int(round(value / step) * step))


def generate_synthetic_rentals(seed: int = DEFAULT_RENTAL_SEED) -> dict[str, Any]:
    """Generate 150 deterministic synthetic Dubai rental listings across 10 communities."""
    rng = random.Random(seed)
    rentals: list[dict[str, Any]] = []
    rental_counter = 1

    for profile in COMMUNITY_PROFILES:
        type_counts = _COMMUNITY_TYPE_RENT_COUNTS[profile.name]
        type_sequence: list[str] = []
        for prop_type, count in type_counts.items():
            type_sequence.extend([prop_type] * count)

        for index_in_community, prop_type in enumerate(type_sequence):
            bedrooms, bathrooms = _pick_bedrooms_and_bathrooms(rng, prop_type)
            size_low, size_high = BEDROOM_SIZE_BANDS[(prop_type, bedrooms)]
            size_sqft = int(round(rng.randint(size_low, size_high) / 10.0) * 10)

            implied_ppsf = rng.randint(*profile.ppsf_range)
            implied_yield_pct = rng.uniform(*profile.yield_range)
            base_annual = (implied_ppsf * size_sqft) * (implied_yield_pct / 100.0)

            lease_type, min_months, max_months, furnishing, payment_frequency = (
                _pick_lease_and_payment_terms(rng, profile.name, prop_type)
            )
            furnishing_factor = {
                "furnished": 1.14,
                "semi_furnished": 1.05,
                "unfurnished": 1.0,
            }[furnishing]

            annual_rent = _round_to_nearest(base_annual * furnishing_factor, 1000)

            # Distinct monthly rate: short-term seasonal stays command higher monthly premium,
            # while yearly contracts remain independent of 12x monthly convenience rates.
            monthly_premium = (
                rng.uniform(1.18, 1.32)
                if lease_type == "short_term"
                else rng.uniform(1.03, 1.09)
            )
            monthly_rent = _round_to_nearest((annual_rent / 12.0) * monthly_premium, 500)

            metro_distance_m = int(round(rng.randint(*profile.metro_distance_range) / 10.0) * 10)
            noise_level = rng.choice(profile.noise_options)
            sub_location = profile.sub_locations[
                (index_in_community + 1) % len(profile.sub_locations)
            ]
            facilities_count = rng.randint(3, min(5, len(profile.facilities_pool)))
            nearby_facilities = rng.sample(profile.facilities_pool, k=facilities_count)

            descriptor = rng.choice(ARCHITECTURAL_DESCRIPTORS[prop_type])
            unit_label = "Studio" if bedrooms == 0 else f"{bedrooms}BR {prop_type}"
            furnish_tag = "Furnished " if furnishing == "furnished" else ""
            title = f"{descriptor} {furnish_tag}{unit_label} for Rent in {sub_location} (Demo)"

            lifestyle_description = _build_rental_description(
                profile=profile,
                property_type=prop_type,
                bedrooms=bedrooms,
                size_sqft=size_sqft,
                metro_distance_m=metro_distance_m,
                noise_level=noise_level,
                facilities=nearby_facilities,
                lease_duration_type=lease_type,
                furnishing_status=furnishing,
                payment_frequency=payment_frequency,
            )

            rentals.append(
                {
                    "id": f"pm-rent-{rental_counter:03d}",
                    "listing_purpose": "rent",
                    "title": title,
                    "community": profile.name,
                    "location": f"{sub_location}, {profile.name}, Dubai",
                    "property_type": prop_type,
                    "bedrooms": bedrooms,
                    "bathrooms": bathrooms,
                    "price_aed": None,
                    "size_sqft": size_sqft,
                    "metro_distance_m": metro_distance_m,
                    "nearby_facilities": nearby_facilities,
                    "lifestyle_description": lifestyle_description,
                    "noise_level": noise_level,
                    "rental_yield": None,
                    "estimated_annual_rent": None,
                    "service_charge": None,
                    "investment_category": None,
                    "monthly_rent": monthly_rent,
                    "annual_rent": annual_rent,
                    "lease_duration_type": lease_type,
                    "minimum_lease_months": min_months,
                    "maximum_lease_months": max_months,
                    "furnishing_status": furnishing,
                    "payment_frequency": payment_frequency,
                    "property_image": None,
                    "is_demo_data": True,
                }
            )
            rental_counter += 1

    dataset_hash = compute_dataset_hash(rentals)
    return {
        "metadata": {
            "dataset_name": RENTAL_DATASET_NAME,
            "version": RENTAL_DATASET_VERSION,
            "sha256_hash": dataset_hash,
            "record_count": len(rentals),
            "seed": seed,
            "is_demo_data": True,
            "disclaimer": (
                "Synthetic Dubai rental demonstration listings for PropMatch AI. "
                "Not real rental availability or official market pricing."
            ),
        },
        "properties": rentals,
    }


def write_rental_dataset(
    output_path: Path = DEFAULT_RENTAL_OUTPUT_PATH,
    seed: int = DEFAULT_RENTAL_SEED,
) -> dict[str, Any]:
    """Generate and persist the synthetic rental dataset JSON file."""
    payload = generate_synthetic_rentals(seed=seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 150 synthetic Dubai rental listings for PropMatch AI."
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_RENTAL_SEED)
    parser.add_argument("--output", type=Path, default=DEFAULT_RENTAL_OUTPUT_PATH)
    args = parser.parse_args()

    payload = write_rental_dataset(output_path=args.output, seed=args.seed)
    meta = payload["metadata"]
    print(
        f"Generated {meta['record_count']} synthetic rental listings -> {args.output} "
        f"(sha256={meta['sha256_hash'][:12]}...)"
    )


if __name__ == "__main__":
    main()
