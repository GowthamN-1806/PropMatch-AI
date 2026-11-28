"""Reproducible synthetic Dubai property dataset generator for PropMatch AI.

Generates exactly 150 synthetic (demo) property records across 10 Dubai
communities using a fixed random seed, calculates a canonical SHA-256 dataset
hash, and writes the output to ``data/raw/dubai_properties_demo.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_SEED = 20260201
DATASET_NAME = "dubai_properties_demo"
DATASET_VERSION = "1.0.0"
EXPECTED_PROPERTY_COUNT = 150

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_PATH = REPO_ROOT / "data" / "raw" / "dubai_properties_demo.json"


@dataclass(frozen=True)
class CommunityProfile:
    """Domain calibration profile for a Dubai real estate community."""

    name: str
    sub_locations: tuple[str, ...]
    type_counts: dict[str, int]
    ppsf_range: tuple[int, int]
    yield_range: tuple[float, float]
    service_charge_per_sqft: tuple[float, float]
    metro_distance_range: tuple[int, int]
    noise_options: tuple[str, ...]
    facilities_pool: tuple[str, ...]
    character_note: str


COMMUNITY_PROFILES: tuple[CommunityProfile, ...] = (
    CommunityProfile(
        name="Dubai Marina",
        sub_locations=(
            "Marina Promenade",
            "Marina Gate Precinct",
            "JBR Walk Edge",
            "Marina Quays",
            "Al Marsa Street",
        ),
        type_counts={"Studio": 3, "Apartment": 10, "Townhouse": 2, "Villa": 0},
        ppsf_range=(1850, 2750),
        yield_range=(5.8, 6.9),
        service_charge_per_sqft=(16.0, 23.0),
        metro_distance_range=(220, 880),
        noise_options=("Moderate", "Lively"),
        facilities_pool=(
            "DMCC Metro Station",
            "Marina Walk Promenade",
            "Waterfront Dining Strip",
            "Marina Mall",
            "Beachfront Jogging Track",
            "Yacht Club Berths",
            "Fitness Studio",
        ),
        character_note="walkable waterfront living with strong short- and long-term tenant demand",
    ),
    CommunityProfile(
        name="Downtown Dubai",
        sub_locations=(
            "Boulevard Crescent",
            "Opera District",
            "Old Town Quarter",
            "South Ridge",
            "Fountain Views Corridor",
        ),
        type_counts={"Studio": 3, "Apartment": 12, "Townhouse": 0, "Villa": 0},
        ppsf_range=(2450, 3650),
        yield_range=(5.2, 6.3),
        service_charge_per_sqft=(20.0, 29.0),
        metro_distance_range=(250, 950),
        noise_options=("Moderate", "Lively"),
        facilities_pool=(
            "Burj Khalifa / Dubai Mall Metro",
            "Dubai Mall Retail",
            "Dubai Opera Cultural Plaza",
            "Burj Park",
            "Sheikh Mohammed bin Rashid Boulevard",
            "Concierge Lobby",
            "Executive Co-Working Lounge",
        ),
        character_note="prime urban core access suited to executives and trophy-asset buyers",
    ),
    CommunityProfile(
        name="Jumeirah Village Circle (JVC)",
        sub_locations=(
            "District 10",
            "District 12",
            "District 14",
            "Circle Mall Precinct",
            "District 15 Greenbelt",
        ),
        type_counts={"Studio": 4, "Apartment": 8, "Townhouse": 3, "Villa": 0},
        ppsf_range=(1050, 1480),
        yield_range=(6.8, 8.1),
        service_charge_per_sqft=(10.5, 15.5),
        metro_distance_range=(2400, 4400),
        noise_options=("Quiet", "Moderate"),
        facilities_pool=(
            "Circle Mall",
            "Community Pocket Parks",
            "Neighborhood Nursery",
            "Cycling & Jogging Loop",
            "Supermarket & Pharmacy",
            "Family Fitness Club",
        ),
        character_note="value-oriented residential enclave favored by yield-focused investors and young families",
    ),
    CommunityProfile(
        name="Business Bay",
        sub_locations=(
            "Canal Front Promenade",
            "Bay Square",
            "Marasi Drive",
            "Executive Towers District",
            "Al Amal Street",
        ),
        type_counts={"Studio": 4, "Apartment": 11, "Townhouse": 0, "Villa": 0},
        ppsf_range=(1700, 2500),
        yield_range=(6.1, 7.3),
        service_charge_per_sqft=(16.5, 24.0),
        metro_distance_range=(280, 980),
        noise_options=("Moderate", "Lively"),
        facilities_pool=(
            "Business Bay Metro Station",
            "Dubai Water Canal Boardwalk",
            "Bay Avenue Retail",
            "Co-Working Hubs",
            "Specialty Cafes",
            "Rooftop Lap Pool",
        ),
        character_note="fast-paced commercial and canal-side corridor minutes from DIFC and Downtown",
    ),
    CommunityProfile(
        name="Dubai Hills Estate",
        sub_locations=(
            "Park Heights",
            "Maple Cluster",
            "Sidra Villas",
            "Golf Place",
            "Collective Precinct",
        ),
        type_counts={"Studio": 0, "Apartment": 6, "Townhouse": 5, "Villa": 4},
        ppsf_range=(1650, 2600),
        yield_range=(4.8, 6.2),
        service_charge_per_sqft=(4.5, 16.0),
        metro_distance_range=(2800, 5200),
        noise_options=("Quiet", "Moderate"),
        facilities_pool=(
            "Dubai Hills Mall",
            "18-Hole Championship Golf Course",
            "Dubai Hills Central Park",
            "King's College Hospital",
            "GEMS International School",
            "Dedicated Cycling Track",
        ),
        character_note="master-planned green community balancing family tranquility with central connectivity",
    ),
    CommunityProfile(
        name="Dubai Creek Harbour",
        sub_locations=(
            "Creek Beach",
            "Creek Island Promenade",
            "Harbour Gate",
            "Creekside 18",
            "Palace Residences Quarter",
        ),
        type_counts={"Studio": 2, "Apartment": 10, "Townhouse": 3, "Villa": 0},
        ppsf_range=(1850, 2650),
        yield_range=(5.6, 6.7),
        service_charge_per_sqft=(14.0, 21.0),
        metro_distance_range=(1400, 3200),
        noise_options=("Quiet", "Moderate"),
        facilities_pool=(
            "Creek Marina Yacht Club",
            "Creek Beach Boardwalk",
            "Ras Al Khor Wildlife Sanctuary Views",
            "Harbour Promenade Cafes",
            "Waterfront Fitness Deck",
            "Children's Splash Park",
        ),
        character_note="contemporary waterfront district offering skyline sunsets and pedestrian plazas",
    ),
    CommunityProfile(
        name="Jumeirah Lake Towers (JLT)",
        sub_locations=(
            "Cluster D Lakefront",
            "Cluster I",
            "Cluster O",
            "Cluster U",
            "JLT Central Park Edge",
        ),
        type_counts={"Studio": 4, "Apartment": 11, "Townhouse": 0, "Villa": 0},
        ppsf_range=(1300, 1850),
        yield_range=(6.5, 7.8),
        service_charge_per_sqft=(13.5, 19.5),
        metro_distance_range=(180, 750),
        noise_options=("Moderate", "Lively"),
        facilities_pool=(
            "Sobha Realty Metro Station",
            "DMCC Metro Station",
            "JLT Lakeside Promenade",
            "JLT Community Park",
            "Neighborhood Bistros",
            "24/7 Grocery & Clinic",
        ),
        character_note="transit-first lakeside clusters prized for high rental occupancy and walkability",
    ),
    CommunityProfile(
        name="Palm Jumeirah",
        sub_locations=(
            "Golden Mile",
            "Shoreline Boulevard",
            "West Crescent",
            "Frond Garden Villas",
            "Palm Trunk Promenade",
        ),
        type_counts={"Studio": 2, "Apartment": 8, "Townhouse": 2, "Villa": 3},
        ppsf_range=(2650, 4300),
        yield_range=(4.4, 5.7),
        service_charge_per_sqft=(8.0, 28.0),
        metro_distance_range=(1100, 3600),
        noise_options=("Quiet", "Moderate"),
        facilities_pool=(
            "Private Beach Access",
            "Nakheel Mall",
            "Al Ittihad Park",
            "Palm Monorail Station",
            "Resort Spa & Beach Clubs",
            "Waterfront Running Path",
        ),
        character_note="resort-caliber island living with private coastal access and iconic sea vistas",
    ),
    CommunityProfile(
        name="Arabian Ranches",
        sub_locations=(
            "Alma Community",
            "Saheel Enclave",
            "Mirador",
            "Palmera",
            "Ranches Souk Quarter",
        ),
        type_counts={"Studio": 0, "Apartment": 0, "Townhouse": 7, "Villa": 8},
        ppsf_range=(1450, 2250),
        yield_range=(4.3, 5.4),
        service_charge_per_sqft=(3.8, 6.8),
        metro_distance_range=(5500, 9200),
        noise_options=("Quiet",),
        facilities_pool=(
            "Arabian Ranches Golf Club",
            "Ranches Souk",
            "Jumeirah English Speaking School",
            "Equestrian & Polo Club",
            "Shaded Tree-Lined Trails",
            "Community Tennis Courts",
        ),
        character_note="established suburban villa sanctuary known for quiet streets, gardens, and schools",
    ),
    CommunityProfile(
        name="Dubai Islands",
        sub_locations=(
            "Island A Marina District",
            "Centara Waterfront",
            "South Beach Residences",
            "Deira Corniche Overlook",
            "Island B Resort Quarter",
        ),
        type_counts={"Studio": 2, "Apartment": 7, "Townhouse": 3, "Villa": 3},
        ppsf_range=(1600, 2450),
        yield_range=(5.7, 6.9),
        service_charge_per_sqft=(7.5, 18.0),
        metro_distance_range=(2100, 4300),
        noise_options=("Quiet", "Moderate"),
        facilities_pool=(
            "Blue-Flag Island Beach",
            "Waterfront Marina Promenade",
            "Coastal Cycling Path",
            "Boutique Resort Dining",
            "Community Wellness Center",
            "Retail Boardwalk",
        ),
        character_note="emerging coastal destination combining beachfront residences with long-term appreciation potential",
    ),
)

BEDROOM_SIZE_BANDS: dict[tuple[str, int], tuple[int, int]] = {
    ("Studio", 0): (390, 560),
    ("Apartment", 1): (700, 1020),
    ("Apartment", 2): (1150, 1620),
    ("Apartment", 3): (1750, 2380),
    ("Apartment", 4): (2550, 3350),
    ("Townhouse", 3): (2150, 2650),
    ("Townhouse", 4): (2650, 3150),
    ("Villa", 4): (3650, 4600),
    ("Villa", 5): (4700, 5850),
    ("Villa", 6): (5900, 7200),
}

ARCHITECTURAL_DESCRIPTORS: dict[str, tuple[str, ...]] = {
    "Studio": ("Bright Open-Plan", "Smart Corner", "Modern Compact", "Sunlit Designer"),
    "Apartment": (
        "Floor-to-Ceiling Glass",
        "Spacious Corner",
        "Panoramic Balcony",
        "Contemporary Open-Kitchen",
        "Dual-Aspect",
    ),
    "Townhouse": (
        "End-Unit Garden",
        "Park-Facing",
        "Double-Height Living",
        "Family Courtyard",
    ),
    "Villa": (
        "Private Pool",
        "Signature Corner-Plot",
        "Lush Landscaped",
        "Architectural Atrium",
    ),
}


def _pick_bedrooms_and_bathrooms(
    rng: random.Random,
    property_type: str,
) -> tuple[int, int]:
    if property_type == "Studio":
        return 0, 1
    if property_type == "Apartment":
        bedrooms = rng.choices([1, 2, 3, 4], weights=[35, 40, 18, 7], k=1)[0]
        bathrooms = 1 if bedrooms == 1 else bedrooms + rng.choice([0, 1])
        return bedrooms, bathrooms
    if property_type == "Townhouse":
        bedrooms = rng.choices([3, 4], weights=[60, 40], k=1)[0]
        return bedrooms, bedrooms + 1
    bedrooms = rng.choices([4, 5, 6], weights=[45, 40, 15], k=1)[0]
    return bedrooms, bedrooms + 1


def _determine_investment_category(rental_yield: float, price_aed: int) -> str:
    if price_aed >= 5_500_000:
        return "Luxury Lifestyle"
    if rental_yield >= 6.8:
        return "High Yield"
    if rental_yield >= 5.7:
        return "Balanced Growth"
    return "Capital Appreciation"


def _build_lifestyle_description(
    profile: CommunityProfile,
    property_type: str,
    bedrooms: int,
    size_sqft: int,
    metro_distance_m: int,
    noise_level: str,
    facilities: list[str],
) -> str:
    unit_label = "studio residence" if bedrooms == 0 else f"{bedrooms}-bedroom {property_type.lower()}"
    commute_phrase = (
        f"an easy {metro_distance_m}m walk to nearby metro connectivity"
        if metro_distance_m <= 1000
        else f"situated approximately {metro_distance_m / 1000:.1f} km from the nearest metro station with convenient road links"
    )
    facility_pair = " and ".join(facilities[:2])
    return (
        f"Synthetic demo listing representing a {size_sqft:,} sq ft {unit_label} in "
        f"{profile.name}, featuring {profile.character_note}. "
        f"The home offers a {noise_level.lower()} ambient setting with {commute_phrase}, "
        f"and close access to {facility_pair}."
    )


def compute_dataset_hash(properties: list[dict[str, Any]]) -> str:
    """Compute a deterministic SHA-256 hash over canonical JSON property records."""
    canonical = json.dumps(properties, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def generate_synthetic_properties(seed: int = DEFAULT_SEED) -> dict[str, Any]:
    """Generate exactly 150 reproducible synthetic Dubai properties."""
    rng = random.Random(seed)
    properties: list[dict[str, Any]] = []
    sequence_num = 1

    for profile in COMMUNITY_PROFILES:
        # Build deterministic, shuffled property type list for this community.
        community_types: list[str] = []
        for prop_type, count in profile.type_counts.items():
            community_types.extend([prop_type] * count)
        rng.shuffle(community_types)

        for prop_type in community_types:
            bedrooms, bathrooms = _pick_bedrooms_and_bathrooms(rng, prop_type)
            min_sqft, max_sqft = BEDROOM_SIZE_BANDS[(prop_type, bedrooms)]
            size_sqft = rng.randrange(min_sqft, max_sqft + 1, 10)

            base_ppsf = rng.uniform(*profile.ppsf_range)
            type_multiplier = {
                "Studio": 1.04,
                "Apartment": 1.0,
                "Townhouse": 0.94,
                "Villa": 1.12,
            }[prop_type]
            raw_price = size_sqft * base_ppsf * type_multiplier
            price_aed = max(400_000, int(round(raw_price / 5000.0) * 5000))

            # Larger units slightly compress gross yield; studios/1BR expand yield.
            yield_adjustment = 0.25 if bedrooms <= 1 else (-0.25 if prop_type == "Villa" else 0.0)
            target_yield = max(
                3.8,
                rng.uniform(*profile.yield_range) + yield_adjustment,
            )
            estimated_annual_rent = max(
                28_000,
                int(round((price_aed * (target_yield / 100.0)) / 1000.0) * 1000),
            )
            rental_yield = round((estimated_annual_rent / price_aed) * 100.0, 2)

            if prop_type in ("Villa", "Townhouse"):
                sc_rate = rng.uniform(
                    profile.service_charge_per_sqft[0],
                    min(10.5, profile.service_charge_per_sqft[1]),
                )
            else:
                sc_rate = rng.uniform(
                    max(10.5, profile.service_charge_per_sqft[0]),
                    profile.service_charge_per_sqft[1],
                )
            service_charge = round(size_sqft * sc_rate, 2)

            metro_distance_m = rng.randrange(*profile.metro_distance_range, 10)
            noise_level = rng.choice(profile.noise_options)
            sub_location = rng.choice(profile.sub_locations)
            facility_count = rng.randint(4, min(6, len(profile.facilities_pool)))
            nearby_facilities = rng.sample(profile.facilities_pool, k=facility_count)

            descriptor = rng.choice(ARCHITECTURAL_DESCRIPTORS[prop_type])
            unit_title = "Studio" if bedrooms == 0 else f"{bedrooms}BR {prop_type}"
            title = f"{descriptor} {unit_title} in {sub_location} (Demo)"

            lifestyle_description = _build_lifestyle_description(
                profile=profile,
                property_type=prop_type,
                bedrooms=bedrooms,
                size_sqft=size_sqft,
                metro_distance_m=metro_distance_m,
                noise_level=noise_level,
                facilities=nearby_facilities,
            )

            investment_category = _determine_investment_category(rental_yield, price_aed)
            property_id = f"pm-dxb-{sequence_num:03d}"
            sequence_num += 1

            properties.append(
                {
                    "id": property_id,
                    "title": title,
                    "community": profile.name,
                    "location": f"{sub_location}, {profile.name}, Dubai",
                    "property_type": prop_type,
                    "bedrooms": bedrooms,
                    "bathrooms": bathrooms,
                    "price_aed": price_aed,
                    "size_sqft": size_sqft,
                    "metro_distance_m": metro_distance_m,
                    "nearby_facilities": nearby_facilities,
                    "lifestyle_description": lifestyle_description,
                    "noise_level": noise_level,
                    "rental_yield": rental_yield,
                    "estimated_annual_rent": estimated_annual_rent,
                    "service_charge": service_charge,
                    "investment_category": investment_category,
                    "property_image": None,
                    "is_demo_data": True,
                }
            )

    if len(properties) != EXPECTED_PROPERTY_COUNT:
        raise RuntimeError(
            f"Expected {EXPECTED_PROPERTY_COUNT} properties, generated {len(properties)}."
        )

    dataset_hash = compute_dataset_hash(properties)
    return {
        "metadata": {
            "dataset_name": DATASET_NAME,
            "version": DATASET_VERSION,
            "seed": seed,
            "record_count": len(properties),
            "sha256_hash": dataset_hash,
            "is_demo_data": True,
        },
        "properties": properties,
    }


def write_dataset(
    output_path: Path = DEFAULT_OUTPUT_PATH,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Generate and persist the synthetic dataset JSON to disk."""
    payload = generate_synthetic_properties(seed=seed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 150 reproducible synthetic Dubai property records."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Output JSON file path under data/raw/.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="Fixed random seed for deterministic dataset generation.",
    )
    args = parser.parse_args()

    payload = write_dataset(output_path=args.output, seed=args.seed)
    meta = payload["metadata"]
    print(
        f"Generated {meta['record_count']} synthetic properties -> {args.output} "
        f"(version={meta['version']}, seed={meta['seed']}, sha256={meta['sha256_hash']})"
    )


if __name__ == "__main__":
    main()
